# -*- coding: utf-8 -*-
"""
gen_traveler.py — 旅人（GDD 第 9 章）

5 种旅人，每种 待机 4 帧 + 离去 4 帧 = 8 帧，共 40 帧。
尺寸 24×40（比角色矮小，是过客不是队友）

  逃难者  破布斗篷，低头
  拾荒人  背着破筐，拄拐
  游吟者  抱着乐器，戴帽
  老兵    独臂，佩残剑
  无面者  通体漆黑，无五官
"""
from __future__ import annotations

import json
import math
import sys

import numpy as np

sys.path.insert(0, "/".join(__file__.split("/")[:-1]))
from pixel_core import C, Canvas, hx, mix, pack_sheet

W, H = 24, 40
INK = hx("#05060A")
SKIN = hx("#AFC4D2")
SKIN_D = hx("#7E96A8")
SKIN_S = hx("#5E7486")

TRAVELERS = {
    "refugee": dict(
        cloak=hx("#3E3222"), cloak_d=hx("#241C12"), cloth=hx("#4A3A26"),
        accent=hx("#8A6E45"), name="逃难者"),
    "scavenger": dict(
        cloak=hx("#2E3A2A"), cloak_d=hx("#1A2218"), cloth=hx("#3E4A36"),
        accent=hx("#6B5638"), name="拾荒人"),
    "bard": dict(
        cloak=hx("#4A2A3A"), cloak_d=hx("#2A1622"), cloth=hx("#5D275D"),
        accent=C["gold"], name="游吟者"),
    "veteran": dict(
        cloak=hx("#333C57"), cloak_d=hx("#1E2436"), cloth=hx("#41526E"),
        accent=hx("#94B0C2"), name="老兵"),
    "faceless": dict(
        cloak=hx("#14121C"), cloak_d=hx("#0A0910"), cloth=hx("#1E1C2A"),
        accent=hx("#5D275D"), name="无面者"),
}


def _body(c, sp, bob=0, walk=0):
    """共用的身体：矮小、佝偻，斗篷为主。"""
    top = 11 - bob
    # 斗篷（上宽下窄的梯形）
    c.poly([(5, top), (19, top), (17, 38), (7, 38)], sp["cloak"])
    c.poly([(5, top), (8, top), (9, 38), (7, 38)], sp["cloak_d"])
    c.poly([(16, top + 1), (19, top), (17, 38), (15, 38)],
           mix(sp["cloak"], sp["accent"], 0.22))
    # 下摆
    c.rect(7, 37, 10, 2, sp["cloak_d"])
    # 脚（很小，配合 walk 摆动）
    c.rect(9 + walk, 38, 3, 2, hx("#1C1610"))
    c.rect(13 - walk, 38, 3, 2, hx("#1C1610"))


def _head(c, sp, bob=0, hooded=True, face=True, head_col=None):
    hy = 10 - bob
    c.ellipse(12, hy, 4.6, 4.8, head_col or sp["cloak"])
    if hooded:
        c.ellipse(12, hy - 1, 5.4, 5.2, sp["cloak"])
        c.ellipse(11, hy + 0.5, 3.2, 3.6, sp["cloak_d"])
        # 兜帽内的脸
        c.ellipse(13, hy + 0.8, 2.8, 3.2, SKIN_D)
        c.ellipse(13.6, hy + 1.0, 2.0, 2.4, SKIN)
    if face:
        c.put(14, int(hy + 1), INK)      # 眼
        c.put(15, int(hy + 2), SKIN_S)   # 鼻


def _feet(c, walk, col=hx("#1C1610")):
    c.rect(9 + walk, 38, 3, 2, col)
    c.rect(13 - walk, 38, 3, 2, col)


def draw_refugee(c, sp, f):
    bob = 1 if f in (1, 2) else 0
    walk = 1 if f % 2 else 0
    _body(c, sp, bob, walk)
    _head(c, sp, bob, hooded=True, face=True)
    # 低头的姿态：头略前倾
    c.rect(14, int(9 - bob), 4, 1, sp["cloak"])
    # 手里攥着的小包袱
    c.ellipse(18, 26, 2.4, 2.0, sp["cloth"])
    c.put(18, 24, sp["accent"])
    if f in (2, 3, 6, 7):
        c.put(15, int(12 - bob), SKIN_S)


def draw_scavenger(c, sp, f):
    bob = 1 if f in (1, 2) else 0
    walk = 1 if f % 2 else 0
    _body(c, sp, bob, walk)
    # 背上的破筐
    c.poly([(2, 16), (6, 16), (6, 26), (2, 26)], sp["cloth"])
    for k in range(3):
        c.rect(2, 17 + k * 3, 4, 1, sp["accent"])
    # 拐杖
    c.capsule((19, 14), (20, 38), 0.8, hx("#4A3A26"))
    _head(c, sp, bob, hooded=True, face=True)
    # 手扶拐
    c.rect(18, int(20 - bob), 2, 2, SKIN_S)


def draw_bard(c, sp, f):
    bob = 1 if f in (0, 3) else 0
    _body(c, sp, bob, 0)
    _head(c, sp, bob, hooded=False, face=True, head_col=sp["cloth"])
    # 帽子
    c.poly([(7, 8), (12, 3), (17, 8), (16, 9), (8, 9)], sp["cloak"])
    c.rect(7, 8, 10, 1, sp["accent"])
    # 抱着的乐器（鲁特琴）
    c.ellipse(8.5, 25, 3.4, 4.2, hx("#8A6E45"))
    c.rect(10, 20, 1, 6, hx("#5C4C30"))
    c.rect(11, 19, 1, 2, hx("#6B5638"))
    c.ellipse(8.5, 25, 1.4, 1.8, hx("#3A2A1A"))
    # 拨弦的手
    c.rect(11, int(24 - bob), 2, 2, SKIN_S)


def draw_veteran(c, sp, f):
    bob = 1 if f in (1, 2) else 0
    walk = 1 if f % 2 else 0
    _body(c, sp, bob, walk)
    # 残缺的剑（背在身后，短一截）
    c.capsule((20, 16), (21, 26), 1.2, hx("#94B0C2"))
    c.capsule((19, 26), (21, 28), 1.4, hx("#4A3A26"))
    c.put(21, 15, hx("#F4F4F4"))
    _head(c, sp, bob, hooded=False, face=True, head_col=sp["cloth"])
    # 头盔残片
    c.ellipse(12, 8 - bob, 4.6, 3.0, sp["coatm"] if "coatm" in sp else hx("#566C86"))
    c.rect(8, int(9 - bob), 8, 1, hx("#2E3850"))
    # 独臂：只有一侧有手臂
    c.capsule((17, 18), (19, 26), 1.8, sp["cloth"])
    c.rect(18, int(25 - bob), 2, 2, SKIN_S)


def draw_faceless(c, sp, f):
    """无面者：通体漆黑，没有五官，只有轮廓和一点暗紫。"""
    bob = 1 if f in (1, 2) else 0
    drift = math.sin(f / 4 * 2 * math.pi) * 1.2
    top = 8 - bob
    # 飘忽的身体，下摆散开
    c.poly([(6, top), (18, top), (20 + drift, 38), (4 + drift, 38)], sp["cloak"])
    c.poly([(6, top), (9, top), (8 + drift, 38), (4 + drift, 38)], sp["cloak_d"])
    # 头部：纯黑，没有脸
    c.ellipse(12, top + 2, 4.4, 5.0, sp["cloak_d"])
    c.ellipse(12, top + 2, 3.4, 4.0, ink_black := hx("#07060B"))
    # 两点极暗的紫光（唯一的特征）
    if f % 3 == 0:
        c.put(10, top + 2, sp["accent"])
        c.put(14, top + 2, sp["accent"])
    else:
        c.put(10, top + 2, hx("#2A1622"))
        c.put(14, top + 2, hx("#2A1622"))
    # 下摆飘散
    for k in range(3):
        c.capsule((7 + k * 4 + drift, 36), (6 + k * 4 + drift * 1.5, 40), 0.8, sp["cloak_d"])


DRAW = {"refugee": draw_refugee, "scavenger": draw_scavenger, "bard": draw_bard,
        "veteran": draw_veteran, "faceless": draw_faceless}

ACTIONS = {"idle": 4, "leave": 4}


def traveler(kind, action="idle", frame=0):
    c = Canvas(W, H)
    sp = TRAVELERS[kind]
    if action == "leave":
        # 离去 = 待机动作 + 整体右移淡出
        DRAW[kind](c, sp, frame + 4)
        out = Canvas(W, H)
        arr = c.a.copy()
        ox = frame * 2
        if ox < W:
            out.a[:, :W - ox] = arr[:, ox:]
        return out
    DRAW[kind](c, sp, frame)
    return c


def build(outdir):
    import os
    os.makedirs(outdir, exist_ok=True)
    meta = {"frameWidth": W, "frameHeight": H, "travelers": {}, "totalFrames": 0}
    total = 0
    for kind in DRAW:
        meta["travelers"][kind] = {"name": TRAVELERS[kind]["name"], "actions": {}}
        for act, n in ACTIONS.items():
            frames = [traveler(kind, act, f) for f in range(n)]
            sheet, _ = pack_sheet(frames, n, W, H)
            fn = f"traveler_{kind}_{act}.png"
            sheet.save(os.path.join(outdir, fn), 1)
            meta["travelers"][kind]["actions"][act] = {"file": fn, "frames": n}
            total += n
    meta["totalFrames"] = total
    with open(os.path.join(outdir, "traveler.json"), "w", encoding="utf-8") as fp:
        json.dump(meta, fp, ensure_ascii=False, indent=2)
    return meta


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "assets/lookdev"
    if "--test" in sys.argv:
        sheet = Canvas(W * 5 + 30, H + 16, hx("#101320"))
        for i, kind in enumerate(DRAW):
            sheet.blit(traveler(kind, "idle", 1), 6 + i * (W + 6), 8)
        sheet.save("/tmp/traveler_test.png", 7)
        print("test -> /tmp/traveler_test.png")
    else:
        m = build(out)
        print("built travelers:", m["totalFrames"], "frames")