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
    """state: 0 完好 / 1 轻损 / 2 重损 / 3 濒塌"""
    big = Canvas(W * SS, H * SS)
    rng = np.random.default_rng(seed)

    # ---- 墙体：逐层砖块（画在 2× 画布上）
    brick_h = 8 * SS
    brick_w = 16 * SS
    top_y = 10 * SS if crenel else 2 * SS
    for row in range(int((H * SS - top_y) / brick_h) + 1):
        y = top_y + row * brick_h
        off = _brick_offsets(row) * SS
        for bx in range(-1, 4):
            x = int(bx * brick_w + off)
            # 砖块底色带轻微随机
            base = mix(STONE, STONE_L, 0.05 + rng.random() * 0.12)
            big.rect(x + SS, y + SS, brick_w - SS, brick_h - SS, base)
            # 上缘受光
            big.rect(x + SS, y + SS, brick_w - SS, SS, STONE_L)
            # 下缘压暗
            big.rect(x + SS, y + brick_h - SS, brick_w - SS, SS, STONE_D)
            # 灰缝
            big.rect(x, y, brick_w, SS, MORTAR)

    # ---- 垛口
    if crenel:
        big.rect(0, 0, W * SS, 10 * SS, MORTAR)
        for i in range(3):
            mx = int(i * (W * SS / 3) + 1 * SS)
            mw = int(W * SS / 3) - 2 * SS
            big.rect(mx, 1 * SS, mw, 9 * SS, STONE)
            big.rect(mx, 1 * SS, mw, SS, STONE_HI)
            big.rect(mx, 8 * SS, mw, SS, STONE_D)

    # ---- 破损：裂缝是**连通的折线**，不是随机点
    if state >= 1:
        n_crack = {1: 2, 2: 4, 3: 5}[state]
        for k in range(n_crack):
            x = int(rng.integers(3 * SS, (W - 6) * SS))
            y = int(rng.integers(4 * SS, 16 * SS))
            ln = int(rng.integers(8, 20) * SS)
            for i in range(ln):
                # 每 4 步横向折一次，形成锯齿裂缝
                if i % (3 * SS) == 0:
                    x += int(rng.choice([-1, 1]) * rng.integers(1, 2) * SS)
                yy = y + i
                if 0 <= x < W * SS and 0 <= yy < H * SS:
                    big.rect(x, yy, SS, SS, CRACK)

    # ---- 顶部塌陷：用「锯齿状顶边高度曲线」，不是随机挖洞
    if state >= 2:
        keep_ratio = 0.86 if state == 2 else 0.50
        remove_base = int(H * SS * (1.0 - keep_ratio))
        heights = []
        hh = remove_base
        for xx in range(W * SS):
            if xx % (4 * SS) == 0:
                hh = remove_base + int(rng.integers(-5, 5) * SS)
            heights.append(max(SS, min(H * SS - 2 * SS, hh)))
        # 平滑一下
        sm = []
        for i in range(len(heights)):
            a = heights[max(0, i - 2):min(len(heights), i + 3)]
            sm.append(sum(a) // len(a))
        for xx in range(W * SS):
            for yy in range(0, sm[xx]):
                big.a[yy, xx, 3] = 0
            # 断口描一圈深色
            if 0 < sm[xx] < H * SS:
                big.rect(xx, sm[xx], SS, SS, CRACK)

    if state >= 3:
        # 残基上散落碎石
        for _ in range(10):
            x = int(rng.integers(0, W * SS))
            y = int(rng.integers(int(H * SS * 0.55), H * SS))
            r = int(rng.integers(1, 3) * SS)
            big.ellipse(x, y, r, int(r * 0.7) + 1, mix(STONE, INK, 0.15))
            big.put(int(x), int(y - r), STONE_L)

    # ---- 苔藓与污渍（老墙感）
    for _ in range(int(rng.integers(6, 14))):
        x = int(rng.integers(0, W * SS))
        y = int(rng.integers(0, H * SS))
        if big.a[y, x, 3] > 0:
            big.ellipse(x, y, rng.integers(1, 3) * SS // 2 + 1,
                        rng.integers(1, 2) * SS // 2 + 1,
                        MOSS if rng.random() > 0.4 else MOSS_HI)

    # ---- 外轮廓（和夜色分开）
    big.outline(INK)

    # ---- 缩小回 1×
    from PIL import Image
    img = big.to_image(1).resize((W, H), Image.NEAREST)
    out = Canvas(W, H)
    out.a = np.array(img.convert("RGBA"))
    return out


# 状态 → 文件名
STATES = {0: "wall_full", 1: "wall_crack1", 2: "wall_crack2", 3: "wall_rubble"}

TW, TH = 48, 176


def draw_tower(seed: int = 41) -> Canvas:
    """角楼：比墙更高更宽，带射击孔和顶檐，放在城墙一端做「要塞感」。"""
    big = Canvas(TW * SS, TH * SS)
    rng = np.random.default_rng(seed)
    brick_h = 8 * SS
    brick_w = 16 * SS

    for row in range(int(TH * SS / brick_h) + 1):
        y = row * brick_h
        off = (row % 2) * 8 * SS
        for bx in range(-1, 4):
            x = int(bx * brick_w + off)
            base = mix(STONE, STONE_L, 0.05 + rng.random() * 0.12)
            big.rect(x + SS, y + SS, brick_w - SS, brick_h - SS, base)
            big.rect(x + SS, y + SS, brick_w - SS, SS, STONE_L)
            big.rect(x + SS, y + brick_h - SS, brick_w - SS, SS, STONE_D)
            big.rect(x, y, brick_w, SS, MORTAR)

    # 顶檐：外扩一圈
    big.rect(0, 0, TW * SS, 14 * SS, MORTAR)
    big.rect(2 * SS, 2 * SS, (TW - 4) * SS, 11 * SS, STONE)
    big.rect(2 * SS, 2 * SS, (TW - 4) * SS, SS, STONE_HI)
    # 垛口
    for i in range(4):
        mx = int(i * (TW * SS / 4) + 2 * SS)
        mw = int(TW * SS / 4) - 3 * SS
        big.rect(mx, SS, mw, 7 * SS, STONE)
        big.rect(mx, SS, mw, SS, STONE_HI)
    # 射击孔
    for i in range(3):
        yy = int((34 + i * 34) * SS)
        big.rect(20 * SS, yy, 8 * SS, 16 * SS, MORTAR)
        big.rect(21 * SS, yy + SS, 6 * SS, 14 * SS, CRACK)
        big.rect(21 * SS, yy + SS, 6 * SS, SS, mix(CRACK, STONE, 0.3))
    # 苔藓
    for _ in range(10):
        x = int(rng.integers(0, TW * SS))
        y = int(rng.integers(0, TH * SS))
        if big.a[y, x, 3] > 0:
            big.ellipse(x, y, 2, 1, MOSS if rng.random() > 0.4 else MOSS_HI)

    big.outline(INK)
    from PIL import Image
    img = big.to_image(1).resize((TW, TH), Image.NEAREST)
    out = Canvas(TW, TH)
    out.a = np.array(img.convert("RGBA"))
    return out


def build(outdir: str):
    import os
    os.makedirs(outdir, exist_ok=True)
    meta = {"segmentWidth": W, "segmentHeight": H, "states": {}}
    for st, name in STATES.items():
        c = draw_wall(st, crenel=False, seed=11 + st)
        fn = f"{name}.png"
        c.save(os.path.join(outdir, fn), 1)
        meta["states"][st] = {"file": fn, "size": [W, H]}
    # 垛口段（完好）
    cr = draw_wall(0, crenel=True, seed=31)
    cr.save(os.path.join(outdir, "wall_crenel.png"), 1)
    tw = draw_tower()
    tw.save(os.path.join(outdir, "wall_tower.png"), 1)
    meta["crenel"] = {"file": "wall_crenel.png", "size": [W, H]}
    meta["tower"] = {"file": "wall_tower.png", "size": [TW, TH]}
    with open(os.path.join(outdir, "wall.json"), "w", encoding="utf-8") as fp:
        json.dump(meta, fp, ensure_ascii=False, indent=2)
    return meta


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "assets/lookdev"
    if "--test" in sys.argv:
        sheet = Canvas(W * 4 + TW + 40, TH + 20, hx("#101320"))
        for st in range(4):
            sheet.blit(draw_wall(st, crenel=(st == 0), seed=11 + st),
                       6 + st * (W + 6), TH - H + 10)
        sheet.blit(draw_tower(), 6 + 4 * (W + 6), 10)
        sheet.save("/tmp/wall_test.png", 6)
        print("test -> /tmp/wall_test.png")
    else:
        m = build(out)
        print("built wall:", list(m["states"].keys()))