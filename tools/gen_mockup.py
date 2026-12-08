# -*- coding: utf-8 -*-
"""
gen_mockup.py — 移动端竖屏布局示意图

生成两张：挂机主界面 / 战斗界面
尺寸按 iPhone 15 Pro 的 393×852 CSS px，输出 2×（786×1704）
"""
from __future__ import annotations

import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, "/".join(__file__.split("/")[:-1]))
import gen_bg
import gen_char
import gen_enemy
import gen_flame
from pixel_core import C, E, Canvas, hx, mix

W, H = 786, 1704          # 2× of 393×852
GROUND = 1010             # 篝火/角色脚下的地面线


def font(px, bold=False):
    """PingFang.ttc 里 index 2 才是字形完整的 PingFang SC Regular。"""
    p = "/System/Library/Fonts/PingFang.ttc"
    if os.path.exists(p):
        try:
            return ImageFont.truetype(p, px, index=2)
        except Exception:
            pass
    return ImageFont.load_default()


# ------------------------------------------------------------------ 竖向背景

def portrait_bg(target_w=W, ground=GROUND) -> Canvas:
    """把 16:9 的环带一背景扩展成竖屏大图：上方补夜空，下方放场景。"""
    far = gen_bg.far_layer()      # 640×360
    mid = gen_bg.mid_layer()
    near = gen_bg.near_layer()
    fore = gen_bg.fore_layer()

    c = Canvas(target_w, H)
    # 1) 从顶部到场景线的夜空
    c.gradient_v(0, ground, [(0.00, hx("#05060B")),
                             (0.35, hx("#080A12")),
                             (0.68, hx("#0E1120")),
                             (0.88, hx("#161A2A")),
                             (1.00, hx("#241F1A"))])
    # 2) 星星铺到整个上部
    rng = np.random.default_rng(5)
    for _ in range(420):
        x = int(rng.integers(0, target_w))
        y = int(rng.integers(0, int(ground * 0.92)))
        r = rng.random()
        col = hx("#F4F4F4") if r > 0.93 else (hx("#94B0C2") if r > 0.68 else hx("#39445C"))
        c.put(x, y, col)

    # 3) 把 16:9 的三层背景缩放到宽度后贴在底部
    scale = target_w / far.w * 1.30
    scene_h = int(far.h * scale)
    top = ground - int(300 * scale)      # 让原图的地面线(300)落在 ground 上

    for layer, alpha in ((far, 1.0), (mid, 1.0), (near, 1.0), (fore, 1.0)):
        img = layer.to_image(scale).convert("RGBA")  # noqa
        arr = np.array(img)
        lc = Canvas(arr.shape[1], arr.shape[0])
        lc.a = arr
        c.blit(lc, 0, top)
    return c


def place_fire(c: Canvas, x, ground, level=3, frame=3, scale=2):
    seq = gen_flame.fire_sequence(level)
    f = seq[frame].to_image(scale)
    arr = np.array(f.convert("RGBA"))
    fc = Canvas(arr.shape[1], arr.shape[0])
    fc.a = arr
    c.blit(fc, x, ground - int(62 * scale))


def place_char(c: Canvas, cls, x, ground, scale=2, action="idle", frame=0):
    ch = gen_char.character(cls, action, frame).to_image(scale)
    arr = np.array(ch.convert("RGBA"))
    cc = Canvas(arr.shape[1], arr.shape[0])
    cc.a = arr
    c.blit(cc, x, ground - int(45 * scale))


def place_enemy(c: Canvas, name, x, ground, scale=2):
    e = gen_enemy.enemy(name, "move", 0).to_image(scale)
    arr = np.array(e.convert("RGBA"))
    cc = Canvas(arr.shape[1], arr.shape[0])
    cc.a = arr
    w, h = gen_enemy.ENEMIES[name]["size"]
    c.blit(cc, x, ground - int(h * scale) + int(4 * scale))


# ------------------------------------------------------------------ UI 绘制

def panel(d: ImageDraw.ImageDraw, box, radius=18, fill=(18, 20, 32, 210),
          outline=(41, 54, 111, 255), width=2):
    d.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def label(d, xy, text, size=26, fill="#94B0C2", anchor="la"):
    d.text(xy, text, font=font(size), fill=fill, anchor=anchor)


def button(d, box, text, size=28, accent=False, radius=14):
    if accent:
        d.rounded_rectangle(box, radius=radius, fill=(255, 205, 117, 235),
                            outline=(180, 130, 50, 255), width=2)
        col = (26, 28, 44)
    else:
        d.rounded_rectangle(box, radius=radius, fill=(51, 60, 87, 225),
                            outline=(86, 108, 134, 255), width=2)
        col = (244, 244, 244)
    tw = d.textlength(text, font=font(size))
    d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), text,
           font=font(size), fill=col, anchor="mm")


# ------------------------------------------------------------------ 挂机界面

def mock_camp(path):
    c = portrait_bg()
    place_fire(c, 300, GROUND, level=3, frame=3, scale=2)
    for i, cls in enumerate(("guard", "lantern", "blade", "spark")):
        place_char(c, cls, 318 + i * 96, GROUND, scale=2)

    img = c.to_image(1).convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")

    # ---- 顶部
    d.rectangle([0, 0, W, 108], fill=(6, 7, 12, 240))
    label(d, (30, 30), "长夜", 34, "#FFCD75")
    label(d, (30, 74), "第 12 夜 · 环带一 林缘", 21, "#5C6B85")

    # ---- 资源条
    panel(d, (28, 126, W - 28, 218), radius=16)
    for i, (nm, val, col) in enumerate((("暖意", "1,284", "#EF7D57"),
                                        ("木材", "312/480", "#9A7A50"),
                                        ("金币", "2,050", "#FFCD75"))):
        x = 56 + i * 240
        label(d, (x, 150), nm, 21, col)
        label(d, (x, 176), val, 30, "#F4F4F4")

    # ---- 场景区标注（场景本体已在背景里）
    label(d, (30, 250), "① 主场景：火在下，长夜的天在上", 21, "#FFCD75")

    # ---- 五项升级
    panel(d, (28, 1076, W - 28, 1216), radius=16)
    label(d, (52, 1094), "② 升级入口（可升级的亮红点）", 19, "#5C6B85")
    names = ["加柴", "石墙", "灯柱", "柴仓", "火种"]
    lv = ["Lv4", "Lv2", "Lv3", "Lv5", "Lv1"]
    for i, (n, l) in enumerate(zip(names, lv)):
        x = 52 + i * 146
        d.ellipse([x, 1124, x + 68, 1192], fill=(41, 54, 111, 255),
                  outline=(86, 108, 134, 255), width=2)
        label(d, (x + 34, 1158), l, 19, "#FFCD75", anchor="mm")
        label(d, (x + 34, 1206), n, 18, "#8A94AC", anchor="ma")

    # ---- 底部主操作
    panel(d, (28, 1240, W - 28, 1640), radius=20)
    label(d, (52, 1258), "③ 主操作：拇指可达区", 19, "#5C6B85")
    button(d, (52, 1296, 372, 1404), "添柴", 30)
    button(d, (396, 1296, W - 52, 1404), "远征", 30, accent=True)
    button(d, (52, 1424, 372, 1532), "副本", 30)
    button(d, (396, 1424, W - 52, 1532), "无尽挑战", 28)

    # ---- 底部安全区
    d.rectangle([W // 2 - 130, 1652, W // 2 + 130, 1662], fill=(255, 255, 255, 110))
    label(d, (W // 2, 1620), "iPhone 底部 home 条安全区", 17, "#3E4A63", anchor="mm")

    img.save(path)
    return path


# ------------------------------------------------------------------ 战斗界面

def mock_battle(path):
    c = portrait_bg(target_w=W, ground=GROUND)
    img = c.to_image(1).convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")
    d.rectangle([0, 0, W, H], fill=(6, 7, 12, 200))

    # 顶部
    label(d, (30, 40), "环带一 · 林缘　第 3 波", 26, "#FFCD75")
    panel(d, (30, 84, W - 30, 132), radius=12, fill=(60, 12, 18, 220),
          outline=(177, 62, 83, 255))
    d.rectangle([38, 100, 38 + int((W - 76) * 0.62), 116], fill=(239, 125, 87, 255))
    label(d, (W - 44, 108), "62%", 20, "#FFCD75", anchor="ra")

    # 战斗带（16:9）
    strip_w = W - 40
    strip_h = int(strip_w * 9 / 16)
    sx, sy = 20, 180
    panel(d, (sx - 3, sy - 3, sx + strip_w + 3, sy + strip_h + 3), radius=10,
          fill=(8, 10, 16, 255), outline=(41, 54, 111, 255))
    label(d, (sx + 16, sy + 12), "↑ 横向战斗带 16:9 ＝ 现有美术原样可用", 20, "#FFCD75")

    # 战斗带里放地面和角色
    gy = sy + strip_h - 70
    d.rectangle([sx, gy, sx + strip_w, sy + strip_h], fill=(42, 36, 24, 255))
    for i, cls in enumerate(("guard", "lantern", "blade", "spark")):
        ch = gen_char.character(cls, "idle", 0).to_image(2)
        img.paste(ch, (sx + 60 + i * 96, gy - 96), ch)
    for i, name in enumerate(("ash_rat", "ember_hound")):
        e = gen_enemy.enemy(name, "move", 0).to_image(2)
        img.paste(e, (sx + strip_w - 150 - i * 110, gy - (e.height - 20)), e)

    label(d, (W // 2, gy + 26), "← 敌人从右侧来袭", 20, "#8A94AC", anchor="mm")

    # 技能栏
    label(d, (30, sy + strip_h + 40), "技能（拇指区，热区 ≥44pt）", 22, "#5C6B85")
    by = sy + strip_h + 76
    skills = [("断燃斩", False), ("燃灯", False), ("庇护", False), ("提灯冲击", True)]
    bw = (W - 60 - 3 * 16) // 4
    for i, (n, acc) in enumerate(skills):
        x = 30 + i * (bw + 16)
        button(d, (x, by, x + bw, by + 110), n, 22, accent=acc, radius=18)

    # 底部
    label(d, (30, by + 150), "下方留给：撤退 / 加速 / 自动战斗开关", 22, "#5C6B85")
    d.rectangle([W // 2 - 120, H - 54, W // 2 + 120, H - 44], fill=(255, 255, 255, 90))

    img.save(path)
    return path


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "assets/mobile"
    os.makedirs(out, exist_ok=True)
    print(mock_camp(os.path.join(out, "mock_camp.png")))
    print(mock_battle(os.path.join(out, "mock_battle.png")))