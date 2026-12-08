# -*- coding: utf-8 -*-
"""
gen_scene.py — 场景合成与 look-dev 评审图

产出
  look_scene_zone1.png    英雄图：篝火 + 四人小队 + 环带一背景（2×）
  look_lighting_strip.png 五档距离的色温对比（本作的核心视觉语言）
  look_kit.png            素材总览：色板 / 火焰 / 角色 / UI
"""
from __future__ import annotations

import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, "/".join(__file__.split("/")[:-1]))
from pixel_core import C, E, ZONES, Canvas, hx, mix

import gen_bg
import gen_char
import gen_flame

GROUND_Y = 300
FIRE_X = 186
FIRE_SPRITE_OFFSET = gen_flame.FH - 62      # 让柴堆底边落在地面线上
CHAR_LAYER_Y = GROUND_Y - gen_char.FEET_Y
CHAR_DX = -8          # 48 宽取景框相对原 32 宽的偏移补偿


# ------------------------------------------------------------------ 场景

def _font(px: int):
    for p in ("/System/Library/Fonts/PingFang.ttc",
              "/System/Library/Fonts/Helvetica.ttc",
              "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, px)
            except Exception:
                pass
    return ImageFont.load_default()


def scene_layers():
    """背景四层只生成一次，后面反复复用。"""
    return dict(far=gen_bg.far_layer(), mid=gen_bg.mid_layer(),
                near=gen_bg.near_layer(), fore=gen_bg.fore_layer())


def _lightfield(w, h, fire_r, lamp_x, lamp_y, lamp_r):
    """光源位置图：1 = 被照亮，0 = 纯暗处。用来决定哪里偏冷。"""
    yy, xx = np.mgrid[0:h, 0:w]
    df = np.hypot(xx + 0.5 - FIRE_X, yy + 0.5 - (GROUND_Y - 40)) / max(fire_r, 1)
    dl = np.hypot(xx + 0.5 - lamp_x, yy + 0.5 - lamp_y) / max(lamp_r, 1)
    L = np.clip(1.0 - df, 0, 1) ** 2 + 0.80 * np.clip(1.0 - dl, 0, 1) ** 2
    return np.clip(L, 0, 1).astype(np.float32)


def compose_scene(zone: int = 1, frame: int = 0, layers=None,
                  fire_level: int = 3, w: int = 640, h: int = 360) -> Canvas:
    """距离只改色温，不改亮度 —— 亮度恒定，画面始终可读。"""
    z = ZONES[zone]
    L = layers or scene_layers()
    c = Canvas(w, h)

    light_r = z["radius"] * 14           # 篝火光晕半径（格 → px）
    lamp_x, lamp_y = 330 + 20, GROUND_Y - 34
    lamp_r = 5 * 14                      # 角色提灯半径固定 5 格

    # 1) 背景
    c.blit(L["far"], 0, 0)
    c.blit(L["mid"], 0, 0)
    c.blit(L["near"], 0, 0)

    # 2) 火光打亮环境
    c.glow(FIRE_X, GROUND_Y - 40, light_r, C["gold"], 0.20)
    c.glow(FIRE_X, GROUND_Y - 4, light_r * 0.60, C["ember"], 0.16)
    c.glow(lamp_x, lamp_y, lamp_r, C["gold"], 0.17)
    c.glow(lamp_x, GROUND_Y - 6, lamp_r * 0.8, C["ember"], 0.12)

    # 3) 角色
    char_layer = Canvas(w, h)
    xs = [286, 330, 374, 418]
    for cls, x in zip(("guard", "lantern", "blade", "spark"), xs):
        char_layer.blit(gen_char.character(cls, "idle", frame), x + CHAR_DX, CHAR_LAYER_Y)
    char_layer.glow_opaque(FIRE_X, GROUND_Y - 34, light_r * 1.4, C["ember"], 0.22)
    char_layer.glow_opaque(lamp_x, lamp_y, lamp_r * 1.1, C["gold"], 0.09)
    c.blit(char_layer, 0, 0)

    # 4) 前景
    c.blit(L["fore"], 0, 0)

    # 5) 色温分级：远离光源处偏冷，光源内保持原色；亮度不变
    coldness = {1: 0.14, 2: 0.42, 3: 0.62, 4: 0.80, 5: 0.94}[zone]
    field = _lightfield(w, h, light_r, lamp_x, lamp_y, lamp_r)
    c.grade_temp(hx(z["tint"]), coldness, light=field)

    # 只压暗「无光区域」：有光处一点不动，所以画面始终可读，同时保住深层的压迫感
    shadow_dark = {1: 0.00, 2: 0.08, 3: 0.16, 4: 0.24, 5: 0.32}[zone]
    if shadow_dark > 0:
        blk = c.a.astype(np.float32)
        factor = 1.0 - shadow_dark * (1.0 - np.clip(field * 1.15, 0, 1))
        blk[..., :3] *= factor[..., None]
        c.a = np.clip(blk, 0, 255).astype(np.uint8)

    # 6) 极轻的暗角，只做构图收边
    c.darken_edges(strength=0.22, power=2.0)

    # 7) 篝火与提灯本体不受分级影响，最后叠加
    fire = gen_flame.fire_sequence(fire_level)[frame]
    c.blit(fire, FIRE_X, GROUND_Y - 62)
    c.glow(FIRE_X + 24, GROUND_Y - 46, light_r * 0.55, C["gold"], 0.26)
    c.glow(FIRE_X + 24, GROUND_Y - 34, light_r * 0.30, hx("#FFF0C4"), 0.18)
    # 灯笼本体：小范围、低强度，否则会把提灯者本人洗白
    c.glow(lamp_x, lamp_y, 9, C["gold"], 0.16)
    c.glow(lamp_x, lamp_y, 3, hx("#FFF6D8"), 0.30)
    return c


# ------------------------------------------------------------------ 评审图

def _label(img: Image.Image, xy, text, size=18, fill="#FFCD75"):
    d = ImageDraw.Draw(img)
    d.text(xy, text, font=_font(size), fill=fill)
    return img


def hero(path: str, scale: int = 2):
    layers = scene_layers()
    c = compose_scene(1, frame=3, layers=layers)
    img = c.to_image(scale).convert("RGB")
    # 标题
    d = ImageDraw.Draw(img)
    f_big = _font(34 * scale // 2)
    f_sm = _font(15 * scale // 2)
    d.text((22, 18), "长 夜  Long Night", font=f_big, fill=hx("#FFCD75"))
    d.text((22, 62), "环带一 · 林缘　|　look-dev 视觉样张", font=f_sm, fill=hx("#94B0C2"))
    img.save(path)
    return path


def lighting_strip(path: str, cell=(384, 216), cols=2):
    layers = scene_layers()
    rows = math.ceil(5 / cols)
    pad, bar = 10, 26
    W = cols * (cell[0] + pad) + pad
    H = rows * (cell[1] + bar + pad) + pad + 64
    sheet = Image.new("RGB", (W, H), hx("#0B0D14"))
    d = ImageDraw.Draw(sheet)
    d.text((pad, 12), "距离 → 色温：亮度不变，只有光色变冷", font=_font(20), fill=hx("#FFCD75"))

    for zone in range(1, 6):
        sc = compose_scene(zone, frame=3, layers=layers)      # 固定 640×360
        img = sc.to_image(1).resize((cell[0], cell[1]), Image.LANCZOS)
        col = (zone - 1) % cols
        row = (zone - 1) // cols
        x = pad + col * (cell[0] + pad)
        y = 58 + row * (cell[1] + bar + pad)
        sheet.paste(img, (x, y))
        z = ZONES[zone]
        d.text((x + 4, y + cell[1] + 5),
               f"环带{['一','二','三','四','五'][zone-1]} · {z['name']}"
               f"　环境色 {z['tint']}　光晕 {z['radius']} 格",
               font=_font(13), fill=hx("#94B0C2"))
        # 色温小方块
        d.rectangle([x + cell[0] - 26, y + cell[1] + 4, x + cell[0] - 12, y + cell[1] + 18],
                    fill=hx(z["light"]), outline=hx("#1A1C2C"))
    sheet.save(path)
    return path


def kit_sheet(path: str):
    """素材总览：色板 + 火焰四档 + 四个角色 + UI + 两条条"""
    scale = 3
    W, H = 1200, 810
    img = Image.new("RGB", (W, H), hx("#0B0D14"))
    d = ImageDraw.Draw(img)
    d.text((24, 16), "长夜 · 素材总览（look-dev）", font=_font(26), fill=hx("#FFCD75"))
    d.text((24, 52), "色板 16 色硬限制 · 火焰 4 档 × 12 帧 · 四职业待机 · 像素 UI",
           font=_font(14), fill=hx("#94B0C2"))

    # 色板
    y0 = 96
    d.text((24, y0 - 20), "色板 Sweetie16", font=_font(15), fill=hx("#FFCD75"))
    names = list(C.items())
    for i, (nm, col) in enumerate(names):
        if nm == "none":
            continue
        x = 24 + i * 72
        d.rectangle([x, y0, x + 64, y0 + 40], fill=col)
        d.text((x + 2, y0 + 44), nm, font=_font(11), fill=hx("#94B0C2"))

    # 火焰四档
    y1 = 196
    d.text((24, y1 - 20), "篝火 4 档（Lv1 / Lv4 / Lv6 / Lv9）", font=_font(15), fill=hx("#FFCD75"))
    for i, lv in enumerate((1, 2, 3, 4)):
        seq = gen_flame.fire_sequence(lv)
        tile = seq[3].to_image(scale)
        img.paste(tile.convert("RGB"), (24 + i * 170, y1), tile)
        d.text((24 + i * 170, y1 + 196), f"Lv{lv}  {gen_flame.LEVELS[lv]['h']}px 高",
               font=_font(12), fill=hx("#94B0C2"))

    # 角色
    y2 = 452
    d.text((24, y2 - 22), "四职业待机（32×48，朝右）", font=_font(15), fill=hx("#FFCD75"))
    for i, cls in enumerate(("guard", "lantern", "blade", "spark")):
        tile = gen_char.character(cls, "idle", 0).to_image(4)
        img.paste(tile.convert("RGB"), (24 + i * 140, y2), tile)
        d.text((26 + i * 140, y2 + 196), ["守火者", "提灯者", "燃刃", "流萤"][i],
               font=_font(13), fill=hx("#94B0C2"))

    # UI
    y3 = 726
    d.text((24, y3 - 24), "UI", font=_font(15), fill=hx("#FFCD75"))
    import gen_ui
    x = 24
    for st in ("normal", "hover", "pressed"):
        tile = gen_ui.button(st).to_image(1)
        img.paste(tile, (x, y3), tile)
        x += 96
    for k in ("wood", "wall", "beacon", "store", "ember"):
        tile = gen_ui.icon(k).to_image(2)
        img.paste(tile, (x + 8, y3), tile)
        x += 40
    img.save(path)
    return path


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "assets/lookdev"
    os.makedirs(out, exist_ok=True)
    print(hero(os.path.join(out, "look_scene_zone1.png")))
    print(lighting_strip(os.path.join(out, "look_lighting_strip.png")))
    print(kit_sheet(os.path.join(out, "look_kit.png")))