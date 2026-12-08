# -*- coding: utf-8 -*-
"""
gen_ui.py — 像素 UI 组件

GDD 12.3：按钮三态、九宫格面板、木材条、灯火条、五项升级图标、货币图标。
全部按 9-slice 设计，缩放时只拉伸中段，边角不变形。
"""
from __future__ import annotations

import json
import math
import sys

import numpy as np

sys.path.insert(0, "/".join(__file__.split("/")[:-1]))
from pixel_core import C, E, Canvas, hx, mix

# 按钮
BTN_W, BTN_H, BTN_CORNER = 88, 28, 4
# 面板
PNL_W, PNL_H, PNL_CORNER = 64, 64, 8


# ------------------------------------------------------------------ 按钮

def button(state: str = "normal") -> Canvas:
    c = Canvas(BTN_W, BTN_H)
    if state == "normal":
        edge = hx("#0A0C13")
        border = C["navy"]
        top = hx("#46587F")
        bot = hx("#28304A")
        hi = C["steel"]
        lo = hx("#151824")
    elif state == "hover":
        edge = hx("#3A2A10")
        border = C["gold"]
        top = hx("#5A6E9C")
        bot = hx("#33405F")
        hi = hx("#93A9D4")
        lo = hx("#1B2134")
    else:  # pressed
        edge = hx("#08090F")
        border = hx("#1A1F2E")
        top = hx("#232B40")
        bot = hx("#1B2233")
        hi = hx("#2E3850")
        lo = hx("#12161F")

    dy = 1 if state == "pressed" else 0

    # 主体
    c.roundrect(1, 1 + dy, BTN_W - 2, BTN_H - 2 - dy, BTN_CORNER, edge)
    c.roundrect(1, 1 + dy, BTN_W - 2, BTN_H - 3 - dy, BTN_CORNER, border)
    c.roundrect(2, 2 + dy, BTN_W - 4, BTN_H - 5 - dy, BTN_CORNER - 1, bot)

    # 上半部亮面
    if state != "pressed":
        c.roundrect(2, 2 + dy, BTN_W - 4, (BTN_H - 6) // 2, BTN_CORNER - 1, top)
        # 顶部高光
        c.roundrect(4, 3 + dy, BTN_W - 8, 2, 1, hi)
    # 底部压暗
    c.roundrect(3, BTN_H - 6, BTN_W - 6, 3, 1, lo)

    # 悬停时外圈暖光
    if state == "hover":
        c.glow(BTN_W / 2, BTN_H / 2, BTN_W * 0.62, C["gold"], 0.16)
        c.outline(hx("#FFCD75"))
    elif state == "pressed":
        # 内阴影：按下时上缘压暗
        for x in range(BTN_CORNER + 1, BTN_W - BTN_CORNER - 1):
            c.put(x, 2, hx("#10141E"))
            c.put(x, 3, hx("#161B27"))
        c.outline(edge)
    else:
        c.outline(edge)

    # 左右两端的小铆钉，像素 UI 的常见细节
    for x in (5, BTN_W - 7):
        c.put(x, BTN_H // 2 - 1 + dy, hi if state != "pressed" else lo)
    return c


# ------------------------------------------------------------------ 面板

def panel(fill="#1A1C2C", border="#29366F", accent=False) -> Canvas:
    c = Canvas(PNL_W, PNL_H)
    bd = hx(border)
    fl = hx(fill)
    c.roundrect(1, 1, PNL_W - 2, PNL_H - 2, PNL_CORNER, hx("#08090F"))
    c.roundrect(1, 1, PNL_W - 2, PNL_H - 2, PNL_CORNER, bd)
    c.roundrect(2, 2, PNL_W - 4, PNL_H - 4, PNL_CORNER - 1, fl)
    # 内侧上缘高光
    for x in range(PNL_CORNER, PNL_W - PNL_CORNER):
        c.put(x, 2, hx("#2E3852"))
    # 内侧下缘阴影
    for x in range(PNL_CORNER, PNL_W - PNL_CORNER):
        c.put(x, PNL_H - 3, hx("#0E1018"))
    if accent:
        for x in range(PNL_CORNER, PNL_W - PNL_CORNER):
            c.put(x, 1, C["ember"])
    return c


# ------------------------------------------------------------------ 条

def bar_frame(w=120, h=12, kind="wood") -> Canvas:
    c = Canvas(w, h)
    c.roundrect(0, 0, w, h, 3, hx("#08090F"))
    c.roundrect(1, 1, w - 2, h - 2, 2, C["slate"])
    c.roundrect(2, 2, w - 4, h - 4, 1, hx("#12141C"))
    # 内阴影：上缘更暗
    for x in range(3, w - 3):
        c.put(x, 2, hx("#08090F"))
    # 内侧高光：下缘
    for x in range(3, w - 3):
        c.put(x, h - 3, hx("#3E4A63"))
    return c


def bar_fill(w=116, h=8, kind="wood") -> Canvas:
    """填充条，单独一张，游戏里按百分比裁切。"""
    c = Canvas(w, h)
    if kind == "wood":
        cols = [hx("#5A4530"), hx("#7A5E3E"), hx("#9A7A50")]
    elif kind == "warmth":
        cols = [hx("#B13E53"), hx("#EF7D57"), hx("#FFCD75")]
    else:  # lamp 灯火
        cols = [hx("#29366F"), hx("#41A6F6"), hx("#73EFF7")]
    c.gradient_v(0, h, [(0.0, cols[2]), (0.42, cols[1]), (1.0, cols[0])], dither=False)
    # 顶部高光
    for x in range(w):
        c.put(x, 0, mix(cols[2], (255, 255, 255, 255), 0.35))
    # 右端圆角
    for y in range(h):
        if y in (0, h - 1):
            c.put(w - 1, y, (0, 0, 0, 0))
    return c


# ------------------------------------------------------------------ 图标 16×16

def icon(kind: str) -> Canvas:
    c = Canvas(16, 16)
    if kind == "wood":                      # 柴：一截带年轮的木头
        c.roundrect(3, 5, 11, 7, 2, hx("#2E2419"))
        c.capsule((4, 8), (12, 8), 3.0, hx("#3E3222"))
        c.ellipse(4.5, 8.5, 2.4, 2.4, hx("#6B5638"))
        c.ellipse(4.5, 8.5, 1.3, 1.3, hx("#4A3A26"))
        for y in range(5, 12):
            c.put(13, y, hx("#241C12"))
        c.outline(hx("#0A0806"))
    elif kind == "wall":                    # 石墙：砖块
        for row, yy in enumerate((4, 8, 12)):
            off = 0 if row % 2 == 0 else 4
            for bx in range(-off, 15, 8):
                c.rect(bx + 1, yy, 6, 3, hx("#566C86"))
                c.rect(bx + 1, yy, 6, 1, hx("#94B0C2"))
        c.outline(hx("#0A0C13"))
    elif kind == "beacon":                  # 灯柱
        c.rect(7, 8, 2, 7, hx("#3E3222"))
        c.rect(5, 14, 6, 1, hx("#2E2419"))
        c.roundrect(5, 2, 6, 6, 1, hx("#FFCD75"))
        c.rect(6, 3, 4, 4, hx("#FFF0C4"))
        c.glow(8, 5, 6, C["gold"], 0.55)
        c.outline(hx("#0A0806"))
    elif kind == "store":                   # 柴仓：木箱
        c.rect(2, 5, 12, 9, hx("#3E3222"))
        c.rect(2, 5, 12, 2, hx("#5A4530"))
        c.rect(7, 5, 2, 9, hx("#5A4530"))
        c.rect(3, 7, 4, 2, hx("#2E2419"))
        c.rect(9, 7, 4, 2, hx("#2E2419"))
        for x in range(2, 14, 3):
            c.put(x, 6, hx("#8A6E45"))
        c.outline(hx("#0A0806"))
    elif kind == "ember":                   # 火种：小火苗
        c.poly([(8, 2), (11, 8), (10, 13), (6, 13), (5, 8)], C["ember"])
        c.poly([(8, 5), (10, 9), (9, 12), (7, 12), (6, 9)], C["gold"])
        c.rect(7, 10, 2, 2, hx("#FFF0C4"))
        c.glow(8, 9, 7, C["gold"], 0.35)
        c.outline(hx("#0A0806"))
    return c


def currency_icon(kind: str) -> Canvas:
    c = Canvas(12, 12)
    if kind == "warmth":                    # 暖意：一小簇火
        c.poly([(6, 1), (9, 6), (8, 10), (4, 10), (3, 6)], C["ember"])
        c.poly([(6, 4), (8, 7), (7, 9), (5, 9), (4, 7)], C["gold"])
        c.outline(hx("#0A0806"))
    elif kind == "wood":
        c.capsule((2, 7), (9, 5), 2.2, hx("#3E3222"))
        c.ellipse(3, 6.5, 2.0, 2.0, hx("#6B5638"))
        c.outline(hx("#0A0806"))
    elif kind == "gold":                    # 金币
        c.disc(6, 6, 4.4, C["gold"])
        c.disc(6, 6, 2.8, hx("#D9A02B"))
        c.disc(5, 5, 1.1, hx("#FFF0C4"))
        c.outline(hx("#0A0806"))
    return c


# ------------------------------------------------------------------ 构建

def build(outdir: str):
    import os
    os.makedirs(outdir, exist_ok=True)

    meta = {"nineSlice": {}, "states": {}}

    for st in ("normal", "hover", "pressed"):
        b = button(st)
        b.save(os.path.join(outdir, f"btn_{st}.png"), 1)
        meta["states"][st] = f"btn_{st}.png"
    meta["nineSlice"]["button"] = {
        "file": "btn_normal.png", "size": [BTN_W, BTN_H],
        "corner": [BTN_CORNER, BTN_CORNER, BTN_CORNER, BTN_CORNER],
    }

    panel().save(os.path.join(outdir, "panel.png"), 1)
    panel(accent=True).save(os.path.join(outdir, "panel_accent.png"), 1)
    meta["nineSlice"]["panel"] = {
        "file": "panel.png", "size": [PNL_W, PNL_H],
        "corner": [PNL_CORNER, PNL_CORNER, PNL_CORNER, PNL_CORNER],
    }

    for kind in ("wood", "warmth", "lamp"):
        bar_frame(120, 12, kind).save(os.path.join(outdir, f"bar_frame_{kind}.png"), 1)
        bar_fill(116, 8, kind).save(os.path.join(outdir, f"bar_fill_{kind}.png"), 1)
    meta["bars"] = {k: [120, 12] for k in ("wood", "warmth", "lamp")}

    for k in ("wood", "wall", "beacon", "store", "ember"):
        icon(k).save(os.path.join(outdir, f"icon_up_{k}.png"), 1)
    meta["upgradeIcons"] = [f"icon_up_{k}.png" for k in ("wood", "wall", "beacon", "store", "ember")]

    for k in ("warmth", "wood", "gold"):
        currency_icon(k).save(os.path.join(outdir, f"icon_{k}.png"), 1)
    meta["currencyIcons"] = [f"icon_{k}.png" for k in ("warmth", "wood", "gold")]

    with open(os.path.join(outdir, "ui.json"), "w", encoding="utf-8") as fp:
        json.dump(meta, fp, ensure_ascii=False, indent=2)
    return meta


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "assets/lookdev"
    if "--test" in sys.argv:
        sheet = Canvas(300, 130, hx("#0E1018"))
        sheet.blit(button("normal"), 6, 6)
        sheet.blit(button("hover"), 6, 40)
        sheet.blit(button("pressed"), 6, 74)
        sheet.blit(panel(), 104, 6)
        plate = panel(accent=True)
        sheet.blit(plate, 174, 6)
        for i, k in enumerate(("wood", "wall", "beacon", "store", "ember")):
            sheet.blit(icon(k), 104 + i * 18, 78)
        for i, k in enumerate(("warmth", "wood", "gold")):
            sheet.blit(currency_icon(k), 104 + i * 14, 100)
        sheet.blit(bar_frame(), 196, 80)
        sheet.blit(bar_fill(70, 8, "wood"), 198, 82)
        sheet.blit(bar_frame(), 196, 96)
        sheet.blit(bar_fill(46, 8, "warmth"), 198, 98)
        sheet.blit(bar_frame(), 196, 112)
        sheet.blit(bar_fill(96, 8, "lamp"), 198, 114)
        sheet.save("/tmp/ui_test.png", 4)
        print("test -> /tmp/ui_test.png")
    else:
        build(out)
        print("built ui")