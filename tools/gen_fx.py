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

FX = {"slash": 5, "hit": 4, "crit": 6, "burst": 8, "levelup": 12, "flare": 10, "wallfix": 10, "wallshatter": 10}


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
    """升级反馈：星芒闪 + 两道扩散环 + 上升火星。**不用实心圆**（像素画里像贴了个球）。"""
    c = Canvas(64, 64)
    t = f / (n - 1)
    cx, cy = 32, 40

    # 星芒：4 长 4 短，从中心向外拉，越往外越细
    if t < 0.5:
        k = 1 - t / 0.5
        for i in range(8):
            ang = math.radians(i * 45 + t * 20)
            long_ray = (i % 2 == 0)
            L = (22 if long_ray else 11) * k + 3
            w = (2.4 if long_ray else 1.5) * k + 0.6
            x2 = cx + math.cos(ang) * L
            y2 = cy + math.sin(ang) * L
            c.capsule((cx, cy), (x2, y2), w, C["gold"] if long_ray else C["ember"])
            # 尖端提亮
            if long_ray:
                c.put(int(x2), int(y2), hx("#FFF6D8"))
        # 核心：一小块高光 + 抖动，不是纯白圆
        if k > 0.35:
            # 棋盘抖动的高光核心（不是纯白实心圆）
            for dy in range(-3, 4):
                for dx in range(-3, 4):
                    if (dx + dy) % 2 == 0 and dx * dx + dy * dy <= 9:
                        c.put(cx + dx, cy + dy, hx("#FFF6D8"))

    # 两道环，一前一后
    for ri, delay in enumerate((0.0, 0.25)):
        tt = (t - delay) / (1 - delay)
        if tt <= 0 or tt >= 1:
            continue
        r = 6 + tt * 24
        col = C["gold"] if ri == 0 else C["ember"]
        steps = max(24, int(r * 3))
        for kk in range(steps):
            a = math.radians(kk * (360 / steps))
            if (kk + ri) % 2:
                continue
            c.put(int(cx + math.cos(a) * r), int(cy + math.sin(a) * r * 0.72), col)

    # 上升火星
    rng = np.random.default_rng(77)
    for kk in range(14):
        base_x = cx + rng.uniform(-16, 16)
        spd = rng.uniform(0.6, 1.0)
        y = cy - t * 34 * spd
        x = base_x + math.sin(t * 4 + kk) * 2.5
        if 0 <= y < 64:
            col = C["gold"] if t < 0.5 else C["ember"]
            c.put(int(x), int(y), col)
            if t > 0.2:
                c.put(int(x), int(y) + 1, mix(col, INK, 0.5))
    return c


def fx_flare(f, n=10):
    """爆燃：火焰猛地窜起，向上迸出火星。没有圆、没有环，只有向上升的粒子。"""
    c = Canvas(64, 64)
    t = f / (n - 1)
    cx, base = 32, 54

    # 火苗向上窜：越早越高，逐渐收细、变暗
    rise = min(1.0, t * 1.6)
    height = 8 + rise * 26
    for i in range(int(height)):
        u = i / max(1, height)
        w = (5.5 * (1 - u) ** 0.7) * (1 - t * 0.35)
        jit = math.sin(t * 9 + i * 0.8) * 1.6 * u
        y = base - i
        col = C["gold"] if u < 0.35 else (C["ember"] if u < 0.72 else C["crimson"])
        if t > 0.55:
            col = mix(col, INK, (t - 0.55) * 1.6)
        c.hspan(y, int(cx - w / 2 + jit), int(cx + w / 2 + jit) + 1, col)
        if u < 0.25 and t < 0.5:
            c.put(int(cx + jit), y, hx("#FFF6D8"))

    # 迸出的火星
    rng = np.random.default_rng(53)
    for k in range(16):
        ang = rng.uniform(-2.5, -0.6)
        spd = rng.uniform(0.5, 1.0)
        dist = t * 34 * spd
        x = cx + math.cos(ang) * dist
        y = base - 6 + math.sin(ang) * dist
        if 0 <= y < 64 and 0 <= x < 64 and t < 0.92:
            col = C["gold"] if t < 0.4 else C["ember"]
            c.put(int(x), int(y), col)
    return c


def fx_wallfix(f, n=10):
    """修墙：砖块从下往上一层层补回去，伴随暖光。"""
    c = Canvas(32, 128)
    t = f / (n - 1)
    # 已修复的高度（从底往上）
    h = int(128 * min(1.0, t * 1.25))
    for y in range(128 - h, 128):
        for x in range(2, 30):
            if (x + y) % 9 == 0:      # 砖缝
                continue
            k = (y - (128 - h)) / max(1, h)
            col = mix(C["ember"], C["gold"], k * 0.7)
            c.put(x, y, col)
    # 上升的暖光点
    rng = np.random.default_rng(41)
    for i in range(10):
        px = int(rng.integers(3, 29))
        py = int(128 - ((t * 1.2 + i / 10) % 1.0) * 120)
        if 0 <= py < 128:
            c.put(px, py, C["gold"] if i % 2 else hx("#FFF6D8"))
    return c


def fx_wallshatter(f, n=10):
    """城墙破碎：大量碎石向外抛射 + 尘土。"""
    c = Canvas(64, 64)
    t = f / (n - 1)
    cx, cy = 32, 40
    rng = np.random.default_rng(77)
    # 冲击白闪
    if t < 0.25:
        k = 1 - t/0.25
        c.rect(int(cx-10*k), int(cy-10*k), int(20*k)+1, int(20*k)+1,
               mix(hx("#FFFFFF"), hx("#FFCD75"), 0.4))
    for i in range(70):
        ang = rng.uniform(-2.6, -0.5)
        spd = rng.uniform(0.5, 1.0)
        dist = t * 34 * spd
        x = cx + math.cos(ang) * dist * 1.3
        y = cy + math.sin(ang) * dist + t * t * 20 * spd
        if 0 <= x < 64 and 0 <= y < 64:
            sz = 3 if i % 5 == 0 else (2 if i % 3 == 0 else 1)
            col = hx("#4A5A6A") if i % 3 else hx("#7D93AE")
            c.rect(int(x), int(y), sz, sz, col)
            if sz > 1:
                c.put(int(x)+sz, int(y)+sz, hx("#2A2A36"))
    # 尘土
    if t < 0.85:
        for i in range(34):
            ang = rng.uniform(-3.0, -0.2)
            dist = t * 26
            x = cx + math.cos(ang) * dist
            y = cy + math.sin(ang) * dist
            if 0 <= x < 64 and 0 <= y < 64:
                c.put(int(x), int(y), hx("#3A3A46") if i % 2 else hx("#2A2A36"))
    return c


DRAW = {"slash": fx_slash, "hit": fx_hit, "crit": fx_crit, "burst": fx_burst,
        "levelup": fx_levelup, "flare": fx_flare,
        "wallfix": fx_wallfix, "wallshatter": fx_wallshatter}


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