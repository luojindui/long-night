# -*- coding: utf-8 -*-
"""
build_demo.py — 生成自包含的可跑 HTML demo

思路
  1. 先用 Python 把「带完整光照的战场背景」烘焙成一张 PNG
     （背景四层 + 篝火光池 + 色温分级 + 暗角），这样运行时不用算光照，且和静态图完全一致
  2. 把角色/敌人/火/特效的图集全部 base64 内嵌
  3. 生成单文件 HTML + Canvas2D 游戏循环，双击即可运行，无需服务器

Demo 演示核心循环：自动普攻 + 手动技能 + 敌人来袭 + 伤害数字
"""
from __future__ import annotations

import base64
import json
import os
import sys

import numpy as np

sys.path.insert(0, "/".join(__file__.split("/")[:-1]))
from pixel_core import C, ZONES, Canvas, hx

import gen_anim
import gen_bg
import gen_char
import gen_flame
import gen_scene

W, H = 640, 360
GROUND = 300
FIRE_X = 150
SCALE = 2


# ------------------------------------------------------------------ 烘焙背景

def bake_battle_bg() -> Canvas:
    """战场背景：不含火与角色，光照已烘焙。"""
    far, mid, near, fore = gen_bg.far_layer(), gen_bg.mid_layer(), \
        gen_bg.near_layer(), gen_bg.fore_layer()
    c = Canvas(W, H)
    c.blit(far, 0, 0)
    c.blit(mid, 0, 0)
    c.blit(near, 0, 0)

    light_r = ZONES[1]["radius"] * 14
    lamp_x, lamp_y = 300, GROUND - 34
    c.glow(FIRE_X, GROUND - 40, light_r, C["gold"], 0.22)
    c.glow(FIRE_X, GROUND - 4, light_r * 0.6, C["ember"], 0.16)
    c.glow(lamp_x, lamp_y, 70, C["gold"], 0.14)

    c.blit(fore, 0, 0)

    field = gen_scene._lightfield(W, H, light_r, lamp_x, lamp_y, 70)
    c.grade_temp(hx(ZONES[1]["tint"]), 0.14, light=field)
    c.darken_edges(strength=0.30, power=1.9)
    return c


# ------------------------------------------------------------------ 资源内嵌

def png_data_uri(path: str) -> str:
    with open(path, "rb") as f:
        return "data:image/png;base64," + base64.b64encode(f.read()).decode("ascii")


def collect_assets(asset_dir: str) -> dict:
    """把 demo 要用的图集收进一个字典。"""
    A = {}

    # 烘焙背景
    bgc = bake_battle_bg()
    tmp = os.path.join(asset_dir, "_bg_battle.png")
    bgc.save(tmp, 1)
    A["bg"] = png_data_uri(tmp)
    os.remove(tmp)

    # 角色：4 职业 × idle/attack
    for cls in ("guard", "lantern", "blade", "spark"):
        for act in ("idle", "attack"):
            A[f"c_{cls}_{act}"] = png_data_uri(os.path.join(asset_dir, f"char_{cls}_{act}.png"))

    # 敌人
    for name in ("ash_rat", "ember_hound"):
        for act in ("idle", "move", "attack", "death"):
            A[f"e_{name}_{act}"] = png_data_uri(
                os.path.join(asset_dir, f"enemy_{name}_{act}.png"))

    # 火
    A["fire"] = png_data_uri(os.path.join(asset_dir, "fire_lv3.png"))

    # 特效
    for name in ("slash", "hit", "crit", "burst"):
        A[f"fx_{name}"] = png_data_uri(os.path.join(asset_dir, f"fx_{name}.png"))
    return A


# ------------------------------------------------------------------ HTML

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>长夜 Long Night · 战斗原型</title>
<style>
  html,body{margin:0;height:100%;background:#07080C;overflow:hidden;
    font-family:"PingFang SC","Microsoft YaHei",system-ui,sans-serif;color:#F4F4F4}
  #wrap{position:fixed;inset:0;display:flex;align-items:center;justify-content:center}
  canvas{image-rendering:pixelated;image-rendering:crisp-edges;
    box-shadow:0 0 60px rgba(0,0,0,.9);border-radius:2px;max-width:100vw;max-height:100vh}
  #hint{position:fixed;left:50%;bottom:14px;transform:translateX(-50%);
    font-size:13px;color:#8A94AC;letter-spacing:.5px;pointer-events:none}
  #hint b{color:#FFCD75}
</style>
</head>
<body>
<div id="wrap"><canvas id="cv" width="__W2__" height="__H2__"></canvas></div>
<div id="err" style="position:fixed;top:0;left:0;right:0;padding:8px;background:#300;
  color:#f88;font:12px/1.5 monospace;white-space:pre-wrap;z-index:9;display:none"></div>
<div id="hint">点击画面 / 空格 = 释放技能　·　队伍会自动普攻　·　敌人从右侧来袭</div>
<script>
const ASSETS = __ASSETS__;
window.onerror = function(m, src, ln, col, err){
  const el = document.getElementById('err');
  el.style.display = 'block';
  el.textContent = 'ERROR: ' + m + ' @' + ln + ':' + col + ' | ' + (err && err.stack ? err.stack.replace(/\s+/g,' ') : '');
};

const LW = __W__, LH = __H__, SC = __SCALE__;
const GROUND = __GROUND__;
const FIRE_X = __FIREX__;
const cv = document.getElementById('cv');
const ctx = cv.getContext('2d');
ctx.imageSmoothingEnabled = false;

// ---------- 资源加载
const img = {};
let loaded = 0, total = 0;
for (const k in ASSETS) total++;
function loadAll(cb){
  for (const k in ASSETS){
    const im = new Image();
    im.onload = () => { loaded++; if (loaded === total) cb(); };
    im.onerror = () => { loaded++; window.__ERR = (window.__ERR||'') + ' fail:' + k; };
    im.src = ASSETS[k];
    img[k] = im;
  }
}


// ---------- 精灵表
// sheet: 横向排布，cell 尺寸固定
function drawCell(sheetKey, idx, x, y, cw, ch, flip, alpha){
  const s = img[sheetKey];
  if (!s) return;
  ctx.save();
  if (alpha !== undefined) ctx.globalAlpha = alpha;
  if (flip){
    ctx.translate(x + cw, y);
    ctx.scale(-1, 1);
    ctx.drawImage(s, idx*cw, 0, cw, ch, 0, 0, cw, ch);
  } else {
    ctx.drawImage(s, idx*cw, 0, cw, ch, x, y, cw, ch);
  }
  ctx.restore();
}

// ---------- 状态
const CH = 48, CWD = 48;      // 角色取景框
const party = [
  {cls:'guard',   x:250, hp:100, maxhp:100, atk:9,  cd:0, cdMax:1.15, atkAnim:-1},
  {cls:'lantern', x:288, hp:80,  maxhp:80,  atk:6,  cd:0, cdMax:1.35, atkAnim:-1},
  {cls:'blade',   x:326, hp:70,  maxhp:70,  atk:14, cd:0, cdMax:0.95, atkAnim:-1},
  {cls:'spark',   x:364, hp:65,  maxhp:65,  atk:11, cd:0, cdMax:1.05, atkAnim:-1},
];
const ENEMY_DEF = {
  ash_rat:     {hp:30, atk:4,  spd:34, cw:48, ch:48, gold:3,  name:'灰烬鼠'},
  ember_hound: {hp:90, atk:9,  spd:20, cw:64, ch:64, gold:8,  name:'烬犬'},
};
let enemies = [], fx = [], pops = [], gold = 0, kills = 0;
let spawnT = 1.2, elapsed = 0, wave = 1;
let fireT = 0, fireIdx = 0;
let msg = '', msgT = 0;

function spawnEnemy(){
  const pool = elapsed < 18 ? ['ash_rat'] : (elapsed < 40 ? ['ash_rat','ash_rat','ember_hound'] : ['ash_rat','ember_hound','ember_hound']);
  const type = pool[Math.floor(Math.random()*pool.length)];
  const d = ENEMY_DEF[type];
  enemies.push({
    type, ...d,
    hp: d.hp * (1 + Math.floor(elapsed/35)*0.35),
    maxhp: d.hp * (1 + Math.floor(elapsed/35)*0.35),
    x: 640 + Math.random()*80,
    y: GROUND,
    state: 'move', t: 0, anim: 0, hurtT: 0,
  });
}

function addFx(key, x, y, cw, ch, life){
  fx.push({key, x, y, cw, ch, t:0, life: life || (FXFRAMES[key]/12)});
}
const FXFRAMES = {slash:5, hit:4, crit:6, burst:8};
const FXCELL = {slash:64, hit:32, crit:48, burst:48};

function popup(x, y, text, color){ pops.push({x, y, text, color, t:0}); }

function damage(amount, x, y, crit){
  popup(x, y, String(amount), crit ? '#FFCD75' : '#F4F4F4');
  addFx(crit ? 'crit' : 'hit', x - (crit?24:16), y - (crit?24:16),
        crit?48:32, crit?48:32);
}

// ---------- 主循环
let last = 0;
function loop(ts){
  if (!last) last = ts;
  let dt = Math.min(0.05, (ts - last) / 1000);
  last = ts;
  update(dt);
  render();
  requestAnimationFrame(loop);
}

function update(dt){
  elapsed += dt;
  fireT += dt;
  if (fireT > 1/12){ fireT = 0; fireIdx = (fireIdx + 1) % 12; }

  // 生成敌人
  spawnT -= dt;
  if (spawnT <= 0 && enemies.length < 5){
    spawnEnemy();
    spawnT = Math.max(0.9, 2.1 - elapsed * 0.02);
  }

  // 队伍自动普攻
  for (const p of party){
    if (p.hp <= 0) continue;
    p.cd -= dt;
    if (p.atkAnim >= 0){
      p.atkAnim += dt * 12;
      if (p.atkAnim >= 6) p.atkAnim = -1;
    }
    if (p.cd <= 0){
      // 找最近的敌人
      const alive = enemies.filter(e => e.hp > 0).sort((a,b) => a.x - b.x);
      if (alive.length && alive[0].x < 420){
        const tgt = alive[0];
        const crit = Math.random() < 0.18;
        const dmg = Math.round(p.atk * (crit ? 2.0 : 1.0) * (0.9 + Math.random()*0.2));
        tgt.hp -= dmg;
        tgt.hurtT = 0.18;
        p.cd = p.cdMax;
        p.atkAnim = 0;
        damage(dmg, tgt.x + tgt.cw*0.3, GROUND - tgt.ch*0.55, crit);
        if (tgt.hp <= 0){
          tgt.state = 'death'; tgt.t = 0;
          gold += tgt.gold; kills++;
          addFx('burst', tgt.x + tgt.cw/2 - 24, GROUND - tgt.ch*0.6 - 24, 48, 48, 0.7);
        }
      }
    }
  }

  // 敌人行为
  for (const e of enemies){
    e.t += dt;
    if (e.hurtT > 0) e.hurtT -= dt;
    if (e.state === 'move'){
      e.x -= e.spd * dt;
      e.anim = Math.floor(e.t * 8) % 4;
      if (e.x < 210){
        e.state = 'attack'; e.t = 0;
      }
    } else if (e.state === 'attack'){
      if (e.t > 1.4){
        e.t = 0;
        // 打最靠前的队员
        const target = party.filter(p => p.hp > 0)[0] || party[0];
        const dmg = Math.round(e.atk * (0.85 + Math.random()*0.3));
        target.hp = Math.max(0, target.hp - dmg);
        popup(target.x + 20, GROUND - 70, '-' + dmg, '#EF7D57');
        addFx('hit', target.x + 10, GROUND - 64, 32, 32);
      }
    } else if (e.state === 'death'){
      e.anim = Math.min(7, Math.floor(e.t * 10));
      if (e.t > 0.9) e.dead = true;
    }
    if (e.state === 'attack') e.anim = Math.floor(e.t * 10) % 6;
  }
  enemies = enemies.filter(e => !e.dead);

  // 特效与飘字
  for (const f of fx) f.t += dt;
  fx = fx.filter(f => f.t < f.life);
  for (const p of pops){ p.t += dt; p.y -= dt * 26; }
  pops = pops.filter(p => p.t < 1.0);

  if (msgT > 0) msgT -= dt;
}

function render(){
  ctx.setTransform(1,0,0,1,0,0);
  ctx.imageSmoothingEnabled = false;
  ctx.clearRect(0,0,cv.width,cv.height);
  ctx.scale(SC, SC);

  // 背景
  if (img.bg) ctx.drawImage(img.bg, 0, 0, LW, LH);

  // 篝火动态光
  ctx.save();
  ctx.globalCompositeOperation = 'lighter';
  const fy = GROUND - 40;
  const g = ctx.createRadialGradient(FIRE_X+24, fy, 4, FIRE_X+24, fy, 110);
  g.addColorStop(0, 'rgba(255,205,117,0.22)');
  g.addColorStop(0.5, 'rgba(239,125,87,0.10)');
  g.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = g;
  ctx.fillRect(FIRE_X-100, fy-110, 260, 240);
  ctx.restore();

  // 篝火
  drawCell('fire', fireIdx, FIRE_X, GROUND - 62, 48, 64, false);

  // 敌人（在队伍后方一点绘制）
  for (const e of enemies){
    const act = e.state === 'death' ? 'death' : (e.state === 'attack' ? 'attack' : 'move');
    drawCell(`e_${e.type}_${act}`, e.anim,
             e.x, e.y - e.ch + 4, e.cw, e.ch, false);
    // 血条
    if (e.hp > 0 && e.state !== 'death'){
      const bw = e.cw * 0.7, bh = 3;
      const bx = e.x + (e.cw - bw)/2, by = e.y - e.ch - 6;
      ctx.fillStyle = 'rgba(10,12,19,.85)';
      ctx.fillRect(bx-1, by-1, bw+2, bh+2);
      ctx.fillStyle = '#B13E53';
      ctx.fillRect(bx, by, bw * Math.max(0, e.hp/e.maxhp), bh);
    }
  }

  // 队伍
  for (const p of party){
    const act = p.atkAnim >= 0 ? 'attack' : 'idle';
    const idx = p.atkAnim >= 0 ? Math.min(5, Math.floor(p.atkAnim)) : Math.floor(elapsed*6)%6;
    const alpha = p.hp > 0 ? 1 : 0.35;
    drawCell(`c_${p.cls}_${act}`, idx, p.x, GROUND - 45, CH, CH, false, alpha);
    // 头顶血条
    const bw = 26, bh = 2.5, bx = p.x + 11, by = GROUND - 56;
    ctx.fillStyle = 'rgba(10,12,19,.8)';
    ctx.fillRect(bx-1, by-1, bw+2, bh+2);
    ctx.fillStyle = p.hp > p.maxhp*0.35 ? '#38B764' : '#EF7D57';
    ctx.fillRect(bx, by, bw * Math.max(0, p.hp/p.maxhp), bh);
  }

  // 特效（加色）
  ctx.save();
  ctx.globalCompositeOperation = 'lighter';
  for (const f of fx){
    const cw = FXCELL[f.key];
    const idx = Math.min(FXFRAMES[f.key]-1, Math.floor(f.t / f.life * FXFRAMES[f.key]));
    drawCell('fx_' + f.key, idx, f.x, f.y, cw, cw, false, 0.95);
  }
  ctx.restore();

  // 伤害数字
  ctx.font = 'bold 9px "PingFang SC",monospace';
  ctx.textAlign = 'center';
  for (const p of pops){
    ctx.globalAlpha = Math.max(0, 1 - p.t*1.2);
    ctx.fillStyle = '#0A0C13';
    ctx.fillText(p.text, p.x+1, p.y+1);
    ctx.fillStyle = p.color;
    ctx.fillText(p.text, p.x, p.y);
  }
  ctx.globalAlpha = 1;
  ctx.textAlign = 'left';

  // HUD
  ctx.font = 'bold 10px "PingFang SC",monospace';
  ctx.fillStyle = 'rgba(10,12,19,.72)';
  ctx.fillRect(8, 8, 150, 34);
  ctx.fillStyle = '#FFCD75';
  ctx.fillText('金币 ' + gold, 16, 22);
  ctx.fillStyle = '#94B0C2';
  ctx.fillText('击杀 ' + kills + '　用时 ' + Math.floor(elapsed) + 's', 16, 36);

  // 技能提示
  if (msgT > 0){
    ctx.globalAlpha = Math.min(1, msgT*2);
    ctx.font = 'bold 14px "PingFang SC",monospace';
    ctx.textAlign = 'center';
    ctx.fillStyle = '#FFCD75';
    ctx.fillText(msg, LW/2, 60);
    ctx.textAlign = 'left';
    ctx.globalAlpha = 1;
  }
}

// ---------- 技能（手动）
let skillCd = 0;
function castSkill(){
  if (skillCd > 0) return;
  skillCd = 3.0;
  const alive = enemies.filter(e => e.hp > 0).sort((a,b) => a.x - b.x);
  if (!alive.length){ msg = '没有目标'; msgT = 1.0; return; }
  msg = '提灯冲击！'; msgT = 1.2;
  for (const e of alive.slice(0, 3)){
    const dmg = 34 + Math.floor(Math.random()*14);
    e.hp -= dmg;
    e.hurtT = 0.2;
    addFx('slash', e.x - 8, e.y - e.ch + 2, 64, 64, 0.45);
    damage(dmg, e.x + e.cw*0.3, GROUND - e.ch*0.6, true);
    if (e.hp <= 0 && e.state !== 'death'){
      e.state = 'death'; e.t = 0; gold += e.gold; kills++;
      addFx('burst', e.x + e.cw/2 - 24, GROUND - e.ch*0.6 - 24, 48, 48, 0.7);
    }
  }
  // 角色统一做技能动作
  for (const p of party) if (p.hp > 0) p.atkAnim = 0;
}

cv.addEventListener('pointerdown', castSkill);
window.addEventListener('keydown', e => {
  if (e.code === 'Space'){ e.preventDefault(); castSkill(); }
});

// 技能冷却在 update 里递减
const _update = update;
update = function(dt){ if (skillCd > 0) skillCd -= dt; _update(dt); };

loadAll(() => {
  requestAnimationFrame(loop);
});
</script>
</body>
</html>
"""


def build(asset_dir: str, out_path: str):
    A = collect_assets(asset_dir)
    html = (HTML_TEMPLATE
            .replace("__ASSETS__", json.dumps(A, separators=(",", ":")))
            .replace("__W__", str(W)).replace("__H2__", str(H * SCALE))
            .replace("__W2__", str(W * SCALE))
            .replace("__H__", str(H)).replace("__SCALE__", str(SCALE))
            .replace("__GROUND__", str(GROUND))
            .replace("__FIREX__", str(FIRE_X)))
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    return out_path


if __name__ == "__main__":
    d = sys.argv[1] if len(sys.argv) > 1 else "assets/lookdev"
    out = os.path.join(d, "demo_battle.html")
    p = build(d, out)
    size = os.path.getsize(p) / 1024
    print(f"built {p}  ({size:.0f} KB)")