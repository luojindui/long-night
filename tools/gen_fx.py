# -*- coding: utf-8 -*-
"""
gen_fx.py — 战斗特效（GDD 11.8）

slash  5 帧  近战斩击弧
hit    4 帧  常规命中
crit   6 帧  暴击爆点
burst  8 帧  死亡迸散

像素特效原则：形状清晰、颜色高饱和、持续时间短。全部走加色混合。
"""
from __future__ import annotations

import json
import math
import sys

import numpy as np

sys.path.insert(0, "/".join(__file__.split("/")[:-1]))
from pixel_core import C, Canvas, hx, mix, pack_sheet

INK = hx("#05060A")

FX = {"slash": 5, "hit": 4, "crit": 6, "burst": 8, "levelup": 12}


def _arc(c, cx, cy, r, a0, a1, color, width=2.0, steps=40):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        a = math.radians(a0 + (a1 - a0) * t)
        pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    for i in range(len(pts) - 1):
        c.capsule(pts[i], pts[i + 1], width / 2, color)


def fx_slash(f, n=5):
    """斩击：一道由细变粗再散开的弧。"""
    c = Canvas(64, 64)
    t = f / (n - 1)
    # 弧从右上扫到左下
    a0 = -80 + t * 60
    a1 = 100 + t * 40
    r = 20 + t * 4
    thickness = 3.2 * (1.0 - abs(t - 0.35) * 1.6)
    thickness = max(1.2, thickness)
    cx, cy = 26, 34
    if t < 0.75:
        _arc(c, cx, cy, r, a0, a1, hx("#FFFFFF"), thickness * 0.55)
        _arc(c, cx, cy, r + 1.2, a0, a1, C["cyan"], thickness * 0.8)
        _arc(c, cx, cy, r - 1.6, a0, a1, C["sky"], thickness * 0.5)
    else:
        # 收尾：弧散成几点余辉
        for k in range(6):
            a = math.radians(a0 + (a1 - a0) * k / 5)
            px = cx + math.cos(a) * (r + 2)
            py = cy + math.sin(a) * (r + 2)
            c.put(int(px), int(py), C["cyan"] if k % 2 else hx("#FFFFFF"))
    return c


def fx_hit(f, n=4):
    """命中：小范围十字迸发。"""
    c = Canvas(32, 32)
    t = f / (n - 1)
    cx, cy = 16, 16
    r = 3 + t * 7
    n_rays = 5
    for k in range(n_rays):
        a = math.radians(-90 + k * (360 / n_rays) + t * 12)
        x0 = cx + math.cos(a) * r * 0.35
        y0 = cy + math.sin(a) * r * 0.35
        x1 = cx + math.cos(a) * r
        y1 = cy + math.sin(a) * r
        w = max(0.6, 1.8 * (1 - t))
        c.capsule((x0, y0), (x1, y1), w, C["gold"] if t < 0.5 else C["ember"])
    if t < 0.5:
        c.disc(cx, cy, 2.6 * (1 - t), hx("#FFFFFF"))
    return c


def fx_crit(f, n=6):
    """暴击：更大的星芒 + 环。"""
    c = Canvas(48, 48)
    t = f / (n - 1)
    cx, cy = 24, 24
    # 八向星芒
    for k in range(8):
        a = math.radians(k * 45 + t * 20)
        r = (6 + t * 16) * (1.0 if k % 2 == 0 else 0.62)
        w = max(0.5, 2.6 * (1 - t))
        c.capsule((cx + math.cos(a) * 2, cy + math.sin(a) * 2),
                  (cx + math.cos(a) * r, cy + math.sin(a) * r),
                  w, C["gold"] if k % 2 == 0 else C["ember"])
    # 扩散环
    if 0.15 < t < 0.85:
        rr = 4 + t * 18
        for k in range(28):
            a = math.radians(k * (360 / 28))
            c.put(int(cx + math.cos(a) * rr), int(cy + math.sin(a) * rr), C["gold"])
    if t < 0.45:
        c.disc(cx, cy, 5 * (1 - t * 1.6), hx("#FFFFFF"))
        c.disc(cx, cy, 3 * (1 - t), hx("#FFF6D8"))
    return c


def fx_burst(f, n=8):
    """死亡迸散：余烬四散上升。"""
    c = Canvas(48, 48)
    t = f / (n - 1)
    rng = np.random.default_rng(31)
    cx, cy = 24, 30
    count = 16
    for k in range(count):
        ang = rng.uniform(0, 2 * math.pi)
        spd = rng.uniform(0.5, 1.0)
        life = t * 1.0
        r = 3 + life * 18 * spd
        x = cx + math.cos(ang) * r
        y = cy + math.sin(ang) * r * 0.6 - life * 10
        fade = 1.0 - life
        if fade <= 0.05:
            continue
        col = C["gold"] if fade > 0.65 else (C["ember"] if fade > 0.3 else C["crimson"])
        c.put(int(x), int(y), col)
        if fade > 0.6:
            c.put(int(x) + 1, int(y), mix(col, (255, 255, 255, 255), 0.4))
    return c


def fx_levelup(f, n=12):
    """升级反馈：两道金色扩散环 + 上升火星 + 中心闪光。"""
    c = Canvas(64, 64)
    t = f / (n - 1)
    cx, cy = 32, 40

    # 中心爆闪（前期）
    if t < 0.35:
        k = 1 - t / 0.35
        c.disc(cx, cy, 9 * k, hx("#FFFFFF"))
        c.disc(cx, cy, 6 * k, hx("#FFF6D8"))

    # 两道环，一前一后
    for ri, delay in enumerate((0.0, 0.25)):
        tt = (t - delay) / (1 - delay)
        if tt <= 0 or tt >= 1:
            continue
        r = 6 + tt * 24
        alpha_col = C["gold"] if ri == 0 else C["ember"]
        steps = max(20, int(r * 3))
        for k in range(steps):
            a = math.radians(k * (360 / steps))
            if (k + ri) % 2:
                continue
            c.put(int(cx + math.cos(a) * r), int(cy + math.sin(a) * r * 0.72),
                  alpha_col)

    # 上升火星
    rng = np.random.default_rng(77)
    for k in range(14):
        base_x = cx + rng.uniform(-16, 16)
        spd = rng.uniform(0.6, 1.0)
        y = cy - t * 34 * spd
        x = base_x + math.sin(t * 4 + k) * 2.5
        if 0 <= y < 64:
            col = C["gold"] if t < 0.5 else C["ember"]
            c.put(int(x), int(y), col)
            if t > 0.2:
                c.put(int(x), int(y) + 1, mix(col, INK, 0.5))
    return c


DRAW = {"slash": fx_slash, "hit": fx_hit, "crit": fx_crit, "burst": fx_burst,
        "levelup": fx_levelup}


def frame(name, i):
    return DRAW[name](i, FX[name])


def sequence(name):
    return [frame(name, i) for i in range(FX[name])]


def build(outdir: str):
    import os
    os.makedirs(outdir, exist_ok=True)
    meta = {"blend": "additive", "effects": {}, "totalFrames": 0}
    total = 0
    for name, n in FX.items():
        frames = sequence(name)
        w, h = frames[0].w, frames[0].h
        sheet, _ = pack_sheet(frames, n, w, h)
        fn = f"fx_{name}.png"
        sheet.save(os.path.join(outdir, fn), 1)
        meta["effects"][name] = {"file": fn, "frames": n, "size": [sheet.w, sheet.h],
                                 "cell": [w, h]}
        total += n
    meta["totalFrames"] = total
    with open(os.path.join(outdir, "fx.json"), "w", encoding="utf-8") as fp:
        json.dump(meta, fp, ensure_ascii=False, indent=2)
    return meta


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "assets/lookdev"
    if "--test" in sys.argv:
        base = hx("#101320")
        sheet = Canvas(280, 70, base)
        x = 6
        for name in FX:
            f = frame(name, len(sequence(name)) // 3)
            sheet.blit(f, x, 8)
            x += f.w + 8
        sheet.save("/tmp/fx_test.png", 6)
        print("test -> /tmp/fx_test.png")
    else:
        m = build(out)
        print("built fx:", m["totalFrames"], "frames")