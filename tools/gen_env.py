# -*- coding: utf-8 -*-
"""
gen_env.py — 环境动画（GDD 11.9「环境动画 约 12 组」）

  lantern   悬挂提灯    16×24   8 帧  轻微摇摆 + 灯火呼吸
  torch     壁挂火把    16×28   8 帧  火焰跳动
  firefly   萤火虫      8×8     8 帧  明灭漂移
  embers    地面余烬    24×10   8 帧  明灭闪烁

全部透明底，引擎侧加色混合。
"""
from __future__ import annotations

import json
import math
import sys

import numpy as np

sys.path.insert(0, "/".join(__file__.split("/")[:-1]))
from pixel_core import C, Canvas, hx, mix, pack_sheet

INK = hx("#05060A")
WOOD_D = hx("#2E2419")
WOOD = hx("#4A3A26")
WOOD_L = hx("#6B5638")
IRON = hx("#333C57")
IRON_L = hx("#566C86")
GLASS = hx("#7A5E3E")


def env_lantern(f, n=8):
    """悬挂提灯：绳索 + 灯笼外壳 + 里面跳动的火。"""
    c = Canvas(16, 24)
    sway = math.sin(f / n * 2 * math.pi) * 1.6
    cx = 8 + sway

    # 吊绳
    c.line((8, 0), (cx, 4), IRON_L)
    # 顶部挂钩
    c.rect(int(cx) - 2, 3, 5, 2, IRON)
    # 灯笼外壳
    c.rect(int(cx) - 4, 6, 9, 2, IRON)
    c.rect(int(cx) - 4, 8, 9, 9, GLASS)
    c.rect(int(cx) - 4, 8, 1, 9, IRON)
    c.rect(int(cx) + 4, 8, 1, 9, IRON)
    # 灯芯火焰（呼吸）
    k = 0.55 + 0.45 * math.sin(f / n * 2 * math.pi * 2)
    if k > 0.7:
        c.rect(int(cx) - 1, 9, 3, 6, C["gold"])
        c.rect(int(cx), 10, 1, 4, hx("#FFF6D8"))
    elif k > 0.4:
        c.rect(int(cx) - 1, 10, 3, 5, C["ember"])
        c.rect(int(cx), 11, 1, 3, C["gold"])
    else:
        c.rect(int(cx) - 1, 11, 3, 4, hx("#8A3520"))
        c.rect(int(cx), 12, 1, 2, C["ember"])
    # 底部
    c.rect(int(cx) - 4, 17, 9, 2, IRON)
    c.rect(int(cx) - 2, 19, 5, 1, WOOD)
    c.outline(INK)
    return c


def env_torch(f, n=8):
    """壁挂火把：斜插的木柄 + 顶部火焰。"""
    c = Canvas(16, 28)
    # 柄
    c.capsule((8, 27), (8, 14), 1.6, WOOD)
    c.capsule((8, 27), (8, 14), 0.6, WOOD_L)
    # 缠布
    c.rect(6, 12, 5, 3, hx("#3A2A1A"))
    c.rect(6, 12, 5, 1, WOOD_L)
    # 火焰：多帧跳动
    ph = f / n * 2 * math.pi
    h = 7 + math.sin(ph) * 1.8
    for i in range(int(h)):
        t = i / max(1, h)
        w = (1 - t) * 3.2 + 0.8
        jitter = math.sin(ph * 2 + i * 0.9) * 1.2
        y = 11 - i
        col = C["white"] if t < 0.15 else (C["gold"] if t < 0.45 else
                                           (C["ember"] if t < 0.75 else C["crimson"]))
        c.hspan(y, int(8 - w / 2 + jitter), int(8 + w / 2 + jitter) + 1, col)
    c.outline(INK)
    return c


def env_firefly(f, n=8):
    """萤火虫：小小的光点，明灭 + 轻微漂移。"""
    c = Canvas(8, 8)
    ph = f / n * 2 * math.pi
    k = 0.5 + 0.5 * math.sin(ph)
    x = 4 + math.cos(ph * 0.7) * 1.4
    y = 4 + math.sin(ph * 1.1) * 1.4
    if k > 0.75:
        c.put(int(x), int(y), hx("#F2FFC0"))
        c.put(int(x) + 1, int(y), C["lime"])
        c.put(int(x), int(y) + 1, C["lime"])
    elif k > 0.4:
        c.put(int(x), int(y), C["lime"])
        c.put(int(x), int(y) + 1, hx("#3A5530"))
    elif k > 0.15:
        c.put(int(x), int(y), hx("#24301E"))
    return c


def env_embers(f, n=8):
    """地面余烬：几处明灭的炭火。"""
    c = Canvas(24, 10)
    c.ellipse(12, 8, 11, 2.4, hx("#2A2418"))
    c.ellipse(12, 8, 8, 1.6, hx("#3A322C"))
    spots = [(5, 7), (11, 8), (17, 7), (8, 8), (15, 8)]
    rng = np.random.default_rng(13)
    base = rng.random(len(spots))
    for i, (x, y) in enumerate(spots):
        ph = (f / n + base[i]) % 1.0
        k = math.sin(ph * math.pi) ** 2
        if k > 0.75:
            c.put(x, y - 1, C["gold"])
            c.put(x, y, C["ember"])
        elif k > 0.35:
            c.put(x, y, C["ember"] if i % 2 else C["crimson"])
        else:
            c.put(x, y, hx("#5D1C12"))
    return c


SETS = {
    "lantern": dict(fn=env_lantern, n=8, size=(16, 24)),
    "torch": dict(fn=env_torch, n=8, size=(16, 28)),
    "firefly": dict(fn=env_firefly, n=8, size=(8, 8)),
    "embers": dict(fn=env_embers, n=8, size=(24, 10)),
}


def frame(name, i):
    spec = SETS[name]
    return spec["fn"](i, spec["n"])


def build(outdir):
    import os
    os.makedirs(outdir, exist_ok=True)
    meta = {"sets": {}, "totalFrames": 0, "blend": "additive"}
    total = 0
    for name, spec in SETS.items():
        frames = [frame(name, i) for i in range(spec["n"])]
        w, h = spec["size"]
        sheet, _ = pack_sheet(frames, spec["n"], w, h)
        fn = f"env_{name}.png"
        sheet.save(os.path.join(outdir, fn), 1)
        meta["sets"][name] = {"file": fn, "frames": spec["n"], "cell": [w, h],
                              "size": [sheet.w, sheet.h]}
        total += spec["n"]
    meta["totalFrames"] = total
    with open(os.path.join(outdir, "env.json"), "w", encoding="utf-8") as fp:
        json.dump(meta, fp, ensure_ascii=False, indent=2)
    return meta


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "assets/lookdev"
    if "--test" in sys.argv:
        sheet = Canvas(260, 60, hx("#101320"))
        x = 6
        for name, spec in SETS.items():
            w, h = spec["size"]
            sheet.blit(frame(name, 2), x, 10)
            x += w + 12
        sheet.save("/tmp/env_test.png", 6)
        print("test -> /tmp/env_test.png")
    else:
        m = build(out)
        print("built env:", m["totalFrames"], "frames")