"""
pixel_core.py — 《长夜》像素美术程序化生成核心库

约定
  * 素材尺寸遵循 GDD 11.2：瓦片 32×32、角色 32×48、Boss 128×128
  * 全部输出 RGBA PNG，缩放只用 NEAREST
  * 色板见 GDD 11.3，环境色见 11.4
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image

# ------------------------------------------------------------------ 色板 (GDD 11.3)

SWEETIE16 = {
    "void":    "#1A1C2C",
    "plum":    "#5D275D",
    "crimson": "#B13E53",
    "ember":   "#EF7D57",
    "gold":    "#FFCD75",
    "lime":    "#A7F070",
    "green":   "#38B764",
    "teal":    "#257179",
    "navy":    "#29366F",
    "blue":    "#3B5DC9",
    "sky":     "#41A6F6",
    "cyan":    "#73EFF7",
    "white":   "#F4F4F4",
    "silver":  "#94B0C2",
    "steel":   "#566C86",
    "slate":   "#333C57",
}

# 环境扩展色（GDD 11.4 给出的环带底色 + 必要的中间调）
ENV = {
    "night0":  "#0A0C13",
    "night1":  "#141826",
    "night2":  "#1F2433",
    "soil0":   "#1A150E",
    "soil1":   "#2A2418",   # 环带一 环境主色
    "soil2":   "#3E3222",
    "bark":    "#1C1610",
    "bark_hi": "#3E3222",
    "moss":    "#24301E",
    "moss_hi": "#3A5530",
    "shadow":  "#0C0D14",
}

# 各环带光照参数（GDD 11.4 表）
ZONES = {
    1: dict(name="林缘",     tint="#2A2418", light="#FFCD75", radius=12, bright=1.00),
    2: dict(name="枯林",     tint="#241A14", light="#EF7D57", radius=9,  bright=0.82),
    3: dict(name="古战场",   tint="#1F1620", light="#B13E53", radius=7,  bright=0.64),
    4: dict(name="深渊边缘", tint="#141826", light="#5D275D", radius=5,  bright=0.46),
    5: dict(name="无光之野", tint="#0C0D14", light="#29366F", radius=3,  bright=0.30),
}


def hx(s: str) -> tuple[int, int, int, int]:
    s = s.lstrip("#")
    if len(s) == 6:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), 255)
    if len(s) == 8:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), int(s[6:8], 16))
    raise ValueError(s)


C = {k: hx(v) for k, v in SWEETIE16.items()}
E = {k: hx(v) for k, v in ENV.items()}
C["none"] = (0, 0, 0, 0)


def mix(a, b, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(4))


def mul(c, k):
    """整体明度乘算，保持 alpha"""
    return (max(0, min(255, int(c[0] * k))),
            max(0, min(255, int(c[1] * k))),
            max(0, min(255, int(c[2] * k))), c[3])


def lighter(c, t=0.3):
    return mix(c, (255, 255, 255, c[3]), t)


def darker(c, t=0.3):
    return mix(c, (0, 0, 0, c[3]), t)


# ------------------------------------------------------------------ 噪声

def _hash2(xi: int, yi: int, seed: int) -> float:
    n = (xi * 374761393 + yi * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = (n ^ (n >> 13)) * 1274126177 & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0


def vnoise(x: float, y: float, seed: int = 0) -> float:
    """二维值噪声，平滑插值到 0..1"""
    xi, yi = math.floor(x), math.floor(y)
    xf, yf = x - xi, y - yi
    u = xf * xf * (3 - 2 * xf)
    v = yf * yf * (3 - 2 * yf)
    a = _hash2(xi, yi, seed)
    b = _hash2(xi + 1, yi, seed)
    c = _hash2(xi, yi + 1, seed)
    d = _hash2(xi + 1, yi + 1, seed)
    return (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v


def wrapnoise(x: float, y: float, W: int, cell: float, seed: int = 0) -> float:
    """x 方向以 W 为周期的值噪声，用于可无缝平铺的贴图。cell 为格大小(像素)。"""
    gx, gy = x / cell, y / cell
    x0, y0 = math.floor(gx), math.floor(gy)
    xf, yf = gx - x0, gy - y0
    u = xf * xf * (3 - 2 * xf)
    v = yf * yf * (3 - 2 * yf)
    gwm = max(1, int(round(W / cell)))

    def h(ix, iy):
        return _hash2(ix % gwm, iy, seed)

    a, b = h(x0, y0), h(x0 + 1, y0)
    c, d = h(x0, y0 + 1), h(x0 + 1, y0 + 1)
    return (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v


def wrapfbm(x: float, y: float, W: int, cell: float, seed: int = 0, octaves: int = 3) -> float:
    v, amp, tot = 0.0, 1.0, 0.0
    for i in range(octaves):
        v += wrapnoise(x, y, W, cell / (2 ** i), seed + i * 31) * amp
        tot += amp
        amp *= 0.5
    return v / tot


def fbm(x: float, y: float, seed: int = 0, octaves: int = 3) -> float:
    v, amp, tot = 0.0, 1.0, 0.0
    for i in range(octaves):
        v += vnoise(x * (2 ** i), y * (2 ** i), seed + i * 17) * amp
        tot += amp
        amp *= 0.5
    return v / tot


# 8×8 Bayer 抖动矩阵（比 4×4 细腻，避免出现可见的横向条纹）
BAYER8 = np.array([
    [0, 32, 8, 40, 2, 34, 10, 42],
    [48, 16, 56, 24, 50, 18, 58, 26],
    [12, 44, 4, 36, 14, 46, 6, 38],
    [60, 28, 52, 20, 62, 30, 54, 22],
    [3, 35, 11, 43, 1, 33, 9, 41],
    [51, 19, 59, 27, 49, 17, 57, 25],
    [15, 47, 7, 39, 13, 45, 5, 37],
    [63, 31, 55, 23, 61, 29, 53, 21],
], dtype=np.float32) / 64.0

# 4×4 Bayer 抖动矩阵
BAYER4 = np.array([[0, 8, 2, 10],
                   [12, 4, 14, 6],
                   [3, 11, 1, 9],
                   [15, 7, 13, 5]], dtype=np.float32) / 16.0


# ------------------------------------------------------------------ 画布

class Canvas:
    def __init__(self, w: int, h: int, fill=(0, 0, 0, 0)):
        self.w, self.h = int(w), int(h)
        self.a = np.zeros((self.h, self.w, 4), dtype=np.uint8)
        if fill[3] > 0:
            self.a[:, :] = fill

    # -- 写入 ------------------------------------------------------
    def fill(self, color):
        self.a[:, :] = color
        return self

    def put(self, x, y, color):
        x, y = int(x), int(y)
        if 0 <= x < self.w and 0 <= y < self.h:
            self.a[y, x] = color

    def get(self, x, y):
        return tuple(int(v) for v in self.a[int(y), int(x)])

    def opaque(self, x, y) -> bool:
        x, y = int(x), int(y)
        return 0 <= x < self.w and 0 <= y < self.h and self.a[y, x, 3] > 0

    def rect(self, x, y, w, h, color):
        x0, y0 = int(x), int(y)
        x1, y1 = x0 + int(w), y0 + int(h)
        ax0, ay0 = max(0, x0), max(0, y0)
        ax1, ay1 = min(self.w, x1), min(self.h, y1)
        if ax1 > ax0 and ay1 > ay0:
            self.a[ay0:ay1, ax0:ax1] = color
        return self

    def hspan(self, y, x0, x1, color):
        y = int(y)
        if 0 <= y < self.h:
            a, b = max(0, int(x0)), min(self.w, int(x1))
            if b > a:
                self.a[y, a:b] = color
        return self

    def vspan(self, x, y0, y1, color):
        x = int(x)
        if 0 <= x < self.w:
            a, b = max(0, int(y0)), min(self.h, int(y1))
            if b > a:
                self.a[a:b, x] = color
        return self

    def _mask_apply(self, x0, y0, x1, y1, mask_fn, color):
        x0, y0 = max(0, int(x0)), max(0, int(y0))
        x1, y1 = min(self.w, int(x1)), min(self.h, int(y1))
        if x1 <= x0 or y1 <= y0:
            return self
        yy, xx = np.mgrid[y0:y1, x0:x1]
        m = mask_fn(xx + 0.5, yy + 0.5)
        self.a[y0:y1, x0:x1][m] = color
        return self

    def disc(self, cx, cy, r, color):
        return self.ellipse(cx, cy, r, r, color)

    def ellipse(self, cx, cy, rx, ry, color):
        rx, ry = max(rx, 0.5), max(ry, 0.5)
        return self._mask_apply(cx - rx - 1, cy - ry - 1, cx + rx + 2, cy + ry + 2,
                                lambda xx, yy: ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1.0,
                                color)

    def roundrect(self, x, y, w, h, r, color):
        r = max(0.0, min(r, w / 2, h / 2))
        if r <= 0.5:
            return self.rect(x, y, w, h, color)
        cx0, cy0 = x + r, y + r
        cx1, cy1 = x + w - r, y + h - r

        def fn(xx, yy):
            px, py = xx, yy
            qx = np.clip(px, cx0, cx1)
            qy = np.clip(py, cy0, cy1)
            inside_rect = (px >= x) & (px < x + w) & (py >= y) & (py < y + h)
            corner_ok = ((px - qx) ** 2 + (py - qy) ** 2) <= r * r
            in_mid_x = (px >= cx0) & (px <= cx1)
            in_mid_y = (py >= cy0) & (py <= cy1)
            return inside_rect & (corner_ok | in_mid_x | in_mid_y)
        return self._mask_apply(x - 1, y - 1, x + w + 1, y + h + 1, fn, color)

    def capsule(self, p0, p1, r, color):
        (x0, y0), (x1, y1) = p0, p1
        r = max(r, 0.5)
        bx0 = min(x0, x1) - r - 1
        by0 = min(y0, y1) - r - 1
        bx1 = max(x0, x1) + r + 2
        by1 = max(y0, y1) + r + 2
        vx, vy = x1 - x0, y1 - y0
        L2 = vx * vx + vy * vy

        def fn(xx, yy):
            if L2 < 1e-9:
                return (xx - x0) ** 2 + (yy - y0) ** 2 <= r * r
            t = np.clip(((xx - x0) * vx + (yy - y0) * vy) / L2, 0, 1)
            dx = xx - (x0 + t * vx)
            dy = yy - (y0 + t * vy)
            return dx * dx + dy * dy <= r * r
        return self._mask_apply(bx0, by0, bx1, by1, fn, color)

    def line(self, p0, p1, color, width=1):
        if width > 1:
            return self.capsule(p0, p1, (width - 1) / 2, color)
        x0, y0 = int(round(p0[0])), int(round(p0[1]))
        x1, y1 = int(round(p1[0])), int(round(p1[1]))
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        while True:
            self.put(x0, y0, color)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x0 += sx
            if e2 < dx:
                err += dx
                y0 += sy
        return self

    def poly(self, pts, color):
        """扫描线多边形填充"""
        pts = [(float(x), float(y)) for x, y in pts]
        ys = [p[1] for p in pts]
        y0, y1 = int(math.floor(min(ys))), int(math.ceil(max(ys)))
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for i in range(len(pts)):
                ax, ay = pts[i]
                bx, by = pts[(i + 1) % len(pts)]
                if (ay - yc) * (by - yc) <= 0 and abs(ay - by) > 1e-9:
                    xs.append(ax + (yc - ay) / (by - ay) * (bx - ax))
            if len(xs) >= 2:
                xs.sort()
                for i in range(0, len(xs) - 1, 2):
                    self.hspan(y, int(round(xs[i])), int(round(xs[i + 1])) + 1, color)
        return self

    # -- 渐变 ------------------------------------------------------
    def gradient_v(self, y0, y1, stops, dither=True):
        """竖直渐变（向量化）。stops = [(t, color), ...]，t 为 0..1。"""
        y0, y1 = max(0, int(y0)), min(self.h, int(y1))
        if y1 <= y0:
            return self
        stops = sorted(stops, key=lambda s: s[0])
        ts = np.array([s[0] for s in stops], dtype=np.float32)
        cols = np.array([[s[1][0], s[1][1], s[1][2]] for s in stops], dtype=np.float32)

        ys = np.arange(y0, y1, dtype=np.float32)
        t = (ys - y0) / max(1, (y1 - y0))
        out = np.empty((y1 - y0, self.w, 3), dtype=np.float32)
        for ch in range(3):
            out[..., ch] = np.interp(t, ts, cols[:, ch])[:, None]

        if dither:
            b = (BAYER8 - 0.5) * 3.2
            tile = np.tile(b, ((y1 - y0) // 8 + 2, self.w // 8 + 2))[:y1 - y0, :self.w]
            out += tile[..., None]

        blk = np.clip(out, 0, 255).astype(np.uint8)
        self.a[y0:y1, :, :3] = blk
        self.a[y0:y1, :, 3] = 255
        return self

    # -- 合成 ------------------------------------------------------
    def blit(self, src: "Canvas", ox=0, oy=0, alpha=1.0):
        ox, oy = int(ox), int(oy)
        x0, y0 = max(0, ox), max(0, oy)
        x1, y1 = min(self.w, ox + src.w), min(self.h, oy + src.h)
        if x1 <= x0 or y1 <= y0:
            return self
        s = src.a[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
        d = self.a[y0:y1, x0:x1]
        sa = (s[..., 3:4].astype(np.float32) / 255.0) * alpha
        da = d[..., 3:4].astype(np.float32) / 255.0
        oa = sa + da * (1 - sa)
        safe = np.where(oa > 0, oa, 1.0)
        rgb = (s[..., :3] * sa + d[..., :3] * da * (1 - sa)) / safe
        d[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
        d[..., 3:4] = np.clip(oa * 255, 0, 255).astype(np.uint8)
        return self

    def glow(self, cx, cy, r, color, strength=1.0):
        """加色径向光晕 — 提灯、篝火、技能光"""
        x0, y0 = max(0, int(cx - r)), max(0, int(cy - r))
        x1, y1 = min(self.w, int(cx + r) + 1), min(self.h, int(cy + r) + 1)
        if x1 <= x0 or y1 <= y0:
            return self
        yy, xx = np.mgrid[y0:y1, x0:x1]
        d = np.hypot(xx + 0.5 - cx, yy + 0.5 - cy) / max(r, 0.5)
        w = np.clip(1.0 - d, 0, 1) ** 2 * strength
        blk = self.a[y0:y1, x0:x1].astype(np.float32)
        for i in range(3):
            blk[..., i] = np.clip(blk[..., i] + color[i] * w, 0, 255)
        blk[..., 3] = np.clip(np.maximum(blk[..., 3], w * 255), 0, 255)
        self.a[y0:y1, x0:x1] = blk.astype(np.uint8)
        return self

    def glow_opaque(self, cx, cy, r, color, strength=1.0):
        """只对已有像素加光，不在空处产生光雾 —— 用于火光打在柴堆上。"""
        x0, y0 = max(0, int(cx - r)), max(0, int(cy - r))
        x1, y1 = min(self.w, int(cx + r) + 1), min(self.h, int(cy + r) + 1)
        if x1 <= x0 or y1 <= y0:
            return self
        yy, xx = np.mgrid[y0:y1, x0:x1]
        d = np.hypot(xx + 0.5 - cx, yy + 0.5 - cy) / max(r, 0.5)
        w = (np.clip(1.0 - d, 0, 1) ** 1.7) * strength
        blk = self.a[y0:y1, x0:x1].astype(np.float32)
        opaque = blk[..., 3] > 0
        for i in range(3):
            blk[..., i] = np.where(opaque, np.clip(blk[..., i] + color[i] * w, 0, 255), blk[..., i])
        self.a[y0:y1, x0:x1] = np.clip(blk, 0, 255).astype(np.uint8)
        return self

    def tint(self, color, amount=1.0):
        """正片叠底式环境色，用来做「距离→色温」"""
        blk = self.a.astype(np.float32)
        t = np.array(color[:3], dtype=np.float32) / 255.0
        k = np.float32(amount)
        for i in range(3):
            f = t[i] * k + (1 - k)
            blk[..., i] = blk[..., i] * f
        self.a = np.clip(blk, 0, 255).astype(np.uint8)
        return self

    def grade_temp(self, color, amount, light=None):
        """色温分级：把颜色朝目标色相混合，但**保持每像素亮度不变**。

        amount 可以是标量，也可以是 h×w 的逐像素权重数组。
        light 为逐像素权重时，只有暗处会被冷色染色，光照区域内保持原色。
        """
        rgb = self.a[..., :3].astype(np.float32)
        Y = rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114

        tgt = np.array(color[:3], dtype=np.float32)
        tgt_Y = max(1e-3, float(tgt[0] * 0.299 + tgt[1] * 0.587 + tgt[2] * 0.114))

        amt = np.asarray(amount, dtype=np.float32)
        if amt.ndim == 0:
            amt = np.full((self.h, self.w), float(amt), dtype=np.float32)
        elif light is not None:
            amt = amt * (1.0 - np.clip(light, 0, 1))

        # 目标色按当前亮度缩放 → 只换色相，不换亮度
        scale = (Y / tgt_Y)[..., None]
        target = np.clip(tgt[None, None, :] * scale, 0, 255)
        out = rgb * (1 - amt[..., None]) + target * amt[..., None]
        self.a[..., :3] = np.clip(out, 0, 255).astype(np.uint8)
        return self

    def darken_edges(self, strength=0.55, power=1.6):
        """四周压暗，聚焦画面中心"""
        yy, xx = np.mgrid[0:self.h, 0:self.w]
        cx, cy = self.w / 2, self.h / 2
        d = np.hypot((xx - cx) / (self.w / 2), (yy - cy) / (self.h / 2))
        v = 1.0 - np.clip(d, 0, 1) ** power * strength
        blk = self.a.astype(np.float32)
        for i in range(3):
            blk[..., i] *= v
        self.a = np.clip(blk, 0, 255).astype(np.uint8)
        return self

    # -- 后处理 ----------------------------------------------------
    def _shift(self, m, dy, dx):
        out = np.zeros_like(m)
        h, w = m.shape
        ys = slice(max(0, -dy), h - max(0, dy))
        yd = slice(max(0, dy), h - max(0, -dy))
        xs = slice(max(0, -dx), w - max(0, dx))
        xd = slice(max(0, dx), w - max(0, -dx))
        out[yd, xd] = m[ys, xs]
        return out

    def outline(self, color=None, diagonal=True):
        color = color or E["shadow"]
        m = self.a[..., 3] > 0
        dil = m.copy()
        offs = [(-1, 0), (1, 0), (0, -1), (0, 1)]
        if diagonal:
            offs += [(-1, -1), (1, -1), (-1, 1), (1, 1)]
        for dy, dx in offs:
            dil |= self._shift(m, dy, dx)
        self.a[dil & ~m] = color
        return self

    def outline_sel(self, light_side=None, dark_side=None, diagonal=True):
        """选择性描边：受光侧用亮一档的轮廓色，背光侧用深色。像素画常用技巧。"""
        light_side = light_side or hx("#232A3C")
        dark_side = dark_side or hx("#05060A")
        m = self.a[..., 3] > 0
        offs_up = [(-1, 0), (0, -1), (-1, -1)]
        offs_dn = [(1, 0), (0, 1), (1, 1)]
        if diagonal:
            offs_dn += [(1, -1), (-1, 1)]
        ring = np.zeros_like(m)
        for dy, dx in offs_up + offs_dn:
            ring |= self._shift(m, dy, dx)
        ring &= ~m
        # 上方/左侧像素用亮描边
        up_mask = np.zeros_like(m)
        for dy, dx in offs_up:
            up_mask |= self._shift(m, dy, dx)
        up_mask &= ~m
        self.a[ring & up_mask] = light_side
        self.a[ring & ~up_mask] = dark_side
        return self

    def rim(self, light=None, dark=None, up=0.5, down=0.4):
        """顶亮底暗，给平面色块体积感"""
        light = light or C["gold"]
        dark = dark or E["shadow"]
        m = self.a[..., 3] > 0
        up_m = m & ~self._shift(m, -1, 0)
        dn_m = m & ~self._shift(m, 1, 0)
        lf_m = m & ~self._shift(m, 0, -1)
        rg_m = m & ~self._shift(m, 0, 1)
        base = self.a[..., :3].astype(np.float32)
        lit = np.array(light[:3], dtype=np.float32)
        drk = np.array(dark[:3], dtype=np.float32)

        def apply(mask, target, t):
            sel = mask[..., None]
            base[...] = np.where(sel, base * (1 - t) + target * t, base)

        apply(up_m & lf_m, lit, up)
        apply(up_m, lit, up * 0.65)
        apply(lf_m, lit, up * 0.35)
        apply(dn_m & rg_m, drk, down)
        apply(dn_m, drk, down * 0.7)
        self.a[..., :3] = np.clip(base, 0, 255).astype(np.uint8)
        return self

    def checker(self, color, x0=0, y0=0, x1=None, y1=None, only_opaque=True):
        x1 = self.w if x1 is None else x1
        y1 = self.h if y1 is None else y1
        for y in range(max(0, y0), min(self.h, y1)):
            for x in range(max(0, x0), min(self.w, x1)):
                if (x + y) % 2 == 0 and (self.a[y, x, 3] > 0 or not only_opaque):
                    self.a[y, x] = color
        return self

    # -- 变换 ------------------------------------------------------
    def flip_h(self):
        out = Canvas(self.w, self.h)
        out.a = np.ascontiguousarray(self.a[:, ::-1])
        return out

    def copy(self):
        out = Canvas(self.w, self.h)
        out.a = self.a.copy()
        return out

    def sub(self, x, y, w, h):
        out = Canvas(w, h)
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(self.w, x + w), min(self.h, y + h)
        if x1 > x0 and y1 > y0:
            out.a[y0 - y:y1 - y, x0 - x:x1 - x] = self.a[y0:y1, x0:x1]
        return out

    def paste(self, src, ox, oy):
        ox, oy = int(ox), int(oy)
        x0, y0 = max(0, ox), max(0, oy)
        x1, y1 = min(self.w, ox + src.w), min(self.h, oy + src.h)
        if x1 > x0 and y1 > y0:
            s = src.a[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
            self.a[y0:y1, x0:x1] = s
        return self

    # -- 输出 ------------------------------------------------------
    def to_image(self, scale=1):
        img = Image.fromarray(self.a, "RGBA")
        if scale != 1:
            img = img.resize((int(self.w * scale), int(self.h * scale)), Image.NEAREST)
        return img

    def save(self, path, scale=1):
        self.to_image(scale).save(path)
        return path


def _sample_stops(stops, t):
    if t <= stops[0][0]:
        return stops[0][1]
    if t >= stops[-1][0]:
        return stops[-1][1]
    for i in range(len(stops) - 1):
        t0, c0 = stops[i]
        t1, c1 = stops[i + 1]
        if t0 <= t <= t1:
            k = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
            return mix(c0, c1, k)
    return stops[-1][1]


# ------------------------------------------------------------------ 打包

def pack_sheet(frames, cols, fw, fh, pad=0):
    rows = max(1, math.ceil(len(frames) / cols))
    sheet = Canvas(cols * (fw + pad), rows * (fh + pad))
    for i, f in enumerate(frames):
        cx, cy = (i % cols) * (fw + pad), (i // cols) * (fh + pad)
        sheet.paste(f, cx, cy)
    return sheet, rows


def label_bar(canvas, text, font_size=7):
    """在画布顶部放一条标题（用默认位图字体，够用于评审图）"""
    from PIL import ImageDraw
    img = canvas.to_image(1)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, canvas.w, font_size + 4], fill=hx("#29366F"))
    d.text((3, 2), text, fill=hx("#FFCD75"))
    out = Canvas(canvas.w, canvas.h)
    out.a = np.array(img.convert("RGBA"))
    return out