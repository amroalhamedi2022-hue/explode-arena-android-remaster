"""Cross-check captured RGB565 flash semantics against the private original ARM routine."""

import argparse
from pathlib import Path
from random import Random
import struct

from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
    UC_ARM_REG_SP,
)

from verify_live_hd_frames import Flash, Frame, apply_flash
from verify_original_guest_blits import DEST, RETURN, STACK, guest


def verify(guest_app):
    vm = guest(guest_app.read_bytes())
    source, cutoff, feedback = 0x60000000, 0x60020000, 0x60040000
    for address in (source, cutoff, feedback):
        vm.mem_map(address, 0x20000)

    pitch, bottom = 192, 216
    count = pitch * (bottom + 1)
    frame = Frame(1, DEST + 8 * 384 + 16, 176, 208, 384)
    rng = Random(20261204)
    cases = ((False, 0), (False, 72), (False, 256), (True, 96), (True, 256))
    for invert, progress in cases:
        saved = rng.randbytes(count * 2)
        thresholds = rng.randbytes(count)
        history = rng.randbytes(count)
        rows = [
            (saved[row * 384:(row + 1) * 384],
             thresholds[row * pitch:(row + 1) * pitch],
             history[row * pitch:(row + 1) * pitch])
            for row in range(bottom + 1)
        ]
        flash = Flash(0, invert, progress, rows)

        sp = STACK + 0x8000
        vm.mem_write(source, saved)
        vm.mem_write(cutoff, thresholds)
        vm.mem_write(feedback, history)
        vm.mem_write(DEST, bytes(count * 2))
        vm.mem_write(sp, struct.pack("<4I", pitch, bottom, invert, progress))
        for register, value in ((UC_ARM_REG_R0, DEST), (UC_ARM_REG_R1, source),
                                (UC_ARM_REG_R2, cutoff), (UC_ARM_REG_R3, feedback),
                                (UC_ARM_REG_SP, sp), (UC_ARM_REG_LR, RETURN)):
            vm.reg_write(register, value)
        vm.emu_start(0x1000AD40, RETURN, count=8000000)
        if vm.reg_read(UC_ARM_REG_PC) != RETURN:
            raise RuntimeError("Original RGB565 flash did not return")
        actual = [
            color for row in range(frame.height)
            for color in struct.unpack("<176H", vm.mem_read(frame.base + row * frame.stride, 352))
        ]
        expected = [0] * len(actual)
        apply_flash(frame, flash, expected, bytearray(len(expected)))
        if actual != expected:
            raise ValueError(f"RGB565 flash parity failed for direction={invert}, progress={progress}")
    print(f"PASS {len(cases)} original ARM flash cases with {frame.width * frame.height} pixels each")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("guest_app", type=Path)
    args = parser.parse_args()
    verify(args.guest_app)
