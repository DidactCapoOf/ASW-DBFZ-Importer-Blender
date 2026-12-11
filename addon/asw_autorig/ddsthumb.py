"""
Small DDS -> PNG thumbnail maker (pure Python, no Blender needed).
Reads the first mip level that is <= MAX px wide, so it only decodes a few
thousand pixels. Supports DXT1 / DXT3 / DXT5 and uncompressed 32-bit BGRA,
which is what umodel/FModel write for DBFZ textures.
"""
import struct
import zlib

MAX = 128


def _c565(c):
    r = (c >> 11) & 31
    g = (c >> 5) & 63
    b = c & 31
    return ((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2))


def _color_block(blk, w, h, x0, y0, out, dxt1):
    c0, c1, bits = struct.unpack_from("<HHI", blk, 0)
    p0, p1 = _c565(c0), _c565(c1)
    if c0 > c1 or not dxt1:
        p2 = tuple((2 * a + b) // 3 for a, b in zip(p0, p1))
        p3 = tuple((a + 2 * b) // 3 for a, b in zip(p0, p1))
    else:
        p2 = tuple((a + b) // 2 for a, b in zip(p0, p1))
        p3 = (0, 0, 0)
    pal = (p0, p1, p2, p3)
    for j in range(4):
        y = y0 + j
        if y >= h:
            break
        for i in range(4):
            x = x0 + i
            if x >= w:
                continue
            o = (y * w + x) * 3
            out[o:o + 3] = bytes(pal[(bits >> (2 * (4 * j + i))) & 3])


def thumbnail_png(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"DDS ":
        raise ValueError("not a DDS file")
    h, w = struct.unpack_from("<II", data, 12)
    mips = max(1, struct.unpack_from("<I", data, 28)[0])
    pf_flags = struct.unpack_from("<I", data, 80)[0]
    fourcc = data[84:88]
    bpp = struct.unpack_from("<I", data, 88)[0]
    off = 128
    if fourcc == b"DX10":
        fmt = struct.unpack_from("<I", data, 128)[0]
        off += 20
        fourcc = {71: b"DXT1", 72: b"DXT1", 74: b"DXT3", 75: b"DXT3", 77: b"DXT5", 78: b"DXT5",
                  87: b"RGBA", 91: b"RGBA"}.get(fmt, b"????")
    if fourcc in (b"DXT1", b"DXT3", b"DXT5"):
        bs = 8 if fourcc == b"DXT1" else 16
        size = lambda ww, hh: max(1, (ww + 3) // 4) * max(1, (hh + 3) // 4) * bs
    elif not (pf_flags & 4) and bpp == 32 or fourcc == b"RGBA":
        size = lambda ww, hh: ww * hh * 4
    else:
        raise ValueError("unsupported DDS format %r" % fourcc)
    # walk to the first mip that is small enough
    level = 0
    while level < mips - 1 and w > MAX:
        off += size(w, h)
        w, h = max(1, w // 2), max(1, h // 2)
        level += 1
    if fourcc in (b"DXT1", b"DXT3", b"DXT5"):
        # no small mip stored: sample one pixel per block (and skip blocks) instead of decoding all
        bs = 8 if fourcc == b"DXT1" else 16
        bw, bh = max(1, (w + 3) // 4), max(1, (h + 3) // 4)
        step = max(1, -(-bw // MAX))
        tw, th = -(-bw // step), -(-bh // step)
        out = bytearray(tw * th * 3)
        for ty in range(th):
            for tx in range(tw):
                p = off + ((ty * step) * bw + tx * step) * bs + bs - 8
                c0, c1, bits = struct.unpack_from("<HHI", data, p)
                k = (bits >> 10) & 3            # pixel (1,1) of the block
                a, b = _c565(c0), _c565(c1)
                if k == 0:
                    col = a
                elif k == 1:
                    col = b
                elif fourcc == b"DXT1" and c0 <= c1:
                    col = tuple((x + y) // 2 for x, y in zip(a, b)) if k == 2 else (0, 0, 0)
                else:
                    col = tuple(((2 * x + y) if k == 2 else (x + 2 * y)) // 3 for x, y in zip(a, b))
                o = (ty * tw + tx) * 3
                out[o:o + 3] = bytes(col)
        w, h = tw, th
    else:
        step = max(1, -(-w // MAX))
        tw, th = -(-w // step), -(-h // step)
        out = bytearray(tw * th * 3)
        swap = fourcc != b"RGBA"
        for ty in range(th):
            for tx in range(tw):
                i = off + ((ty * step) * w + tx * step) * 4
                b0, g0, r0 = data[i], data[i + 1], data[i + 2]
                o = (ty * tw + tx) * 3
                out[o:o + 3] = bytes((r0, g0, b0) if swap else (b0, g0, r0))
        w, h = tw, th
    raw = b"".join(b"\x00" + bytes(out[y * w * 3:(y + 1) * w * 3]) for y in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))
