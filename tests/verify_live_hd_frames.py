"""Verify ordered RGB565 replay of the original game's private EKA2L1 frame trace."""

import argparse
from collections import Counter
from dataclasses import dataclass, field
from hashlib import sha256
import json
from pathlib import Path
import struct


ROUTINES = {
    0x1002C0C0: ("tile-opaque", 4),
    0x1002C58C: ("tile-keyed", 4),
    0x1002C614: ("tile-keyed", 4),
    0x1002C69C: ("tile-blend75", 4),
    0x1002C790: ("tile-blend50", 4),
    0x1002C86C: ("tile-blend25", 4),
    0x1002C960: ("tile-add", 4),
    0x1002CA54: ("tile-subtract", 4),
    0x1002CB30: ("sprite-keyed", 8),
    0x1002D050: ("sprite-keyed", 8),
    0x1002D100: ("sprite-blend25", 8),
    0x1002D1C4: ("sprite-blend50", 8),
    0x1002D27C: ("sprite-blend75", 8),
    0x1002D340: ("sprite-add", 8),
    0x1002D404: ("sprite-subtract", 8),
    0x1002D4C8: ("sprite-shadow", 8),
}


@dataclass
class Flash:
    draw_index: int
    invert: bool
    progress: int
    rows: list[tuple[bytes, bytes, bytes]] = field(default_factory=list)


@dataclass
class Frame:
    update: int
    base: int
    width: int
    height: int
    stride: int
    before: list[bytes] = field(default_factory=list)
    after: list[bytes] = field(default_factory=list)
    draws: list[tuple] = field(default_factory=list)
    rejections: int = 0
    flashes: list[Flash] = field(default_factory=list)


def frames(log):
    current = None
    previous_update = 0
    flash = None
    with log.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            _, flash_separator, message = line.partition("EA_FLASH_")
            if flash_separator:
                kind, update, number, *args = message.split()
                if (current is None or current.update != int(update) or current.after
                        or int(number) != len(current.flashes) + 1 or int(number) > 4):
                    raise ValueError(f"Flash record outside frame {update}")
                if kind == "BEGIN":
                    draw_index, invert, progress = map(int, args)
                    if (flash is not None or len(current.before) != current.height
                            or draw_index != len(current.draws)
                            or invert not in (0, 1) or not 0 <= progress <= 256):
                        raise ValueError(f"Invalid RGB565 flash in frame {update}")
                    flash = Flash(draw_index, bool(invert), progress)
                elif kind == "ROW":
                    row, *encoded = args
                    values = tuple(bytes.fromhex(value) for value in encoded)
                    if (flash is None or int(row) != len(flash.rows) or int(row) > current.height + 8
                            or tuple(map(len, values)) != (current.stride, current.stride // 2,
                                                          current.stride // 2)):
                        raise ValueError(f"Invalid RGB565 flash row in frame {update}")
                    flash.rows.append(values)
                elif kind == "END":
                    if flash is None or args or len(flash.rows) != current.height + 9:
                        raise ValueError(f"Incomplete RGB565 flash in frame {update}")
                    current.flashes.append(flash)
                    flash = None
                else:
                    raise ValueError(f"Unknown RGB565 flash record: {kind}")
                continue
            _, separator, message = line.partition("EA_FRAME_")
            if not separator:
                continue
            kind, *args = message.split()
            if kind == "HOOK":
                continue
            update = int(args.pop(0))
            if flash is not None:
                raise ValueError(f"Unexpected frame operation within RGB565 flash in {update}")
            if kind == "BEGIN":
                if current is not None or update <= previous_update:
                    raise ValueError(f"Unexpected frame start {update}")
                base = int(args[0], 16)
                width, height, stride = map(int, args[1:])
                if (width, height, stride) != (176, 208, 384) or base & 1:
                    raise ValueError(f"Unsupported frame geometry at {update}")
                current = Frame(update, base, width, height, stride)
                continue
            if current is None or current.update != update:
                raise ValueError(f"Record outside frame {update}")
            if kind == "ROW":
                phase, row, pixels = args
                if phase not in ("before", "after"):
                    raise ValueError(f"Unknown capture phase {phase}")
                rows = current.before if phase == "before" else current.after
                if int(row) != len(rows) or int(row) >= current.height:
                    raise ValueError(f"Out-of-order row in {update} {phase}")
                if phase == "before" and current.draws:
                    raise ValueError(f"Initial row after draw in {update}")
                if phase == "after" and len(current.before) != current.height:
                    raise ValueError(f"Missing initial rows in {update}")
                values = bytes.fromhex(pixels)
                if len(values) != current.width * 2:
                    raise ValueError(f"Unexpected row width at {update} {phase} {row}")
                rows.append(values)
            elif kind == "DRAW":
                if len(current.before) != current.height or current.after or len(current.draws) >= 8192:
                    raise ValueError(f"Draw outside ordered capture in {update}")
                address, mode, destination, width, height, skip, indexed, colors = args
                routine, bpp = ROUTINES[int(address, 16)]
                width, height, skip = int(width), int(height), int(skip)
                pixels, palette = bytes.fromhex(indexed), bytes.fromhex(colors)
                if (mode != routine or not 0 < width <= 176 or not 0 < height <= 208
                        or not 0 <= skip <= 1024 or (bpp == 4 and (width, height, skip) != (8, 8, 0))
                        or (bpp == 8 and width % 8)
                        or len(pixels) != width * height * bpp // 8
                        or len(palette) != 2 * (1 << bpp)):
                    raise ValueError(f"Invalid indexed draw in {update}")
                current.draws.append((mode, bpp, int(destination, 16), width, height, pixels, palette))
            elif kind == "END":
                recorded, rejects = map(int, args)
                if recorded != len(current.draws) or rejects < len(current.flashes):
                    raise ValueError(f"Frame count mismatch at {update}")
                current.rejections = rejects
                if len(current.before) != current.height or len(current.after) != current.height:
                    raise ValueError(f"Missing capture rows at {update}")
                yield current
                previous_update = update
                current = None
            else:
                raise ValueError(f"Unknown capture record: {kind}")
    # A collection process can be stopped in the middle of its last frame.


def blend(mode, source, destination):
    color = 0
    for shift in (0, 6, 11):
        s, d = (source >> shift) & 31, (destination >> shift) & 31
        if mode.endswith("blend75"):
            value = (3 * s + d) // 4
        elif mode.endswith("blend50"):
            value = (s + d) // 2
        elif mode.endswith("blend25"):
            value = (s + 3 * d) // 4
        elif mode.endswith("-add"):
            value = min(31, s + d)
        elif mode == "sprite-shadow":
            value = 3 * d // 4
        else:
            value = max(0, d - s)
        color |= value << shift
    return color


def apply_flash(frame, flash, colors, covered):
    pitch = frame.stride // 2
    saved, threshold, initial_history = (b"".join(items) for items in zip(*flash.rows))
    source = struct.unpack(f"<{len(saved) // 2}H", saved)
    history = bytearray(initial_history)
    for position in range(7 * pitch, 9 * pitch):
        if threshold[position] < flash.progress:
            history[position] = min(255, history[position] + 32)

    masked = 0
    snapshot_difference = 0
    for y in range(frame.height):
        row = (y + 8) * pitch
        for x in range(pitch):
            position = row + x
            below = history[position + pitch]
            if threshold[position + pitch] < flash.progress:
                history[position + pitch] = min(255, below + 64)
            strength = (below + history[position - 1] + history[position + 1]
                        + history[position - pitch]) // 4
            history[position] = strength
            if 8 <= x < frame.width + 8:
                target = y * frame.width + x - 8
                base = source[position]
                snapshot_difference += base != colors[target]
                strength = 256 - strength if flash.invert else strength
                if strength > 192:
                    colors[target] = 65535
                    masked += 1
                else:
                    amount = strength // 8
                    colors[target] = sum(min(31, ((base >> shift) & 31) + amount) << shift
                                         for shift in (0, 6, 11))
                covered[target] = 1
    return {
        "draw_index": flash.draw_index,
        "towards_saved_bitmap": flash.invert,
        "progress": flash.progress,
        "saturated_pixels": masked,
        "saved_bitmap_mismatches_before_effect": snapshot_difference,
    }


def replay(frame):
    packed_before, packed_after = b"".join(frame.before), b"".join(frame.after)
    layout = f"<{frame.width * frame.height}H"
    colors = list(struct.unpack(layout, packed_before))
    actual = struct.unpack(layout, packed_after)
    guarded = frame.base - 8 * frame.stride - 16
    unsupported_destination = 0
    covered = bytearray(len(colors))
    counts = Counter()
    indexed = iter(frame.draws)
    flashes = iter(frame.flashes)
    flash = next(flashes, None)
    transitions = []
    for draw_index in range(len(frame.draws) + 1):
        while flash is not None and flash.draw_index == draw_index:
            transitions.append(apply_flash(frame, flash, colors, covered))
            flash = next(flashes, None)
        if draw_index == len(frame.draws):
            break
        mode, bpp, destination, width, height, pixels, palette = next(indexed)
        offset = destination - guarded
        y, x_bytes = divmod(offset, frame.stride)
        x = x_bytes // 2
        counts[mode] += 1
        if x_bytes & 1 or x + width > frame.stride // 2 or y < 0 or y + height > frame.height + 16:
            unsupported_destination += 1
            continue
        x -= 8
        y -= 8
        palette = struct.unpack(f"<{1 << bpp}H", palette)
        uses_blend = mode not in ("tile-opaque", "tile-keyed", "sprite-keyed")
        for sy in range(max(0, -y), min(height, frame.height - y)):
            for sx in range(max(0, -x), min(width, frame.width - x)):
                i = sy * width + sx
                if bpp == 4:
                    index = (pixels[i // 2] >> (4 * (i & 1))) & 15
                else:
                    index = pixels[i]
                if mode == "tile-opaque" or index:
                    pos = (y + sy) * frame.width + x + sx
                    source = palette[index]
                    colors[pos] = blend(mode, source, colors[pos]) if uses_blend else source
                    covered[pos] = 1
    mismatches = [i for i, (a, b) in enumerate(zip(colors, actual)) if a != b]
    return {
        "update": frame.update,
        "draws": dict(counts),
        "rejected_hooks": frame.rejections,
        "unreplayed_rejections": frame.rejections - len(transitions),
        "verified_flash_transforms": transitions,
        "unsupported_destinations": unsupported_destination,
        "covered_pixels": sum(covered),
        "rgb565_pixel_mismatches": len(mismatches),
        "covered_pixel_mismatches": sum(covered[i] for i in mismatches),
        "original_sha256": sha256(packed_after).hexdigest(),
        "replay_sha256": sha256(struct.pack(layout, *colors)).hexdigest(),
    }


def verify(log):
    results = [replay(frame) for frame in frames(log)]
    if not results:
        raise ValueError("No complete captured frames")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.log), indent=2))
