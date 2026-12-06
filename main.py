#!/usr/bin/env python3
"""Draw the Cutest Puppy — pure stdlib, no network.

Renders one 1024x1024 PNG of a puppy drawn entirely with code: a small
signed-distance-field scene is rasterised at 256x256, then upscaled with
bilinear interpolation. Deterministic across runs (no randomness, only a
fixed integer hash for the subtle fur texture).
"""
import math
import os
import struct
import zlib

# ---------------------------------------------------------------- colours
CREAM_TOP = (255, 243, 220)
CREAM_BOT = (255, 221, 187)
GLOW = (255, 233, 168)
FUR = (233, 169, 91)
FUR_DARK = (192, 127, 58)
FUR_LIGHT = (246, 206, 143)
CREAM_FUR = (255, 243, 217)
EAR = (154, 98, 50)
EAR_INNER = (122, 74, 34)
OUTLINE = (122, 74, 34)
EYE = (43, 27, 18)
NOSE = (74, 44, 26)
BLUSH = (242, 160, 160)
TONGUE = (242, 139, 139)
TONGUE_LINE = (217, 106, 106)
HEART = (242, 125, 125)
SHADOW = (120, 70, 40)
WHITE = (255, 255, 255)


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return (lerp(c1[0], c2[0], t), lerp(c1[1], c2[1], t), lerp(c1[2], c2[2], t))


def sstep(e0, e1, x):
    t = clamp((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def hash2(ix, iy):
    """Deterministic integer hash -> [0, 1)."""
    h = (ix * 374761393 + iy * 668265263) & 0xFFFFFFFF
    h = (h ^ (h >> 13)) * 1274126177 & 0xFFFFFFFF
    h = (h ^ (h >> 16)) & 0xFFFFFFFF
    return h / 4294967295.0


def vnoise(x, y):
    """Smooth value noise, two octaves."""
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = x - ix, y - iy
    sx = fx * fx * (3 - 2 * fx)
    sy = fy * fy * (3 - 2 * fy)
    a = hash2(ix, iy)
    b = hash2(ix + 1, iy)
    c = hash2(ix, iy + 1)
    d = hash2(ix + 1, iy + 1)
    v = lerp(lerp(a, b, sx), lerp(c, d, sx), sy)
    ix2, iy2 = ix * 2, iy * 2
    fx2, fy2 = x * 2 - ix2, y * 2 - iy2
    sx2 = fx2 * fx2 * (3 - 2 * fx2)
    sy2 = fy2 * fy2 * (3 - 2 * fy2)
    a2 = hash2(ix2, iy2)
    b2 = hash2(ix2 + 1, iy2)
    c2 = hash2(ix2, iy2 + 1)
    d2 = hash2(ix2 + 1, iy2 + 1)
    v2 = lerp(lerp(a2, b2, sx2), lerp(c2, d2, sx2), sy2)
    return v * 0.7 + v2 * 0.3


# ---------------------------------------------------------------- SDFs
def sd_circle(px, py, cx, cy, r):
    return math.hypot(px - cx, py - cy) - r


def sd_ellipse(px, py, cx, cy, rx, ry):
    qx = (px - cx) / rx
    qy = (py - cy) / ry
    return (math.hypot(qx, qy) - 1.0) * min(rx, ry)


def sd_ellipse_rot(px, py, cx, cy, rx, ry, ang):
    dx = px - cx
    dy = py - cy
    ca = math.cos(ang)
    sa = math.sin(ang)
    rx_ = dx * ca + dy * sa
    ry_ = -dx * sa + dy * ca
    qx = rx_ / rx
    qy = ry_ / ry
    return (math.hypot(qx, qy) - 1.0) * min(rx, ry)


def sd_round_box(px, py, cx, cy, hx, hy, r):
    qx = abs(px - cx) - hx
    qy = abs(py - cy) - hy
    ox = max(qx, 0.0)
    oy = max(qy, 0.0)
    return math.hypot(ox, oy) + min(max(qx, qy), 0.0) - r


def sd_arc(px, py, cx, cy, r, a0, a1):
    """Distance to a circular arc (angles in radians, y down)."""
    dx = px - cx
    dy = py - cy
    ang = math.atan2(dy, dx)
    while ang < a0:
        ang += 2 * math.pi
    while ang > a1:
        ang -= 2 * math.pi
    if a0 <= ang <= a1:
        return abs(math.hypot(dx, dy) - r)
    ex0 = cx + r * math.cos(a0)
    ey0 = cy + r * math.sin(a0)
    ex1 = cx + r * math.cos(a1)
    ey1 = cy + r * math.sin(a1)
    return min(math.hypot(px - ex0, py - ey0), math.hypot(px - ex1, py - ey1))


def smin(a, b, k):
    h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return lerp(b, a, h) - k * h * (1.0 - h)


# ---------------------------------------------------------------- scene
AA = 0.006  # anti-aliasing band, in scene units (scene is 1x1)


def fur_tex(px, py, scale=90.0):
    """Subtle fur shading, -1..1."""
    return (vnoise(px * scale, py * scale) - 0.5) * 2.0


def shade_fur(col, px, py, amt=0.05):
    n = fur_tex(px, py)
    f = 1.0 + n * amt
    return (col[0] * f, col[1] * f, col[2] * f)


def paint(px, py, out):
    """Blend one pixel. `out` is a mutable [r, g, b] list."""

    def lay(d, col, alpha=1.0):
        cov = 1.0 - sstep(-AA, AA, d)
        a = cov * alpha
        if a <= 0.0:
            return
        out[0] = lerp(out[0], col[0], a)
        out[1] = lerp(out[1], col[1], a)
        out[2] = lerp(out[2], col[2], a)

    def lay_fur(d, col, px_, py_, amt=0.05, alpha=1.0):
        cov = 1.0 - sstep(-AA, AA, d)
        a = cov * alpha
        if a <= 0.0:
            return
        c = shade_fur(col, px_, py_, amt)
        out[0] = lerp(out[0], c[0], a)
        out[1] = lerp(out[1], c[1], a)
        out[2] = lerp(out[2], c[2], a)

    # --- background: vertical gradient + warm glow behind the head
    bg = mix(CREAM_TOP, CREAM_BOT, py)
    glow = 1.0 - sstep(0.10, 0.55, math.hypot(px - 0.5, (py - 0.40) * 1.15))
    bg = mix(bg, GLOW, glow * 0.55)
    out[0], out[1], out[2] = bg
    # faint polka dots
    gx = px * 11.0
    gy = py * 11.0
    cx = math.floor(gx) + (0.5 if int(math.floor(gy)) % 2 else 0.0)
    cy = math.floor(gy)
    dd = math.hypot(gx - cx - 0.5, gy - cy - 0.5)
    dot = 1.0 - sstep(0.10, 0.16, dd)
    out[0] = lerp(out[0], 255, dot * 0.10)
    out[1] = lerp(out[1], 255, dot * 0.10)
    out[2] = lerp(out[2], 255, dot * 0.10)

    # --- ground shadow
    lay(sd_ellipse(px, py, 0.5, 0.965, 0.30, 0.035), SHADOW, 0.18)

    # --- tail (right side, wagging up, clearly outside the body)
    d = sd_ellipse_rot(px, py, 0.745, 0.77, 0.030, 0.08, 0.65)
    lay_fur(d, FUR, px, py)
    d = sd_circle(px, py, 0.80, 0.715, 0.026)
    lay_fur(d, FUR_LIGHT, px, py)

    # --- floppy ears (behind the head)
    for s in (-1.0, 1.0):
        ex = 0.5 + s * 0.265
        d = sd_ellipse_rot(px, py, ex, 0.46, 0.068, 0.165, s * 0.30)
        lay_fur(d, EAR, px, py, 0.06)
        d = sd_ellipse_rot(px, py, ex + s * 0.008, 0.50, 0.038, 0.10, s * 0.30)
        lay(d, EAR_INNER, 0.8)

    # --- body (tucked under the chin, no gap)
    d = sd_ellipse(px, py, 0.5, 0.82, 0.24, 0.15)
    lay_fur(d, FUR, px, py)
    # cream belly
    d = sd_ellipse(px, py, 0.5, 0.86, 0.125, 0.09)
    lay_fur(d, CREAM_FUR, px, py, 0.03)

    # --- head (with a soft outline drawn as a slightly larger shape first)
    d = sd_circle(px, py, 0.5, 0.42, 0.278)
    lay(d, OUTLINE)
    d = sd_circle(px, py, 0.5, 0.42, 0.268)
    lay_fur(d, FUR, px, py)
    # forehead tuft: three soft bumps on top
    for tx, tr in ((0.465, 0.032), (0.5, 0.038), (0.535, 0.032)):
        d = sd_circle(px, py, tx, 0.175, tr)
        lay_fur(d, FUR_LIGHT, px, py, 0.04)
    # light forehead patch, small
    d = sd_ellipse(px, py, 0.5, 0.26, 0.075, 0.04)
    lay_fur(d, FUR_LIGHT, px, py, 0.04)

    # --- collar under the chin, with a little gold tag
    d = sd_ellipse(px, py, 0.5, 0.692, 0.15, 0.020)
    lay(d, (217, 85, 85))
    d = sd_circle(px, py, 0.5, 0.722, 0.018)
    lay(d, (240, 190, 90))
    d = sd_circle(px, py, 0.494, 0.716, 0.005)
    lay(d, WHITE, 0.9)

    # --- muzzle
    d = sd_ellipse(px, py, 0.5, 0.555, 0.145, 0.095)
    lay_fur(d, CREAM_FUR, px, py, 0.03)

    # --- blush
    for s in (-1.0, 1.0):
        d = sd_ellipse(px, py, 0.5 + s * 0.175, 0.525, 0.048, 0.030)
        lay(d, BLUSH, 0.55)

    # --- eyes: big, glossy, with lashes and brows
    for s in (-1.0, 1.0):
        ex = 0.5 + s * 0.115
        ey = 0.40
        d = sd_circle(px, py, ex, ey, 0.055)
        lay(d, EYE)
        # big upper-left highlight
        d = sd_circle(px, py, ex - 0.019, ey - 0.020, 0.017)
        lay(d, WHITE)
        # small lower-right sparkle
        d = sd_circle(px, py, ex + 0.020, ey + 0.019, 0.008)
        lay(d, WHITE, 0.9)
        # lashes: two tiny ticks on the outer top edge
        for la, ll in ((-0.50, 0.015), (-0.85, 0.012)):
            tx = ex + s * math.cos(la) * 0.055
            ty = ey + math.sin(la) * 0.055
            d = sd_round_box(px, py, tx, ty, 0.0035, ll, 0.002)
            lay(d, EYE)
        # brow: soft light arc above the eye
        d = sd_ellipse_rot(px, py, ex, ey - 0.082, 0.045, 0.013, s * -0.12)
        lay(d, FUR_LIGHT, 0.9)

    # --- nose
    d = smin(sd_circle(px, py, 0.485, 0.512, 0.024),
             sd_circle(px, py, 0.515, 0.512, 0.024), 0.012)
    d = smin(d, sd_circle(px, py, 0.5, 0.528, 0.020), 0.010)
    lay(d, NOSE)
    d = sd_circle(px, py, 0.491, 0.508, 0.006)
    lay(d, WHITE, 0.85)

    # --- mouth: little w curve under the nose
    for s in (-1.0, 1.0):
        d = sd_arc(px, py, 0.5 + s * 0.022, 0.528, 0.024,
                   math.pi * 0.15, math.pi * 0.85)
        # stroke the arc: distance to arc centreline < width
        cov = 1.0 - sstep(0.0015, 0.0040, d)
        if cov > 0:
            a = cov * 0.9
            out[0] = lerp(out[0], NOSE[0], a)
            out[1] = lerp(out[1], NOSE[1], a)
            out[2] = lerp(out[2], NOSE[2], a)

    # --- tongue peeking out, small and round, with a centre line
    d = sd_round_box(px, py, 0.5, 0.598, 0.022, 0.026, 0.020)
    lay(d, TONGUE)
    cov = 1.0 - sstep(0.0012, 0.0030,
                      abs(px - 0.5) if 0.580 < py < 0.618 else 9.0)
    if cov > 0:
        a = cov * 0.7
        out[0] = lerp(out[0], TONGUE_LINE[0], a)
        out[1] = lerp(out[1], TONGUE_LINE[1], a)
        out[2] = lerp(out[2], TONGUE_LINE[2], a)

    # --- front paws (light tan so they read against the cream belly)
    for s in (-1.0, 1.0):
        pxp = 0.5 + s * 0.105
        d = sd_ellipse(px, py, pxp, 0.925, 0.062, 0.045)
        lay_fur(d, FUR_LIGHT, px, py, 0.03)
        for tx in (-0.022, 0.022):
            cov = 1.0 - sstep(0.0012, 0.0030,
                              abs(px - (pxp + tx)) if 0.915 < py < 0.955 else 9.0)
            if cov > 0:
                a = cov * 0.55
                out[0] = lerp(out[0], OUTLINE[0], a)
                out[1] = lerp(out[1], OUTLINE[1], a)
                out[2] = lerp(out[2], OUTLINE[2], a)

    # --- floating hearts
    for hx, hy, hs in ((0.135, 0.145, 0.030), (0.875, 0.175, 0.024)):
        d = smin(sd_circle(px, py, hx - hs * 0.45, hy - hs * 0.25, hs * 0.55),
                 sd_circle(px, py, hx + hs * 0.45, hy - hs * 0.25, hs * 0.55), hs * 0.3)
        d = smin(d, sd_ellipse_rot(px, py, hx, hy + hs * 0.45, hs * 0.75, hs * 0.75,
                                   math.pi / 4), hs * 0.3)
        lay(d, HEART, 0.85)

    # --- gentle vignette
    v = sstep(0.55, 1.05, math.hypot((px - 0.5) * 1.15, py - 0.5))
    out[0] = lerp(out[0], out[0] * 0.94, v * 0.35)
    out[1] = lerp(out[1], out[1] * 0.92, v * 0.35)
    out[2] = lerp(out[2], out[2] * 0.90, v * 0.35)


def render_small(w=256, h=256):
    buf = bytearray(w * h * 3)
    for y in range(h):
        py = (y + 0.5) / h
        for x in range(w):
            px = (x + 0.5) / w
            out = [0.0, 0.0, 0.0]
            paint(px, py, out)
            i = (y * w + x) * 3
            buf[i] = int(clamp(out[0], 0, 255) + 0.5)
            buf[i + 1] = int(clamp(out[1], 0, 255) + 0.5)
            buf[i + 2] = int(clamp(out[2], 0, 255) + 0.5)
    return buf, w, h


def upscale_bilinear(src, sw, sh, dw, dh):
    dst = bytearray(dw * dh * 3)
    for y in range(dh):
        sy = (y + 0.5) * sh / dh - 0.5
        y0 = int(math.floor(sy))
        y1 = y0 + 1
        fy = sy - y0
        y0 = clamp(y0, 0, sh - 1)
        y1 = clamp(y1, 0, sh - 1)
        for x in range(dw):
            sx = (x + 0.5) * sw / dw - 0.5
            x0 = int(math.floor(sx))
            x1 = x0 + 1
            fx = sx - x0
            x0 = clamp(x0, 0, sw - 1)
            x1 = clamp(x1, 0, sw - 1)
            for c in range(3):
                p00 = src[(y0 * sw + x0) * 3 + c]
                p10 = src[(y0 * sw + x1) * 3 + c]
                p01 = src[(y1 * sw + x0) * 3 + c]
                p11 = src[(y1 * sw + x1) * 3 + c]
                v = (lerp(p00, p10, fx) * (1 - fy) + lerp(p01, p11, fx) * fy)
                dst[(y * dw + x) * 3 + c] = int(v + 0.5)
    return dst


def write_png(path, w, h, rgb):
    def chunk(typ, data):
        c = struct.pack(">I", len(data)) + typ + data
        return c + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", ihdr)
           + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    small, sw, sh = render_small()
    big = upscale_bilinear(small, sw, sh, 1024, 1024)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, 1024, 1024, big)
    print(f"wrote {path} ({size} bytes)")


if __name__ == "__main__":
    main()
