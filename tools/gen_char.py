# -*- coding: utf-8 -*-
"""
gen_char.py — 四职业角色精灵与动作组（32×48，侧面朝右）

动作组（GDD 11.5）
  idle   6 帧   呼吸起伏
  run    6 帧   双腿交替 + 身体上下
  attack 6 帧   起手 2 / 命中 2 / 收招 2
  skill  8 帧   长起手 + 技能光
  hurt   3 帧   后仰
  death  8 帧   倒下 + 化为余烬

姿势由 make_pose(action, i) 给出，绘制函数读取 pose 里的
  dx / dy        上半身偏移
  foot_f/foot_b  两只脚的世界坐标
  knee_f/knee_b  膝盖前后弯曲
  reach          前手伸出距离
  wrot           武器旋转角（度）
  glow           技能光强度
  dissolve       消散比例（0..1）
"""
from __future__ import annotations

import json
import math
import sys

import numpy as np

sys.path.insert(0, "/".join(__file__.split("/")[:-1]))
from pixel_core import C, E, Canvas, hx, mix, pack_sheet

# 取景框 48×48（GDD 11.2：含武器摆动可占 48×48），角色本体 32 宽居中
CW, CH = 48, 48
DW = 64                     # 绘制用画布，比取景框更宽，避免道具被裁
OX = (CW - DW) // 2 + 8     # 绘制画布 → 取景框的水平偏移
FEET_Y = 45
INK = hx("#05060A")
SKIN = hx("#AFC4D2")
SKIN_D = hx("#7E96A8")
SKIN_S = hx("#5E7486")

ACTIONS = {"idle": 6, "run": 6, "attack": 6, "skill": 8, "hurt": 3, "death": 8}


# ------------------------------------------------------------------ 姿势

def _base():
    return dict(dx=0, dy=0,
                foot_f=(17.8, 44.0), foot_b=(15.2, 44.0),
                knee_f=1.0, knee_b=-1.0,
                reach=0.0, wrot=0.0, glow=0.0, dissolve=0.0, sway=0.0)


def make_pose(action: str, i: int) -> dict:
    p = _base()
    n = ACTIONS[action]

    if action == "idle":
        p["dy"] = -1 if i in (2, 3) else 0
        p["reach"] = 0.0

    elif action == "run":
        ph = 2 * math.pi * i / n
        # 前摆阶段（cos>0）抬脚，后蹬阶段贴地
        lift_f = max(0.0, 3.4 * math.cos(ph))
        lift_b = max(0.0, -3.4 * math.cos(ph))
        p["foot_f"] = (17.8 + 4.4 * math.sin(ph), 44.0 - lift_f)
        p["foot_b"] = (15.2 - 4.4 * math.sin(ph), 44.0 - lift_b)
        p["sway"] = 1.8 * math.sin(ph)          # 长袍/斗篷下摆随步伐摆动
        p["dy"] = -1 if i in (1, 4) else 0
        p["dx"] = 1 if i in (0, 1, 2) else 0
        p["reach"] = 0.8 * math.sin(ph + math.pi)

    elif action == "attack":
        #        dx  dy  wrot reach
        table = [(0, 0, 0.0, 0.0),
                 (-1, -1, -34.0, -1.0),
                 (-1, -1, -50.0, -2.0),
                 (2, 0, 55.0, 2.0),
                 (1, 0, 34.0, 1.0),
                 (0, 0, 8.0, 0.0)]
        dx, dy, wrot, reach = table[i]
        p.update(dx=dx, dy=dy, wrot=wrot, reach=reach)
        p["foot_f"] = (18.2 + dx * 0.6, 44.0)
        p["foot_b"] = (14.0 - dx * 0.3, 44.0)

    elif action == "skill":
        table = [(0, 0, 0.0, 0.0, 0.0),
                 (-1, -1, -26.0, -1.0, 0.15),
                 (-2, -2, -46.0, -2.0, 0.35),
                 (-2, -2, -58.0, -2.5, 0.60),
                 (2, 1, 62.0, 2.5, 1.00),
                 (2, 0, 46.0, 2.0, 0.70),
                 (1, 0, 26.0, 1.0, 0.30),
                 (0, 0, 6.0, 0.0, 0.00)]
        dx, dy, wrot, reach, glow = table[i]
        p.update(dx=dx, dy=dy, wrot=wrot, reach=reach, glow=glow)
        p["foot_f"] = (18.2 + dx * 0.5, 44.0)
        p["foot_b"] = (14.0 - dx * 0.4, 44.0)

    elif action == "hurt":
        table = [(-2, 0), (-3, 1), (-1, 0)]
        dx, dy = table[i]
        p.update(dx=dx, dy=dy)
        p["knee_f"] = 0.2
        p["knee_b"] = -0.4

    elif action == "death":
        # 注意：绘制里 dy = -p["dy"]，所以要向下沉就必须给负值
        table = [(0, 0, 0.00), (-1, -1, 0.00), (-2, -2, 0.00), (-3, -4, 0.00),
                 (-3, -5, 0.15), (-3, -6, 0.40), (-3, -7, 0.70), (-3, -8, 1.00)]
        dx, dy, dis = table[i]
        p.update(dx=dx, dy=dy, dissolve=dis)
        p["knee_f"] = 2.0
        p["knee_b"] = -2.0
        p["foot_f"] = (17.0, 44.0)
        p["foot_b"] = (13.4, 44.0)
    return p


# ------------------------------------------------------------------ 部件

def _rot(px, py, cx, cy, deg):
    r = math.radians(deg)
    cs, sn = math.cos(r), math.sin(r)
    dx, dy = px - cx, py - cy
    return (cx + dx * cs - dy * sn, cy + dx * sn + dy * cs)


def _neck(c, p):
    c.rect(15 + p["dx"], int(12.2 - p["dy"]), 3, 3, SKIN_S)


def _torso(c, sp, p, mat=None):
    dx, dy = p["dx"], -p["dy"]
    m = mat or sp["armor"]
    md, ml = sp["armor_d"], sp["armor_l"]
    top = 14 + dy
    c.poly([(12 + dx, top), (20 + dx, top), (19 + dx, 26 + dy), (13 + dx, 26 + dy)], m)
    c.poly([(12 + dx, top), (13.6 + dx, top), (14.4 + dx, 26 + dy), (13 + dx, 26 + dy)], md)
    c.poly([(18.4 + dx, top + 1), (20 + dx, top + 1), (19 + dx, 25 + dy), (17.8 + dx, 25 + dy)], ml)
    c.rect(13 + dx, int(25.4 + dy), 6, 2, sp["armor_d"])
    c.put(14 + dx, int(25.4 + dy), sp["accent"])


def ik2(root, end, l1, l2, bend=1.0):
    """两骨骼 IK：给定根与末端，解出中间关节位置。bend 决定弯曲方向。"""
    dx, dy = end[0] - root[0], end[1] - root[1]
    d = math.hypot(dx, dy)
    if d < 1e-6:
        return (root[0], root[1] + l1)
    d = min(d, l1 + l2 - 0.02)
    a = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, l1 * l1 - a * a))
    ux, uy = dx / math.hypot(dx, dy), dy / math.hypot(dx, dy)
    mx, my = root[0] + ux * a, root[1] + uy * a
    return (mx - uy * h * bend, my + ux * h * bend)


def _limb2(c, root, end, l1, l2, width, color, bend=1.0):
    joint = ik2(root, end, l1, l2, bend)
    c.capsule(root, joint, width / 2, color)
    c.capsule(joint, end, width / 2 * 0.88, color)
    return joint


def _boot(c, x, y, col, hi, scale=1.0):
    """侧视靴子：脚踝 → 脚尖朝右，带鞋底和鞋头高光。"""
    x, y = float(x), float(y)
    dark = mix(col, (0, 0, 0, 255), 0.45)
    # 脚掌（从脚跟到脚尖）
    c.capsule((x - 1.0, y), (x + 2.0, y + 0.4), 1.45 * scale, col)
    # 脚背抬起
    c.rect(int(x - 1), int(y - 1.4), 3, 2, col)
    # 鞋底
    c.rect(int(x - 1), int(y + 1.1), 4, 1, dark)
    # 鞋头高光
    c.put(int(x + 1.6), int(y - 0.3), hi)
    c.put(int(x - 0.6), int(y - 1.2), hi)


def _legs(c, sp, p):
    bob = -p["dy"]
    fF, fB = p["foot_f"], p["foot_b"]
    a, ad = sp["armor"], sp["armor_d"]
    boot = hx("#1A140E")

    hip_b = (15.6 + p["dx"] * 0.3, 27.0 + bob)
    hip_f = (17.4 + p["dx"] * 0.3, 27.0 + bob)

    # 远腿先画（暗），近腿后画（亮）并压在上面 → 才有侧视的前后关系
    _limb2(c, hip_b, fB, 8.8, 8.8, 4.0, ad, bend=-1.0)
    _boot(c, fB[0], fB[1] - 0.4, hx("#181309"), mix(boot, (255, 255, 255, 255), 0.14), 0.92)

    knee = _limb2(c, hip_f, fF, 8.8, 8.8, 4.2, a, bend=-1.0)
    _boot(c, fF[0], fF[1] - 0.2, boot, mix(boot, (255, 255, 255, 255), 0.32), 1.0)
    c.ellipse(knee[0], knee[1], 1.4, 1.1, sp["armor_l"])


def _face_in_hole(c, p, ox=0.0, oy=0.0):
    cy = 8.2 - p["dy"] + oy
    cx = 17.0 + p["dx"] + ox
    c.ellipse(cx - 0.6, cy, 3.4, 3.7, SKIN_D)
    c.ellipse(cx + 0.6, cy + 0.2, 2.9, 3.3, SKIN)
    c.ellipse(cx + 0.2, cy + 2.4, 2.2, 1.4, SKIN_D)
    ex, ey = int(cx + 1.2), int(cy - 0.4)
    c.put(ex, ey - 1, SKIN_S)
    c.put(ex, ey, INK)
    c.put(ex + 2, ey + 1, SKIN_S)
    c.put(ex, ey + 2, SKIN_S)


def _face_open(c, p):
    cy = 8.0 - p["dy"]
    cx = 16.8 + p["dx"]
    c.ellipse(cx, cy, 4.0, 4.3, SKIN)
    c.ellipse(cx - 1.4, cy, 2.5, 3.9, SKIN_D)
    c.ellipse(cx + 1.2, cy + 2.9, 2.6, 1.9, SKIN)
    ex, ey = int(cx + 1.4), int(cy - 0.2)
    c.put(ex, ey - 1, SKIN_S)
    c.put(ex, ey, INK)
    c.put(ex + 2, ey + 1, SKIN_S)
    c.put(ex, ey + 2, SKIN_S)


def _hood(c, cloth, cloth_hi, p):
    dx, dy = p["dx"], -p["dy"]
    c.ellipse(16.0 + dx, 8.0 + dy, 4.5, 4.7, cloth)
    c.ellipse(14.0 + dx, 7.8 + dy, 2.7, 3.6, mix(cloth, INK, 0.35))
    c.ellipse(17.2 + dx, 8.4 + dy, 3.4, 3.7, mix(cloth, INK, 0.70))
    _face_in_hole(c, p)
    c.poly([(11.4 + dx, 5.2 + dy), (14.8 + dx, 3.0 + dy), (16.4 + dx, 2.6 + dy),
            (19.2 + dx, 4.2 + dy), (19.4 + dx, 6.2 + dy), (17.0 + dx, 6.8 + dy),
            (12.6 + dx, 6.8 + dy)], cloth_hi)
    c.poly([(16.4 + dx, 5.6 + dy), (19.6 + dx, 5.4 + dy), (19.8 + dx, 6.8 + dy),
            (16.8 + dx, 7.6 + dy)], mix(cloth, INK, 0.55))
    c.ellipse(13.2 + dx, 4.4 + dy, 2.0, 1.2, mix(cloth_hi, (255, 255, 255, 255), 0.22))


def _arm(c, sp, p, grip, bend=1.0, width=3.8, color=None):
    """从肩到手的两段手臂，手的位置由武器决定。"""
    sh = (19.2 + p["dx"], 17.0 - p["dy"])
    col = color or sp["armor"]
    _limb2(c, sh, grip, 6.4, 6.4, width, col, bend=bend)
    c.rect(int(grip[0] - 1), int(grip[1] - 1), 2, 2, SKIN_S)


def _finish(c, sp, p, warm=None):
    warm = warm or mix(sp["armor_l"], (255, 255, 255, 255), 0.2)
    c.rim(light=warm, dark=INK, up=0.22, down=0.30)
    c.outline_sel(hx("#232A3C"), INK)
    _apply_dissolve(c, p, sp)


def _apply_dissolve(c, p, sp):
    """死亡消散：按比例挖空像素，边缘补余烬色。"""
    d = p.get("dissolve", 0.0)
    if d <= 0:
        return
    if d >= 1.0:                 # 最后一帧彻底消失，不留残余粒子
        c.a[..., 3] = 0
        return
    rng = np.random.default_rng(97)
    m = c.a[..., 3] > 0
    hole = rng.random(m.shape) < (d * 0.92)
    hole &= m
    c.a[hole, 3] = 0
    edge = c.a[..., 3] > 0
    ys, xs = np.nonzero(edge)
    if len(ys):
        k = max(1, int(len(ys) * d * 0.35))
        idx = rng.choice(len(ys), size=min(k, len(ys)), replace=False)
        for i in idx:
            c.a[ys[i], xs[i]] = C["ember"] if rng.random() > 0.4 else C["gold"]


# ------------------------------------------------------------------ 守火者

def draw_guard(c, sp, p):
    a, ad, al = sp["armor"], sp["armor_d"], sp["armor_l"]
    dx, dy = p["dx"], -p["dy"]

    c.poly([(11.6 + dx, 15 + dy), (14 + dx, 15 + dy), (14 + dx, 34 + dy), (8.5 + dx, 32 + dy)],
           sp["cloth"])
    c.poly([(11.6 + dx, 15 + dy), (12.6 + dx, 15 + dy), (12.4 + dx, 33 + dy), (8.5 + dx, 32 + dy)],
           sp["cloth_d"])

    _legs(c, sp, p)
    _torso(c, sp, p)

    c.poly([(13 + dx, 15 + dy), (19 + dx, 15 + dy), (18.4 + dx, 20 + dy), (13.4 + dx, 20 + dy)], al)
    c.rect(12.6 + dx, int(20 + dy), 7, 1, ad)

    c.ellipse(19.6 + dx, 15.4 + dy, 3.2, 2.6, a)
    c.ellipse(19.2 + dx, 14.6 + dy, 2.2, 1.4, al)
    c.ellipse(12.4 + dx, 15.0 + dy, 2.2, 1.9, ad)

    # 全盔
    _neck(c, p)
    c.ellipse(16.4 + dx, 8.0 + dy, 4.3, 4.5, a)
    c.ellipse(16.0 + dx, 6.2 + dy, 3.0, 1.7, al)
    c.ellipse(16.8 + dx, 7.6 + dy, 3.0, 3.2, ad)
    c.rect(14 + dx, int(7.6 + dy), 6, 2, ad)
    c.rect(15 + dx, int(8.0 + dy), 5, 1, sp["accent"])
    c.rect(15 + dx, int(11.0 + dy), 5, 2, ad)
    c.rect(16 + dx, int(3.2 + dy), 2, 2, al)

    # 手随盾前推，手臂自动连过去
    push = p["wrot"] * 0.040
    grip = (21.6 + dx + push + p["reach"] * 0.7, 20.5 + dy)
    _arm(c, sp, p, grip, bend=1.0, width=3.6)

    # 风筝盾挂在手上
    sx = grip[0] + 1.4
    sy = grip[1] - 5.0
    c.poly([(sx, sy), (sx + 6.2, sy + 2.6), (sx + 6.2, sy + 13), (sx + 3.1, sy + 17),
            (sx, sy + 13)], ad)
    c.poly([(sx + 0.8, sy + 1), (sx + 5.4, sy + 3.2), (sx + 5.4, sy + 12.4),
            (sx + 3.1, sy + 15.8), (sx + 0.8, sy + 12.4)], a)
    c.poly([(sx + 1.6, sy + 2), (sx + 4.8, sy + 3.6), (sx + 4.8, sy + 11.6),
            (sx + 3.1, sy + 14.2), (sx + 1.6, sy + 11.6)], al)
    c.rect(int(sx + 2.8), int(sy + 3), 1, 10, sp["accent"])
    c.rect(int(sx + 2.2), int(sy + 7), 3, 1, sp["accent"])

    _finish(c, sp, p)


# ------------------------------------------------------------------ 提灯者

def draw_lantern(c, sp, p):
    a, ad, al = sp["armor"], sp["armor_d"], sp["armor_l"]
    dx, dy = p["dx"], -p["dy"]

    sw = p.get("sway", 0.0)
    c.poly([(12 + dx, 14 + dy), (20 + dx, 14 + dy), (23 + dx, 34 + dy),
            (23.5 + dx + sw, 44), (8.5 + dx - sw, 44), (9 + dx, 34 + dy)], sp["cloth"])
    c.poly([(12 + dx, 14 + dy), (13.8 + dx, 14 + dy), (12.5 + dx - sw, 44),
            (8.5 + dx - sw, 44), (9 + dx, 34 + dy)], sp["cloth_d"])
    c.poly([(18.4 + dx, 15 + dy), (20 + dx, 14 + dy), (23 + dx, 34 + dy), (23 + dx, 42),
            (20.5 + dx, 42)], mix(sp["cloth"], sp["armor_l"], 0.20))
    c.rect(9 + dx, 42, 15, 1, sp["trim"])
    c.rect(10 + dx, 44, 13, 1, mix(sp["trim"], INK, 0.5))

    _torso(c, sp, p)
    _neck(c, p)
    _hood(c, sp["cloth"], mix(sp["cloth"], sp["armor_l"], 0.32), p)

    # 提灯杖：整根从地面伸到灯笼，手抓在中段
    foot_pt = (25.2 + dx, 43.5)
    tip = (24.8 + dx + p["reach"] * 0.5, 13.5 + dy)
    tip = _rot(tip[0], tip[1], foot_pt[0], foot_pt[1], -p["wrot"] * 0.30)
    c.capsule(foot_pt, tip, 0.95, hx("#4A3A26"))
    c.capsule(foot_pt, tip, 0.4, hx("#7A5E3E"))

    lx, ly = tip
    c.rect(int(lx) - 2, int(ly) - 3, 5, 1, ad)
    c.rect(int(lx) - 1, int(ly) - 2, 3, 4, C["gold"])
    c.rect(int(lx) - 1, int(ly) - 2, 3, 1, hx("#FFF6D8"))
    c.rect(int(lx) - 2, int(ly) + 2, 5, 1, ad)
    c.put(int(lx), int(ly) - 4, hx("#94B0C2"))

    grip = (foot_pt[0] + (tip[0] - foot_pt[0]) * 0.62,
            foot_pt[1] + (tip[1] - foot_pt[1]) * 0.62)
    _arm(c, sp, p, grip, bend=1.0, width=3.4)

    _finish(c, sp, p, warm=mix(C["gold"], (255, 255, 255, 255), 0.28))


# ------------------------------------------------------------------ 燃刃

def draw_blade(c, sp, p):
    fl = math.sin(p["wrot"] * 0.02)
    a, ad, al = sp["armor"], sp["armor_d"], sp["armor_l"]
    dx, dy = p["dx"], -p["dy"]

    c.capsule((12.6 + dx, 18.6 + dy), (8.4 + dx - fl * 0.8, 22.4 + dy), 0.95, sp["cloth"])
    c.capsule((8.4 + dx - fl * 0.8, 22.4 + dy), (5.6 + dx - fl * 1.4, 27.4 + dy), 0.65,
              sp["accent"])
    c.capsule((12.6 + dx, 23.4 + dy), (8.6 + dx - fl * 0.5, 26.6 + dy), 0.6, sp["cloth_d"])

    _legs(c, sp, p)
    _torso(c, sp, p)

    c.poly([(13.2 + dx, 15 + dy), (19.2 + dx, 15 + dy), (18.6 + dx, 22 + dy),
            (13.8 + dx, 22 + dy)], sp["trim"])
    c.rect(13 + dx, int(18 + dy), 6, 1, ad)
    c.capsule((13 + dx, 15 + dy), (18.4 + dx, 18 + dy), 0.9, ad)

    _neck(c, p)
    _face_open(c, p)
    c.ellipse(15.8 + dx, 5.8 + dy, 3.8, 2.8, hx("#3E3222"))
    c.poly([(13.4 + dx, 7.0 + dy), (16 + dx, 3.4 + dy), (20.2 + dx, 4.6 + dy),
            (20.6 + dx, 7.4 + dy), (18.6 + dx, 6.6 + dy), (16.6 + dx, 7.6 + dy)],
           hx("#3E3222"))
    c.ellipse(15.4 + dx, 4.8 + dy, 2.4, 1.2, hx("#6B5638"))
    c.rect(12.6 + dx, int(6.4 + dy), 2, 3, hx("#3E3222"))

    # 肩为支点：手 + 剑整体旋转，手臂自动连过去
    sh = (19.2 + dx, 17 + dy)
    ang = -p["wrot"]
    grip = _rot(sh[0] + 2.6, sh[1] + 10.2, sh[0], sh[1], ang)
    tip = _rot(grip[0] + 5.6, grip[1] - 12.4, grip[0], grip[1], ang)
    hilt = _rot(grip[0] - 1.6, grip[1] + 2.0, grip[0], grip[1], ang)
    c.capsule(hilt, tip, 1.5, hx("#7D93AE"))
    c.capsule(grip, hilt, 1.4, hx("#4A3A26"))
    mid = ((grip[0] + tip[0]) / 2, (grip[1] + tip[1]) / 2)
    c.capsule(mid, tip, 0.5, hx("#FFFFFF"))
    _arm(c, sp, p, grip, bend=-1.0, width=3.5)

    _finish(c, sp, p)


# ------------------------------------------------------------------ 流萤

def draw_spark(c, sp, p):
    fl = math.sin(p["wrot"] * 0.03) * 1.2
    a, ad, al = sp["armor"], sp["armor_d"], sp["armor_l"]
    dx, dy = p["dx"], -p["dy"]

    sw = p.get("sway", 0.0) * 0.6
    c.poly([(11.4 + dx, 14 + dy), (19.6 + dx, 14 + dy), (22.0 + dx + fl, 31 + dy),
            (10.0 + dx + fl - sw, 31 + dy)], sp["cloth"])
    c.poly([(11.4 + dx, 14 + dy), (13.0 + dx, 14 + dy), (12.4 + dx + fl, 31 + dy),
            (10.0 + dx + fl, 31 + dy)], sp["cloth_d"])
    c.poly([(18.2 + dx, 15 + dy), (19.6 + dx, 14 + dy), (22.0 + dx + fl, 31 + dy),
            (20.2 + dx + fl, 31 + dy)], mix(sp["cloth"], sp["armor_l"], 0.22))

    _legs(c, sp, p)
    _torso(c, sp, p)
    _neck(c, p)
    _hood(c, sp["cloth"], mix(sp["cloth"], sp["armor_l"], 0.28), p)

    # 弓：wrot 表示拉弓程度
    pull = max(0.0, p["wrot"]) * 0.05
    bx = 24.8 + dx + p["reach"] * 0.4
    c.capsule((bx - 0.4, 10 + dy), (bx + 2.8, 17 + dy), 1.0, hx("#5A4530"))
    c.capsule((bx + 2.8, 17 + dy), (bx + 3.2, 23 + dy), 1.0, hx("#5A4530"))
    c.capsule((bx + 3.2, 23 + dy), (bx + 2.8, 29 + dy), 1.0, hx("#5A4530"))
    c.capsule((bx + 2.8, 29 + dy), (bx - 0.4, 36 + dy), 1.0, hx("#5A4530"))
    string_x = bx - 0.2 - pull * 3
    c.line((bx - 0.4, 10 + dy), (string_x, 23 + dy), hx("#AFC4D2"))
    c.line((string_x, 23 + dy), (bx - 0.4, 36 + dy), hx("#AFC4D2"))
    if pull > 0.05:
        c.line((string_x, 23 + dy), (bx + 6, 23 + dy), hx("#AFC4D2"))

    c.capsule((10.2 + dx, 17 + dy), (8.4 + dx, 25 + dy), 1.35, hx("#4A3A26"))
    c.capsule((10.0 + dx, 17.4 + dy), (8.4 + dx, 24 + dy), 0.6, hx("#6B5638"))
    c.rect(8 + dx, 16 + dy, 3, 1, hx("#2E2419"))
    for i in range(3):
        c.line((9.6 + dx + i * 0.5, 16 + dy), (8.6 + dx + i * 0.5, 10 + dy), hx("#AFC4D2"))
        c.put(int(8.6 + dx + i * 0.5), int(9 + dy), sp["accent"])

    bow_grip = (bx + 1.0, 23 + dy)
    _arm(c, sp, p, bow_grip, bend=1.0, width=3.3)
    if pull > 0.05:
        # 拉弦的手
        sh = (19.2 + dx, 17 - p["dy"])
        c.capsule(sh, (string_x, 23 + dy), 1.15, sp["armor_d"])
        c.rect(int(string_x - 1), int(22 + dy), 2, 2, SKIN_S)

    _finish(c, sp, p)


DRAW = {"guard": draw_guard, "lantern": draw_lantern,
        "blade": draw_blade, "spark": draw_spark}

SPECS = {
    "guard": dict(armor=hx("#41526E"), armor_d=hx("#222B3E"), armor_l=hx("#738CAA"),
                  cloth=hx("#2B3A72"), cloth_d=hx("#161C33"),
                  accent=C["gold"], trim=hx("#8AA0B8")),
    "lantern": dict(armor=hx("#4A3E2B"), armor_d=hx("#2A2418"), armor_l=hx("#7A6440"),
                    cloth=hx("#33291B"), cloth_d=hx("#191209"),
                    accent=C["gold"], trim=hx("#9A7A50")),
    "blade": dict(armor=hx("#A83A50"), armor_d=hx("#5D275D"), armor_l=hx("#D9694F"),
                  cloth=hx("#B13E53"), cloth_d=hx("#5D275D"),
                  accent=C["ember"], trim=hx("#3B4A63")),
    "spark": dict(armor=hx("#2E737B"), armor_d=hx("#12383D"), armor_l=hx("#54A0AC"),
                  cloth=hx("#214F55"), cloth_d=hx("#0E2A2E"),
                  accent=C["cyan"], trim=hx("#AFC4D2")),
}


def character(cls: str, action: str = "idle", frame: int = 0) -> Canvas:
    big = Canvas(DW, CH)
    DRAW[cls](big, SPECS[cls], make_pose(action, frame))
    return big.sub(OX, 0, CW, CH)


def sequence(cls: str, action: str):
    return [character(cls, action, f) for f in range(ACTIONS[action])]


def build(outdir: str):
    import os
    os.makedirs(outdir, exist_ok=True)
    meta = {"frameWidth": CW, "frameHeight": CH, "facing": "right",
            "feetY": FEET_Y, "classes": {}}
    total = 0
    for cls in DRAW:
        meta["classes"][cls] = {}
        for act, n in ACTIONS.items():
            frames = sequence(cls, act)
            sheet, _ = pack_sheet(frames, n, CW, CH)
            fn = f"char_{cls}_{act}.png"
            sheet.save(os.path.join(outdir, fn), 1)
            meta["classes"][cls][act] = {"file": fn, "frames": n,
                                         "size": [sheet.w, sheet.h]}
            total += n
    meta["totalFrames"] = total
    with open(os.path.join(outdir, "char.json"), "w", encoding="utf-8") as fp:
        json.dump(meta, fp, ensure_ascii=False, indent=2)
    return meta


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "assets/lookdev"
    if "--test" in sys.argv:
        # 每个职业一行，六种动作依次排开
        cols = sum(ACTIONS.values()) + len(ACTIONS)
        sheet = Canvas(CW * 40, CH * 4 + 20, hx("#151A28"))
        y = 6
        for cls in ("guard", "lantern", "blade", "spark"):
            x = 4
            for act, n in ACTIONS.items():
                for f in range(n):
                    sheet.blit(character(cls, act, f), x, y)
                    x += CW + 1
                x += 4
            y += CH + 4
        sheet.save("/tmp/char_actions.png", 5)
        print("test -> /tmp/char_actions.png")
    else:
        m = build(out)
        print("built chars:", m["totalFrames"], "frames")