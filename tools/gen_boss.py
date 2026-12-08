# -*- coding: utf-8 -*-
"""
gen_boss.py — 环带一「林缘」据点 Boss：焚木巨像 Emberwood Colossus

设计（GDD 11.6）
  * 128×128，大型，多阶段形态变化
  * 明显发光弱点：胸口余烬核心，是玩家集火的目标
  * 由烧焦巨木与树根构成，符合环带一「枯树林、余烬」的环境

动作（6 组，共 43 帧）
  idle 6 / move 6 / attack 8 / skill 10 / hurt 3 / death 10

姿势参数
  bob      上半身垂直偏移
  lean     躯干前倾
  arm_l    左臂（远侧）角度
  arm_r    右臂（近侧）角度
  step     腿部相位
  core     余烬核心强度 0..1（攻击/技能时变亮）
  dissolve 消散比例
"""
from __future__ import annotations

import json
import math
import sys

import numpy as np

sys.path.insert(0, "/".join(__file__.split("/")[:-1]))
from pixel_core import C, Canvas, hx, mix, pack_sheet

W, H = 128, 128
GROUND_Y = 120
INK = hx("#05060A")

ACTIONS = {"idle": 6, "move": 6, "attack": 8, "skill": 10, "hurt": 3, "death": 10}

# 材质
CHAR0 = hx("#14100B")     # 最深的焦炭
CHAR1 = hx("#241C12")     # 焦木
WOOD0 = hx("#2E2419")     # 木身暗部
WOOD1 = hx("#4A3A26")     # 木身中调
WOOD2 = hx("#6B5638")     # 木身受光
WOOD3 = hx("#8A6E45")     # 木身高光
ASH = hx("#3A342E")       # 灰烬
MOSS = hx("#24301E")
MOSS_HI = hx("#3A5530")
EMBER_D = hx("#5D1C12")
EMBER_M = C["crimson"]
EMBER = C["ember"]
EMBER_HI = C["gold"]
EMBER_CORE = hx("#FFF6D8")


def _pose(action: str, i: int) -> dict:
    p = dict(bob=0, lean=0, arm_l=0.0, arm_r=0.0, step=0, core=0.35, dissolve=0.0)
    n = ACTIONS[action]

    if action == "idle":
        ph = 2 * math.pi * i / n
        p["bob"] = int(round(math.sin(ph) * 1.2))
        p["core"] = 0.32 + 0.12 * math.sin(ph * 2)

    elif action == "move":
        ph = 2 * math.pi * i / n
        p["bob"] = int(round(abs(math.sin(ph * 2)) * -2))
        p["step"] = math.sin(ph)
        p["arm_l"] = math.sin(ph + math.pi) * 7
        p["arm_r"] = math.sin(ph) * 7
        p["lean"] = 3
        p["core"] = 0.40

    elif action == "attack":
        # 起手抬臂 → 砸下
        table = [(0, 0, 0, 0.35), (-2, 0, 44, 0.45), (-3, 0, 62, 0.62),
                 (-3, 2, 70, 0.75), (2, 10, -22, 0.95), (3, 8, -8, 0.70),
                 (2, 4, 4, 0.50), (0, 0, 0, 0.38)]
        bob, lean, arm_r, core = table[i]
        p.update(bob=bob, lean=lean, arm_r=arm_r, core=core)
        p["arm_l"] = arm_r * 0.35

    elif action == "skill":
        # 双臂高举 → 核心爆发 → 震地
        table = [(0, 0, 0, 0, 0.35), (-2, -2, 30, 26, 0.45), (-4, -4, 56, 50, 0.60),
                 (-5, -5, 74, 70, 0.80), (-4, -3, 80, 78, 1.00), (1, 6, -30, -34, 1.00),
                 (3, 9, -14, -16, 0.85), (2, 6, -2, -4, 0.60),
                 (1, 3, 0, 0, 0.45), (0, 0, 0, 0, 0.35)]
        bob, lean, arm_l, arm_r, core = table[i]
        p.update(bob=bob, lean=lean, arm_l=arm_l, arm_r=arm_r, core=core)

    elif action == "hurt":
        table = [(-2, 0, 0.5), (-4, 2, 0.62), (-2, 0, 0.40)]
        bob, lean, core = table[i]
        p.update(bob=bob, lean=lean, core=core)
        p["arm_l"] = -6
        p["arm_r"] = -4

    elif action == "death":
        table = [(0, 0, 0.35, 0.00), (-1, 0, 0.40, 0.00), (-3, 2, 0.50, 0.00),
                 (-6, 4, 0.55, 0.00), (-10, 7, 0.45, 0.12), (-14, 10, 0.35, 0.32),
                 (-18, 12, 0.25, 0.55), (-22, 14, 0.15, 0.75),
                 (-26, 16, 0.08, 0.92), (-30, 18, 0.00, 1.00)]
        bob, lean, core, dis = table[i]
        p.update(bob=bob, lean=lean, core=core, dissolve=dis)
        p["arm_l"] = -30
        p["arm_r"] = -26
    return p


# ------------------------------------------------------------------ 部件

def _log(c, p0, p1, r, base=WOOD1, lit=WOOD3, dark=CHAR1):
    """一根焦木：中调 + 上缘受光 + 下缘焦黑。"""
    c.capsule(p0, p1, r, base)
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = max(1e-6, math.hypot(dx, dy))
    nx, ny = -dy / L, dx / L
    c.capsule((p0[0] + nx * r * 0.55, p0[1] + ny * r * 0.55),
              (p1[0] + nx * r * 0.55, p1[1] + ny * r * 0.55), r * 0.42, lit)
    c.capsule((p0[0] - nx * r * 0.6, p0[1] - ny * r * 0.6),
              (p1[0] - nx * r * 0.6, p1[1] - ny * r * 0.6), r * 0.4, dark)


def _core(c, cx, cy, r, intensity):
    """胸口余烬核心：从暗红到白热。"""
    if intensity <= 0.02:
        c.ellipse(cx, cy, r * 0.8, r * 1.0, EMBER_D)
        return
    k = min(1.0, intensity)
    c.ellipse(cx, cy, r * 1.05, r * 1.25, EMBER_D)
    c.ellipse(cx, cy, r * 0.85, r * 1.02, mix(EMBER_D, EMBER_M, k))
    c.ellipse(cx, cy, r * 0.60, r * 0.78, mix(EMBER_M, EMBER, k))
    c.ellipse(cx, cy, r * 0.36, r * 0.50, mix(EMBER, EMBER_HI, k))
    if k > 0.55:
        c.ellipse(cx, cy, r * 0.18, r * 0.26, EMBER_CORE)
    # 核心周围的裂纹
    for a in range(6):
        ang = math.radians(a * 60 + 12)
        x1 = cx + math.cos(ang) * r * 1.05
        y1 = cy + math.sin(ang) * r * 1.05
        x2 = cx + math.cos(ang) * r * 1.75
        y2 = cy + math.sin(ang) * r * 1.75
        c.capsule((x1, y1), (x2, y2), 0.9, mix(EMBER_M, INK, 0.35 + 0.3 * k))
        if k > 0.5:
            c.put(int(x2), int(y2), EMBER)


def _arm(c, shoulder, angle_deg, side, scale=1.0):
    """树根手臂：肩 → 肘 → 爪。side=+1 近侧，-1 远侧。"""
    base = WOOD1 if side > 0 else WOOD0
    lit = WOOD3 if side > 0 else WOOD2
    # angle_deg = 0 表示自然下垂，80 表示举过头顶
    raise_ = max(-0.6, min(1.0, angle_deg / 80.0))
    a1 = math.radians(90 - raise_ * 170 * side)
    el = (shoulder[0] + math.cos(a1) * 17 * scale,
          shoulder[1] + math.sin(a1) * 17 * scale)
    a2 = a1 + math.radians(28 * side)
    hd = (el[0] + math.cos(a2) * 14 * scale,
          el[1] + math.sin(a2) * 14 * scale)
    _log(c, shoulder, el, 5.8 * scale, base, lit, CHAR1)
    _log(c, el, hd, 4.2 * scale, base, lit, CHAR1)
    # 木节：让手臂不是光滑香肠
    for t in (0.35, 0.65):
        mx = shoulder[0] + (el[0] - shoulder[0]) * t
        my = shoulder[1] + (el[1] - shoulder[1]) * t
        c.ellipse(mx, my, 3.0 * scale, 2.2 * scale, CHAR1)
        c.put(int(mx), int(my - 2), lit)
    # 小枝杈
    a_stub = a1 + math.radians(70 * side)
    c.capsule(el, (el[0] + math.cos(a_stub) * 7, el[1] + math.sin(a_stub) * 7),
              1.5 * scale, CHAR1)
    # 树根爪
    for k in (-1, 0, 1):
        ang = a2 + math.radians(k * 30)
        tip = (hd[0] + math.cos(ang) * 5 * scale,
               hd[1] + math.sin(ang) * 5 * scale)
        c.capsule(hd, tip, 1.3 * scale, CHAR1)
        c.put(int(tip[0]), int(tip[1]), lit)
    return hd


def _legs(c, p, s=1.0):
    """树根腿。"""
    step = p["step"]
    for side, base in ((-1, WOOD0), (1, WOOD1)):
        hip = (64 + side * 13, 84 - p["bob"])
        knee_x = 64 + side * (15 + step * 5 * side)
        knee = (knee_x, 102)
        foot = (64 + side * (16 + step * 6 * side), GROUND_Y - 1)
        _log(c, hip, knee, 7.0 * s, base, WOOD2, CHAR0)
        _log(c, knee, foot, 6.0 * s, base, WOOD2, CHAR0)
        # 脚掌分叉
        for k in (-1, 0, 1):
            c.capsule(foot, (foot[0] + k * 7, foot[1] + 4), 1.8, CHAR1)
            c.put(int(foot[0] + k * 7), int(foot[1] + 5), WOOD2)


def _head(c, p):
    hy = 32 - p["bob"]
    # 头骨：被烧空的树干断面
    c.ellipse(64, hy, 16, 17, CHAR0)
    c.ellipse(63, hy - 1, 14, 15, WOOD0)
    c.ellipse(60, hy - 4, 10, 10, WOOD1)
    c.ellipse(57, hy - 7, 6, 4, WOOD2)

    # 面部凹陷（先铺底，再画眼）
    c.ellipse(65, hy + 2, 10, 9.5, mix(CHAR0, INK, 0.45))
    # 洞口边缘：一圈不规则的烧焦树皮，避免变成纯圆
    for k in range(14):
        ang = math.radians(k * (360 / 14) + 8)
        rr = 12.5 + (k % 3) * 1.6
        bx = 65 + math.cos(ang) * rr
        by = hy + 2 + math.sin(ang) * (rr * 0.92)
        c.ellipse(bx, by, 2.6, 2.4, CHAR1 if k % 2 else WOOD0)
        if k % 4 == 0:
            c.put(int(bx), int(by - 1), WOOD2)

    # 两只眼：横向裂口，核心越亮眼越亮
    bright = p["core"]
    eye = EMBER_HI if bright > 0.45 else EMBER
    eye2 = EMBER_CORE if bright > 0.75 else EMBER
    for ex in (59, 71):
        c.rect(ex - 3, int(hy - 1), 7, 3, EMBER_D)
        c.rect(ex - 2, int(hy - 1), 5, 2, eye)
        c.put(ex, int(hy - 1), eye2)
        c.put(ex + 1, int(hy - 1), eye2)

    # 嘴：一道烧裂的横缝
    c.rect(60, int(hy + 8), 10, 1, mix(EMBER_D, INK, 0.5))
    c.rect(62, int(hy + 8), 6, 1, mix(EMBER_M, INK, 0.55))

    # 头顶焦枝
    for k, ang in enumerate((-62, -34, -8, 16, 42)):
        a = math.radians(ang - 90)
        L = 8 + (k % 3) * 2
        st = (64 + math.cos(a) * 6, hy - 9 + math.sin(a) * 6)
        tip = (64 + math.cos(a) * L, hy - 9 + math.sin(a) * L)
        c.capsule(st, tip, 2.2, CHAR1)
        c.put(int(tip[0]), int(tip[1]), WOOD1)

    # 头部两侧的树皮裂口
    for sx in (48, 80):
        c.capsule((sx, hy - 2), (sx + (2 if sx < 64 else -2), hy + 8), 1.4, CHAR0)


def draw_boss(c, p):
    bob, lean = p["bob"], p["lean"]
    cx = 64

    _legs(c, p)

    # 躯干：一捆焦木
    tx, ty = cx + lean * 0.5, 46 - bob
    for k in range(7):
        off = (k - 3) * 5.5
        h = 44 - abs(k - 3) * 4
        _log(c, (tx + off, ty + abs(k - 3) * 2), (tx + off * 1.1, ty + h),
             4.0, WOOD0 if k % 2 else WOOD1, WOOD2, CHAR0)

    # 横向捆扎：打断竖条纹，像一捆被藤蔓绑住的木头
    for k in range(3):
        ry = ty + 10 + k * 13
        c.capsule((tx - 20, ry), (tx + 20, ry + 1), 2.2, CHAR1)
        c.capsule((tx - 20, ry - 1), (tx + 20, ry), 1.0, WOOD2)
    # 焦痕斑块
    rng0 = np.random.default_rng(31)
    for _ in range(16):
        bx = int(tx - 18 + rng0.integers(0, 37))
        by = int(ty + rng0.integers(2, 42))
        if c.opaque(bx, by):
            c.ellipse(bx, by, rng0.integers(1, 3), rng0.integers(1, 3), CHAR0)

    # 肩：两块大木瘤
    c.ellipse(tx - 23, ty + 4, 12, 10, WOOD0)
    c.ellipse(tx - 24, ty + 1, 8, 6, WOOD1)
    c.ellipse(tx + 23, ty + 3, 13, 11, WOOD1)
    c.ellipse(tx + 22, ty, 9, 7, WOOD2)

    # 胸腔：开口露出余烬核心
    c.ellipse(tx, ty + 20, 17, 15, CHAR0)
    c.ellipse(tx, ty + 20, 14, 12, mix(CHAR0, EMBER_D, 0.5))
    _core(c, tx, ty + 20, 8.5, p["core"])

    # 远侧手臂先画
    _arm(c, (tx - 22, ty + 6), p["arm_l"], -1)

    _head(c, p)

    # 近侧手臂后画
    _arm(c, (tx + 22, ty + 6), p["arm_r"], 1)

    # 苔藓与灰烬点缀
    rng = np.random.default_rng(7)
    for _ in range(24):
        x = int(rng.integers(40, 90))
        y = int(rng.integers(46, 96))
        if c.opaque(x, y):
            c.put(x, y, MOSS if rng.random() > 0.5 else MOSS_HI)

    c.rim(light=WOOD3, dark=INK, up=0.20, down=0.34)
    c.outline_sel(hx("#2A2620"), INK)
    _apply_dissolve(c, p)


def _apply_dissolve(c, p):
    d = p.get("dissolve", 0.0)
    if d <= 0:
        return
    if d >= 1.0:
        c.a[..., 3] = 0
        return
    rng = np.random.default_rng(211)
    m = c.a[..., 3] > 0
    hole = (rng.random(m.shape) < d * 0.9) & m
    c.a[hole, 3] = 0
    edge = c.a[..., 3] > 0
    ys, xs = np.nonzero(edge)
    if len(ys):
        k = max(1, int(len(ys) * d * 0.4))
        idx = rng.choice(len(ys), size=min(k, len(ys)), replace=False)
        for i in idx:
            c.a[ys[i], xs[i]] = EMBER if rng.random() > 0.4 else EMBER_HI


def boss(action="idle", frame=0) -> Canvas:
    c = Canvas(W, H)
    draw_boss(c, _pose(action, frame))
    return c


def sequence(action):
    return [boss(action, f) for f in range(ACTIONS[action])]


def build(outdir):
    import os
    os.makedirs(outdir, exist_ok=True)
    meta = {"name": "焚木巨像", "nameEn": "Emberwood Colossus",
            "zone": 1, "size": [W, H], "facing": "left", "actions": {}}
    total = 0
    for act, n in ACTIONS.items():
        frames = sequence(act)
        sheet, _ = pack_sheet(frames, n, W, H)
        fn = f"boss_emberwood_{act}.png"
        sheet.save(os.path.join(outdir, fn), 1)
        meta["actions"][act] = {"file": fn, "frames": n, "size": [sheet.w, sheet.h]}
        total += n
    meta["totalFrames"] = total
    with open(os.path.join(outdir, "boss.json"), "w", encoding="utf-8") as fp:
        json.dump(meta, fp, ensure_ascii=False, indent=2)
    return meta


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "assets/lookdev"
    if "--test" in sys.argv:
        sheet = Canvas(W * 4 + 30, H + 20, hx("#101320"))
        for i, act in enumerate(("idle", "attack", "skill", "death")):
            f = 1 if act == "idle" else (4 if act == "skill" else 3)
            sheet.blit(boss(act, min(f, ACTIONS[act] - 1)), 6 + i * (W + 6), 10)
        sheet.save("/tmp/boss_test.png", 3)
        print("test -> /tmp/boss_test.png")
    else:
        m = build(out)
        print("built boss:", m["totalFrames"], "frames")