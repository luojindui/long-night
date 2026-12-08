# -*- coding: utf-8 -*-
"""
gen_enemy.py — 敌人精灵（GDD 11.6）

环带一：灰烬鼠（小怪） 枯枝行者（小怪）
环带二：烬犬（精锐）   树影（精锐）

设计约束（GDD 11.6）：外形要能让玩家一眼判断该先打哪个
  * 小怪：小体型、成群、动作快、无明显发光
  * 精锐：中等体型、有**明显的发光弱点**、动作重
动作：idle 4 / move 4 / attack 6 / death 8
"""
from __future__ import annotations

import json
import math
import sys

import numpy as np

sys.path.insert(0, "/".join(__file__.split("/")[:-1]))
from pixel_core import C, E, Canvas, hx, mix, pack_sheet

INK = hx("#05060A")
ACTIONS = {"idle": 4, "move": 4, "attack": 6, "death": 8}


def _dissolve(c, amount, seed=13):
    if amount <= 0:
        return
    if amount >= 1.0:
        c.a[..., 3] = 0
        return
    rng = np.random.default_rng(seed)
    m = c.a[..., 3] > 0
    hole = (rng.random(m.shape) < amount * 0.92) & m
    c.a[hole, 3] = 0
    edge = c.a[..., 3] > 0
    ys, xs = np.nonzero(edge)
    if len(ys):
        k = max(1, int(len(ys) * amount * 0.3))
        idx = rng.choice(len(ys), size=min(k, len(ys)), replace=False)
        for i in idx:
            c.a[ys[i], xs[i]] = C["ember"] if rng.random() > 0.4 else C["gold"]


def _finish(c, warm, up=0.20, down=0.30):
    c.rim(light=warm, dark=INK, up=up, down=down)
    c.outline_sel(hx("#2A3142"), INK)


def _pose(action, i):
    p = dict(bob=0, lunge=0.0, dissolve=0.0, mouth=0.0)
    n = ACTIONS[action]
    if action == "idle":
        p["bob"] = 1 if i in (1, 2) else 0
    elif action == "move":
        p["bob"] = 1 if i % 2 == 0 else 0
        p["leg"] = i
    elif action == "attack":
        seq = [(-1, 0.0, 0.0), (-2, 0.1, 0.2), (2, 0.6, 0.8),
               (3, 1.0, 1.0), (2, 0.6, 0.6), (0, 0.2, 0.3)]
        lunge, mouth, _ = seq[i]
        p["lunge"], p["mouth"] = lunge, mouth
        p["bob"] = 1 if i in (1, 2) else 0
    elif action == "death":
        seq = [(0, 0.0), (0, 0.0), (-1, 0.0), (-1, 0.15),
               (-1, 0.40), (-2, 0.65), (-2, 0.85), (-2, 1.0)]
        p["bob"], p["dissolve"] = seq[i]
    return p


# ------------------------------------------------------------------ 灰烬鼠

def draw_ash_rat(c, p):
    """小怪：低伏的四足小兽，灰烬色，红眼。剪影：横向低矮。"""
    dx = p["lunge"] * 0.6
    dy = p["bob"]
    fur = hx("#4A4250")
    fur_d = hx("#2A2632")
    fur_l = hx("#6E6478")
    belly = hx("#38323E")
    y0 = 38 - dy

    # 尾巴
    tw = math.sin(p.get("leg", 0) / 4 * 6.28) * 2
    c.capsule((14, y0 - 4), (6, y0 - 10 + tw), 1.0, fur_d)
    c.capsule((6, y0 - 10 + tw), (4, y0 - 15 + tw), 0.7, fur_d)

    # 身体
    c.ellipse(21 + dx, y0 - 5, 9.5, 6.0, fur)
    c.ellipse(19 + dx, y0 - 2, 8.0, 3.4, belly)      # 腹部暗
    c.ellipse(23 + dx, y0 - 8, 6.0, 2.6, fur_l)      # 背部受光

    # 四条腿
    for i, (lx, ph) in enumerate(((15, 0), (18, 2), (25, 2), (28, 0))):
        sw = math.sin((p.get("leg", 0) + ph) / 4 * 6.28) * 2.0
        c.capsule((lx + dx, y0 - 2), (lx + dx + sw, y0 + 4), 1.4, fur_d)
        c.put(int(lx + dx + sw), y0 + 5, INK)

    # 头（比身体略低，鼠类特有的前倾）
    hx_ = 30 + dx
    hy_ = y0 - 7
    c.ellipse(hx_, hy_, 5.6, 4.8, fur)
    c.ellipse(hx_ - 1.2, hy_ - 1.6, 3.8, 2.2, fur_l)
    # 耳朵：两只立起的三角
    c.poly([(hx_ - 4, hy_ - 3), (hx_ - 3, hy_ - 10), (hx_ + 1, hy_ - 4)], fur)
    c.poly([(hx_ - 2.4, hy_ - 4), (hx_ - 2, hy_ - 8.4), (hx_ - 0.2, hy_ - 4.4)], hx("#7A4A58"))
    c.poly([(hx_ + 1.5, hy_ - 4), (hx_ + 3.2, hy_ - 9), (hx_ + 5.2, hy_ - 3.4)], fur_d)
    # 吻部：向前拉长
    c.poly([(hx_ + 3, hy_ - 2), (hx_ + 9, hy_ - 1), (hx_ + 9, hy_ + 2),
            (hx_ + 3, hy_ + 3)], fur)
    c.put(int(hx_ + 9), int(hy_ + 0.5), hx("#B13E53"))   # 鼻头
    # 红眼
    c.put(int(hx_ + 3), int(hy_ - 1), C["crimson"])
    c.put(int(hx_ + 4), int(hy_ - 1), C["ember"])
    # 胡须
    c.line((hx_ + 9, hy_ + 1), (hx_ + 12, hy_ - 1), fur_l)
    c.line((hx_ + 9, hy_ + 1), (hx_ + 12, hy_ + 1), fur_l)
    # 张嘴
    if p["mouth"] > 0.4:
        c.rect(int(hx_ + 5), int(hy_ + 2), 4, 1, INK)
        c.put(int(hx_ + 7), int(hy_ + 2), hx("#B13E53"))
    _finish(c, hx("#8A7E92"))
    _dissolve(c, p["dissolve"])


# ------------------------------------------------------------------ 枯枝行者

def draw_twig_walker(c, p):
    """小怪：树枝拼成的人形，胸中有微弱余烬。剪影：细高、枝杈外张。"""
    dx = p["lunge"]
    dy = p["bob"]
    bark = hx("#3A3020")
    bark_d = hx("#221B10")
    bark_l = hx("#5A4A2E")
    glow = C["ember"]

    y0 = 42 - dy
    head_y = 10 - dy

    # 腿（细枝）
    sw = math.sin((p.get("leg", 0)) / 4 * 6.28) * 2.0
    c.capsule((20, 30), (18 + sw + dx * 0.3, y0), 1.3, bark_d)
    c.capsule((23, 30), (24 - sw + dx * 0.3, y0), 1.3, bark)
    c.put(int(18 + sw), y0 + 1, bark_d)
    c.put(int(24 - sw), y0 + 1, bark_d)

    # 躯干：几根竖枝
    c.capsule((21 + dx, 13), (21 + dx, 31), 2.6, bark)
    c.capsule((19 + dx, 15), (19.6 + dx, 30), 1.4, bark_d)
    c.capsule((23.4 + dx, 16), (23 + dx, 30), 1.4, bark_l)
    # 肋骨
    for k in range(3):
        yy = 18 + k * 4
        c.capsule((19 + dx, yy), (23.4 + dx, yy + 1), 0.8, bark_d)

    # 胸口余烬（弱点）
    c.ellipse(21.5 + dx, 21, 2.4, 2.8, hx("#6B2018"))
    c.ellipse(21.5 + dx, 21, 1.3, 1.6, glow)

    # 手臂：外张的细枝杈
    arm_sw = math.sin(p.get("leg", 0) / 4 * 6.28) * 1.5
    c.capsule((20 + dx, 15), (13 + dx, 22 + arm_sw), 1.2, bark_d)
    c.capsule((13 + dx, 22 + arm_sw), (10 + dx, 30 + arm_sw), 0.9, bark_d)
    c.capsule((23 + dx, 15), (30 + dx + p["lunge"], 20 + arm_sw), 1.2, bark)
    c.capsule((30 + dx + p["lunge"], 20 + arm_sw), (34 + dx + p["lunge"], 27 + arm_sw), 0.9, bark)
    # 枝杈小分叉
    c.line((13 + dx, 22 + arm_sw), (11 + dx, 18 + arm_sw), bark_d)
    c.line((30 + dx, 20 + arm_sw), (33 + dx, 16 + arm_sw), bark)

    # 头：枝结
    c.ellipse(21.5 + dx, head_y + 3, 3.6, 3.4, bark)
    c.ellipse(20.6 + dx, head_y + 2, 2.2, 1.6, bark_l)
    # 头顶枝杈
    c.line((21 + dx, head_y), (19 + dx, head_y - 4), bark_d)
    c.line((22 + dx, head_y), (24 + dx, head_y - 5), bark)
    c.line((21 + dx, head_y), (21.5 + dx, head_y - 6), bark_d)
    # 眼
    c.put(int(23 + dx), int(head_y + 3), C["ember"])
    c.put(int(24 + dx), int(head_y + 3), glow)
    _finish(c, hx("#7A6440"))
    _dissolve(c, p["dissolve"])


# ------------------------------------------------------------------ 烬犬

def draw_ember_hound(c, p):
    """精锐：大型四足，背脊与胸腔有炽热裂口。剪影：前倾的凶犬。"""
    dx = p["lunge"] * 1.0
    dy = p["bob"]
    fur = hx("#3E2A2E")
    fur_d = hx("#241418")
    fur_l = hx("#6A4046")
    y0 = 52 - dy
    cx = 30

    # 尾巴（火焰状）
    sw = math.sin((p.get("leg", 0)) / 4 * 6.28)
    c.capsule((cx - 16, y0 - 8), (cx - 24, y0 - 16 + sw * 2), 1.6, fur_d)
    c.poly([(cx - 23, y0 - 15 + sw * 2), (cx - 28, y0 - 23 + sw * 3),
            (cx - 25, y0 - 14), (cx - 21, y0 - 10)], C["ember"])

    # 身体
    c.ellipse(cx + dx, y0 - 10, 12.5, 7.5, fur)
    c.ellipse(cx + dx, y0 - 5, 10.0, 3.8, fur_d)
    c.ellipse(cx + dx - 2, y0 - 14, 8.4, 3.0, fur_l)

    # 背脊炽裂纹
    for k in range(4):
        xx = cx - 8 + k * 5 + dx
        c.put(int(xx), int(y0 - 15), C["gold"] if k % 2 else C["ember"])
        c.put(int(xx), int(y0 - 16), C["ember"])

    # 腿
    for lx, ph in ((cx - 9, 0), (cx - 5, 2), (cx + 6, 2), (cx + 10, 0)):
        sw2 = math.sin((p.get("leg", 0) + ph) / 4 * 6.28) * 3.2
        c.capsule((lx + dx, y0 - 6), (lx + dx + sw2, y0 + 4), 2.3, fur_d)
        c.rect(int(lx + dx + sw2) - 1, y0 + 4, 4, 2, fur)

    # 颈 + 头
    hx_ = cx + 17 + dx
    c.capsule((cx + 9 + dx, y0 - 12), (hx_ - 2, y0 - 18), 4.0, fur)
    c.ellipse(hx_, y0 - 19, 7.0, 6.0, fur)
    c.ellipse(hx_ - 1, y0 - 21, 5.0, 2.6, fur_l)
    # 耳
    c.poly([(hx_ - 5, y0 - 24), (hx_ - 3, y0 - 32), (hx_ + 1, y0 - 24)], fur_d)
    c.poly([(hx_ + 1, y0 - 24), (hx_ + 4, y0 - 31), (hx_ + 6, y0 - 23)], fur)
    # 吻
    c.ellipse(hx_ + 7, y0 - 16, 4.4, 3.0, fur)
    c.ellipse(hx_ + 9, y0 - 15, 2.4, 1.8, fur_d)
    # 眼
    c.put(int(hx_ + 3), int(y0 - 21), C["crimson"])
    c.put(int(hx_ + 4), int(y0 - 21), C["gold"])
    # 张口的炽热喉咙
    if p["mouth"] > 0.3:
        c.ellipse(hx_ + 8, y0 - 13, 3.0, 2.2 * p["mouth"], hx("#7A1E10"))
        c.ellipse(hx_ + 8, y0 - 13, 1.8, 1.2 * p["mouth"], C["gold"])
    _finish(c, hx("#A06B6B"))
    _dissolve(c, p["dissolve"])


# ------------------------------------------------------------------ 树影

def draw_tree_shade(c, p):
    """精锐：漂浮的高大暗影，兜帽状树冠，无腿。剪影：高而窄。"""
    dx = p["lunge"] * 0.8
    dy = p["bob"]
    body = hx("#14121C")
    body_d = hx("#0A0910")
    body_l = hx("#262233")
    y0 = 57 - dy
    cx = 32 + dx

    # 下方飘散的须
    for k in range(7):
        sway = math.sin((p.get("leg", 0) / 4 * 6.28) + k * 0.9) * 2.2
        lx = cx - 12 + k * 4
        c.capsule((lx, y0 - 14), (lx + sway, y0 - 3), 1.2, body_d)

    # 主体：上宽下窄的斗篷
    c.poly([(cx - 16, y0 + 2), (cx - 15, y0 - 26), (cx - 9, y0 - 40),
            (cx, y0 - 44), (cx + 9, y0 - 40), (cx + 15, y0 - 26),
            (cx + 16, y0 + 2)], body)
    c.poly([(cx - 16, y0 + 2), (cx - 12, y0 - 24), (cx - 6, y0 - 36),
            (cx - 2, y0 - 40), (cx - 3, y0 + 2)], body_d)
    c.poly([(cx + 10, y0 - 30), (cx + 15, y0 - 26), (cx + 16, y0 + 2),
            (cx + 9, y0 + 2)], body_l)

    # 树冠轮廓：顶部参差
    for k in range(5):
        bx = cx - 12 + k * 6
        hh = 4 + (k % 3) * 3
        c.poly([(bx, y0 - 40), (bx + 3, y0 - 40 - hh), (bx + 6, y0 - 40)], body)

    # 面部阴影像（先铺，再画眼）
    c.rect(cx - 3, int(y0 - 33), 12, 6, body_d)
    # 两只发光眼（后画，否则被盖住）
    ex = cx + 1
    for k in range(2):
        bx = int(ex + k * 5)
        c.put(bx, int(y0 - 31), C["lime"])
        c.put(bx + 1, int(y0 - 31), hx("#F2FFC0"))
        c.put(bx, int(y0 - 30), C["lime"])
        c.put(bx + 1, int(y0 - 30), C["lime"])

    # 伸出的枯枝手
    arm = math.sin(p.get("leg", 0) / 4 * 6.28) * 2
    c.capsule((cx + 13, y0 - 22), (cx + 20 + p["lunge"] * 0.5, y0 - 16 + arm), 1.3, body)
    c.capsule((cx + 20 + p["lunge"] * 0.5, y0 - 16 + arm),
              (cx + 23 + p["lunge"] * 0.5, y0 - 9 + arm), 0.9, body_d)
    _finish(c, hx("#3A3550"), up=0.14, down=0.40)
    _dissolve(c, p["dissolve"])


ENEMIES = {
    "ash_rat":      dict(size=(48, 48), draw=draw_ash_rat,      kind="小怪", zone=1),
    "twig_walker":  dict(size=(48, 48), draw=draw_twig_walker,  kind="小怪", zone=1),
    "ember_hound":  dict(size=(64, 64), draw=draw_ember_hound,  kind="精锐", zone=2),
    "tree_shade":   dict(size=(64, 64), draw=draw_tree_shade,   kind="精锐", zone=2),
}


def enemy(name: str, action: str = "idle", frame: int = 0) -> Canvas:
    """敌人在右侧生成、向左进攻，所以精灵统一水平翻转成面朝左。"""
    spec = ENEMIES[name]
    w, h = spec["size"]
    c = Canvas(w, h)
    spec["draw"](c, _pose(action, frame))
    return c.flip_h()


def sequence(name: str, action: str):
    return [enemy(name, action, f) for f in range(ACTIONS[action])]


def build(outdir: str):
    import os
    os.makedirs(outdir, exist_ok=True)
    meta = {"facing": "left", "enemies": {}, "totalFrames": 0}
    total = 0
    for name, spec in ENEMIES.items():
        w, h = spec["size"]
        meta["enemies"][name] = {"kind": spec["kind"], "zone": spec["zone"],
                                 "size": [w, h], "actions": {}}
        for act, n in ACTIONS.items():
            frames = sequence(name, act)
            sheet, _ = pack_sheet(frames, n, w, h)
            fn = f"enemy_{name}_{act}.png"
            sheet.save(os.path.join(outdir, fn), 1)
            meta["enemies"][name]["actions"][act] = {"file": fn, "frames": n,
                                                     "size": [sheet.w, sheet.h]}
            total += n
    meta["totalFrames"] = total
    with open(os.path.join(outdir, "enemy.json"), "w", encoding="utf-8") as fp:
        json.dump(meta, fp, ensure_ascii=False, indent=2)
    return meta


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "assets/lookdev"
    if "--test" in sys.argv:
        base = hx("#151A28")
        sheet = Canvas(300, 150, base)
        x = 6
        for name in ENEMIES:
            f = enemy(name, "idle", 0)
            sheet.blit(f, x, 20)
            x += f.w + 8
        sheet.save("/tmp/enemy_test.png", 6)
        print("test -> /tmp/enemy_test.png")
    else:
        m = build(out)
        print("built enemies:", m["totalFrames"], "frames")