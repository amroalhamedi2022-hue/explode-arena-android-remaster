"""Decode the Okumura LZARI stream used by Explode Arena (4096-byte dictionary)."""

from bisect import bisect_right
from itertools import accumulate
import struct

WINDOW = 4096
MATCH_LIMIT = 60
SYMBOLS = 314
QUARTER = 32768
POSITION = tuple(reversed(tuple(accumulate(
    (10000 // (index + 200) for index in range(WINDOW, 0, -1)), initial=0
))))
POSITION_ASCENDING = POSITION[::-1]


def decode(stream, expected):
    if len(stream) < 7 or not 0 < expected <= 16 * 1024 ** 2:
        raise ValueError("Invalid LZARI stream size")
    if struct.unpack_from("<I", stream)[0] != expected:
        raise ValueError("LZARI length differs from PAK index")

    bit_offset = 32
    bit_end = len(stream) * 8

    def bit():
        nonlocal bit_offset
        if bit_offset >= bit_end + 17:
            raise ValueError("Truncated LZARI arithmetic stream")
        index = bit_offset
        bit_offset += 1
        return (stream[index // 8] >> (7 - index % 8)) & 1 if index < bit_end else 0

    low, high, value = 0, 4 * QUARTER, 0
    for _ in range(17):
        value = (value << 1) | bit()

    def select(descending, ascending=None):
        nonlocal low, high, value
        width = high - low
        target = ((value - low + 1) * descending[0] - 1) // width
        if ascending is not None:
            index = len(descending) - bisect_right(ascending, target)
        else:
            first, last = 1, len(descending) - 1
            while first < last:
                middle = (first + last) // 2
                if descending[middle] > target:
                    first = middle + 1
                else:
                    last = middle
            index = first

        high = low + width * descending[index - 1] // descending[0]
        low += width * descending[index] // descending[0]
        while True:
            if low >= 2 * QUARTER:
                shift = 2 * QUARTER
            elif low >= QUARTER and high <= 3 * QUARTER:
                shift = QUARTER
            elif high <= 2 * QUARTER:
                shift = 0
            else:
                return index
            low = (low - shift) * 2
            high = (high - shift) * 2
            value = (value - shift) * 2 + bit()

    symbols = [-1, *range(SYMBOLS)]
    frequencies = [0] + [1] * SYMBOLS
    cumulative = list(range(SYMBOLS, -1, -1))
    cursor = WINDOW - MATCH_LIMIT
    dictionary = bytearray(b" " * cursor + bytes(MATCH_LIMIT))
    output = bytearray()
    while len(output) < expected:
        index = select(cumulative)
        symbol = symbols[index]
        if cumulative[0] >= QUARTER - 1:
            total = 0
            for rank in range(SYMBOLS, 0, -1):
                cumulative[rank] = total
                frequencies[rank] = (frequencies[rank] + 1) // 2
                total += frequencies[rank]
            cumulative[0] = total
        rank = index
        while frequencies[rank] == frequencies[rank - 1]:
            rank -= 1
        symbols[index], symbols[rank] = symbols[rank], symbols[index]
        frequencies[rank] += 1
        for preceding in range(rank):
            cumulative[preceding] += 1

        if symbol < 256:
            output.append(symbol)
            dictionary[cursor] = symbol
            cursor = (cursor + 1) % WINDOW
        else:
            length = symbol - 253
            if len(output) + length > expected:
                raise ValueError("LZARI match extends beyond declared length")
            source = (cursor - select(POSITION, POSITION_ASCENDING)) % WINDOW
            for displacement in range(length):
                byte = dictionary[(source + displacement) % WINDOW]
                output.append(byte)
                dictionary[cursor] = byte
                cursor = (cursor + 1) % WINDOW
    return bytes(output)
