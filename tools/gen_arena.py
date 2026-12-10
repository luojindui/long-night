# -*- coding: utf-8 -*-
"""
gen_arena.py — 战斗场景的「台面平台」背景

与营地的可平铺背景不同，战斗场景是一张**固定构图**：
    天空 + 远树 + 透视梯形土地台面 + 台体厚度 + 台下暗部

台面是「台球桌式」的：后缘窄、前缘宽，线性插值形成透视。
角色站在台面上，脚底 y 决定纵深。

尺寸：360 × 360（正好是手机端战斗带的尺寸）
"""
from __future__ import annotations

import math
import sys

import numpy as np

sys.path.insert(0, "/".join(__file__.split("/")[:-1]))
from pixel_core import C, Canvas, hx, mix, wrapfbm

W, H = 360, 360

# 台面几何（相对本图顶部）
BACK_Y = 150          # 后缘 y
FRONT_Y = 300         # 前缘 y
BACK_L, BACK_R = -40, 400
FRONT_L, FRONT_R = -40, 400
RIM = 5               # 后缘边框厚度
THICK = 10            # 台体厚度

# 泥土色板
SOIL_D = hx("#2A2318")     # 最暗土
SOIL_M = hx("#332B1E")     # 暗土
SOIL_L = hx("#3C3324")     # 中土
SOIL_HI = hx("#463B29")    # 亮土
STONE_S = hx("#4A4238")
STONE_SH = hx("#5C5245")
GRASS_D = hx("#24301E")
GRASS_HI = hx("#3A5530")
CRACK = hx("#1A150E")


def x_at(y: float):
    """给定 y 返回台面左右边界（透视插值）"""
    t = (y - BACK_Y) / float(FRONT_Y - BACK_Y)
    return (BACK_L + (FRONT_L - BACK_L) * t,
            BACK_R + (FRONT_R - BACK_R) * t)


def draw_arena(seed: int = 17) -> Canvas:
    c = Canvas(W, H)
    rng = np.random.default_rng(seed)

    # ---------------------------------------------------------- 天空
    c.gradient_v(0, BACK_Y + 6, [
        (0.00, hx("#05060B")),
        (0.45, hx("#080A12")),
        (0.80, hx("#0D1019")),
        (1.00, hx("#12141F")),
    ])
    for _ in range(230):
        x = int(rng.integers(0, W))
        y = int(rng.integers(0, BACK_Y - 8))
        r = rng.random()
        col = hx("#F4F4F4") if r > 0.94 else (hx("#94B0C2") if r > 0.70 else hx("#39445C"))
        c.put(x, y, col)

    # ---------------------------------------------------------- 远景树影（复用现成中景树层）
    import gen_bg
    mid = gen_bg.mid_layer()          # 1280×360，横向可平铺
    crop = mid.sub(120, 0, W, mid.h)  # 取中间一段
    dark = Canvas(W, mid.h)
    arr = crop.a.copy()
    arr[..., :3] = (arr[..., :3].astype(np.float32) * 0.62).astype(np.uint8)
    dark.a = arr
    c.blit(dark, 0, BACK_Y - 296)     # 让树根接近 BACK_Y

    # ---------------------------------------------------------- 台面（梯形）
    for y in range(BACK_Y, FRONT_Y + 1):
        xl, xr = x_at(y)
        depth = (y - BACK_Y) / float(FRONT_Y - BACK_Y)
        for x in range(max(0, int(xl)), min(W, int(xr) + 1)):
            # 大尺度起伏 + 细颗粒，避免大块迷彩
            n1 = wrapfbm(x, y, W, 48.0, seed=seed, octaves=2)
            n2 = wrapfbm(x, y, W, 7.0, seed=seed + 11, octaves=2)
            n3 = wrapfbm(x, y, W, 3.0, seed=seed + 29, octaves=1)
            v = (n1 * 0.5 + n2 * 0.3 + n3 * 0.2) * (0.90 + 0.16 * depth)
            # 收紧分布：大部分落在中间两档
            if v < 0.30:
                col = SOIL_D
            elif v < 0.45:
                col = SOIL_M
            elif v < 0.66:
                col = SOIL_L
            else:
                col = SOIL_HI
            c.put(x, y, col)

    # 碎石
    for _ in range(120):
        y = int(rng.integers(BACK_Y + 4, FRONT_Y - 2))
        xl, xr = x_at(y)
        if int(xr) - int(xl) < 6:
            continue
        x = int(rng.integers(int(xl) + 2, int(xr) - 2))
        r = rng.uniform(0.7, 1.6)
        c.ellipse(x, y, r, r * 0.62, STONE_S if rng.random() > 0.55 else SOIL_D)
        if r > 1.2:
            c.put(int(x), int(y - r), STONE_SH)

    # 干裂纹（随机游走 + 分叉）
    for _ in range(10):
        x = int(rng.integers(12, W - 12))
        y = int(rng.integers(BACK_Y + 8, FRONT_Y - 6))
        for _ in range(int(rng.integers(10, 24))):
            if not (0 <= x < W and 0 <= y < H):
                break
            c.put(x, y, CRACK)
            x += int(rng.choice([-1, 0, 1]))
            y += int(rng.choice([0, 1, 1]))
            if rng.random() > 0.92:
                bx, by = x, y
                for _ in range(int(rng.integers(2, 6))):
                    bx += int(rng.choice([-1, 0, 1]))
                    by += int(rng.choice([0, 1]))
                    if 0 <= bx < W and 0 <= by < H:
                        c.put(bx, by, CRACK)

    # ---------------------------------------------------------- 后缘：边框 + 枯草
    xl0, xr0 = x_at(BACK_Y)
    for yy in range(BACK_Y - RIM, BACK_Y):
        t = (yy - (BACK_Y - RIM)) / RIM
        c.hspan(yy, max(0, int(xl0) - 2), min(W, int(xr0) + 2),
                mix(hx("#242018"), hx("#3A3222"), t))
    for x in range(max(0, int(xl0) - 2), min(W, int(xr0) + 2)):
        c.put(x, BACK_Y - RIM, SOIL_HI)
    for x in range(max(0, int(xl0)), min(W, int(xr0))):
        if rng.random() > 0.52:
            hgt = int(rng.integers(1, 5))
            for k in range(hgt):
                c.put(x, BACK_Y - k, GRASS_HI if k == hgt - 1 else GRASS_D)
        if rng.random() > 0.975:
            c.put(x, BACK_Y - 1, C["green"])

    # ---------------------------------------------------------- 前缘 + 台体厚度
    xl, xr = x_at(FRONT_Y)
    c.hspan(FRONT_Y, max(0, int(xl)), min(W, int(xr) + 1), SOIL_HI)
    c.hspan(FRONT_Y + 1, max(0, int(xl)), min(W, int(xr) + 1), SOIL_L)
    bands = [(2, hx("#332C20")), (4, hx("#2A2418")),
             (6, hx("#241E15")), (8, hx("#1A150E"))]
    for dy, col in bands:
        yy = FRONT_Y + dy
        if yy < H:
            c.hspan(yy, max(0, int(xl)), min(W, int(xr) + 1), col)
    for _ in range(26):
        yy = int(rng.integers(FRONT_Y + 2, min(H, FRONT_Y + THICK)))
        xx = int(rng.integers(max(0, int(xl)), min(W, int(xr))))
        if rng.random() > 0.5:
            c.ellipse(xx, yy, rng.uniform(1, 2), 1, STONE_S)

    # ---------------------------------------------------------- 台下暗部
    for k in range(20):
        yy = FRONT_Y + THICK + k
        if yy >= H:
            break
        t = k / 20.0
        c.hspan(yy, 0, W, (8, 7, 6, int(255 * (1 - t) ** 1.5)))

    return c


def build(outdir: str):
    import json
    import os
    os.makedirs(outdir, exist_ok=True)
    cv = draw_arena()
    path = os.path.join(outdir, "arena_bg.png")
    cv.save(path, 1)
    meta = {"file": "arena_bg.png", "size": [W, H],
            "geometry": {"backY": BACK_Y, "frontY": FRONT_Y,
                         "backL": BACK_L, "backR": BACK_R,
                         "frontL": FRONT_L, "frontR": FRONT_R,
                         "rim": RIM, "thick": THICK}}
    with open(os.path.join(outdir, "arena.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    return meta


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "assets/lookdev"
    if "--test" in sys.argv:
        draw_arena().save("/tmp/arena_test.png", 2)
        print("test -> /tmp/arena_test.png")
    else:
        m = build(out)
        print("built arena:", m["size"])