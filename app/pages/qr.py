"""QR symbols for a wa.me link. Byte mode, error correction M, versions 1 to 6.

The drawing is SVG rectangles. No image file and no extra library.
"""

from __future__ import annotations

_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]

# (ecc codewords per block, number of blocks, data codewords per block, remainder bits)
_VERSIONS = {
    1: (10, 1, 16, 0),
    2: (16, 1, 28, 7),
    3: (26, 1, 44, 7),
    4: (18, 2, 32, 7),
    5: (24, 2, 43, 7),
    6: (16, 4, 27, 7),
}
_ALIGN = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34]}


def _rs_block(data: list[int], ecc_len: int) -> list[int]:
    gen = [1]
    for i in range(ecc_len):
        gen = _poly_mul(gen, [1, _EXP[i]])
    padded = data + [0] * ecc_len
    for i in range(len(data)):
        factor = padded[i]
        if factor == 0:
            continue
        log_factor = _LOG[factor]
        for j in range(len(gen)):
            padded[i + j] ^= _EXP[_LOG[gen[j]] + log_factor]
    return padded[-ecc_len:]


def _poly_mul(a: list[int], b: list[int]) -> list[int]:
    out = [0] * (len(a) + len(b) - 1)
    for i, av in enumerate(a):
        if av == 0:
            continue
        for j, bv in enumerate(b):
            if bv:
                out[i + j] ^= _EXP[_LOG[av] + _LOG[bv]]
    return out


def _bits_for(payload: bytes) -> list[int]:
    version = 0
    body = [0, 1, 0, 0]  # byte mode
    count = len(payload)
    for shift in range(7, -1, -1):
        body.append((count >> shift) & 1)
    for byte in payload:
        for shift in range(7, -1, -1):
            body.append((byte >> shift) & 1)
    for ver, (ecc, blocks, data_len, _rest) in _VERSIONS.items():
        capacity = blocks * data_len * 8
        if len(body) + 4 <= capacity:
            version = ver
            break
    if version == 0:
        raise ValueError("link is too long for the QR sizes this page draws")
    ecc, blocks, data_len, remainder = _VERSIONS[version]
    capacity = blocks * data_len * 8
    body.extend([0] * min(4, capacity - len(body)))
    while len(body) % 8:
        body.append(0)
    pad = (0xEC, 0x11)
    while len(body) < capacity:
        for byte in pad:
            if len(body) >= capacity:
                break
            for shift in range(7, -1, -1):
                body.append((byte >> shift) & 1)
    codewords = [int("".join(str(b) for b in body[i : i + 8]), 2) for i in range(0, len(body), 8)]
    data_blocks = [codewords[i * data_len : (i + 1) * data_len] for i in range(blocks)]
    ecc_blocks = [_rs_block(block, ecc) for block in data_blocks]
    interleaved: list[int] = []
    for i in range(data_len):
        for block in data_blocks:
            interleaved.append(block[i])
    for i in range(ecc):
        for block in ecc_blocks:
            interleaved.append(block[i])
    stream: list[int] = []
    for word in interleaved:
        for shift in range(7, -1, -1):
            stream.append((word >> shift) & 1)
    stream.extend([0] * remainder)
    return version, stream


def _matrix(version: int, stream: list[int]) -> list[list[bool | None]]:
    size = 21 + 4 * (version - 1)
    grid: list[list[bool | None]] = [[None] * size for _ in range(size)]
    reserved = [[False] * size for _ in range(size)]

    def mark(x: int, y: int, dark: bool, hold: bool = True) -> None:
        grid[y][x] = dark
        reserved[y][x] = hold

    def finder(x0: int, y0: int) -> None:
        for y in range(-1, 8):
            for x in range(-1, 8):
                xx, yy = x0 + x, y0 + y
                if 0 <= xx < size and 0 <= yy < size:
                    on = 0 <= x <= 6 and 0 <= y <= 6 and (x in (0, 6) or y in (0, 6) or 2 <= x <= 4 and 2 <= y <= 4)
                    mark(xx, yy, on)

    finder(0, 0)
    finder(size - 7, 0)
    finder(0, size - 7)
    for i in range(8, size - 8):
        mark(i, 6, i % 2 == 0)
        mark(6, i, i % 2 == 0)
    centers = _ALIGN[version]
    for cy in centers:
        for cx in centers:
            if grid[cy][cx] is not None:
                continue
            for y in range(-2, 3):
                for x in range(-2, 3):
                    mark(cx + x, cy + y, max(abs(x), abs(y)) != 1)
    mark(8, 4 * version + 9, True)
    for i in range(9):
        for x, y in ((8, i), (i, 8), (8, size - 1 - i), (size - 1 - i, 8)):
            if grid[y][x] is None:
                mark(x, y, False)
    if version >= 7:
        pass
    bit = 0
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        for row in range(size):
            y = (size - 1 - row) if upward else row
            for x in (col, col - 1):
                if reserved[y][x]:
                    continue
                dark = False if bit >= len(stream) else bool(stream[bit])
                grid[y][x] = dark
                bit += 1
        upward = not upward
        col -= 2
    return _mask(grid, reserved, version)


def _format_bits(mask: int) -> int:
    """Error correction M (format bits 00) plus the mask index, BCH, then the format mask."""
    data = mask
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ ((rem >> 9) * 0x537)
    return ((data << 10) | rem) ^ 0x5412


def _mask(grid: list[list[bool | None]], reserved: list[list[bool]], version: int) -> list[list[bool]]:
    size = len(grid)
    best_score = None
    best: list[list[bool]] = []
    for mask in range(8):
        painted = [row[:] for row in grid]
        for y in range(size):
            for x in range(size):
                if reserved[y][x] or painted[y][x] is None:
                    continue
                flip = (
                    (x + y) % 2 == 0,
                    y % 2 == 0,
                    x % 3 == 0,
                    (x + y) % 3 == 0,
                    (y // 2 + x // 3) % 2 == 0,
                    (x * y) % 2 + (x * y) % 3 == 0,
                    ((x * y) % 2 + (x * y) % 3) % 2 == 0,
                    ((x + y) % 2 + (x * y) % 3) % 2 == 0,
                )[mask]
                if flip:
                    painted[y][x] = not painted[y][x]
        bits = _format_bits(mask)

        def bit(index: int) -> bool:
            return bool((bits >> index) & 1)

        for i in range(6):
            painted[i][8] = bit(i)
        painted[7][8] = bit(6)
        painted[8][8] = bit(7)
        painted[8][7] = bit(8)
        for i in range(9, 15):
            painted[8][14 - i] = bit(i)
        for i in range(8):
            painted[8][size - 1 - i] = bit(i)
        for i in range(8, 15):
            painted[size - 15 + i][8] = bit(i)
        painted[size - 8][8] = True
        score = _penalty(painted)
        if best_score is None or score < best_score:
            best_score = score
            best = [[bool(cell) for cell in row] for row in painted]
    return best


def _penalty(grid: list[list[bool]]) -> int:
    size = len(grid)
    score = 0
    for row in grid:
        run = 1
        for i in range(1, size):
            if row[i] == row[i - 1]:
                run += 1
                if run == 5:
                    score += 3
                elif run > 5:
                    score += 1
            else:
                run = 1
    for x in range(size):
        run = 1
        for y in range(1, size):
            if grid[y][x] == grid[y - 1][x]:
                run += 1
                if run == 5:
                    score += 3
                elif run > 5:
                    score += 1
            else:
                run = 1
    dark = sum(cell for row in grid for cell in row)
    percent = dark * 100 // (size * size)
    score += abs(percent - 50) // 5 * 10
    return score


def modules(text: str) -> list[list[bool]]:
    version, stream = _bits_for(text.encode("utf-8"))
    return _matrix(version, stream)


def svg(text: str) -> str:
    """A quiet-zone QR drawing. Module colours are set in CSS."""
    grid = modules(text)
    size = len(grid)
    quiet = 4
    span = size + quiet * 2
    parts = [f'<svg class="qr" viewBox="0 0 {span} {span}" role="img">']
    for y, row in enumerate(grid):
        run = None
        for x, dark in enumerate(row + [False]):
            if dark and run is None:
                run = x
            elif not dark and run is not None:
                parts.append(f'<rect x="{run + quiet}" y="{y + quiet}" width="{x - run}" height="1"/>')
                run = None
    parts.append("</svg>")
    return "".join(parts)
