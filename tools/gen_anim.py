# -*- coding: utf-8 -*-
"""
gen_anim.py — 动图预览

产出
  look_battle.gif   战斗场景动图：篝火 + 四人小队循环 idle / attack / skill
  look_actions.gif  动作总览：四个职业并排演示 run → attack → skill
"""
from __future__ import annotations

import math
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, "/".join(__file__.split("/")[:-1]))
import gen_char
import gen_flame
import gen_scene
from pixel_core import C, ZONES, Canvas, hx


# ------------------------------------------------------------------ 战斗场景动图

def battle_frames(n=36, w=640, h=360) -> list[Image.Image]:
    """3 个循环：0-11 idle，12-23 attack，24-35 skill。按 640×360 合成再缩放。"""
    layers = gen_scene.scene_layers()
    out = []
    classes = ("guard", "lantern", "blade", "spark")
    xs = [286, 330, 374, 418]
    scale = 1

    for i in range(n):
        cyc = i // 12
        f_in = i % 12
        action = ("idle", "attack", "skill")[cyc]
        n_act = gen_char.ACTIONS[action]
        ai = int(f_in / 12 * n_act) % n_act

        c = Canvas(w, h)
        fire_f = i % gen_flame.NFRAMES

        # 背景三层
        c.blit(layers["far"], 0, 0)
        c.blit(layers["mid"], 0, 0)
        c.blit(layers["near"], 0, 0)

        light_r = ZONES[1]["radius"] * 14
        fire_x = 186
        lamp_x = xs[1] + 20
        ground = 300

        c.glow(fire_x, ground - 40, light_r, C["gold"], 0.20)
        c.glow(fire_x, ground - 4, light_r * 0.60, C["ember"], 0.16)
        c.glow(lamp_x, ground - 34, 70, C["gold"], 0.17)

        # 角色
        ch = Canvas(w, h)
        for cl, x in zip(classes, xs):
            act = action
            ci = ai
            if cl not in ("blade",) and action == "attack":
                act, ci = "idle", 0
            ch.blit(gen_char.character(cl, act, ci), x, ground - gen_char.FEET_Y)
        ch.glow_opaque(fire_x, ground - 34, light_r * 1.4, C["ember"], 0.22)
        ch.glow_opaque(lamp_x, ground - 34, 78, C["gold"], 0.09)
        c.blit(ch, 0, 0)

        c.blit(layers["fore"], 0, 0)

        field = gen_scene._lightfield(w, h, light_r, lamp_x, ground - 34, 70)
        c.grade_temp(hx(ZONES[1]["tint"]), 0.14, light=field)
        c.darken_edges(strength=0.22, power=2.0)

        # 火与灯
        c.blit(gen_flame.fire_sequence(3)[fire_f], fire_x, ground - 62)
        c.glow(fire_x + 24, ground - 46, light_r * 0.55, C["gold"], 0.26)
        c.glow(lamp_x, ground - 34, 9, C["gold"], 0.16)

        img = c.to_image(1).resize((320, 180), Image.LANCZOS).convert("RGB")
        out.append(img)
    return out


# ------------------------------------------------------------------ 动作总览动图

def action_frames(cls: str, action: str, scale=5):
    frames = gen_char.sequence(cls, action)
    imgs = []
    for f in frames:
        tile = f.to_image(scale).convert("RGB")
        bg = Image.new("RGB", tile.size, hx("#151A28"))
        bg.paste(tile, (0, 0), f.to_image(scale))
        imgs.append(bg)
    return imgs


def strip_gif(path: str, rows, w, h, durations=110):
    """把多行动作拼成一张动图，每行一个职业，循环最短的那个。"""
    n = max(len(r) for r in rows)
    out = []
    for i in range(n):
        frame = Image.new("RGB", (w, h), hx("#151A28"))
        for r, imgs in enumerate(rows):
            img = imgs[i % len(imgs)].convert("RGB")
            frame.paste(img, (r * (img.width + 6) + 6, 8))
        out.append(frame)
    out[0].save(path, save_all=True, append_images=out[1:],
                duration=durations, loop=0, optimize=False)
    return path


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "assets/lookdev"
    os.makedirs(out, exist_ok=True)

    print("battle frames...")
    bf = battle_frames()
    p1 = os.path.join(out, "look_battle.gif")
    bf[0].save(p1, save_all=True, append_images=bf[1:], duration=70, loop=0, optimize=True)
    print(p1, len(bf), "frames")

    # 四个职业：跑动
    rows = [action_frames(c, "run") for c in ("guard", "lantern", "blade", "spark")]
    tw = rows[0][0].width
    p2 = os.path.join(out, "look_actions.gif")
    strip_gif(p2, rows, tw * 4 + 30, rows[0][0].height + 16)
    print(p2)

    # 四个职业：攻击
    rows = [action_frames(c, "attack") for c in ("guard", "lantern", "blade", "spark")]
    tw = max(i.width for r in rows for i in r)
    p3 = os.path.join(out, "look_actions_attack.gif")
    strip_gif(p3, rows, tw * 4 + 30, rows[0][0].height + 16)
    print(p3)