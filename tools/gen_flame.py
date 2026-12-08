# -*- coding: utf-8 -*-
"""
gen_flame.py — 篝火动画

GDD 11.8 规格：火焰循环 12 帧 × 4 档火势，加色混合。
火势档位与火焰等级 L 对应：Lv1-3 → 档1，Lv4-5 → 档2，Lv6-8 → 档3，Lv9-10 → 档4。
"""
from __future__ import annotations

import math
import sys

import numpy as np

sys.path.insert(0, "/".join(__file__.split("/")[:-1]))
from pixel_core import C, E, Canvas, fbm, hx, mix, pack_sheet

FW, FH = 48, 64          # 单帧画布
BASE_Y = 54              # 火焰根部
NFRAMES = 12

# 火势档位：根部半径 / 火焰高度 / 强度
LEVELS = {
    1: dict(r=5.2, h=19, power=0.92, logs=0.82),
    2: dict(r=6.6, h=27, power=1.00, logs=0.92),
    3: dict(r=8.2, h=36, power=1.08, logs=1.00),
    4: dict(r=9.8, h=45, power=1.16, logs=1.00),
}


def heat_color(h: float):
    """热度 → 色板。外缘偏紫红，核心发白。"""
    if h >= 1.02:
        return C["white"]
    if h >= 0.74:
        return C["gold"]
    if h >= 0.50:
        return C["ember"]
    if h >= 0.26:
        return C["crimson"]
    return C["plum"]


def flame_frame(level: int, f: int, seed: int = 7) -> Canvas:
    """主火舌 + 两侧小火舌，逐像素取最热，得到真实的火苗层次。"""
    cfg = LEVELS[level]
    base_r, height, power = cfg["r"], cfg["h"], cfg["power"]
    c = Canvas(FW, FH)
    ph = 2 * math.pi * f / NFRAMES
    cx0 = FW / 2.0

    # (水平偏移系数, 高度系数, 相位偏移, 强度系数, 噪声种子)
    tongues = [
        (0.00, 1.00, 0.0, 1.00, seed),
        (-0.52, 0.78, 1.9, 0.88, seed + 11),
        (0.48, 0.70, 3.6, 0.84, seed + 23),
        (-0.18, 0.90, 5.1, 0.92, seed + 31),
    ]

    heat_map = np.zeros((FH, FW), dtype=np.float32)

    for off, hk, pz, ik, sd in tongues:
        h_loc = height * hk
        top = BASE_Y - h_loc
        for y in range(int(top) - 2, BASE_Y + 1):
            u = (BASE_Y - y) / h_loc
            if u < 0 or u > 1.02:
                continue
            r = base_r * hk * max(0.0, 1.0 - u) ** 0.58
            if r < 0.4:
                continue
            sway = (base_r * 0.55 * math.sin(u * 2.7 + ph + pz)
                    + base_r * 0.30 * math.sin(u * 5.4 - ph * 1.7 + pz)) * (u ** 1.15)
            cx = cx0 + off * base_r + sway
            x_lo, x_hi = int(cx - r * 1.8) - 1, int(cx + r * 1.8) + 2
            for x in range(max(0, x_lo), min(FW, x_hi)):
                dxn = abs(x + 0.5 - cx) / max(r, 0.4)
                # 高频噪声 → 锯齿状火苗边缘
                nz = fbm(x * 0.62, y * 0.62 - f * 0.62, sd, 2)
                edge = 0.44 + 1.05 * nz
                if dxn > edge:
                    continue
                # 顶端撕裂
                if u > 0.5:
                    cut = fbm(x * 1.15 + 17.0, y * 1.15 - f * 1.1, sd + 7, 2)
                    if u > 0.5 + cut * 0.62:
                        continue
                heat = (1.0 - dxn / max(edge, 0.01)) * (1.0 - u * 0.60)
                if u < 0.32 and dxn < 0.40:
                    heat += (0.32 - u) * 0.95
                heat = max(0.0, min(1.0, heat ** 0.80)) * power * ik
                if heat > heat_map[y, x]:
                    heat_map[y, x] = heat

    ys, xs = np.nonzero(heat_map > 0.02)
    for y, x in zip(ys, xs):
        c.put(x, y, heat_color(float(heat_map[y, x])))
    return c


def embers(level: int, f: int, seed: int = 21) -> Canvas:
    """火焰上方的火星，帧间独立随机但可循环"""
    c = Canvas(FW, FH)
    rng = np.random.default_rng(1000 + level * 37)
    n = 2 + level
    cfg = LEVELS[level]
    for i in range(n):
        life = ((f / NFRAMES) + i / n) % 1.0
        x0 = FW / 2 + rng.normal(0, cfg["r"] * 0.55)
        y0 = BASE_Y - cfg["h"] * (0.35 + 0.5 * rng.random())
        rise = life * cfg["h"] * 0.85
        drift = math.sin(life * 5 + i) * 3.0
        x = int(x0 + drift)
        y = int(y0 - rise)
        if 0 <= y < FH and 0 <= x < FW:
            col = C["gold"] if life < 0.35 else (C["ember"] if life < 0.7 else C["crimson"])
            c.put(x, y, col)
            if life < 0.25:
                c.put(x + 1, y, C["ember"])
    return c


def _log(c: Canvas, p0, p1, r, lit=True, tone=None):
    """单根柴：中调 + 上缘受光 + 下缘压暗，读得出是一根木头。"""
    bark = tone or hx("#2E2419")
    c.capsule(p0, p1, r, bark)
    if lit:
        dy = -r * 0.52
        c.capsule((p0[0], p0[1] + dy), (p1[0], p1[1] + dy), r * 0.56, hx("#55432B"))
    dy2 = r * 0.66
    c.capsule((p0[0], p0[1] + dy2), (p1[0], p1[1] + dy2), r * 0.42, hx("#0E0A06"))


def log_pile(level: int = 3) -> Canvas:
    """柴堆：静态，只有火焰在动。"""
    c = Canvas(FW, FH)
    char = hx("#17120D")

    # 从后往前叠
    _log(c, (6, 57), (42, 55), 3.1, lit=True)                 # 后排长柴
    _log(c, (11, 63), (31, 54), 3.0, lit=True)                # 前左斜柴
    _log(c, (38, 63), (22, 55), 2.8, lit=False, tone=hx("#1E170F"))  # 前右，背光
    _log(c, (15, 52), (34, 50), 2.0, lit=True, tone=hx("#3A2D1C"))   # 顶上细柴

    # 柴的端面（年轮）
    for ex, ey in ((7, 56), (40, 56), (30, 53), (23, 54)):
        if c.opaque(ex, ey):
            c.put(ex, ey, hx("#6B5638"))
            c.put(ex + 1, ey, hx("#4A3A26"))

    # 烧黑的部位
    for x, y in ((19, 60), (20, 60), (23, 58), (24, 58), (31, 58),
                 (32, 59), (27, 56), (18, 57), (35, 57)):
        if c.opaque(x, y):
            c.put(x, y, char)

    # 外轮廓，和夜色分开
    c.outline(hx("#08060A"))

    # 火光打在柴堆上（只作用于柴本身，不产生光雾）
    c.glow_opaque(24, 53, 22, C["ember"], 0.62)
    c.glow_opaque(24, 55, 12, C["gold"], 0.42)
    return c


def _embers_bed(level: int) -> Canvas:
    """柴缝里的余烬和灰，单独一层画在柴之后、火焰之前"""
    c = Canvas(FW, FH)
    for gx, gy, col in ((17, 57, C["ember"]), (24, 56, C["gold"]),
                        (29, 57, C["crimson"]), (21, 59, C["ember"]),
                        (26, 54, C["gold"]), (33, 56, C["ember"]),
                        (14, 58, C["crimson"]), (36, 58, C["ember"]),
                        (22, 55, C["ember"]), (30, 55, C["crimson"])):
        c.put(gx, gy, col)
    c.glow(24, 57, 11, C["gold"], 0.35)
    return c


def fire_sequence(level: int):
    """完整的一档火焰（12 帧，柴堆 + 火焰 + 火星）"""
    logs = log_pile(level)
    out = []
    for f in range(NFRAMES):
        c = logs.copy()
        c.blit(_embers_bed(level))
        c.blit(flame_frame(level, f))
        c.blit(embers(level, f))
        out.append(c)
    return out


def fire_glow_canvas(level: int, f: int = 0, pad: int = 40):
    """带光晕的一帧，用于场景合成时叠加"""
    seq = fire_sequence(level)
    c = Canvas(FW + pad * 2, FH + pad * 2)
    c.blit(seq[f], pad, pad)
    cx, cy = FW / 2 + pad, BASE_Y - LEVELS[level]["h"] * 0.35 + pad
    c.glow(cx, cy, 26 + level * 5, C["gold"], 0.55 + level * 0.1)
    c.glow(cx, cy, 14 + level * 3, C["ember"], 0.35)
    return c


def build(outdir: str):
    """输出：4 档 spritesheet（12 帧横排） + 单帧预览"""
    import json
    import os

    os.makedirs(outdir, exist_ok=True)
    meta = {"frameWidth": FW, "frameHeight": FH, "frames": NFRAMES,
            "baseY": BASE_Y, "levels": {}}

    for lv in LEVELS:
        frames = fire_sequence(lv)
        sheet, rows = pack_sheet(frames, NFRAMES, FW, FH)
        path = os.path.join(outdir, f"fire_lv{lv}.png")
        sheet.save(path, 1)
        meta["levels"][lv] = {
            "file": f"fire_lv{lv}.png",
            "size": [sheet.w, sheet.h],
            "frames": NFRAMES,
            "flameRadius": LEVELS[lv]["r"],
            "flameHeight": LEVELS[lv]["h"],
        }
    with open(os.path.join(outdir, "fire.json"), "w", encoding="utf-8") as fp:
        json.dump(meta, fp, ensure_ascii=False, indent=2)
    return meta


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "assets/lookdev"
    if "--test" in sys.argv:
        seq = fire_sequence(3)
        grid = Canvas(FW * 6, FH * 2, E["night1"])
        for i, fr in enumerate(seq[:12]):
            grid.paste(fr, (i % 6) * FW, (i // 6) * FH)
        grid.save("/tmp/fire_test.png", 4)
        print("test -> /tmp/fire_test.png")
    else:
        m = build(out)
        print("built fire:", list(m["levels"].keys()))