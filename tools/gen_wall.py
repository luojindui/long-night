# -*- coding: utf-8 -*-
"""
gen_wall.py — 城墙素材（守城玩法核心）

一套城墙由「段」拼成，每段 32×64，横向可无缝拼接。
每段有 4 个破损状态：完好 / 轻损 / 重损 / 濒塌

  wall_full.png     完好 32×64
  wall_crack1.png   轻损（细裂缝、缺角）
  wall_crack2.png   重损（大缺口、砖块脱落）
  wall_rubble.png   濒塌（只剩残基）

另外提供
  wall_crenel.png   垛口段（顶部有齿，用于城墙最上层装饰）

所有段横向平铺时左右边缘必须对齐（砖缝周期 32 的整数分之一）。
"""
from __future__ import annotations

import json
import sys

import numpy as np

sys.path.insert(0, "/".join(__file__.split("/")[:-1]))
from pixel_core import Canvas, hx, mix

SS = 2                      # 超采样倍率：先画 2× 再缩小，得到像素级细节
W, H = 32, 128

STATES = {0: "wall_full", 1: "wall_crack1", 2: "wall_crack2", 3: "wall_rubble"}

# 材质
STONE_D = hx("#1E2730")
STONE = hx("#2F3B48")
STONE_L = hx("#3E4D5C")
STONE_HI = hx("#52657A")
MORTAR = hx("#161E26")
MOSS = hx("#24301E")
MOSS_HI = hx("#3A5530")
CRACK = hx("#151C24")
INK = hx("#0A0D12")


def _brick_offsets(row: int) -> int:
    """奇偶行错缝，保证横向平铺时接缝连续。"""
    return 0 if row % 2 == 0 else 8


def draw_wall(state: int = 0, crenel: bool = True, seed: int = 5) -> Canvas:
    """城墙段 32×128。

    造型要点：
      * 顶部垛口（merlon）占 16px，明显可辨 —— 这是「城墙」和「砖墙」的分界
      * 底部加厚（batter）：越靠下越宽 1~2px，有受力感
      * 石层错缝 + 每层明暗微差，避免死板
      * 墙根压暗 + 苔藓
    """
    big = Canvas(W * SS, H * SS)
    rng = np.random.default_rng(seed)

    MERLON_H = 16          # 垛口区高度（1x 像素）
    brick_h = 10
    brick_w = 16

    # ---------- 墙身（从垛口下沿到底）
    body_top = MERLON_H if crenel else 0
    rows = int((H - body_top) / brick_h) + 1
    for row in range(rows):
        y = (body_top + row * brick_h) * SS
        off = (row % 2) * (brick_w // 2) * SS
        for bx in range(-1, 4):
            x = int(bx * brick_w * SS + off)
            base = mix(STONE, STONE_L, 0.04 + rng.random() * 0.14)
            big.rect(x + SS, y + SS, brick_w * SS - SS, brick_h * SS - SS, base)
            big.rect(x + SS, y + SS, brick_w * SS - SS, SS, STONE_L)      # 上缘受光
            big.rect(x + SS, y + brick_h * SS - SS, brick_w * SS - SS, SS, STONE_D)  # 下缘阴影
            big.rect(x, y, brick_w * SS, SS, MORTAR)                      # 灰缝

    # ---------- 垛口区：垛与缺口交替，缺口必须**透明**（能看到天空）
    if crenel:
        # 先铺一道横向石带（垛口底座）
        base_h = 5
        for yy in range(MERLON_H - base_h, MERLON_H):
            big.rect(0, yy * SS, W * SS, SS, STONE if yy > MERLON_H - base_h + 1 else STONE_L)
        big.rect(0, (MERLON_H - base_h) * SS, W * SS, SS, STONE_HI)
        # 垛（merlon）：两座，中间与两侧留空
        merlons = [(0, 12), (19, 13)]      # 缺口更宽，垛更明显
        for mx, mw in merlons:
            x0, w0 = mx * SS, mw * SS
            top = (MERLON_H - base_h - 11) * SS   # 垛顶
            hgt = MERLON_H * SS - top
            big.rect(x0, top, w0, hgt, STONE)
            big.rect(x0, top, w0, SS, STONE_HI)            # 垛顶受光
            big.rect(x0, top, SS, hgt, STONE_L)            # 左缘受光
            big.rect(x0 + w0 - SS, top, SS, hgt, STONE_D)  # 右缘阴影
            # 垛顶撒一点苔
            if mx % 2 == 0:
                big.rect(x0 + 2 * SS, top, SS, SS, MOSS)

    # ---------- 底部加厚（batter）：把最底部几行整体外扩，形成梯形基座
    for k in range(7):
        y = (H - 1 - k) * SS
        extra = (7 - k) // 2 + 1          # 1..4 px
        for xx in range(0, extra * SS):
            big.rect(xx, y, SS, SS, STONE_D if xx < extra * SS - SS else STONE)
            big.rect(W * SS - SS - xx, y, SS, SS, STONE_D if xx < extra * SS - SS else STONE)

    # ---------- 墙根压暗
    for k in range(14):
        y = (H - 1 - k) * SS
        f = 0.45 * (1 - k / 14)
        row_px = big.a[y, :]
        mask = row_px[:, 3] > 0
        for i in range(3):
            row_px[mask, i] = (row_px[mask, i] * (1 - f)).astype(np.uint8)

    # ---------- 破损
    if state >= 1:
        n_crack = {1: 2, 2: 4, 3: 5}[state]
        for _ in range(n_crack):
            x = int(rng.integers(3 * SS, (W - 6) * SS))
            y = int(rng.integers(6 * SS, 20 * SS))
            ln = int(rng.integers(10, 22) * SS)
            for i in range(ln):
                if i % (3 * SS) == 0:
                    x += int(rng.choice([-1, 1]) * rng.integers(1, 2) * SS)
                yy = y + i
                if 0 <= x < W * SS and 0 <= yy < H * SS:
                    big.rect(x, yy, SS, SS, CRACK)

    if state >= 2:
        keep_ratio = 0.86 if state == 2 else 0.50
        remove_base = int(H * SS * (1.0 - keep_ratio))
        heights, hh = [], remove_base
        for xx in range(W * SS):
            if xx % (4 * SS) == 0:
                hh = remove_base + int(rng.integers(-4, 4) * SS)
            heights.append(max(SS, min(H * SS - 2 * SS, hh)))
        sm = [sum(heights[max(0, i - 2):min(len(heights), i + 3)]) // len(heights[max(0, i - 2):min(len(heights), i + 3)])
              for i in range(len(heights))]
        for xx in range(W * SS):
            for yy in range(sm[xx]):
                big.a[yy, xx, 3] = 0
            if 0 < sm[xx] < H * SS:
                big.rect(xx, sm[xx], SS, SS, CRACK)

    if state >= 3:
        for _ in range(8):
            x = int(rng.integers(0, W * SS))
            y = int(rng.integers(int(H * SS * 0.55), H * SS))
            r = int(rng.integers(1, 3) * SS)
            big.ellipse(x, y, r, int(r * 0.7) + 1, mix(STONE, INK, 0.15))

    # ---------- 苔藓
    for _ in range(int(rng.integers(5, 12))):
        x = int(rng.integers(0, W * SS))
        y = int(rng.integers(int(H * SS * 0.4), H * SS))
        if big.a[y, x, 3] > 0:
            big.ellipse(x, y, 2, 1, MOSS if rng.random() > 0.4 else MOSS_HI)

    big.outline(INK)

    from PIL import Image
    img = big.to_image(1).resize((W, H), Image.NEAREST)
    out = Canvas(W, H)
    out.a = np.array(img.convert("RGBA"))
    return out


def build(outdir: str):
    import os
    os.makedirs(outdir, exist_ok=True)
    meta = {"segmentWidth": W, "segmentHeight": H, "states": {}}
    for st, name in STATES.items():
        c = draw_wall(st, crenel=(st == 0), seed=11 + st)
        fn = f"{name}.png"
        c.save(os.path.join(outdir, fn), 1)
        meta["states"][st] = {"file": fn, "size": [W, H]}
    # 垛口段（完好）
    cr = draw_wall(0, crenel=True, seed=31)
    cr.save(os.path.join(outdir, "wall_crenel.png"), 1)
    meta["crenel"] = {"file": "wall_crenel.png", "size": [W, H]}
    with open(os.path.join(outdir, "wall.json"), "w", encoding="utf-8") as fp:
        json.dump(meta, fp, ensure_ascii=False, indent=2)
    return meta


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "assets/lookdev"
    if "--test" in sys.argv:
        sheet = Canvas(W * 4 + 30, H + 20, hx("#101320"))
        for st in range(4):
            sheet.blit(draw_wall(st, crenel=(st == 0), seed=11 + st),
                       6 + st * (W + 6), 10)
        sheet.save("/tmp/wall_test.png", 6)
        print("test -> /tmp/wall_test.png")
    else:
        m = build(out)
        print("built wall:", list(m["states"].keys()))