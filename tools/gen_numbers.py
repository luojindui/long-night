# -*- coding: utf-8 -*-
"""
gen_numbers.py — 生成 data/数值表.xlsx

全部用**真公式**（openpyxl 写公式，再用 office_recalculate 刷缓存值），
改参数即可重算，不是写死的数字。

工作表
  说明        本表用途、公式来源、颜色图例
  火焰等级    L1-10 的暖意产出 / 柴耗 / 光晕半径 / 净柴增长
  升级成本    五项升级 1-10 级成本与效果
  柴仓        容量、拾柴速率、离线可挂时长
  离线验算    不同离线时长下的收益封顶情况
  战斗数值    角色与敌人属性、伤害验算

公式来源：GDD 4.3、4.6、6.5、10.2
"""
from __future__ import annotations

import os
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

OUT = "data/数值表.xlsx"

# ---- 样式
HDR_FILL = PatternFill("solid", fgColor="29366F")
HDR_FONT = Font(color="FFFFFF", bold=True, size=10.5)
TITLE_FONT = Font(bold=True, size=13, color="1A1C2C")
NOTE_FONT = Font(size=9.5, color="5A627A")
INPUT_FILL = PatternFill("solid", fgColor="FFF6E8")   # 可改参数
CALC_FILL = PatternFill("solid", fgColor="F2F4F9")    # 公式列
KEY_FILL = PatternFill("solid", fgColor="FFCD75")
THIN = Side(style="thin", color="C9CFDD")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center")


def style_header(ws, row=1, ncol=1):
    for c in range(1, ncol + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = HDR_FILL
        cell.font = HDR_FONT
        cell.alignment = CENTER
        cell.border = BORDER


def set_widths(ws, widths):
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


# ------------------------------------------------------------------ 说明
def sheet_readme(wb):
    ws = wb.active
    ws.title = "说明"
    ws["A1"] = "长夜 Long Night · 数值表"
    ws["A1"].font = Font(bold=True, size=16, color="FFCD75")
    ws["A2"] = "v1.0　2026-12-08　挂机循环数值（M2 阶段）"
    ws["A2"].font = NOTE_FONT

    rows = [
        ("", ""),
        ("本表用途", "挂机产出→消耗→升级的完整数值，供实现与调参使用"),
        ("公式来源", "GDD 4.3（燃烧与拾柴模型）、4.6（五项升级）、6.5（伤害）、10.2（曲线）"),
        ("", ""),
        ("颜色图例", ""),
        ("黄底", "关键结果指标"),
        ("米色底", "可调参数（改这里会带动下游公式）"),
        ("浅蓝底", "公式自动计算，不要手改"),
        ("", ""),
        ("核心公式", ""),
        ("暖意产出", "W/s = 0.8 × L^1.15"),
        ("柴耗", "F/s = 0.15 × L × (1 − 石墙减免)　石墙每级 −8%，上限 −60%"),
        ("拾柴速率", "G/s = 0.35 × (1 + 0.25 × (柴仓等级 − 1))　Lv1 时 0.35/s"),
        ("柴仓容量", "Cap = 200 × 1.55^(柴仓等级 − 1)"),
        ("篝火光晕", "R = 3 + 0.9 × L （格）"),
        ("升级成本", "Cost(n) = Base × 1.18^(n−1)"),
        ("爆燃倍率", "2.5 + 0.5 × 火种等级，持续 10 秒"),
        ("伤害", "DMG = ATK × 100/(100+DEF) × 技能倍率 × 暴击"),
        ("", ""),
        ("平衡意图", ""),
        ("要点 1", "L=1 时柴耗 0.15/s、拾柴 0.35/s，净增长为正 → 挂机半小时能把柴仓填满，促使玩家回来"),
        ("待确认", "GDD 4.3 的拾柴公式写作 0.35×(1+0.25×等级)，但备注说 Lv1 = 0.35/s，两者矛盾。本表按备注取 (等级−1)"),
        ("要点 2", "L 提升后柴耗增长快于拾柴 → 必须持续升级柴仓与石墙，形成升级压力"),
        ("要点 3", "离线时长上限 12 小时；离线期间柴烧完则火焰降为余烬（产出 ×0.2）"),
    ]
    r = 3
    for k, v in rows:
        ws.cell(row=r, column=1, value=k).font = Font(bold=True, size=10)
        ws.cell(row=r, column=2, value=v).font = Font(size=10)
        ws.cell(row=r, column=2).alignment = Alignment(wrap_text=True, vertical="top")
        r += 1
    set_widths(ws, [16, 86])


# ------------------------------------------------------------------ 火焰等级
def sheet_flame(wb):
    ws = wb.create_sheet("火焰等级")
    ws["A1"] = "火焰等级曲线（L 由「加柴」升级决定）"
    ws["A1"].font = TITLE_FONT

    # 参数区
    ws["A3"] = "可调参数"
    ws["A3"].font = Font(bold=True, size=10.5)
    params = [
        ("暖意系数", 0.8, "GDD 4.3"),
        ("暖意指数", 1.15, "GDD 4.3"),
        ("柴耗系数", 0.15, "GDD 4.3"),
        ("光晕基数", 3.0, "格"),
        ("光晕系数", 0.9, "格/级"),
    ]
    for i, (nm, val, src) in enumerate(params):
        r = 4 + i
        ws.cell(row=r, column=1, value=nm).font = Font(size=10)
        c = ws.cell(row=r, column=2, value=val)
        c.fill = INPUT_FILL
        c.border = BORDER
        ws.cell(row=r, column=3, value=src).font = NOTE_FONT

    ws["E3"] = "石墙减免（由石墙等级决定）"
    ws["E3"].font = Font(bold=True, size=10.5)
    ws["E4"] = "石墙等级"
    ws["F4"] = 0
    ws["F4"].fill = INPUT_FILL
    ws["F4"].border = BORDER
    ws["E5"] = "柴耗减免"
    ws["F5"] = "=MIN(0.6, F4*0.08)"
    ws["F5"].fill = CALC_FILL
    ws["F5"].number_format = "0%"

    # 主表
    hdr = ["L", "暖意 W/s", "柴耗 F/s（无石墙）", "柴耗 F/s（含减免）",
           "净柴 Δ/s", "光晕半径（格）", "每小时暖意"]
    hr = 11
    for i, h in enumerate(hdr, start=1):
        ws.cell(row=hr, column=i, value=h)
    style_header(ws, hr, len(hdr))

    for idx, L in enumerate(range(1, 11)):
        r = hr + 1 + idx
        ws.cell(row=r, column=1, value=L).alignment = CENTER
        ws.cell(row=r, column=2, value=f"=$B$4*A{r}^$B$5")
        ws.cell(row=r, column=3, value=f"=$B$6*A{r}")
        ws.cell(row=r, column=4, value=f"=C{r}*(1-$F$5)")
        ws.cell(row=r, column=5, value=f"=0.35-D{r}")     # 柴仓 Lv1 的拾柴速率
        ws.cell(row=r, column=6, value=f"=$B$7+$B$8*A{r}")
        ws.cell(row=r, column=7, value=f"=B{r}*3600")
        for c in range(2, 8):
            cell = ws.cell(row=r, column=c)
            cell.fill = CALC_FILL
            cell.border = BORDER
            if c in (2, 3, 4, 5, 7):
                cell.number_format = "0.00"
            else:
                cell.number_format = "0.0"

    last = hr + 10
    ws.cell(row=last + 2, column=1,
            value="注：净柴 Δ 用柴仓 Lv1 的拾柴速率 0.35/s 计算。").font = NOTE_FONT
    ws.cell(row=last + 3, column=1,
            value="净增长为负时要靠手动捡柴或旅人过夜费补，这是设计上的「升级压力」。").font = NOTE_FONT
    set_widths(ws, [8, 14, 18, 18, 12, 16, 14, 3, 14, 12, 14])


# ------------------------------------------------------------------ 升级成本
def sheet_upgrade(wb):
    ws = wb.create_sheet("升级成本")
    ws["A1"] = "五项升级：成本与效果（Cost(n) = Base × 1.18^(n−1)）"
    ws["A1"].font = TITLE_FONT

    ws["A3"] = "成长系数"
    ws["A3"].font = Font(bold=True)
    ws["B3"] = 1.18
    ws["B3"].fill = INPUT_FILL
    ws["B3"].border = BORDER

    items = [
        ("加柴", 50, 10, "提升火焰等级 L（产出 + 光晕）"),
        ("城墙", 40, 8, "城墙耐久 +15%/级，受伤 −5%/级"),
        ("灯柱", 60, 10, "旅人出现频率 +12%/级"),
        ("柴仓", 45, 10, "容量与拾柴速率"),
        ("火种", 80, 8, "爆燃倍率 +0.5/级"),
    ]

    hr = 5
    ws.cell(row=hr, column=1, value="升级项")
    ws.cell(row=hr, column=2, value="基础成本")
    ws.cell(row=hr, column=3, value="等级上限")
    ws.cell(row=hr, column=4, value="作用")
    style_header(ws, hr, 4)

    for i, (nm, base, cap, desc) in enumerate(items):
        r = hr + 1 + i
        ws.cell(row=r, column=1, value=nm).font = Font(bold=True, size=10)
        c = ws.cell(row=r, column=2, value=base)
        c.fill = INPUT_FILL
        c.border = BORDER
        ws.cell(row=r, column=3, value=cap).alignment = CENTER
        ws.cell(row=r, column=4, value=desc).font = Font(size=9.5)

    # 成本明细
    hr2 = hr + len(items) + 3
    ws.cell(row=hr2, column=1, value="逐级成本明细")
    ws.cell(row=hr2, column=1).font = Font(bold=True, size=11)

    hdr = ["等级"] + [it[0] for it in items] + ["五项全买一轮"]
    for i, h in enumerate(hdr, start=1):
        ws.cell(row=hr2 + 1, column=i, value=h)
    style_header(ws, hr2 + 1, len(hdr))

    for idx in range(10):
        r = hr2 + 2 + idx
        lv = idx + 1
        ws.cell(row=r, column=1, value=lv).alignment = CENTER
        for j, (nm, base, cap, _) in enumerate(items, start=2):
            if lv <= cap:
                ws.cell(row=r, column=j, value=f"=$B${hr+j-1}*$B$3^(A{r}-1)")
            else:
                ws.cell(row=r, column=j, value="—")
            cell = ws.cell(row=r, column=j)
            cell.fill = CALC_FILL if lv <= cap else PatternFill("solid", fgColor="E8EBF2")
            cell.border = BORDER
            cell.number_format = "#,##0"
        ws.cell(row=r, column=7,
                value=f"=SUMIF(B{r}:F{r},\">0\")")
        ws.cell(row=r, column=7).fill = KEY_FILL
        ws.cell(row=r, column=7).number_format = "#,##0"
        ws.cell(row=r, column=7).border = BORDER

    set_widths(ws, [10, 16, 14, 14, 14, 14, 16, 12])


# ------------------------------------------------------------------ 柴仓
def sheet_store(wb):
    ws = wb.create_sheet("柴仓")
    ws["A1"] = "柴仓：容量、拾柴速率、可挂机时长"
    ws["A1"].font = TITLE_FONT

    ws["A3"] = "容量系数"
    ws["B3"] = 200
    ws["B3"].fill = INPUT_FILL
    ws["A4"] = "容量成长"
    ws["B4"] = 1.55
    ws["B4"].fill = INPUT_FILL
    ws["A5"] = "拾柴基础"
    ws["B5"] = 0.35
    ws["B5"].fill = INPUT_FILL
    ws["A6"] = "拾柴加成/级"
    ws["B6"] = 0.25
    ws["B6"].fill = INPUT_FILL
    for r in range(3, 7):
        ws.cell(row=r, column=2).border = BORDER

    hdr = ["柴仓等级", "容量 Cap", "拾柴 G/s", "满仓耗时（分钟）",
           "火焰 L1 可烧时长（分钟）", "火焰 L5 可烧时长（分钟）"]
    hr = 8
    for i, h in enumerate(hdr, start=1):
        ws.cell(row=hr, column=i, value=h)
    style_header(ws, hr, len(hdr))

    for idx, lv in enumerate(range(1, 11)):
        r = hr + 1 + idx
        ws.cell(row=r, column=1, value=lv).alignment = CENTER
        ws.cell(row=r, column=2, value=f"=$B$3*$B$4^(A{r}-1)")
        ws.cell(row=r, column=3, value=f"=$B$5*(1+$B$6*(A{r}-1))")
        ws.cell(row=r, column=4, value=f"=B{r}/C{r}/60")
        ws.cell(row=r, column=5, value=f"=B{r}/0.15/60")
        ws.cell(row=r, column=6, value=f"=B{r}/(0.15*5)/60")
        for c in range(2, 7):
            cell = ws.cell(row=r, column=c)
            cell.fill = CALC_FILL
            cell.border = BORDER
            cell.number_format = "#,##0" if c == 2 else "0.0"

    last = hr + 11
    ws.cell(row=last, column=1,
            value="满仓耗时 = 容量 / 拾柴速率；可烧时长 = 容量 / 柴耗。").font = NOTE_FONT
    ws.cell(row=last + 1, column=1,
            value="这两个数字决定「多久回来收一次」，是挂机节奏的核心。").font = NOTE_FONT
    set_widths(ws, [12, 16, 14, 20, 24, 24])


# ------------------------------------------------------------------ 离线验算
def sheet_offline(wb):
    ws = wb.create_sheet("离线验算")
    ws["A1"] = "离线收益验算（离线时长上限 12 小时）"
    ws["A1"].font = TITLE_FONT

    # 输入参数放 B3..B6
    params = [("火焰等级 L", 5), ("石墙等级", 3), ("柴仓等级", 4), ("离线小时数", 8)]
    for i, (nm, v) in enumerate(params):
        r = 3 + i
        ws.cell(row=r, column=1, value=nm).font = Font(size=10)
        c = ws.cell(row=r, column=2, value=v)
        c.fill = INPUT_FILL
        c.border = BORDER

    # 计算区从第 9 行开始，逐行给出（公式引用前面的行）
    rows = [
        ("拾柴速率 G/s",        "=0.35*(1+0.25*(B5-1))",                "0.00"),
        ("燃烧柴耗 F/s",        "=0.15*B3*(1-MIN(0.6,B4*0.08))",        "0.00"),
        ("净柴 Δ/s",            "=B9-B10",                              "0.00"),
        ("离线时长（秒）",      "=MIN(12,B6)*3600",                    "#,##0"),
        ("柴仓容量 Cap",        "=200*1.55^(B5-1)",                     "#,##0"),
        ("离线拾柴总量",        "=B9*B12",                              "#,##0"),
        ("封顶后实际拾柴",      "=MIN(B14,B13)",                        "#,##0"),
        ("离线期间柴耗总量",    "=B10*B12",                             "#,##0"),
        ("火焰能否烧到底",      '=IF(B15>=B16,"能","不能，中途降为余烬")', "@"),
        ("离线暖意（正常燃烧）","=0.8*B3^1.15*B12",                     "#,##0"),
        ("离线暖意（烧完）",    "=0.8*B3^1.15*B12*0.2",                 "#,##0"),
        ("实际离线暖意",        "=IF(B15>=B16,B18,B19)",                "#,##0"),
        ("折合每小时暖意",      "=B20/(B12/3600)",                      "#,##0.0"),
    ]
    r0 = 9
    for i, (nm, f, fmt) in enumerate(rows):
        r = r0 + i
        ws.cell(row=r, column=1, value=nm).font = Font(size=10)
        c = ws.cell(row=r, column=2, value=f)
        c.fill = CALC_FILL
        c.border = BORDER
        if fmt != "@":
            c.number_format = fmt
    # 关键结果高亮
    for r in (20, 21):
        ws.cell(row=r, column=2).fill = KEY_FILL

    ws.cell(row=r0 + len(rows) + 1, column=1,
            value="注：离线期间如果柴烧完，火焰降为余烬，产出按 ×0.2 计。").font = NOTE_FONT
    set_widths(ws, [22, 26])


# ------------------------------------------------------------------ 战斗数值
def sheet_combat(wb):
    ws = wb.create_sheet("战斗数值")
    ws["A1"] = "战斗数值：角色 / 敌人 / 伤害验算"
    ws["A1"].font = TITLE_FONT

    ws["A3"] = "角色（Lv1 基准）"
    ws["A3"].font = Font(bold=True, size=11)
    hdr = ["职业", "HP", "ATK", "DEF", "攻速(s)", "普攻倍率"]
    for i, h in enumerate(hdr, start=1):
        ws.cell(row=4, column=i, value=h)
    style_header(ws, 4, len(hdr))

    chars = [("守火者", 120, 9, 14, 1.15, 1.0),
             ("提灯者", 90, 6, 8, 1.35, 1.0),
             ("燃刃", 80, 14, 6, 0.95, 1.0),
             ("流萤", 75, 11, 5, 1.05, 1.0)]
    for i, row in enumerate(chars):
        for j, v in enumerate(row, start=1):
            c = ws.cell(row=5 + i, column=j, value=v)
            c.border = BORDER
            if j == 1:
                c.font = Font(bold=True, size=10)

    ws["A11"] = "敌人"
    ws["A11"].font = Font(bold=True, size=11)
    for i, h in enumerate(["名称", "HP", "ATK", "DEF", "速度", "金币"], start=1):
        ws.cell(row=12, column=i, value=h)
    style_header(ws, 12, 6)

    enemies = [("灰烬鼠", 34, 5, 2, 36, 3),
               ("枯枝行者", 45, 7, 4, 24, 5),
               ("烬犬", 110, 11, 6, 22, 9),
               ("树影", 140, 13, 8, 18, 12),
               ("焚木巨像(Boss)", 900, 18, 12, 14, 80)]
    for i, row in enumerate(enemies):
        for j, v in enumerate(row, start=1):
            c = ws.cell(row=13 + i, column=j, value=v)
            c.border = BORDER
            if j == 1:
                c.font = Font(bold=True, size=10)

    ws["A20"] = "伤害验算（DMG = ATK × 100/(100+DEF)）"
    ws["A20"].font = Font(bold=True, size=11)
    for i, h in enumerate(["攻击方", "受击方", "ATK", "DEF", "实际伤害", "击杀所需次数"], start=1):
        ws.cell(row=21, column=i, value=h)
    style_header(ws, 21, 6)

    pairs = [("燃刃", "灰烬鼠", 14, 2, 34),
             ("燃刃", "烬犬", 14, 6, 110),
             ("燃刃", "焚木巨像", 14, 12, 900),
             ("流萤", "枯枝行者", 11, 4, 45),
             ("守火者", "烬犬", 9, 6, 110)]
    for i, (a, b, atk, df, hp) in enumerate(pairs):
        r = 22 + i
        ws.cell(row=r, column=1, value=a).font = Font(size=10)
        ws.cell(row=r, column=2, value=b).font = Font(size=10)
        ws.cell(row=r, column=3, value=atk)
        ws.cell(row=r, column=4, value=df)
        ws.cell(row=r, column=5, value=f"=MAX(1,C{r}*100/(100+D{r}))")
        ws.cell(row=r, column=6, value=f"=ROUNDUP({hp}/E{r},0)")
        for c in (5, 6):
            cell = ws.cell(row=r, column=c)
            cell.fill = CALC_FILL
            cell.border = BORDER
            cell.number_format = "0.0" if c == 5 else "0"

    set_widths(ws, [16, 16, 10, 10, 14, 16])


def sheet_wall(wb):
    """城墙数值（守城玩法）"""
    ws = wb.create_sheet("城墙")
    ws["A1"] = "城墙数值（守城玩法，GDD 6.2 / 6.7）"
    ws["A1"].font = TITLE_FONT

    params = [("基础耐久", 1000), ("每级耐久加成", 0.15),
              ("每级减伤", 0.05), ("减伤上限", 0.60)]
    for i, (nm, v) in enumerate(params):
        r = 3 + i
        ws.cell(row=r, column=1, value=nm).font = Font(size=10)
        c = ws.cell(row=r, column=2, value=v)
        c.fill = INPUT_FILL
        c.border = BORDER
        if v < 1:
            c.number_format = "0%"

    # 城墙等级表
    hdr = ["城墙等级", "耐久上限", "减伤", "等效耐久", "可扛小怪攻击次数", "可扛Boss攻击次数"]
    hr = 9
    for i, h in enumerate(hdr, start=1):
        ws.cell(row=hr, column=i, value=h)
    style_header(ws, hr, len(hdr))
    for idx in range(8):
        r = hr + 1 + idx
        lv = idx + 1
        ws.cell(row=r, column=1, value=lv).alignment = CENTER
        ws.cell(row=r, column=2, value=f"=$B$3*(1+$B$4*(A{r}-1))")
        ws.cell(row=r, column=3, value=f"=MIN($B$6, $B$5*(A{r}-1))")
        ws.cell(row=r, column=4, value=f"=B{r}/(1-C{r})")
        ws.cell(row=r, column=5, value=f"=ROUNDDOWN(D{r}/20,0)")
        ws.cell(row=r, column=6, value=f"=ROUNDDOWN(D{r}/120,0)")
        for c in range(2, 7):
            cell = ws.cell(row=r, column=c)
            cell.fill = CALC_FILL
            cell.border = BORDER
            cell.number_format = "#,##0" if c in (2, 4, 5, 6) else "0%"

    # 敌人攻墙表
    hr2 = hr + 12
    ws.cell(row=hr2, column=1, value="敌人攻墙数值").font = Font(bold=True, size=11)
    for i, h in enumerate(["敌人", "每次墙伤", "攻击间隔(秒)", "DPS"], start=1):
        ws.cell(row=hr2 + 1, column=i, value=h)
    style_header(ws, hr2 + 1, 4)
    enemies = [("灰烬鼠", 20, 1.4), ("枯枝行者", 25, 1.4),
               ("烬犬", 45, 1.4), ("树影", 50, 1.4), ("焚木巨像(Boss)", 120, 2.2)]
    for i, (nm, dmg, cd) in enumerate(enemies):
        r = hr2 + 2 + i
        ws.cell(row=r, column=1, value=nm).font = Font(size=10)
        ws.cell(row=r, column=2, value=dmg).border = BORDER
        ws.cell(row=r, column=3, value=cd).border = BORDER
        ws.cell(row=r, column=4, value=f"=B{r}/C{r}")
        ws.cell(row=r, column=4).fill = CALC_FILL
        ws.cell(row=r, column=4).number_format = "0.0"
        ws.cell(row=r, column=4).border = BORDER

    set_widths(ws, [12, 14, 10, 14, 20, 20])


def main():
    os.makedirs("data", exist_ok=True)
    wb = Workbook()
    sheet_readme(wb)
    sheet_flame(wb)
    sheet_upgrade(wb)
    sheet_store(wb)
    sheet_offline(wb)
    sheet_combat(wb)
    sheet_wall(wb)
    wb.save(OUT)
    print("written:", OUT)


if __name__ == "__main__":
    main()