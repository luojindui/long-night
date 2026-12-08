# -*- coding: utf-8 -*-
"""
build_mobile_demo.py — 移动端竖屏可跑 demo

布局（内部逻辑分辨率 360 × 780，整数倍放大到屏幕）
  0..52     顶部：标题 + 三资源
  52..466   场景带：竖屏篝火场景（战斗也在这条里打）
  470..562  升级入口（五个）
  566..700  主操作按钮（2×2）
  700..780  底部安全区

三种状态
  camp    挂机：火烧着、队伍待机、资源自然增长。**永不失败**
  battle  战斗：敌人从右侧来袭，队伍自动普攻，手动技能
  result  结算：队灭后弹出，显示本轮战果，可重来或回火

改动（相对 PC 版）
  * 竖屏 + 触屏 + 安全区
  * 角色死亡播放死亡动画（消散成余烬），不再只是变淡
  * 队灭判定 + 结算面板
  * 挂机模式单独处理：不出队灭，血量最低保 1 点并自动恢复
"""
from __future__ import annotations

import base64
import json
import os
import sys

import numpy as np

sys.path.insert(0, "/".join(__file__.split("/")[:-1]))
from pixel_core import C, ZONES, Canvas, hx

import gen_bg
import gen_char
import gen_enemy
import gen_flame
import gen_scene

# 内部逻辑分辨率
LW, LH = 360, 720
BAND_Y = 52          # 场景带顶部
BAND_H = 360         # 场景带高度 = 16:9 世界裁切后的高度
GROUND = BAND_Y + 300  # 地面线：世界 y=300 映射到画面
CROP_X = 120         # 从 640 宽的世界里横向裁 120..480
FIRE_WORLD_X = 150   # 篝火在世界坐标里的 x


# ------------------------------------------------------------------ 背景烘焙

def bake_portrait_bg() -> Canvas:
    """竖屏篝火场景 = 16:9 世界横向裁 360px，放进场景带。"""
    far = gen_bg.far_layer()
    mid = gen_bg.mid_layer()
    near = gen_bg.near_layer()
    fore = gen_bg.fore_layer()

    c = Canvas(LW, LH)
    c.fill(hx("#080A12"))

    top = GROUND - 300          # 世界 y=0 对应的画面 y
    for layer in (far, mid, near, fore):
        crop = layer.sub(CROP_X, 0, LW, layer.h)
        c.blit(crop, 0, top)

    fire_x = FIRE_WORLD_X - CROP_X
    c.glow(fire_x + 24, GROUND - 40, 120, C["gold"], 0.20)
    c.glow(fire_x + 24, GROUND - 6, 80, C["ember"], 0.16)

    yy, xx = np.mgrid[0:LH, 0:LW]
    df = np.hypot(xx + 0.5 - fire_x - 24, yy + 0.5 - (GROUND - 40)) / 130.0
    dl = np.hypot(xx + 0.5 - 190, yy + 0.5 - (GROUND - 34)) / 70.0
    L = np.clip(1.0 - df, 0, 1) ** 2 + 0.8 * np.clip(1.0 - dl, 0, 1) ** 2
    c.grade_temp(hx(ZONES[1]["tint"]), 0.14, light=np.clip(L, 0, 1))
    c.darken_edges(strength=0.30, power=1.9)
    return c


# ------------------------------------------------------------------ 素材内嵌

def data_uri(path):
    with open(path, "rb") as f:
        return "data:image/png;base64," + base64.b64encode(f.read()).decode("ascii")


def collect(asset_dir, outdir):
    A = {}
    bgc = bake_portrait_bg()
    tmp = os.path.join(outdir, "_bg.png")
    bgc.save(tmp, 1)
    A["bg"] = data_uri(tmp)
    os.remove(tmp)

    for cls in ("guard", "lantern", "blade", "spark"):
        for act in ("idle", "attack", "death"):
            A[f"c_{cls}_{act}"] = data_uri(os.path.join(asset_dir, f"char_{cls}_{act}.png"))
    for name in ("ash_rat", "ember_hound"):
        for act in ("move", "attack", "death"):
            A[f"e_{name}_{act}"] = data_uri(os.path.join(asset_dir, f"enemy_{name}_{act}.png"))
    A["fire"] = data_uri(os.path.join(asset_dir, "fire_lv3.png"))
    for fx in ("slash", "hit", "crit", "burst"):
        A[f"fx_{fx}"] = data_uri(os.path.join(asset_dir, f"fx_{fx}.png"))
    return A


HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<title>长夜 · 移动端原型</title>
<style>
  *{margin:0;padding:0;box-sizing:border-box;-webkit-tap-highlight-color:transparent;
    -webkit-touch-callout:none;user-select:none}
  html,body{height:100%;background:#05060A;overflow:hidden;
    font-family:-apple-system,"PingFang SC","Helvetica Neue",sans-serif;
    touch-action:none;overscroll-behavior:none}
  #stage{position:fixed;inset:0;display:flex;align-items:center;justify-content:center}
  canvas{image-rendering:pixelated;image-rendering:crisp-edges;display:block}
</style>
</head>
<body>
<div id="stage"><canvas id="cv"></canvas></div>
<script>
const ASSETS = __ASSETS__;
const LW = __LW__, LH = __LH__;
const BAND_Y = __BANDY__, BAND_H = __BANDH__, GROUND = __GROUND__;
const FIRE_X = __FIREX__;

const cv = document.getElementById('cv');
const ctx = cv.getContext('2d');
let SC = 2;   // 整数放大倍率

function fit(){
  const vw = window.innerWidth, vh = window.innerHeight;
  const dpr = Math.min(window.devicePixelRatio || 1, 3);
  const s = Math.min(vw / LW, vh / LH);
  SC = Math.max(1, Math.floor(s * dpr));
  cv.width = LW * SC;
  cv.height = LH * SC;
  cv.style.width = (LW * s) + 'px';
  cv.style.height = (LH * s) + 'px';
  ctx.imageSmoothingEnabled = false;
}
window.addEventListener('resize', fit);
window.addEventListener('orientationchange', () => setTimeout(fit, 120));

// ---------- 资源
const img = {}; let loaded = 0, total = 0;
for (const k in ASSETS) total++;
function loadAll(cb){
  for (const k in ASSETS){
    const im = new Image();
    im.onload = () => { if (++loaded === total) cb(); };
    im.src = ASSETS[k]; img[k] = im;
  }
}
function cell(key, idx, x, y, cw, ch, flip, alpha){
  const s = img[key]; if (!s || !s.complete) return;
  ctx.save();
  if (alpha !== undefined) ctx.globalAlpha = alpha;
  if (flip){ ctx.translate(x + cw, y); ctx.scale(-1, 1);
    ctx.drawImage(s, idx*cw, 0, cw, ch, 0, 0, cw, ch); }
  else ctx.drawImage(s, idx*cw, 0, cw, ch, x, y, cw, ch);
  ctx.restore();
}

// ---------- 游戏状态
const CLASSES = ['guard','lantern','blade','spark'];
const PARTY_X = [150, 188, 226, 264];   // 场景带内坐标
const party = [
  {cls:'guard',   hp:120, maxhp:120, atk:9,  cd:0, cdMax:1.15, anim:-1, deathT:-1},
  {cls:'lantern', hp:90,  maxhp:90,  atk:6,  cd:0, cdMax:1.35, anim:-1, deathT:-1},
  {cls:'blade',   hp:80,  maxhp:80,  atk:14, cd:0, cdMax:0.95, anim:-1, deathT:-1},
  {cls:'spark',   hp:75,  maxhp:75,  atk:11, cd:0, cdMax:1.05, anim:-1, deathT:-1},
];
const EDEF = {
  ash_rat:     {hp:34, atk:5, spd:36, cw:48, ch:48, gold:3},
  ember_hound: {hp:110, atk:11, spd:22, cw:64, ch:64, gold:9},
};

let mode = 'camp';          // camp | battle | result
let enemies = [], fx = [], pops = [];
let gold = 0, wood = 312, woodMax = 480, warmth = 1284;
let wave = 1, kills = 0, runGold = 0;
let spawnT = 0, elapsed = 0, battleT = 0;
let fireT = 0, fireIdx = 0;
let warmT = 0;
let skillCd = 0;
let result = null;
let hint = '', hintT = 0;

const FXN = {slash:5, hit:4, crit:6, burst:8};
const FXC = {slash:64, hit:32, crit:48, burst:48};

function popup(x,y,t,c){ pops.push({x,y,t:text=>0,text:t,color:c,life:0}); }
function addFx(k,x,y,life){ fx.push({k,x,y,t:0,life:life||0.45}); }
function say(t){ hint = t; hintT = 1.4; }

// ---------- 输入
function toLogical(e){
  const r = cv.getBoundingClientRect();
  const px = (e.clientX - r.left) / r.width * LW;
  const py = (e.clientY - r.top) / r.height * LH;
  return {x:px, y:py};
}
const BTN = {
  upgrade: [], action: [], skill: [], resultBtn: [],
};
function hit(list, p){
  for (const b of list) if (p.x>=b.x && p.x<=b.x+b.w && p.y>=b.y && p.y<=b.y+b.h) return b;
  return null;
}
cv.addEventListener('pointerdown', e => {
  e.preventDefault();
  const p = toLogical(e);
  if (mode === 'result'){
    const b = hit(BTN.resultBtn, p);
    if (b){ b.act(); }
    return;
  }
  if (mode === 'camp'){
    const a = hit(BTN.action, p);
    if (a){ a.act(); return; }
    const u = hit(BTN.upgrade, p);
    if (u){ u.act(); return; }
  } else if (mode === 'battle'){
    const s = hit(BTN.skill, p);
    if (s){ s.act(); return; }
  }
}, {passive:false});

// ---------- 战斗
function startBattle(){
  mode = 'battle';
  enemies = []; fx = []; pops = [];
  wave = 1; kills = 0; runGold = 0;
  battleT = 0; spawnT = 0.4;
  for (const p of party){ p.hp = p.maxhp; p.cd = 0; p.anim = -1; p.deathT = -1; }
  say('远征开始');
}
function endBattle(wiped){
  mode = 'result';
  result = {wiped, wave, kills, gold: runGold, time: Math.round(battleT)};
}
function backToCamp(){
  mode = 'camp';
  enemies = []; fx = []; pops = [];
  for (const p of party){ p.hp = p.maxhp; p.deathT = -1; p.anim = -1; }
}
function spawn(){
  const elite = wave >= 3 && Math.random() < 0.4;
  const type = elite ? 'ember_hound' : 'ash_rat';
  const d = EDEF[type];
  const scale = 1 + (wave - 1) * 0.30;
  enemies.push({type, cw:d.cw, ch:d.ch, spd:d.spd, atk:d.atk, gold:d.gold,
    hp: d.hp*scale, maxhp: d.hp*scale,
    x: 380 + Math.random()*50, y: GROUND, state:'move', t:0, anim:0});
}

function update(dt){
  fireT += dt;
  if (fireT > 1/12){ fireT = 0; fireIdx = (fireIdx+1)%12; }
  if (hintT > 0) hintT -= dt;

  if (mode === 'camp'){
    warmT += dt;
    if (warmT > 1){ warmT = 0; warmth += 3; }
    // 挂机：血量自动回满，永不失败
    for (const p of party) p.hp = Math.min(p.maxhp, p.hp + 3*dt);
    // 场景里角色待机动画
    return;
  }

  if (mode !== 'battle') return;
  battleT += dt;
  if (runGold + kills*10 > (wave) * 34){ }   // 波次推进由击杀数控制

  // 刷怪
  spawnT -= dt;
  if (spawnT <= 0 && enemies.filter(e=>e.hp>0).length < 4){
    spawn();
    spawnT = Math.max(0.7, 1.9 - wave*0.08);
  }
  // 波次：每杀 4 个进一波
  if (kills > 0 && kills % 4 === 0 && !enemies.some(e=>e.state!=='death')){
    wave++;
  }

  if (skillCd > 0) skillCd -= dt;

  // 队伍行为
  for (const p of party){
    if (p.hp <= 0){
      if (p.deathT >= 0) p.deathT += dt;
      continue;
    }
    if (p.anim >= 0){ p.anim += dt*12; if (p.anim >= 6) p.anim = -1; }
    p.cd -= dt;
    if (p.cd <= 0){
      const alive = enemies.filter(e => e.hp > 0).sort((a,b)=>a.x-b.x);
      if (alive.length && alive[0].x < 340){
        const tgt = alive[0];
        const crit = Math.random() < 0.18;
        const dmg = Math.round(p.atk * (crit?2:1) * (0.9+Math.random()*0.2));
        tgt.hp -= dmg; tgt.hurt = 0.18;
        p.cd = p.cdMax; p.anim = 0;
        addFx(crit?'crit':'hit', tgt.x + tgt.cw*0.3, GROUND - tgt.ch*0.6, crit?0.5:0.33);
        popup(tgt.x + tgt.cw*0.5, GROUND - tgt.ch*0.75, dmg, crit?'#FFCD75':'#F4F4F4');
        if (tgt.hp <= 0 && tgt.state !== 'death'){
          tgt.state = 'death'; tgt.t = 0; kills++;
          gold += tgt.gold; runGold += tgt.gold;
          addFx('burst', tgt.x + tgt.cw/2, GROUND - tgt.ch*0.6, 0.7);
        }
      }
    }
  }

  // 敌人行为
  for (const e of enemies){
    e.t += dt;
    if (e.hurt > 0) e.hurt -= dt;
    if (e.state === 'move'){
      e.x -= e.spd * dt;
      e.anim = Math.floor(e.t*8) % 4;
      if (e.x < 300){ e.state = 'attack'; e.t = 0; }
    } else if (e.state === 'attack'){
      e.anim = Math.floor(e.t*10) % 6;
      if (e.t > 1.5){
        e.t = 0;
        // 敌人从右侧来 → 攻击最靠右（离它最近）的活着的队员
        const alive = party.filter(p => p.hp > 0);
        if (alive.length){
          const tgt = alive[alive.length - 1];
          const dmg = Math.round(e.atk * (0.85 + Math.random()*0.3));
          tgt.hp = Math.max(0, tgt.hp - dmg);
          popup(PARTY_X[party.indexOf(tgt)] + 24, GROUND - 58, '-'+dmg, '#EF7D57');
          addFx('hit', PARTY_X[party.indexOf(tgt)] + 24, GROUND - 50, 0.33);
          if (tgt.hp <= 0){ tgt.deathT = 0; }
        }
      }
    } else if (e.state === 'death'){
      e.anim = Math.min(7, Math.floor(e.t*10));
      if (e.t > 0.9) e.dead = true;
    }
  }
  enemies = enemies.filter(e => !e.dead);

  // 队灭判定
  if (party.every(p => p.hp <= 0) && party.every(p => p.deathT > 1.1)){
    endBattle(true);
  }

  for (const f of fx) f.t += dt;
  fx = fx.filter(f => f.t < f.life);
  for (const p of pops){ p.life += dt; p.y = p.y; }
  pops = pops.filter(p => p.life < 1.0);
}

// ---------- 绘制
const UPGRADES = [
  {name:'加柴', lv:4}, {name:'石墙', lv:2}, {name:'灯柱', lv:3},
  {name:'柴仓', lv:5}, {name:'火种', lv:1},
];
const ACTIONS = [
  {name:'添柴', act:()=>{ wood = Math.min(woodMax, wood+12); warmth += 8; say('添柴 +12'); }},
  {name:'远征', act:()=>startBattle(), accent:true},
  {name:'副本', act:()=>{ startBattle(); say('副本（占位，与远征同）'); }},
  {name:'无尽', act:()=>{ startBattle(); say('无尽（占位，与远征同）'); }},
];
const SKILLS = ['断燃斩','燃灯','庇护','提灯冲击'];

function btnBoxes(){
  BTN.upgrade = []; BTN.action = []; BTN.skill = []; BTN.resultBtn = [];
  // 升级图标
  for (let i=0;i<5;i++){
    const w = 58, gap = 10, totalW = 5*w + 4*gap;
    const x = (LW - totalW)/2 + i*(w+gap);
    BTN.upgrade.push({x, y:428, w, h:58, i,
      act:()=>say(UPGRADES[i].name + ' 升级')});
  }
  // 主操作 2×2
  const bw = 152, bh = 60, gx = 16, gy = 14;
  for (let i=0;i<4;i++){
    const col = i % 2, row = (i/2)|0;
    const x = 16 + col*(bw+gx);
    const y = 504 + row*(bh+gy);
    BTN.action.push({x, y, w:bw, h:bh, i, act: ACTIONS[i].act});
  }
  // 技能 2×2（战斗时）
  for (let i=0;i<4;i++){
    const col = i % 2, row = (i/2)|0;
    const x = 16 + col*(bw+gx);
    const y = 504 + row*(bh+gy);
    BTN.skill.push({x, y, w:bw, h:bh, i, act: ()=>castSkill(i)});
  }
  // 结算按钮
  BTN.resultBtn = [
    {x: 44, y: 452, w: 128, h: 58, act: ()=>{ backToCamp(); startBattle(); }},
    {x: 188, y: 452, w: 128, h: 58, act: ()=>backToCamp()},
  ];
}

function castSkill(i){
  const alive = enemies.filter(e => e.hp > 0).sort((a,b)=>a.x-b.x);
  if (!alive.length){ say('没有目标'); return; }
  if (skillCd > 0){ say('冷却中'); return; }
  skillCd = [2.2, 2.8, 3.2, 4.0][i];
  const base = [26, 20, 16, 42][i];
  const n = i === 3 ? 3 : 1;
  say(['断燃斩！','燃灯！','庇护！','提灯冲击！'][i]);
  for (const e of alive.slice(0, n)){
    const dmg = base + Math.floor(Math.random()*10);
    e.hp -= dmg; e.hurt = 0.2;
    addFx('slash', e.x + e.cw*0.2, GROUND - e.ch*0.85, 0.45);
    popup(e.x + e.cw*0.5, GROUND - e.ch*0.7, dmg, '#FFCD75');
    if (e.hp <= 0 && e.state !== 'death'){
      e.state='death'; e.t=0; kills++; gold += e.gold; runGold += e.gold;
      addFx('burst', e.x + e.cw/2, GROUND - e.ch*0.6, 0.7);
    }
  }
  for (const p of party) if (p.hp > 0) p.anim = 0;
}

function roundRect(x,y,w,h,r,fill,stroke,sw){
  ctx.beginPath();
  const rr = Math.min(r, w/2, h/2);
  ctx.moveTo(x+rr,y);
  ctx.arcTo(x+w,y,x+w,y+h,rr);
  ctx.arcTo(x+w,y+h,x,y+h,rr);
  ctx.arcTo(x,y+h,x,y,rr);
  ctx.arcTo(x,y,x+w,y,rr);
  ctx.closePath();
  if (fill){ ctx.fillStyle = fill; ctx.fill(); }
  if (stroke){ ctx.strokeStyle = stroke; ctx.lineWidth = sw||1; ctx.stroke(); }
}
function text(str, x, y, size, color, align, bold){
  ctx.font = (bold?'600 ':'') + size + 'px -apple-system,"PingFang SC",sans-serif';
  ctx.fillStyle = color; ctx.textAlign = align || 'left'; ctx.textBaseline = 'middle';
  ctx.fillText(str, x, y);
}

function render(){
  ctx.setTransform(SC,0,0,SC,0,0);
  ctx.imageSmoothingEnabled = false;
  ctx.clearRect(0,0,LW,LH);

  // 背景（裁剪到场景带）
  if (img.bg) ctx.drawImage(img.bg, 0, 0, LW, LH);

  // 场景带遮罩外的区域压暗
  ctx.fillStyle = 'rgba(5,6,10,0.92)';
  ctx.fillRect(0, 0, LW, BAND_Y);
  ctx.fillRect(0, BAND_Y + BAND_H, LW, LH - BAND_Y - BAND_H);

  // 篝火
  cell('fire', fireIdx, FIRE_X, GROUND - 62, 48, 64, false);

  // 队伍
  for (let i=0;i<4;i++){
    const p = party[i], x = PARTY_X[i];
    let key = `c_${p.cls}_idle`, idx = Math.floor(elapsed*6)%6, alpha = 1;
    let skip = false;
    if (p.hp <= 0 && p.deathT >= 0){
      // 死亡动画播完（8 帧 ≈ 0.89s）就不再绘制，避免余烬残留
      if (p.deathT >= 0.90){ skip = true; }
      else { key = `c_${p.cls}_death`; idx = Math.min(7, Math.floor(p.deathT*9)); }
    } else if (p.anim >= 0){
      key = `c_${p.cls}_attack`; idx = Math.min(5, Math.floor(p.anim));
    }
    if (!skip) cell(key, idx, x, GROUND - 45, 48, 48, false, alpha);
    // 血条
    const bw = 26, bx = x + 11, by = GROUND - 56;
    ctx.fillStyle = 'rgba(10,12,19,.85)';
    ctx.fillRect(bx-1, by-1, bw+2, 4);
    ctx.fillStyle = p.hp > p.maxhp*0.35 ? '#38B764' : '#EF7D57';
    ctx.fillRect(bx, by, bw * (p.hp/p.maxhp), 2.5);
  }

  // 敌人
  for (const e of enemies){
    const act = e.state==='death' ? 'death' : (e.state==='attack' ? 'attack' : 'move');
    cell(`e_${e.type}_${act}`, e.anim, e.x, GROUND - e.ch + 4, e.cw, e.ch, false);
    if (e.hp > 0 && e.state !== 'death'){
      const bw = e.cw*0.62, bx = e.x + (e.cw-bw)/2, by = GROUND - e.ch - 4;
      ctx.fillStyle = 'rgba(10,12,19,.85)';
      ctx.fillRect(bx-1, by-1, bw+2, 4);
      ctx.fillStyle = '#B13E53';
      ctx.fillRect(bx, by, bw*Math.max(0,e.hp/e.maxhp), 2.5);
    }
  }

  // 特效
  ctx.save();
  ctx.globalCompositeOperation = 'lighter';
  for (const f of fx){
    const cw = FXC[f.k];
    const idx = Math.min(FXN[f.k]-1, Math.floor(f.t/f.life*FXN[f.k]));
    cell('fx_'+f.k, idx, f.x - cw/2, f.y - cw/2, cw, cw, false, 0.95);
  }
  ctx.restore();

  // 飘字
  for (const p of pops){
    ctx.globalAlpha = Math.max(0, 1 - p.life*1.3);
    text(p.text, p.x, p.y - p.life*22, 10, '#0A0C13', 'center', true);
    text(p.text, p.x, p.y - p.life*22 - 1, 10, p.color, 'center', true);
  }
  ctx.globalAlpha = 1;

  drawHUD();
  if (mode === 'result') drawResult();
}

function drawHUD(){
  // 顶部条
  text('长夜', 16, 20, 15, '#FFCD75', 'left', true);
  text(mode==='battle' ? ('第 '+wave+' 波') : '第 12 夜 · 环带一',
       16, 38, 9, '#5C6B85');
  // 三资源
  const res = [['暖意', Math.floor(warmth), '#EF7D57'],
               ['木材', wood+'/'+woodMax, '#9A7A50'],
               ['金币', gold, '#FFCD75']];
  for (let i=0;i<3;i++){
    const x = LW - 16 - (2-i)*96;
    text(res[i][0], x, 16, 8, res[i][2]);
    text(String(res[i][1]), x, 30, 11, '#F4F4F4', 'left', true);
  }

  if (mode === 'battle'){
    // 队伍血条汇总
    const totalHp = party.reduce((s,p)=>s+p.hp,0);
    const totalMax = party.reduce((s,p)=>s+p.maxhp,0);
    ctx.fillStyle = 'rgba(60,12,18,.85)';
    ctx.fillRect(16, 46, LW-32, 5);
    ctx.fillStyle = '#EF7D57';
    ctx.fillRect(16, 46, (LW-32)*(totalHp/totalMax), 5);
  }

  // 升级入口
  text('升级', 16, 422, 9, '#5C6B85');
  for (const b of BTN.upgrade){
    roundRect(b.x+7, b.y+2, 44, 44, 10, 'rgba(41,54,111,.92)', '#566C86', 1);
    text('Lv'+UPGRADES[b.i].lv, b.x+29, b.y+24, 11, '#FFCD75', 'center', true);
    text(UPGRADES[b.i].name, b.x+29, b.y+52, 8, '#8A94AC', 'center');
  }

  // 主操作 / 技能
  if (mode === 'camp'){
    for (const b of BTN.action){
      const a = ACTIONS[b.i];
      roundRect(b.x, b.y, b.w, b.h, 14,
        a.accent ? 'rgba(255,205,117,.95)' : 'rgba(51,60,87,.92)',
        a.accent ? '#B48232' : '#566C86', 1.5);
      text(a.name, b.x+b.w/2, b.y+b.h/2, 15,
        a.accent ? '#1A1C2C' : '#F4F4F4', 'center', true);
    }
  } else if (mode === 'battle'){
    for (const b of BTN.skill){
      const ready = skillCd <= 0;
      roundRect(b.x, b.y, b.w, b.h, 14,
        ready ? 'rgba(51,60,87,.92)' : 'rgba(28,32,46,.9)',
        b.i===3 ? '#B48232' : '#566C86', 1.5);
      text(SKILLS[b.i], b.x+b.w/2, b.y+b.h/2, 14,
        ready ? (b.i===3?'#FFCD75':'#F4F4F4') : '#4A5468', 'center', true);
    }
    text('撤退', LW-46, 640, 10, '#8A94AC', 'center');
  }

  // 提示
  if (hintT > 0){
    ctx.globalAlpha = Math.min(1, hintT*2);
    text(hint, LW/2, 404, 11, '#FFCD75', 'center', true);
    ctx.globalAlpha = 1;
  }

  // 安全区提示
  ctx.fillStyle = 'rgba(255,255,255,.22)';
  ctx.fillRect(LW/2-52, LH-16, 104, 3);
}

function drawResult(){
  ctx.fillStyle = 'rgba(4,5,9,.86)';
  ctx.fillRect(0,0,LW,LH);
  const px = 28, py = 196, pw = LW-56, ph = 336;
  roundRect(px, py, pw, ph, 18, 'rgba(18,20,32,.98)', '#29366F', 2);
  text(result.wiped ? '队伍全灭' : '撤离成功', LW/2, py+44, 20,
       result.wiped ? '#EF7D57' : '#FFCD75', 'center', true);
  text('抵达第 ' + result.wave + ' 波', LW/2, py+86, 12, '#94B0C2', 'center');
  const rows = [['击杀', result.kills + ' 只'],
                ['金币', '+' + result.gold],
                ['用时', result.time + ' 秒']];
  rows.forEach((r,i)=>{
    const y = py+118+i*32;
    text(r[0], px+34, y, 11, '#5C6B85');
    text(r[1], px+pw-34, y, 12, '#F4F4F4', 'right', true);
  });
  // 按钮
  const labels = ['再来一轮', '回到火边'];
  BTN.resultBtn.forEach((b,i)=>{
    roundRect(b.x, b.y, b.w, b.h, 14,
      i===0 ? 'rgba(255,205,117,.95)' : 'rgba(51,60,87,.95)',
      i===0 ? '#B48232' : '#566C86', 1.5);
    text(labels[i], b.x+b.w/2, b.y+b.h/2, 14,
      i===0 ? '#1A1C2C' : '#F4F4F4', 'center', true);
  });
}

// ---------- 主循环
let last = 0;
function loop(ts){
  if (!last) last = ts;
  let dt = Math.min(0.05, (ts - last)/1000);
  last = ts;
  elapsed += dt;
  update(dt);
  render();
  requestAnimationFrame(loop);
}

btnBoxes();
fit();
loadAll(() => { last = 0; requestAnimationFrame(loop); });
</script>
</body>
</html>
"""


def build(asset_dir: str, outdir: str, out_path: str):
    A = collect(asset_dir, outdir)
    html = (HTML
            .replace("__ASSETS__", json.dumps(A, separators=(",", ":")))
            .replace("__LW__", str(LW)).replace("__LH__", str(LH))
            .replace("__BANDY__", str(BAND_Y)).replace("__BANDH__", str(BAND_H))
            .replace("__GROUND__", str(GROUND))
            .replace("__FIREX__", str(FIRE_WORLD_X - CROP_X)))
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    return out_path


if __name__ == "__main__":
    d = sys.argv[1] if len(sys.argv) > 1 else "assets/lookdev"
    od = sys.argv[2] if len(sys.argv) > 2 else "assets/mobile"
    os.makedirs(od, exist_ok=True)
    p = build(d, od, os.path.join(od, "demo_mobile.html"))
    print(f"built {p}  ({os.path.getsize(p)/1024:.0f} KB)")