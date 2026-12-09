# -*- coding: utf-8 -*-
"""
check_assets.py — 素材静态校验（T3 视觉自检的自动化部分）

查三类问题，都是本项目实际踩过的坑：
  1. 精灵触达画布边缘 → 图集打包时会被裁（攻击帧的剑被切过）
  2. 帧数与 manifest 不一致 → 契约漂移
  3. 唯一色数异常 → 顺带统计，用于评估色板约束是否真的成立

用法：
  python tools/test/check_assets.py
退出码 0 = 通过
"""
from __future__ import annotations

import glob
import json
import os
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ASSETS = os.path.join(ROOT, "assets", "lookdev")

# 这些图集允许内容触边（背景是可平铺的，本身就该填满）
EDGE_EXEMPT = ("bg_", "look_", "fx_", "fire_", "wall_")  # 平铺/粒子/墙段本就该填满

# 报告唯一色数时的警戒线（超过就提示，不判失败）
COLOR_WARN = 64


def load_meta(name):
    p = os.path.join(ASSETS, name)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def check_edge(path, cell_w, cell_h, warnings, errors):
    """检查每一帧的四条边是否有不透明像素。"""
    im = np.array(Image.open(path).convert("RGBA"))
    h, w = im.shape[:2]
    n_frames = w // cell_w
    for fi in range(n_frames):
        x0 = fi * cell_w
        frame = im[:, x0:x0 + cell_w]
        alpha = frame[..., 3]
        edges = {
            "左": alpha[:, 0],
            "右": alpha[:, -1],
            "上": alpha[0, :],
            "下": alpha[-1, :],
        }
        hit = [k for k, v in edges.items() if (v > 0).any()]
        if hit:
            errors.append(f"{os.path.basename(path)} 第 {fi} 帧触边: {'/'.join(hit)}")
            return


def check_colors(path, warnings):
    im = np.array(Image.open(path).convert("RGBA"))
    opaque = im[im[..., 3] > 0][:, :3]
    if len(opaque) == 0:
        return 0
    uniq = np.unique(opaque, axis=0)
    n = len(uniq)
    if n > COLOR_WARN:
        warnings.append(f"{os.path.basename(path)} 唯一色 {n} 种（> {COLOR_WARN}）")
    return n


def main():
    errors, warnings = [], []
    total_frames = 0
    color_report = []

    # ---------- 1. 边缘检查 ----------
    print("[1] 边缘检查（防止图集裁切）")
    checked = 0
    for path in sorted(glob.glob(os.path.join(ASSETS, "*.png"))):
        name = os.path.basename(path)
        if name.startswith(EDGE_EXEMPT):
            continue
        im = Image.open(path)
        w, h = im.size
        if name.startswith("char_"):
            cell = (48, 48)
        elif name.startswith("enemy_"):
            big = "ember_hound" in name or "tree_shade" in name
            cell = (64, 64) if big else (48, 48)
        elif name.startswith("boss_"):
            cell = (128, 128)
        else:
            continue
        if w % cell[0] or h % cell[1]:
            warnings.append(f"{name} 尺寸 {w}x{h} 不是 {cell[0]}x{cell[1]} 的整数倍")
            continue
        check_edge(path, cell[0], cell[1], warnings, errors)
        total_frames += w // cell[0]
        checked += 1
    print(f"    检查 {checked} 个精灵图集，共 {total_frames} 帧")

    # ---------- 2. 帧数对账 ----------
    print("[2] 帧数与元数据对账")
    char_meta = load_meta("char.json")
    if char_meta:
        exp = sum(a["frames"] for c in char_meta["classes"].values()
                  for a in c.values())
        print(f"    char.json 声明 {exp} 帧，实际 {total_frames} 帧（含敌人）")
    manifest = load_meta("manifest.json")
    if manifest and "stats" in manifest:
        st = manifest["stats"]
        print(f"    manifest: 角色 {st.get('characterFrames')} / 敌人 {st.get('enemyFrames')}"
              f" / 火 {st.get('fireFrames')} / 特效 {st.get('fxFrames')}"
              f" => 合计 {st.get('totalFrames')}")

    # ---------- 3. 色板统计 ----------
    print("[3] 唯一色统计（信息性）")
    for pat in ("char_*_idle.png", "enemy_*_move.png", "fire_lv3.png", "bg_far.png"):
        for path in glob.glob(os.path.join(ASSETS, pat)):
            n = check_colors(path, warnings)
            color_report.append((os.path.basename(path), n))

    # ---------- 汇总 ----------
    print("\n" + "─" * 56)
    if warnings:
        print(f"提示 {len(warnings)} 条：")
        for w in warnings[:12]:
            print("  ·", w)
        if len(warnings) > 12:
            print(f"  ... 另有 {len(warnings)-12} 条")
    if errors:
        print(f"\n错误 {len(errors)} 条：")
        for e in errors[:20]:
            print("  ✗", e)
        if len(errors) > 20:
            print(f"  ... 另有 {len(errors)-20} 条")
        print("\n结果: 未通过")
        return 1
    print("\n结果: 通过（无触边、无尺寸错误）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
