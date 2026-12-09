# -*- coding: utf-8 -*-
"""
gen_bg.py — 环带一「林缘」视差背景

图层（尺寸按 GDD 11.7）
  far  640×360  视差 0.1   天空 + 星 + 远山
  mid  1280×360 视差 0.35  枯树林剪影
  near 1280×360 视差 1.0   可行走地面（改自 GDD 的 0.8，见 README 说明）
  fore 1280×360 视差 1.25  前景遮挡

全部图层横向可无缝平铺：所有随机元素都按 W 取模成对绘制。
"""
from __future__ import annotations

import math
import sys

import numpy as np

sys.path.insert(0, "/".join(__file__.split("/")[:-1]))
from pixel_core import C, E, Canvas, fbm, hx, mix, vnoise, wrapfbm

W_FAR, H = 640, 360
W_MID = 1280
W_NEAR = 1280
W_FORE = 1280
GROUND_Y = 300


# ------------------------------------------------------------------ 工具

def pnoise(x, y, W, seed=0, octaves=3, fy=0.06):
    """横向周期噪声：x 方向以 W 为周期，保证平铺无缝。"""
    v, amp, tot = 0.0, 1.0, 0.0
    for k in range(octaves):
        f = (2 ** k) * 1
        a = 2 * math.pi * f * x / W
        b = 2 * math.pi * (k + 1) * fy * y
        v += amp * (math.sin(a + seed * 1.7 + k * 2.3) * 0.6
                    + math.cos(a * (k + 1) + b + seed * 0.9) * 0.4)
        tot += amp
        amp *= 0.5
    return 0.5 + 0.5 * (v / tot)


def ridge(c: Canvas, W, base_y, amp, color, seed=0, rim=None, fill_to=None):
    """山脊剪影：整数频率正弦叠加，天然横向无缝。"""
    rng = np.random.default_rng(seed)
    comps = [(int(rng.integers(1, 3)), rng.random() * 6.28, amp * 0.75),
             (int(rng.integers(3, 6)), rng.random() * 6.28, amp * 0.42),
             (int(rng.integers(7, 12)), rng.random() * 6.28, amp * 0.18)]
    xs = np.arange(W, dtype=np.float64)
    hh = np.zeros(W, dtype=np.float64)
    for f, ph, a in comps:
        hh += a * np.sin(2 * np.pi * f * xs / W + ph)
    ys = np.clip((base_y + hh).astype(int), 0, c.h - 1)
    bottom = c.h if fill_to is None else fill_to
    for x in range(W):
        c.vspan(x, ys[x], bottom, color)
        if rim is not None:
            c.put(x, ys[x], rim)
    return ys


def scatter(c: Canvas, W, n, seed, draw, margin=24):
    """横向环绕散布：靠边的元素在两侧重画，保证平铺。"""
    rng = np.random.default_rng(seed)
    for _ in range(n):
        x = float(rng.integers(0, W))
        y = float(rng.integers(0, c.h))
        for dx in (0, -W, W):
            if -margin <= x + dx <= W + margin:
                draw(c, x + dx, y, rng)


# ------------------------------------------------------------------ far

def far_layer(seed: int = 3) -> Canvas:
    c = Canvas(W_FAR, H)
    # 夜空：顶部近黑，地平线附近透一点暖（远处有别的火）
    c.gradient_v(0, H, [(0.00, hx("#080A10")),
                        (0.30, hx("#0C0F1A")),
                        (0.60, hx("#141826")),
                        (0.82, hx("#1C2030")),
                        (0.94, hx("#262234")),
                        (1.00, hx("#2A2418"))])

    # 星
    rng = np.random.default_rng(seed + 5)
    for _ in range(150):
        x = int(rng.integers(0, W_FAR))
        y = int(rng.integers(0, int(H * 0.58)))
        r = rng.random()
        if r > 0.94:
            col = hx("#F4F4F4")
        elif r > 0.70:
            col = hx("#94B0C2")
        else:
            col = hx("#3E4A63")
        c.put(x, y, col)
        if r > 0.985:
            c.put(x + 1, y, hx("#94B0C2"))
            c.put(x, y + 1, hx("#94B0C2"))

    # 远山两重，**靠明度差分层，不画脊线高光**
    # 之前画了 rim 高光，但山体颜色和天空几乎一样，结果只剩一条亮线浮在夜空里，
    # 看起来就是莫名其妙的"光圈"。改成让山体本身比天空略亮（空气透视）。
    ridge(c, W_FAR, 300, 24, hx("#31344A"), seed=seed + 11)
    ridge(c, W_FAR, 316, 16, hx("#232636"), seed=seed + 23)
    return c


# ------------------------------------------------------------------ mid

def _branch(c, x, y, ang, length, width, depth, color, rng):
    """枯树：主干持续向上生长，侧枝从主干分出并逐级变细变短。"""
    if depth <= 0 or length < 1.4:
        return
    x2 = x + math.cos(ang) * length
    y2 = y + math.sin(ang) * length
    c.capsule((x, y), (x2, y2), max(0.55, width / 2.0), color)

    # 主干继续（轻微偏摆）
    _branch(c, x2, y2, ang + rng.uniform(-0.13, 0.13),
            length * rng.uniform(0.66, 0.80), width * 0.76,
            depth - 1, color, rng)

    # 侧枝：越高的位置分得越多，角度朝上外张
    if depth >= 2:
        for k in (-1, 1):
            if rng.random() < 0.80:
                na = ang + k * rng.uniform(0.42, 0.80)
                sl = length * rng.uniform(0.38, 0.56)
                _branch(c, x2, y2, na, sl, max(1.0, width * 0.50),
                        max(1, depth - 2), color, rng)
                # 侧枝上的小分叉
                if rng.random() < 0.5:
                    ex = x2 + math.cos(na) * sl
                    ey = y2 + math.sin(na) * sl
                    _branch(c, ex, ey, na + k * rng.uniform(0.3, 0.6),
                            sl * 0.6, max(0.8, width * 0.30), 1, color, rng)


def mid_layer(seed: int = 7) -> Canvas:
    c = Canvas(W_MID, H)
    rng = np.random.default_rng(seed)

    trees = []
    # 后排：小、淡、密
    for i in range(19):
        x = (i + rng.uniform(0.1, 0.9)) * (W_MID / 19)
        trees.append((x, rng.uniform(52, 72), rng.uniform(0.82, 1.0), 1))
    # 前排：大、较密
    for i in range(12):
        x = (i + rng.uniform(0.15, 0.85)) * (W_MID / 12)
        trees.append((x, rng.uniform(94, 130), rng.uniform(1.0, 1.22), 0))

    for back in (1, 0):
        tmp = Canvas(W_MID, H)
        col = hx("#0B0F19") if back else hx("#06070D")
        for x, h, sc, b in trees:
            if b != back:
                continue
            trng = np.random.default_rng(int(x * 13) + back * 101 + seed)
            trunk_w = (9.0 if not back else 5.4) * sc
            _branch(tmp, x, GROUND_Y + 12,
                    -math.pi / 2 + trng.uniform(-0.07, 0.07),
                    h * sc * 0.46, trunk_w, 7 if not back else 5, col, trng)
        for dx in (0, -W_MID, W_MID):
            c.blit(tmp, dx, 0)

    # 极淡的冷光边缘
    c.rim(light=hx("#1B2130"), dark=hx("#04050A"), up=0.14, down=0.10)

    # 林下灌木与低矮枯草
    for i in range(30):
        x = int((i + rng.uniform(0.1, 0.9)) * (W_MID / 30))
        bh = int(rng.uniform(7, 16))
        bw = int(rng.uniform(10, 24))
        c.ellipse(x, GROUND_Y - bh * 0.28, bw / 2, bh / 2, hx("#090C13"))
    for i in range(80):
        x = int(rng.integers(0, W_MID))
        hgt = rng.uniform(5, 15)
        c.line((x, GROUND_Y + 4), (x + rng.uniform(-5, 5), GROUND_Y + 4 - hgt), hx("#090C13"))
    return c


def near_layer(seed: int = 13) -> Canvas:
    """可行走地面 —— 画成「平台」而不是一条线。

    三层结构（这是它看起来有立体感的关键）：
      * 顶面：受光的水平带，能看到碎石和草，暗示站在上面
      * 边缘：1~2px 高光，顶面与正面的分界
      * 正面：暗部，竖向裂纹和嵌进去的石头，暗示厚度
    """
    c = Canvas(W_NEAR, H)
    rng = np.random.default_rng(seed)

    # ---- 三条轮廓线：后缘 / 前缘(lip) / 底
    back = np.zeros(W_NEAR, dtype=int)     # 顶面后缘（最远）
    lip = np.zeros(W_NEAR, dtype=int)      # 顶面前缘（角色站在这里）
    for x in range(W_NEAR):
        wob = (3.0 * math.sin(2 * math.pi * 3 * x / W_NEAR + 0.7)
               + 1.6 * math.sin(2 * math.pi * 7 * x / W_NEAR + 2.1))
        wob2 = (2.2 * math.sin(2 * math.pi * 4 * x / W_NEAR + 1.9)
                + 1.1 * math.sin(2 * math.pi * 9 * x / W_NEAR + 0.4))
        lip[x] = int(GROUND_Y + wob)
        back[x] = lip[x] - 4 - int(wob2 * 0.5)    # 顶面 4px 高（太宽会像站墙顶）

    SURF_TOP = hx("#4A3D28")      # 顶面亮
    SURF_MID = hx("#3A3020")
    SURF_DK = hx("#2A2418")
    LIP = hx("#5C4C30")           # 边缘高光
    FACE_HI = hx("#241E15")
    FACE_MID = hx("#1A150E")
    FACE_DK = hx("#100C08")
    CRACK = hx("#0A0705")
    PEBBLE = hx("#3E3222")

    # ---- 1) 顶面：从后缘到前缘
    for x in range(W_NEAR):
        c.vspan(x, back[x], lip[x], SURF_MID)
        c.put(x, back[x], SURF_TOP)                 # 后缘受光
        c.put(x, back[x] + 1, SURF_TOP)

    # 顶面细节：碎石 + 草 + 横向纹理（暗示纵深）
    for x in range(W_NEAR):
        y0, y1 = back[x], lip[x]
        for _ in range(2):
            px = (x + int(rng.integers(-2, 3))) % W_NEAR
            py = int(rng.integers(y0 + 1, max(y0 + 2, y1 - 1)))
            c.put(px, py, PEBBLE if rng.random() > 0.4 else SURF_DK)
        if rng.random() > 0.93:                     # 少量草
            c.put(x, y0, E["moss"])
        if rng.random() > 0.97:
            c.put(x, y0 - 1, C["green"])

    # ---- 2) 边缘高光
    for x in range(W_NEAR):
        c.put(x, lip[x] - 1, LIP)
        c.put(x, lip[x], mix(LIP, SURF_DK, 0.45))

    # ---- 3) 正面：从 lip 到底
    for x in range(W_NEAR):
        y0 = lip[x]
        c.vspan(x, y0, H, FACE_MID)
    for y in range(GROUND_Y - 6, H):
        depth = y - GROUND_Y
        for x in range(W_NEAR):
            if not c.opaque(x, y):
                continue
            n = wrapfbm(x, y, W_NEAR, 14.0, seed=seed, octaves=3)
            n2 = wrapfbm(x, y, W_NEAR, 4.5, seed=seed + 7, octaves=2)
            if n2 > 0.66:
                c.put(x, y, FACE_HI)
            elif n2 < 0.32:
                c.put(x, y, FACE_DK)
            if depth > 22 and n < 0.45:
                c.put(x, y, FACE_DK)

    # 正面竖向裂纹（暗示墙体厚度）
    for i in range(46):
        x = int(rng.integers(0, W_NEAR))
        y0 = lip[x] + int(rng.integers(2, 10))
        ln = int(rng.integers(6, 26))
        for k in range(ln):
            yy = y0 + k
            if yy < H and c.opaque(x, yy):
                c.put(x, yy, CRACK)
            if k % 5 == 0:
                x = (x + int(rng.choice([-1, 0, 1]))) % W_NEAR

    # 正面嵌进去的石头
    for i in range(34):
        x = int(rng.integers(0, W_NEAR))
        y = int(rng.integers(lip[x] + 6, H - 2))
        r = rng.uniform(1.2, 2.8)
        if c.opaque(x, y):
            c.ellipse(x, y, r, r * 0.7, hx("#31313D"))
            c.put(int(x), int(y - r), hx("#41414F"))

    # 底边渐暗
    for y in range(H - 20, H):
        f = (y - (H - 20)) / 20.0
        row = c.a[y]
        mask = row[:, 3] > 0
        for i in range(3):
            row[mask, i] = (row[mask, i] * (1 - 0.55 * f)).astype(np.uint8)

    return c


# ------------------------------------------------------------------ fore

def fore_layer(seed: int = 19) -> Canvas:
    """前景遮挡：比角色更近，压住画面下缘。用不规则土丘，不用规整椭圆。"""
    c = Canvas(W_FORE, H)
    rng = np.random.default_rng(seed)
    col = hx("#090B12")
    rim = hx("#171C28")

    tmp = Canvas(W_FORE, H)

    # 土丘：顶缘用正弦扰动的多边形
    mounds = [(120, 34), (430, 46), (760, 30), (1090, 40)]
    for mx, mh in mounds:
        for rep in (-W_FORE, 0, W_FORE):
            cx = mx + rep
            pts = []
            steps = 26
            for i in range(steps + 1):
                t = i / steps
                x = cx - 130 + t * 260
                edge = (math.sin(t * math.pi) ** 0.7) * mh
                edge *= 1.0 + 0.28 * math.sin(t * 9.1 + mx)
                y = H + 6 - edge
                pts.append((x, y))
            pts.append((cx + 130, H + 6))
            pts.append((cx - 130, H + 6))
            tmp.poly(pts, col)
            # 顶缘一点冷色反光
            for i in range(steps):
                if i % 3 == 0:
                    x0p, y0p = pts[i]
                    tmp.put(int(x0p), int(y0p), rim)

    # 底部枯草剪影
    for _ in range(140):
        x = rng.integers(0, W_FORE)
        hgt = rng.uniform(10, 34)
        lean = rng.uniform(-0.4, 0.4)
        tmp.line((x, H + 2), (x + lean * hgt * 3, H - hgt), col)

    for dx in (0, -W_FORE, W_FORE):
        c.blit(tmp, dx, 0)
    return c


def build(outdir: str):
    import json
    import os

    os.makedirs(outdir, exist_ok=True)
    layers = {
        "far": (far_layer(), 0.10),
        "mid": (mid_layer(), 0.35),
        "near": (near_layer(), 1.00),
        "fore": (fore_layer(), 1.25),
    }
    meta = {"zone": "林缘", "groundY": GROUND_Y, "layers": {}}
    for name, (cv, px) in layers.items():
        path = os.path.join(outdir, f"bg_{name}.png")
        cv.save(path, 1)
        meta["layers"][name] = {"file": f"bg_{name}.png",
                                "size": [cv.w, cv.h],
                                "parallax": px}
    with open(os.path.join(outdir, "bg.json"), "w", encoding="utf-8") as fp:
        json.dump(meta, fp, ensure_ascii=False, indent=2)
    return meta


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "assets/lookdev"
    if "--test" in sys.argv:
        far, mid, near, fore = far_layer(), mid_layer(), near_layer(), fore_layer()
        comp = Canvas(W_FAR, H)
        comp.blit(far, 0, 0)
        comp.blit(mid, 0, 0)
        comp.blit(near, 0, 0)
        comp.blit(fore, 0, 0)
        comp.save("/tmp/bg_test.png", 2)
        print("test -> /tmp/bg_test.png")
    else:
        m = build(out)
        print("built bg:", list(m["layers"].keys()))