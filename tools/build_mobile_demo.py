# -*- coding: utf-8 -*-
"""
build_mobile_demo.py — 移动端竖屏可跑 demo（v2：挂机循环做实）

相比 v1 的改动
  * 挂机产出按 GDD 4.3 公式真实计算，不再是写死的 +3/秒
  * 五项升级真实生效（加柴/石墙/灯柱/柴仓/火种）
  * 火焰等级联动画面（L1-10 → 篝火 4 档外观 + 光晕半径）
  * 木材真实燃烧，烧完火焰降为余烬（产出 ×0.2）
  * 爆燃：火焰闪烁时点击获得倍率
  * 存档（localStorage）+ 离线结算

内部逻辑分辨率 360×720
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
import gen_arena

LW, LH = 360, 720
BAND_Y = 52
BAND_H = 360
GROUND = BAND_Y + 300
CROP_X = 120
FIRE_WORLD_X = 150

# ---- 数值常量（与 data/数值表.xlsx 一致，GDD 4.3 / 4.6）
F_WARMTH_A = 0.8          # 暖意 = A × L^B
F_WARMTH_B = 1.15
F_BURN = 0.15             # 柴耗 = C × L × (1 - 石墙减免)
F_GATHER = 0.35           # 拾柴 = G × (1 + 0.25 × (柴仓-1))
F_GATHER_STEP = 0.25
F_CAP = 200.0             # 容量 = 200 × 1.55^(柴仓-1)
F_CAP_STEP = 1.55
F_COST = 1.18             # 升级成本 = Base × 1.18^(n-1)
F_OFFLINE_MAX = 12 * 3600  # 离线封顶 12 小时
EMBER_FACTOR = 0.2        # 柴烧完后的余烬产出倍率

UP_BASE = {"flame": 50, "wall": 40, "beacon": 60, "store": 45, "ember": 80}
UP_CAP = {"flame": 10, "wall": 8, "beacon": 10, "store": 10, "ember": 8}
UP_NAME = {"flame": "加柴", "wall": "石墙", "beacon": "灯柱", "store": "柴仓", "ember": "火种"}


# ------------------------------------------------------------------ 背景烘焙

def bake_portrait_bg() -> Canvas:
    far, mid, near, fore = gen_bg.far_layer(), gen_bg.mid_layer(), \
        gen_bg.near_layer(), gen_bg.fore_layer()
    c = Canvas(LW, LH)
    c.fill(hx("#080A12"))
    top = GROUND - 300
    for layer in (far, mid, near, fore):
        c.blit(layer.sub(CROP_X, 0, LW, layer.h), 0, top)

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

    # 战斗场景专用背景：台面平台
    arena = gen_arena.draw_arena()
    tmp2 = os.path.join(outdir, "_arena.png")
    arena.save(tmp2, 1)
    A["arena"] = data_uri(tmp2)
    os.remove(tmp2)

    for cls in ("guard", "lantern", "blade", "spark"):
        for act in ("idle", "attack", "death", "hurt"):
            A[f"c_{cls}_{act}"] = data_uri(
                os.path.join(asset_dir, f"char_{cls}_{act}.png"))
    for name in ("ash_rat", "ember_hound"):
        for act in ("move", "attack", "death"):
            A[f"e_{name}_{act}"] = data_uri(
                os.path.join(asset_dir, f"enemy_{name}_{act}.png"))
    for lv in (1, 2, 3, 4):
        A[f"fire{lv}"] = data_uri(os.path.join(asset_dir, f"fire_lv{lv}.png"))
    for act in ("idle", "move", "attack", "death"):
        A[f"boss_{act}"] = data_uri(
            os.path.join(asset_dir, f"boss_emberwood_{act}.png"))
    for tk in ("refugee","scavenger","bard","veteran","faceless"):
        A[f"tv_{tk}"] = data_uri(os.path.join(asset_dir, f"traveler_{tk}_idle.png"))
    for wst in ("full", "crack1", "crack2", "rubble", "crenel"):
        A[f"wall_{wst}"] = data_uri(os.path.join(asset_dir, f"wall_{wst}.png"))
    for tk in ("refugee","scavenger","bard","veteran","faceless"):
        A[f"tv_{tk}"] = data_uri(os.path.join(asset_dir, f"traveler_{tk}_idle.png"))
    for wst in ("full", "crack1", "crack2", "rubble", "crenel"):
        A[f"wall_{wst}"] = data_uri(os.path.join(asset_dir, f"wall_{wst}.png"))
    for fx in ("slash", "hit", "crit", "burst", "levelup", "flare",
             "wallfix", "wallshatter"):
        A[f"fx_{fx}"] = data_uri(os.path.join(asset_dir, f"fx_{fx}.png"))
    return A


HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<title>长夜 · 移动端原型 v2</title>
<style>
  *{margin:0;padding:0;box-sizing:border-box;-webkit-tap-highlight-color:transparent;
    user-select:none;-webkit-touch-callout:none}
  html,body{height:100%;background:#05060A;overflow:hidden;touch-action:none;
    font-family:-apple-system,"PingFang SC",sans-serif}
  #stage{position:fixed;inset:0;display:flex;align-items:center;justify-content:center}
  canvas{image-rendering:pixelated;image-rendering:crisp-edges;display:block}
</style>
</head>
<body><div id="stage"><canvas id="cv"></canvas></div>
<script>
const ASSETS = __ASSETS__;
const LW=__LW__, LH=__LH__, BAND_Y=__BANDY__, BAND_H=__BANDH__, GROUND=__GROUND__;
const FIRE_X=__FIREX__;

// ---- 数值常量（与数值表一致）
const F_WA=__FWA__, F_WB=__FWB__, F_BURN=__FBURN__, F_GATH=__FGATH__,
      F_GSTEP=__FGSTEP__, F_CAP=__FCAP__, F_CSTEP=__FCSTEP__, F_COST=__FCOST__,
      EMBER_FACTOR=__EMBER__, OFFLINE_MAX=__OFFMAX__;
const UP_BASE={flame:50,wall:40,beacon:60,store:45,ember:80};
const UP_CAP={flame:10,wall:8,beacon:10,store:10,ember:8};
const UP_KEYS=['flame','wall','beacon','store','ember'];
const UP_NAME={flame:'加柴',wall:'城墙',beacon:'灯柱',store:'柴仓',ember:'火种'};

const cv=document.getElementById('cv'), ctx=cv.getContext('2d');
let SC=2;
function fit(){
  const vw=innerWidth, vh=innerHeight, dpr=Math.min(devicePixelRatio||1,3);
  const s=Math.min(vw/LW, vh/LH);
  SC=Math.max(1, Math.floor(s*dpr));
  cv.width=LW*SC; cv.height=LH*SC;
  cv.style.width=(LW*s)+'px'; cv.style.height=(LH*s)+'px';
  ctx.imageSmoothingEnabled=false;
}
addEventListener('resize',fit);
addEventListener('orientationchange',()=>setTimeout(fit,120));

const img={}; let loaded=0,total=0;
for(const k in ASSETS) total++;
function loadAll(cb){
  for(const k in ASSETS){
    const im=new Image();
    im.onload=()=>{ if(++loaded===total) cb(); };
    im.src=ASSETS[k]; img[k]=im;
  }
}
function cell(key,idx,x,y,cw,ch,flip,alpha){
  const s=img[key]; if(!s||!s.complete) return;
  ctx.save();
  if(alpha!==undefined) ctx.globalAlpha=alpha;
  if(flip){ctx.translate(x+cw,y);ctx.scale(-1,1);
    ctx.drawImage(s,idx*cw,0,cw,ch,0,0,cw,ch);}
  else ctx.drawImage(s,idx*cw,0,cw,ch,x,y,cw,ch);
  ctx.restore();
}

// ================= 存档与状态 =================
const SAVE_KEY='longnight_demo_v2';
const S={
  flame:1, wall:1, beacon:1, store:1, ember:1,
  warmth:0, wood:120, gold:0,
  lastSave:Date.now(), totalWarmth:0, bestWave:0, playTime:0,
};
function loadSave(){
  try{
    const raw=localStorage.getItem(SAVE_KEY);
    if(raw){ const o=JSON.parse(raw); Object.assign(S,o); return true; }
  }catch(e){}
  return false;
}
function save(){
  S.lastSave=Date.now();
  try{ localStorage.setItem(SAVE_KEY, JSON.stringify(S)); }catch(e){}
}

// ================= 公式（GDD 4.3 / 4.6）=================
const FM={
  warmthRate: () => F_WA * Math.pow(S.flame, F_WB),
  burnRate:   () => F_BURN * S.flame,        // 石墙已改为城墙属性，不再减柴耗
  gatherRate: () => F_GATH * (1 + F_GSTEP*(S.store-1)),
  cap:        () => F_CAP * Math.pow(F_CSTEP, S.store-1),
  flareMult:  () => 2.5 + 0.5*S.ember,
  upgradeCost:(k) => Math.round(UP_BASE[k] * Math.pow(F_COST, S[k]-1)),
  lightRadius:() => (3 + 0.9*S.flame) * 14,   // 格 → px
  fireTier:   () => S.flame<=3?1 : S.flame<=5?2 : S.flame<=8?3 : 4,
};

// ================= 游戏状态 =================
let mode='camp';                 // camp | battle | result | offline
let S_state='ok';                // ok | ember（柴烧完）
let enemies=[],fx=[],pops=[],
    fireT=0,fireIdx=0,
    wave=1,kills=0,runGold=0,spawnT=0,battleT=0,
    skillCd=0,hint='',hintT=0,elapsed=0,
    flareWin=0,flareT=0,flareReady=0,
    acc={warm:0,wood:0,burn:0},
    offlineReport=null;

const CLASSES=['guard','lantern','blade','spark'];
// 队形：前排 2 人踩地平线，后排 2 人抬高 20px 并压暗，形成纵深
// back:true 的画在后面且更暗（空气透视），不缩放（像素画非整数缩放会糊）
// 角色站位：x + 脚底相对台面前缘的偏移（dy 越负=越靠后=越远）
// 角色竖向排列（微斜列）：x 相近，脚底 y 递进 = 纵深
const PARTY_XS=[44,54,64,74];
const PARTY_FEET=[238,278,316,350];
// 营地：四人并排站在营地地面线上；战斗：竖排（脚底 y = 纵深）
const CAMP_FEET = 348;
function partyFeetY(i){
  return (typeof mode!=='undefined' && mode!=='camp') ? PARTY_FEET[i] : CAMP_FEET;
}
const CAMP_XS=[46,92,138,184];   // 营地：横向排开围着火堆
function partyX(i){
  return (typeof mode!=='undefined' && mode!=='camp') ? PARTY_XS[i] : CAMP_XS[i];
}
const DRAW_ORDER=[1,3,0,2];   // 先画后排，再画前排
// 角色不再有血量（守城只守墙）：只保留攻击与动作状态
const party=[
  {cls:'guard',  atk:9, cd:0, cdMax:1.15, anim:-1},
  {cls:'lantern',atk:6, cd:0, cdMax:1.35, anim:-1},
  {cls:'blade',  atk:14,cd:0, cdMax:0.95, anim:-1},
  {cls:'spark',  atk:11,cd:0, cdMax:1.05, anim:-1},
];
// ---- 守城参数（D-08 定案）
const WALL_SEG_N=2, WALL_SEG_W=32, WALL_H=148;
const WALL_X=130;                       // 城墙左缘（左移，给怪物腾出 166px）
// 台面在屏幕上的范围：arena 图内 backY=214 / frontY=292，贴到 BAND_Y=52
const ARENA_BACK_Y = BAND_Y + 150;      // 202
const ARENA_FRONT_Y = BAND_Y + 300;     // 352
const WALL_BASE_Y = ARENA_FRONT_Y - 24; // 城墙站在台面中前段 (328)
const WALL_BASE_HP=1000;
const WALL_DMG={ash_rat:20, twig_walker:25, ember_hound:45, tree_shade:50, boss:120};
const EDEF={ash_rat:{hp:34,atk:5,spd:58,cw:48,ch:48,gold:3},
            ember_hound:{hp:110,atk:11,spd:38,cw:64,ch:64,gold:9},
            boss:{hp:900,atk:16,spd:46,cw:128,ch:128,gold:80}};
const BOSS_ANIM={idle:6,move:6,attack:8,death:10};
const DUNGEON_WAVES=3;         // 副本：3 波小怪后出 Boss
const FXN={slash:5,hit:4,crit:6,burst:8,levelup:12,flare:10,wallfix:10,wallshatter:10};
const FXC={slash:64,hit:32,crit:48,burst:48,levelup:64,flare:64,wallfix:128,wallshatter:64};

function popup(x,y,t,c){
  // 防重叠：若附近已有飘字，向上错开
  let dy=0;
  for(const q of pops){ if(Math.abs(q.x-x)<22 && Math.abs(q.y-y-dy)<9) dy-=11; }
  pops.push({x:Math.max(14,Math.min(LW-14,x+(Math.random()-0.5)*8)),
             y:y-dy-(Math.random()*4),text:t,color:c,life:0});
}
function addFx(k,x,y,life){fx.push({k,x,y,t:0,life:life||0.45});}
function say(t){hint=t;hintT=1.6;}

// ================= 离线结算 =================
function settleOffline(){
  const now=Date.now();
  const dt=Math.min(OFFLINE_MAX, Math.max(0,(now-S.lastSave)/1000));
  if(dt<60) return null;
  const gather=FM.gatherRate()*dt;
  const capRoom=FM.cap()-S.wood;
  const gathered=Math.min(gather, Math.max(0,capRoom));
  const burn=FM.burnRate()*dt;
  const available=S.wood+gathered;
  const burned=Math.min(burn, available);
  const emberTime= burn>available ? (burn-available)/FM.burnRate() : 0;
  const okTime=dt-emberTime;
  const warm=FM.warmthRate()*okTime + FM.warmthRate()*EMBER_FACTOR*emberTime;
  S.wood=Math.max(0, available-burned);
  S.warmth+=warm; S.totalWarmth+=warm;
  return {seconds:Math.round(dt), wood:Math.round(gathered),
          warm:Math.round(warm), woodLeft:Math.round(S.wood),
          ember:emberTime>1};
}

// ================= 挂机刻 =================
let lastTick=0;
function idleTick(dt){
  S.playTime+=dt;
  const burning = S.wood>0;
  S_state = burning ? 'ok' : 'ember';
  const mult = burning ? 1 : EMBER_FACTOR;
  const flareOn = flareT>0;
  const flareMul = flareOn ? FM.flareMult() : 1;

  // 产出
  const w=FM.warmthRate()*mult*flareMul*dt;
  S.warmth+=w; S.totalWarmth+=w;
  // 烧柴
  if(burning){
    const b=FM.burnRate()*dt;
    S.wood=Math.max(0,S.wood-b);
  }
  // 拾柴
  S.wood=Math.min(FM.cap(), S.wood + FM.gatherRate()*dt);

  if(btnFlash){ btnFlash.t-=dt; if(btnFlash.t<=0) btnFlash=null; }
  if(flareT>0) flareT-=dt;
  flareReady-=dt;
  if(flareReady<=0 && flareT<=0){
    flareWin=3.0;                    // 闪烁窗口 3 秒
    flareReady=10+Math.random()*6;
  }
  if(flareWin>0) flareWin-=dt;
}

function tryFlare(){
  if(flareWin>0 && flareT<=0){
    flareT=10;
    flareWin=0;
    say('爆燃！产出 ×'+FM.flareMult().toFixed(1));
    return true;
  }
  return false;
}

// ================= 升级 =================
function canPay(k){ return S.warmth>=FM.upgradeCost(k) && S[k]<UP_CAP[k]; }
function buy(k){
  if(S[k]>=UP_CAP[k]){ say(UP_NAME[k]+' 已满级'); return false; }
  const cost=FM.upgradeCost(k);
  if(S.warmth<cost){ say('暖意不足（需 '+cost+'）'); return false; }
  S.warmth-=cost; S[k]++;
  btnFlash={i:UP_KEYS.indexOf(k), t:0.45};
  say(UP_NAME[k]+' → Lv'+S[k]);
  save();
  return true;
}

// ================= 战斗 =================
let battleKind='expedition';   // expedition | dungeon
let bossSpawned=false, bossRef=null, victory=false, battleEnded=false;
// 城墙状态
let wall={hp:WALL_BASE_HP, maxhp:WALL_BASE_HP, broken:false,
          shield:0,           // 庇护剩余秒数
          hitFlash:[0,0,0],   // 每段受击闪白剩余
          repairT:0};         // 修墙动画计时
function wallMaxHp(){
  // 石墙等级 → 耐久上限（+15%/级）
  return Math.round(WALL_BASE_HP * (1 + 0.15*(S.wall-1)));
}
function wallDmgReduce(){
  // 石墙等级 → 减伤（-5%/级，上限 -60%）
  return Math.min(0.6, 0.05*(S.wall-1));
}
function wallSegStates(){
  // 2 段墙：整墙一个血池，右段（靠怪物侧）先坏，共 4 档可辨
  if(wall.broken) return [3,3];
  const r=wall.hp/wall.maxhp;
  if(r>=0.85) return [0,0];   // 完好
  if(r>=0.60) return [0,1];   // 右段轻损
  if(r>=0.35) return [1,2];   // 左轻 右重
  if(r>=0.15) return [2,2];   // 双侧重损
  return [2,3];               // 左重 右残
}
function damageWall(amount){
  if(wall.broken) return 0;
  if(wall.shield>0) return 0;            // 庇护：完全免伤
  const real=Math.max(1, Math.round(amount*(1-wallDmgReduce())));
  wall.hp=Math.max(0, wall.hp-real);
  // 受击闪白：固定最右段（怪都在右侧打墙）
  const idx=WALL_SEG_N-1;
  wall.hitFlash[idx]=0.12;
  // 碎石粒子
  for(let k=0;k<4;k++){
    fx.push({k:'debris', x:WALL_X+(idx+0.5)*WALL_SEG_W+ (Math.random()-0.5)*10,
             y:WALL_BASE_Y-WALL_H*0.55, t:0, life:0.5,
             vx:(Math.random()-0.5)*40, vy:-Math.random()*40-10});
  }
  if(wall.hp<=0 && !wall.broken){
    wall.broken=true;
    addFx('wallshatter', WALL_X+WALL_SEG_W*1.5, WALL_BASE_Y-WALL_H*0.55, 0.55);
    say('城墙被攻破了！');
    shakeT=0.3;
    // 正在砸墙的敌人立刻转为向角色推进
    for(const en of enemies){
      if(en.state==='attack_wall'){ en.state='move'; en.t=0; }
    }
  }
  return real;
}
function repairWall(ratio){
  if(wall.broken) return;
  const target=Math.min(wall.maxhp, wall.hp+wall.maxhp*ratio);
  // 不瞬间跳变：记录目标值，由 update 里的 repairT 逐帧补上去
  wall.repairTarget=target;
  wall.repairT=0.45;
  addFx('wallfix', WALL_X+WALL_SEG_W*1.2, WALL_BASE_Y-WALL_H*0.5, 0.55);
}

function startBattle(kind){
  battleKind=kind||'expedition';
  mode='battle'; enemies=[];fx=[];pops=[];
  wave=1;kills=0;runGold=0;battleT=0;spawnT=0.4;lastWaveKills=0;
  bossSpawned=false;bossRef=null;victory=false;battleEnded=false;
  for(const p of party){p.cd=0;p.anim=-1;}
  atkBuffT=0; atkBuffMul=1;
  const wmax = battleKind==='endless'
      ? Math.max(200, Math.round(wallMaxHp()*0.7))   // 无尽：墙更薄
      : wallMaxHp();
  wall={hp:wmax, maxhp:wmax, broken:false, shield:0,
        hitFlash:[0,0], repairT:0};
  say(battleKind==='dungeon'?'攻打据点':'远征开始');
}

function spawnBoss(){
  const d=EDEF.boss;
  const b={type:'boss',cw:128,ch:128,spd:d.spd,atk:d.atk,gold:d.gold,feetY:GROUND,
    hp:d.hp,maxhp:d.hp,x:356,y:GROUND,state:'move',t:0,anim:0,hurt:0,
    phase:1,roar:1.0};
  enemies.push(b); bossRef=b; bossSpawned=true;
  say('焚木巨像 现身！');
}
function endBattle(wiped){
  mode='result';
  S.bestWave=Math.max(S.bestWave,wave);
  if(!wiped && battleKind==='dungeon'){
    victory=true;
    S.unlocked=Math.max(S.unlocked||1,2);   // 通关据点 → 解锁环带二
  }
  save();
  result={wiped,victory,dungeon:battleKind==='dungeon',
    wave,kills,gold:runGold,time:Math.round(battleT)};
}
let result=null;
function backToCamp(){
  mode='camp';enemies=[];fx=[];pops=[];
  for(const p of party){p.anim=-1;}
}
// ================= 调试模式 =================
const dbg={open:false, speed:1};
let codexOpen=false, codexPage=0;
const DBG_BTNS=[
  {label:'暖意+1k',  act:()=>{S.warmth+=1000;}},
  {label:'暖意+10万',act:()=>{S.warmth+=100000;}},
  {label:'暖意归零', act:()=>{S.warmth=0;}},
  {label:'木材加满', act:()=>{S.wood=FM.cap();}},
  {label:'木材清空', act:()=>{S.wood=0;}},
  {label:'金币+1k',  act:()=>{S.gold+=1000;}},
  {label:'全升级+1', act:()=>{UP_KEYS.forEach(k=>{if(S[k]<UP_CAP[k])S[k]++;});}},
  {label:'全部满级', act:()=>{UP_KEYS.forEach(k=>{S[k]=UP_CAP[k];});}},
  {label:'速度×1',   act:()=>{dbg.speed=1;}},
  {label:'速度×5',   act:()=>{dbg.speed=5;}},
  {label:'速度×20',  act:()=>{dbg.speed=20;}},
  {label:'触发爆燃', act:()=>{flareWin=3;flareT=0;tryFlare();}},
  {label:'直奔Boss', act:()=>{startBattle('dungeon');wave=DUNGEON_WAVES+1;enemies.length=0;kills=1;}},
  {label:'离线1h',   act:()=>{S.lastSave=Date.now()-3600e3;offlineReport=settleOffline();mode='offline';}},
  {label:'离线8h',   act:()=>{S.lastSave=Date.now()-8*3600e3;offlineReport=settleOffline();mode='offline';}},
  {label:'重置存档', act:()=>{localStorage.removeItem(SAVE_KEY);location.reload();}},
];
let DBG_POS=[], DBG_TOGGLE=null;
function syncDbgRefs(){}

let skillCdBase=0;
let atkBuffT=0, atkBuffMul=1;
let shakeT=0;   // 破墙屏震
let lastWaveKills=0;

// ---- 旅人系统（GDD 第 9 章，让「灯柱」升级有实际效果）
const TRAVELERS=[
  {k:'refugee', name:'逃难者', wood:[5,10], gold:[10,20],
   msg:'往北走三里，有片烧焦的林子。别去。那里的树会看着你。'},
  {k:'scavenger', name:'拾荒人', wood:[10,18], gold:[8,16],
   msg:'东边的废墟底下还埋着东西，就是不太干净。'},
  {k:'bard', name:'游吟者', wood:[0,0], gold:[25,45],
   msg:'长夜之前，这里是有太阳的。歌里是这么唱的。'},
  {k:'veteran', name:'老兵', wood:[6,12], gold:[15,30],
   msg:'深渊边上别久留。我这条胳膊，就是在那儿丢的。'},
  {k:'faceless', name:'无面者', wood:[20,30], gold:[40,70],
   msg:'……（它什么都没有说。）'},
];
let traveler=null;         // 当前到访的旅人
let travelerT=0;           // 剩余停留时间
let travelerCd=45;         // 下次到访倒计时（秒）
let travelerLog=[];        // 已收集的留言

function travelerInterval(){
  // 灯柱每级 -12%，下限 25 秒
  return Math.max(25, 90 * Math.pow(0.88, S.beacon-1));
}
function spawnTraveler(){
  const t=TRAVELERS[Math.floor(Math.random()*TRAVELERS.length)];
  const w=Math.round(t.wood[0]+Math.random()*(t.wood[1]-t.wood[0]));
  const g=Math.round(t.gold[0]+Math.random()*(t.gold[1]-t.gold[0]));
  traveler={...t, wood:w, gold:g};
  travelerT=30;
  travelerLog.push(t.msg);
  say(t.name+' 来到火边');
}
function claimTraveler(){
  if(!traveler) return;
  S.wood=Math.min(FM.cap(), S.wood+traveler.wood);
  S.gold+=traveler.gold;
  say(traveler.name+' 留下 '+traveler.wood+' 柴 / '+traveler.gold+' 金币');
  traveler=null; travelerT=0;
  travelerCd=travelerInterval();
  save();
}
let btnFlash=null;   // 升级按钮的短暂高亮反馈
function spawn(){
  const elite=wave>=3&&Math.random()<0.4;
  const type=elite?'ember_hound':'ash_rat';
  const d=EDEF[type], sc=1+(wave-1)*0.30;
  enemies.push({type,cw:d.cw,ch:d.ch,spd:d.spd,atk:d.atk,gold:d.gold,
    hp:d.hp*sc,maxhp:d.hp*sc,x:360+d.cw*0.5,
    feetY: ARENA_FRONT_Y - 4 - Math.random()*26,   // 脚底落在台面上（随机纵深）
    state:'move',t:0,anim:0,hurt:0});
}
function castSkill(i){
  if(skillCd>0){say('冷却中');return;}
  const alive=enemies.filter(e=>e.hp>0).sort((a,b)=>a.x-b.x);
  skillCd=[2.2,2.8,3.2,4.0][i];
  const NAME=['断燃斩','燃灯','庇护','提灯冲击'];
  say(NAME[i]+'！');
  for(const p of party) p.anim=0;

  // --- 0 断燃斩：纯单体伤害（D-08d 保持纯输出）
  if(i===0){
    if(!alive.length){say('没有目标');return;}
    const e=alive[0];
    const dmg=80+Math.floor(Math.random()*16);
    e.hp-=dmg; e.hurt=0.2;
    addFx('slash', e.x+e.cw*0.2, e.feetY-e.ch*0.85, 0.45);
    popup(e.x+e.cw*0.5, e.feetY-e.ch*0.7, dmg, '#FFCD75');
    killCheck(e);
    for(let k=0;k<2;k++)
      fx.push({k:'debris',x:e.x+e.cw/2,y:e.feetY-e.ch*0.5,t:0,life:0.4,
               vx:(Math.random()-0.5)*50,vy:-Math.random()*30-8});
    return;
  }

  // --- 1 燃灯：全队攻速提升 8 秒
  if(i===1){
    atkBuffT=8; atkBuffMul=1.4;
    say('全队攻速提升');
    for(let pi=0;pi<4;pi++){
      {
        // 小火星而不是大十字
        for(let k=0;k<5;k++){
          fx.push({k:'debris', x:partyX(pi)+24+(Math.random()-0.5)*18,
                   y:partyFeetY(pi)-46-Math.random()*10, t:0, life:0.6,
                   vx:(Math.random()-0.5)*20, vy:-Math.random()*30-10});
        }
      }
    }
    return;
  }

  // --- 2 庇护：城墙免伤 5 秒
  if(i===2){
    if(wall.broken){ say('城墙已破'); return; }
    wall.shield=5;
    addFx('crit', WALL_X+WALL_SEG_W*1.5, WALL_BASE_Y-WALL_H*0.6, 0.8);
    say('城墙获得庇护 5 秒');
    return;
  }

  // --- 3 提灯冲击：墙前敌人 80 伤害 + 修墙 8%（D-08d：给数值，不清怪）
  if(i===3){
    const targets=alive.filter(e=>e.x < WALL_X+WALL_SEG_N*WALL_SEG_W+70).slice(0,3);
    if(!targets.length && wall.broken){ say('没有目标'); return; }
    for(const e of targets){
      const dmg=80+Math.floor(Math.random()*10);
      e.hp-=dmg; e.hurt=0.2;
      addFx('slash', e.x+e.cw*0.2, e.feetY-e.ch*0.85, 0.45);
      popup(e.x+e.cw*0.5, e.feetY-e.ch*0.7, dmg, '#FFCD75');
      killCheck(e);
    }
    if(!wall.broken){ repairWall(0.08); say('修墙 +8%'); }
    return;
  }
}

function killCheck(e){
  if(e.hp<=0 && e.state!=='death'){
    e.state='death'; e.t=0; kills++; S.gold+=e.gold; runGold+=e.gold;
    addFx('burst', e.x+e.cw/2, e.feetY-e.ch*0.6, 0.7);
    if(e.type==='boss' && battleKind==='dungeon'){ }
  }
}

function update(dt){
  elapsed+=dt;
  fireT+=dt; if(fireT>1/12){fireT=0;fireIdx=(fireIdx+1)%12;}
  if(hintT>0) hintT-=dt;
  // 屏震/受击闪白等瞬时效果必须在这里衰减，否则 result/camp 提前 return 会永久卡住
  if(shakeT>0) shakeT-=dt;
  for(let i=0;i<wall.hitFlash.length;i++) if(wall.hitFlash[i]>0) wall.hitFlash[i]-=dt;
  if(mode==='offline') return;

  idleTick(dt*dbg.speed);             // 挂机产出（调试模式可加速）

  for(const p of party){ if(p.hurtT>0) p.hurtT-=dt; }
  if(mode==='camp'){
    // 旅人：到访 → 停留 30 秒 → 离开
    if(traveler){
      travelerT-=dt;
      if(travelerT<=0){ traveler=null; travelerCd=travelerInterval(); }
    }else{
      travelerCd-=dt;
      if(travelerCd<=0) spawnTraveler();
    }
    return;
  }
  if(mode!=='battle') return;

  battleT+=dt;
  if(skillCd>0) skillCd-=dt;
  spawnT-=dt;
  const aliveN=enemies.filter(e=>e.hp>0).length;
  if(battleKind==='dungeon'&&wave>DUNGEON_WAVES&&!bossSpawned&&aliveN===0){
    spawnBoss();
  }else if(spawnT<=0&&aliveN<4&&!(battleKind==='dungeon'&&wave>DUNGEON_WAVES)){
    spawn(); spawnT=Math.max(0.7,1.9-wave*0.08);
  }
  // 波数推进：每清除 4 只进一波，且只在「刚清完」那一刻触发一次
  const aliveNow=enemies.filter(e=>e.state!=='death').length;
  if(aliveNow===0 && kills>=wave*4 && lastWaveKills!==kills){
    lastWaveKills=kills; wave++;
    if(battleKind==='dungeon'&&wave===DUNGEON_WAVES+1) say('据点守卫出现');
  }

  for(const p of party){
    if(p.anim>=0){p.anim+=dt*12; if(p.anim>=6)p.anim=-1;}
    p.cd-=dt;
    if(p.cd<=0){
      const alive=enemies.filter(e=>e.hp>0).sort((a,b)=>a.x-b.x);
      if(alive.length&&alive[0].x+alive[0].cw<=362){
        const tgt=alive[0], crit=Math.random()<0.18;
        const dmg=Math.round(p.atk*(crit?2:1)*(0.9+Math.random()*0.2));
        tgt.hp-=dmg;tgt.hurt=0.18;p.cd=p.cdMax*(atkBuffT>0?1/atkBuffMul:1);p.anim=0;
        addFx(crit?'crit':'hit',tgt.x+tgt.cw*0.3,GROUND-tgt.ch*0.6,crit?0.5:0.33);
        popup(tgt.x+tgt.cw*0.5,GROUND-tgt.ch*0.75,dmg,crit?'#FFCD75':'#F4F4F4');
        if(tgt.hp<=0&&tgt.state!=='death'){
          tgt.state='death';tgt.t=0;kills++;S.gold+=tgt.gold;runGold+=tgt.gold;
          addFx('burst',tgt.x+tgt.cw/2,GROUND-tgt.ch*0.6,0.7);
        }
      }
    }
  }
  for(const e of enemies){
    e.t+=dt;
    if(e.hurt>0)e.hurt-=dt;

    // ---- Boss 专用 AI ----
    if(e.type==='boss'){
      // 二阶段判定：不受城墙状态影响
      if(e.phase===1 && e.hp < e.maxhp*0.5 && e.state!=='death'){
        e.phase=2; e.spd*=1.4; e.roar=1.0;
        say('焚木巨像 狂暴了！');
        addFx('crit', e.x+e.cw/2, e.feetY-70, 0.7);
      }
      // 城墙未破时，Boss 同样必须先砸墙（C1）
      if(!wall.broken && e.state!=='death'){
        if(e.roar>0){ e.roar-=dt; e.anim=Math.floor(e.t*6)%6; continue; }
        if(e.state==='move'){
          e.x-=e.spd*dt; e.anim=Math.floor(e.t*6)%6;
          if(e.x + e.cw >= WALL_X+WALL_SEG_N*WALL_SEG_W){ e.x = WALL_X+WALL_SEG_N*WALL_SEG_W - e.cw + 6;
            e.state='attack_wall'; e.t=0;
          }
        }else if(e.state==='attack_wall'){
          e.anim=Math.floor(e.t*7)%8;
          if(e.t>2.2){
            e.t=0;
            damageWall(WALL_DMG.boss);
            popup(WALL_X+WALL_SEG_W*1.5, WALL_BASE_Y-WALL_H*0.62, '-'+WALL_DMG.boss, '#B13E53');
            addFx('hit', WALL_X+WALL_SEG_W*1.5, WALL_BASE_Y-WALL_H*0.5, 0.35);
          }
        }
        continue;
      }
      if(wall.broken && e.state==='attack_wall'){ e.state='move'; e.t=0; }
      if(e.roar>0){ e.roar-=dt; e.anim=Math.floor(e.t*6)%6; continue; }
      if(e.state==='death'){
        e.anim=Math.min(9,Math.floor(e.t*7));
        if(e.t>1.2){ e.dead=true; endBattle(false); }
        continue;
      }
      if(e.state==='move'){
        e.x-=e.spd*dt; e.anim=Math.floor(e.t*6)%6;
        if(e.x<232){ e.state='attack'; e.t=0; }
      }else if(e.state==='attack'){
        e.anim=Math.floor(e.t*7)%8;
        const cd = e.phase===2?1.1:1.7;
        if(e.t>cd){
          e.t=0;
          {
            const alive=[0,1,2,3];
            // 群体震地：打所有人
            const hitAll = Math.random()<0.45;
            const tgtList = hitAll?alive:[alive[alive.length-1]];
            for(const tgt of tgtList){
              const dmg=Math.round(e.atk*(0.8+Math.random()*0.4)*(hitAll?0.65:1));
              tgt.hp=Math.max(0,tgt.hp-dmg);
              tgt.hurtT=0.22;
              const idx=party.indexOf(tgt);
              popup(partyX(idx)+24,partyFeetY(idx)-58,'-'+dmg,'#EF7D57');
              addFx('hit',partyX(idx)+24,GROUND-50,0.33);
              if(tgt.hp<=0)tgt.deathT=0;
            }
            if(hitAll){ addFx('crit',LW/2,GROUND-20,0.6); say('震地！'); }
          }
        }
      }
      continue;
    }

    // 城墙还在 → 走到墙前砸墙；墙破了 → 穿过去打角色
    const wallFrontX = WALL_X + WALL_SEG_N*WALL_SEG_W;   // 308
    if(e.state==='move'){
      e.x-=e.spd*dt; e.anim=Math.floor(e.t*8)%4;
      if(!wall.broken && e.x <= wallFrontX + 6){
        e.state='attack_wall'; e.t=0;
      }else if(wall.broken && e.x <= 280){
        e.state='attack'; e.t=0;
      }
    }else if(e.state==='attack_wall'){
      e.anim=Math.floor(e.t*10)%6;
      const cd = e.type==='boss' ? 2.2 : 1.4;
      if(e.t>cd){
        e.t=0;
        damageWall(WALL_DMG[e.type]||20);
        addFx('hit', WALL_X+(1.5)*WALL_SEG_W, WALL_BASE_Y-WALL_H*0.5, 0.3);
        popup(WALL_X+WALL_SEG_W*1.5, WALL_BASE_Y-WALL_H*0.62,
              '-'+(WALL_DMG[e.type]||20), '#B13E53');
      }
    }else if(e.state==='attack'){
      e.anim=Math.floor(e.t*10)%6;
      if(e.t>1.5){
        e.t=0;
        {
          const alive=[0,1,2,3];
          const tgt=alive[alive.length-1];
          const dmg=Math.round(e.atk*(0.85+Math.random()*0.3));
          tgt.hp=Math.max(0,tgt.hp-dmg);
          tgt.hurtT=0.22;
          const idx=party.indexOf(tgt);
          popup(partyX(idx)+24,partyFeetY(idx)-58,'-'+dmg,'#EF7D57');
          addFx('hit',partyX(idx)+24,partyFeetY(idx)-50,0.33);
          if(tgt.hp<=0)tgt.deathT=0;
        }
      }
    }else if(e.state==='death'){
      e.anim=Math.min(7,Math.floor(e.t*10));
      if(e.t>0.9)e.dead=true;
    }
  }
  enemies=enemies.filter(e=>!e.dead);

  // 失败条件：城墙已破 **且** 角色全灭（D-08b）
  // 城墙血量归零 = 立即失败（角色无血量）
  if(wall.hp<=0 && !battleEnded){ battleEnded=true; endBattle(true); }

  // 城墙状态衰减
  if(wall.shield>0) wall.shield-=dt;
  if(atkBuffT>0) atkBuffT-=dt;
  if(wall.repairT>0){
    wall.repairT-=dt;
    if(wall.repairTarget!==undefined && wall.hp<wall.repairTarget){
      const step=(wall.repairTarget-wall.hp)*Math.min(1,dt*8);
      wall.hp=Math.min(wall.repairTarget, wall.hp+Math.max(1,step));
    }
  }
  // 碎石粒子物理
  for(const f of fx) if(f.k==='debris'){ f.vy+=180*dt; f.x+=f.vx*dt; f.y+=f.vy*dt; }

  for(const f of fx) f.t+=dt;
  fx=fx.filter(f=>f.t<f.life);
  for(const p of pops) p.life+=dt;
  pops=pops.filter(p=>p.life<1.0);
}

// ================= 绘制 =================
function roundRect(x,y,w,h,r,fill,stroke,sw){
  ctx.beginPath();
  const rr=Math.min(r,w/2,h/2);
  ctx.moveTo(x+rr,y);
  ctx.arcTo(x+w,y,x+w,y+h,rr);ctx.arcTo(x+w,y+h,x,y+h,rr);
  ctx.arcTo(x,y+h,x,y,rr);ctx.arcTo(x,y,x+w,y,rr);
  ctx.closePath();
  if(fill){ctx.fillStyle=fill;ctx.fill();}
  if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=sw||1;ctx.stroke();}
}
function text(str,x,y,size,color,align,bold){
  ctx.font=(bold?'600 ':'')+size+'px -apple-system,"PingFang SC",sans-serif';
  ctx.fillStyle=color;ctx.textAlign=align||'left';ctx.textBaseline='middle';
  ctx.fillText(str,x,y);
}
function fmt(n){
  n=Math.floor(n);
  if(n>=1e6) return (n/1e6).toFixed(1)+'M';
  if(n>=1e4) return (n/1e3).toFixed(1)+'k';
  return String(n);
}

const BTN={upgrade:[],action:[],skill:[],resultBtn:[],fire:null};
function btnBoxes(){
  BTN.upgrade=[];BTN.action=[];BTN.skill=[];BTN.resultBtn=[];
  for(let i=0;i<5;i++){
    const w=58,gap=10,tot=5*w+4*gap;
    BTN.upgrade.push({x:(LW-tot)/2+i*(w+gap),y:428,w,h:64,i,
      act:()=>buy(UP_KEYS[i])});
  }
  const bw=152,bh=60,gx=16,gy=14;
  for(let i=0;i<4;i++){
    const col=i%2,row=(i/2)|0;
    const x=16+col*(bw+gx), y=520+row*(bh+gy);
    BTN.action.push({x,y,w:bw,h:bh,i,act:null});
    BTN.skill.push({x,y,w:bw,h:bh,i,act:()=>castSkill(i)});
  }
  BTN.resultBtn=[
    {x:44,y:452,w:128,h:58,act:()=>{backToCamp();startBattle();}},
    {x:188,y:452,w:128,h:58,act:()=>backToCamp()},
  ];
  BTN.fire={x:FIRE_X-14,y:GROUND-104,w:78,h:116};
  BTN.retreat={x:LW-78,y:646,w:66,h:26};
  // 调试面板：4 列 × 4 行
  DBG_TOGGLE={x:12,y:LH-52,w:26,h:26};
  BTN.codex={x:LW-40,y:LH-52,w:26,h:26};
  DBG_POS=[];
  const dw=76, dh=40, dgx=6, dgy=8, cols=4;
  const totalW=cols*dw+(cols-1)*dgx;
  const ox=(LW-totalW)/2, oy=150;
  DBG_BTNS.forEach((b,i)=>{
    const c=i%cols, r=(i/cols)|0;
    DBG_POS.push({x:ox+c*(dw+dgx), y:oy+r*(dh+dgy), w:dw, h:dh, i,
                  act:DBG_BTNS[i].act});
  });
}

function toLogical(e){
  const r=cv.getBoundingClientRect();
  return {x:(e.clientX-r.left)/r.width*LW, y:(e.clientY-r.top)/r.height*LH};
}
function hit(list,p){
  for(const b of list) if(p.x>=b.x&&p.x<=b.x+b.w&&p.y>=b.y&&p.y<=b.y+b.h) return b;
  return null;
}
cv.addEventListener('pointerdown',e=>{
  e.preventDefault();
  const p=toLogical(e);
  // 调试模式：面板打开时吞掉所有点击
  if(dbg.open){
    const db=hit(DBG_POS,p);
    syncDbgRefs();
    if(db){ db.act(); save(); return; }
    // 点面板外 = 关闭
    if(p.y<140||p.y>380){ dbg.open=false; return; }
    return;
  }
  if(DBG_TOGGLE&&hit([DBG_TOGGLE],p)&&mode==='camp'){ dbg.open=true; return; }
  if(codexOpen){
    if(p.y>300){ codexOpen=false; return; }
    if(p.x<LW/2 && codexPage>0){ codexPage--; return; }
    if(p.x>=LW/2 && (codexPage+1)*4<travelerLog.length){ codexPage++; return; }
    return;
  }
  if(BTN.codex&&hit([BTN.codex],p)&&mode==='camp'){ codexOpen=true; codexPage=0; return; }
  if(mode==='offline'){ mode='camp'; offlineReport=null; save(); return; }
  if(mode==='result'){
    const b=hit(BTN.resultBtn,p); if(b)b.act(); return;
  }
  if(mode==='camp'){
    // 旅人
    if(traveler && p.x>=56 && p.x<=96 && p.y>=GROUND-60 && p.y<=GROUND+4){
      claimTraveler(); return;
    }
    if(hit([BTN.fire],p)){ tryFlare(); return; }
    const a=hit(BTN.action,p); if(a){
      if(a.i===1){ startBattle('expedition'); return; }   // 远征
      if(a.i===2){ startBattle('dungeon'); return; }      // 副本
      if(a.i===3){ startBattle('endless'); return; }      // 无尽
      if(a.i===0){ // 添柴
        const add=Math.min(20, FM.cap()-S.wood);
        if(add>0){S.wood+=add;say('添柴 +'+Math.round(add));}else say('柴仓已满');
        return;
      }
    }
    const u=hit(BTN.upgrade,p); if(u){u.act();return;}
  }else if(mode==='battle'){
    if(BTN.retreat && hit([BTN.retreat],p)){ endBattle(false); return; }
    const s=hit(BTN.skill,p); if(s)s.act();
  }
},{passive:false});

// 接触阴影：在已有像素上叠一层暗椭圆（不改 alpha）
function groundShadow(cx, feetY, w){
  ctx.save();
  ctx.globalAlpha = 0.42;
  ctx.fillStyle = '#05060A';
  const t = Math.max(0, Math.min(1, (feetY - ARENA_BACK_Y)/(ARENA_FRONT_Y-ARENA_BACK_Y)));
  const rw = w*(0.66+0.34*t);
  const rh = 2.2 + 1.8*t;
  ctx.beginPath();
  ctx.ellipse(cx, feetY-1, rw, rh, 0, 0, Math.PI*2);
  ctx.fill();
  ctx.restore();
}

function render(){
  ctx.setTransform(SC,0,0,SC,0,0);
  if(shakeT>0){
    const k=shakeT/0.3;
    ctx.translate((Math.random()-0.5)*6*k, (Math.random()-0.5)*6*k);
  }
  ctx.imageSmoothingEnabled=false;
  ctx.clearRect(0,0,LW,LH);

  // 战斗场景用台面平台背景；营地用原背景
  if(mode==='battle'||mode==='result'){
    if(img.arena) ctx.drawImage(img.arena, 0, BAND_Y, LW, 360);
  }else{
    if(img.bg) ctx.drawImage(img.bg,0,0,LW,LH);
  }
  ctx.fillStyle='rgba(5,6,10,.92)';
  ctx.fillRect(0,0,LW,BAND_Y);
  ctx.fillRect(0,BAND_Y+BAND_H,LW,LH-BAND_Y-BAND_H);

  // 篝火：**只在营地绘制**（战斗中零机制作用，已移除）
  if(mode==='camp'){
  const tier=FM.fireTier();
  const lr = S_state==='ember' ? 40 : FM.lightRadius();
  ctx.save();
  ctx.globalCompositeOperation='lighter';
  const g=ctx.createRadialGradient(FIRE_X+24,GROUND-40,4,FIRE_X+24,GROUND-40,lr);
  const strength = S_state==='ember'?0.10:0.22;
  g.addColorStop(0,'rgba(255,205,117,'+strength+')');
  g.addColorStop(0.5,'rgba(239,125,87,'+(strength*0.45)+')');
  g.addColorStop(1,'rgba(0,0,0,0)');
  ctx.fillStyle=g;
  ctx.fillRect(FIRE_X-160,GROUND-40-lr,340,lr*2);
  ctx.restore();

  if(S_state==='ember'){
    // 余烬：只画暗红底
    ctx.fillStyle='#5D1C12';
    ctx.fillRect(FIRE_X+14,GROUND-12,26,7);
  }else{
    // 爆燃期间直接把火焰升一档——素材本来就有 4 档尺寸，
    // 比叠一张独立火焰图可靠得多（不会错位、不会出现基座亮斑）
    const drawTier = flareT>0 ? Math.min(4, tier+1) : tier;
    cell('fire'+drawTier, fireIdx, FIRE_X,GROUND-62,48,64,false);
    if(flareT>0){
      // 起手 0.35 秒内额外加一层同图，做出爆闪
      const burst=Math.max(0,1-(10-flareT)/0.35);
      if(burst>0){
        ctx.save();
        ctx.globalCompositeOperation='lighter';
        ctx.globalAlpha=0.32*burst;
        cell('fire'+drawTier, fireIdx, FIRE_X,GROUND-62,48,64,false);
        ctx.restore();
      }
      // 实时上升火星：直接从火焰位置长出来，不存在对不齐的问题
      ctx.save();
      ctx.globalCompositeOperation='lighter';
      for(let i=0;i<9;i++){
        const seed=i*0.618;
        const ph=((elapsed*0.85)+seed)%1;
        // 收在火苗柱附近，别飘得满屏都是
        const sx=Math.round(FIRE_X+24+Math.sin(seed*17+ph*5)*6*(0.35+ph*0.8));
        const sy=Math.round(GROUND-24-ph*40);
        ctx.globalAlpha=(1-ph)*0.9;
        ctx.fillStyle=ph<0.3?'#FFF6D8':(ph<0.65?'#FFCD75':'#EF7D57');
        ctx.fillRect(sx,sy,1,1);           // 1px 火星，不是方块
      }
      ctx.restore();
    }
  }
  }  // end if(mode==='camp') 篝火

  // 爆燃窗口提示：柔和脉动光晕（不要实心硬边圆，会像贴了个圆片）
  if(mode==='camp' && flareWin>0){
    const k=0.5+0.5*Math.sin(elapsed*7);
    const fr=34+k*12;
    ctx.save();
    ctx.globalCompositeOperation='lighter';
    const fg=ctx.createRadialGradient(FIRE_X+24,GROUND-44,2,FIRE_X+24,GROUND-44,fr);
    fg.addColorStop(0,'rgba(255,246,216,'+(0.10+0.10*k)+')');
    fg.addColorStop(0.5,'rgba(255,205,117,'+(0.06+0.06*k)+')');
    fg.addColorStop(1,'rgba(0,0,0,0)');
    ctx.fillStyle=fg;
    ctx.fillRect(FIRE_X+24-fr,GROUND-44-fr,fr*2,fr*2);
    ctx.restore();
    // 火苗上方飘几颗火星，提示"现在可以点"
    ctx.save();
    ctx.globalCompositeOperation='lighter';
    for(let i=0;i<3;i++){
      const ph=(elapsed*1.6+i*0.33)%1;
      const sx=FIRE_X+24+Math.sin(ph*6+i)*7;
      const sy=GROUND-58-ph*22;
      ctx.globalAlpha=(1-ph)*0.9;
      ctx.fillStyle=i===0?'#FFF6D8':'#FFCD75';
      ctx.fillRect(sx,sy,1.5,1.5);
    }
    ctx.restore();
    // 提示文字：不写的话玩家不知道要点头上这团火
    const bob=Math.sin(elapsed*7)*2;
    text('点燃',FIRE_X+24,GROUND-92+bob,10,'#FFCD75','center',true);
  }

  // 旅人（营地态，站在火堆右侧）
  if(mode==='camp' && traveler && img['tv_'+traveler.k]){
    const ty=GROUND-4, tx=64;
    groundShadow(tx+12, ty, 9);
    cell('tv_'+traveler.k, Math.floor(elapsed*4)%4, tx, ty-40, 24, 40, false);
    // 头顶提示
    const bob=Math.sin(elapsed*3)*2;
    text('旅人', tx+12, ty-48+bob, 7, '#FFCD75', 'center');
  }

  // 队伍（竖向排列：按脚底 y 从小到大画，远的先画被近的遮挡）
  const order=[0,1,2,3].sort((a,b)=>partyFeetY(a)-partyFeetY(b));
  for(const i of order){
    const p=party[i], x=partyX(i), feetY=partyFeetY(i);
    const lunge = p.anim>=0 ? Math.sin(Math.min(1,p.anim/5)*Math.PI)*3 : 0;
    let key='c_'+p.cls+'_idle', idx=Math.floor(elapsed*6+i)%6;
    if(p.anim>=0){ key='c_'+p.cls+'_attack'; idx=Math.min(5,Math.floor(p.anim)); }
    groundShadow(x+24, feetY, 13);
    cell(key,idx,x+Math.round(lunge),feetY-47,48,48,false);
  }


  // 城墙（在敌人与角色之间）
  if(mode==='battle'||mode==='result'){
    const st=wallSegStates();
    const NAME=['full','crack1','crack2','rubble'];
    for(let i=0;i<WALL_SEG_N;i++){
      const key='wall_'+NAME[st[i]];
      const wx=WALL_X+i*WALL_SEG_W;
      // 庇护护盾：整墙覆一层青光
      cell(key,0,wx,WALL_BASE_Y-WALL_H,WALL_SEG_W,WALL_H,false);
      if(wall.hitFlash[i]>0){
        ctx.save(); ctx.globalCompositeOperation='lighter'; ctx.globalAlpha=0.55;
        cell(key,0,wx,WALL_BASE_Y-WALL_H,WALL_SEG_W,WALL_H,false,0.55);
        ctx.restore();
      }
      if(wall.shield>0){
        ctx.save(); ctx.globalCompositeOperation='lighter';
        ctx.globalAlpha=0.10+0.06*Math.sin(elapsed*8);
        ctx.fillStyle='#73EFF7';
        ctx.fillRect(wx,WALL_BASE_Y-WALL_H,WALL_SEG_W,WALL_H);
        ctx.restore();
      }
    }
  }

  // 敌人
  for(const e of enemies){
    if(e.type==='boss'){
      const act=e.state==='death'?'death':(e.state==='attack'?'attack':
                 (e.state==='move'?'move':'idle'));
      const n=BOSS_ANIM[act]||6;
      cell('boss_'+act, Math.min(n-1,e.anim), e.x, GROUND-119, 128,128,false);
      continue;
    }
    const act=e.state==='death'?'death':(e.state==='attack'?'attack':'move');
    if(e.yOff){ ctx.save(); ctx.globalAlpha=0.75;
      cell('e_'+e.type+'_'+act,e.anim,e.x,GROUND-e.ch+4+e.yOff,e.cw,e.ch,false);
      ctx.restore(); }
    else cell('e_'+e.type+'_'+act,e.anim,e.x,e.feetY-e.ch+4,e.cw,e.ch,false);
    if(e.hp>0&&e.state!=='death'){
      const bw=Math.min(e.cw*0.62, 40); let bx=e.x+(e.cw-bw)/2; const by=e.feetY-e.ch-1;
      bx=Math.max(2, Math.min(LW-bw-2, bx));
      ctx.fillStyle='rgba(10,12,19,.85)';ctx.fillRect(bx-1,by-1,bw+2,4);
      ctx.fillStyle='#B13E53';ctx.fillRect(bx,by,bw*Math.max(0,e.hp/e.maxhp),2.5);
    }
  }

  // 碎石（直接绘制，不走 fx 图集）
  for(const f of fx) if(f.k==='debris'){
    ctx.save();
    ctx.globalAlpha=Math.max(0,1-f.t/f.life);
    ctx.fillStyle='#7A7468';
    ctx.fillRect(Math.round(f.x),Math.round(f.y),2,2);
    ctx.restore();
  }

  // 特效
  ctx.save();ctx.globalCompositeOperation='lighter';
  for(const f of fx){
    const cw=FXC[f.k];
    const ch=(f.k==='wallfix')?128:cw;   // 修墙特效是竖长条
    const idx=Math.min(FXN[f.k]-1,Math.floor(f.t/f.life*FXN[f.k]));
    cell('fx_'+f.k,idx,f.x-cw/2,f.y-ch/2,cw,ch,false,0.95);
  }
  ctx.restore();

  // 飘字
  for(const p of pops){
    ctx.globalAlpha=Math.max(0,1-p.life*1.3);
    text(p.text,p.x,p.y-p.life*22,10,'#0A0C13','center',true);
    text(p.text,p.x,p.y-p.life*22-1,10,p.color,'center',true);
  }
  ctx.globalAlpha=1;

  drawHUD();
  if(mode==='result') drawResult();
  if(mode==='offline') drawOffline();
  drawDebug();
  drawCodex();
}

function drawHUD(){
  text('长夜',16,20,15,'#FFCD75','left',true);
  text(mode==='battle'?('第 '+wave+' 波'):('第 12 夜 · 环带一'),16,38,9,'#5C6B85');

  // 资源
  const res=[['暖意',fmt(S.warmth),'#EF7D57'],
             ['木材',Math.floor(S.wood)+'/'+Math.floor(FM.cap()),'#9A7A50'],
             ['金币',fmt(S.gold),'#FFCD75']];
  for(let i=0;i<3;i++){
    const x=LW-14-(2-i)*96;
    text(res[i][0],x,16,8,res[i][2]);
    text(String(res[i][1]),x,30,11,'#F4F4F4','left',true);
  }
  // 产出速率
  text('+'+FM.warmthRate().toFixed(1)+' 暖意/秒'+(flareT>0?'（爆燃中）':''),
       16,70,9,flareT>0?'#FFCD75':'#5C6B85');

  if(mode==='battle'){
    // ---- 城墙血条（主血条：墙在时角色免伤，所以只显示墙）
    if(!wall.broken){
      const bx=16, by=60, bw=LW-32;
      ctx.fillStyle='rgba(10,12,19,.9)'; ctx.fillRect(bx-2,by-13,bw+4,22);
      ctx.fillStyle='#2A3346'; ctx.fillRect(bx,by,bw,6);
      const r=Math.max(0,wall.hp/wall.maxhp);
      const col = r>0.5?'#7D93AE':(r>0.25?'#EF7D57':'#B13E53');
      ctx.fillStyle=col; ctx.fillRect(bx,by,bw*r,6);
      // 分段刻度
      for(let i=1;i<2;i++){ ctx.fillStyle='rgba(8,9,14,.9)';
        ctx.fillRect(bx+bw*i/2,by,1,6); }
      text('城墙 '+Math.ceil(r*100)+'%', bx, by-7, 8, '#94B0C2');
      if(wall.shield>0) text('庇护中', bx+bw, by-7, 8, '#73EFF7', 'right');
    }else{
      // 墙已破：显示队伍血条
      const th=party.reduce((s,p)=>s+p.hp,0), tm=party.reduce((s,p)=>s+p.maxhp,0);
      const bx=16, by=60, bw=LW-32;
      ctx.fillStyle='rgba(10,12,19,.9)'; ctx.fillRect(bx-2,by-13,bw+4,22);
      ctx.fillStyle='rgba(60,12,18,.9)'; ctx.fillRect(bx,by,bw,6);
      ctx.fillStyle='#38B764'; ctx.fillRect(bx,by,bw*(th/tm),6);
      text('队伍生命 '+Math.round(th)+'/'+tm, bx, by-7, 8, '#EF7D57');
    }
    // Boss 血条
    if(bossRef && bossRef.hp>0){
      const bw=LW-56, bx=28, by=104;
      ctx.fillStyle='rgba(10,12,19,.85)';ctx.fillRect(bx-2,by-10,bw+4,19);
      text('焚木巨像'+(bossRef.phase===2?'　狂暴':'')　,bx,by-4,8,bossRef.phase===2?'#EF7D57':'#FFCD75');
      ctx.fillStyle='#3A1620';ctx.fillRect(bx,by+1,bw,5);
      const r=Math.max(0,bossRef.hp/bossRef.maxhp);
      ctx.fillStyle=bossRef.phase===2?'#B13E53':'#EF7D57';
      ctx.fillRect(bx,by+1,bw*r,5);
    }
  }

  // 旅人提示
  if(mode==='camp' && traveler){
    const x=44, y=GROUND-72;
    ctx.fillStyle='rgba(10,12,19,.9)';
    ctx.fillRect(x-2, y-9, 84, 17);
    text(traveler.name+'  '+Math.ceil(travelerT)+'s', x, y, 7, '#FFCD75');
    text('点击领取 +'+traveler.wood+'柴 +'+traveler.gold+'金', x, y+7, 6, '#8A94AC');
  }

  // 升级入口
  for(const b of BTN.upgrade){
    const k=UP_KEYS[b.i], maxed=S[k]>=UP_CAP[k];
    const ok=canPay(k), cost=FM.upgradeCost(k);
    roundRect(b.x+7,b.y+2,44,44,10,
      maxed?'rgba(70,52,20,.9)':(ok?'rgba(90,72,26,.95)':'rgba(41,54,111,.92)'),
      ok?'#FFCD75':'#566C86',1);
    text('Lv'+S[k],b.x+29,b.y+24,11,maxed?'#8A94AC':'#FFCD75','center',true);
    text(UP_NAME[k],b.x+29,b.y+52,8,'#8A94AC','center');
    if(!maxed) text(fmt(cost),b.x+29,b.y+63,7,ok?'#FFCD75':'#6B7A96','center');
    if(btnFlash&&btnFlash.i===b.i){
      const k=btnFlash.t/0.45;
      ctx.save();
      ctx.globalAlpha=k;
      ctx.strokeStyle='#FFF6D8'; ctx.lineWidth=2;
      roundRect(b.x+4,b.y,50,50,12,null,'#FFF6D8',2);
      ctx.globalAlpha=k*0.35;
      roundRect(b.x+7,b.y+2,44,44,10,'rgba(255,246,216,.5)',null);
      ctx.restore();
    }
  }

  if(mode==='camp'){
    const labels=['添柴','远征','副本','无尽'];
    for(const b of BTN.action){
      const acc=b.i===1;
      roundRect(b.x,b.y,b.w,b.h,14,
        acc?'rgba(255,205,117,.95)':'rgba(51,60,87,.92)',
        acc?'#B48232':'#566C86',1.5);
      text(labels[b.i],b.x+b.w/2,b.y+b.h/2,15,
        acc?'#1A1C2C':'#F4F4F4','center',true);
    }
  }else if(mode==='battle'){
    const S_LABELS=['断燃斩','燃灯','庇护','提灯冲击'];
    for(const b of BTN.skill){
      const ready=skillCd<=0;
      roundRect(b.x,b.y,b.w,b.h,14,
        ready?'rgba(51,60,87,.92)':'rgba(28,32,46,.9)',
        b.i===3?'#B48232':'#566C86',1.5);
      text(S_LABELS[b.i],b.x+b.w/2,b.y+b.h/2,14,
        ready?(b.i===3?'#FFCD75':'#F4F4F4'):'#4A5468','center',true);
    }
    // 撤退按钮（可点）
    roundRect(LW-78,646,66,26,8,'rgba(51,60,87,.92)','#566C86',1.2);
    text('撤退',LW-45,659,10,'#F4F4F4','center',true);
  }

  if(hintT>0){
    ctx.globalAlpha=Math.min(1,hintT*2);
    text(hint,LW/2,410,11,'#FFCD75','center',true);
    ctx.globalAlpha=1;
  }
  ctx.fillStyle='rgba(255,255,255,.22)';
  ctx.fillRect(LW/2-52,LH-16,104,3);
}

function drawResult(){
  ctx.fillStyle='rgba(4,5,9,.86)';ctx.fillRect(0,0,LW,LH);
  const px=28,py=196,pw=LW-56,ph=336;
  roundRect(px,py,pw,ph,18,'rgba(18,20,32,.98)','#29366F',2);
  const title = result.victory ? '据点已清' : (result.wiped?'城墙被攻破':'撤离成功');
  const tcol  = result.victory ? '#FFCD75' : (result.wiped?'#EF7D57':'#94B0C2');
  text(title,LW/2,py+44,20,tcol,'center',true);
  text(result.victory ? ('爆燃巨像倒下 · 解锁环带二')
       : ('抵达第 '+result.wave+' 波'),LW/2,py+86,11,'#94B0C2','center');
  const rows=[['击杀',result.kills+' 只'],['金币','+'+result.gold],
              ['用时',result.time+' 秒']];
  rows.forEach((r,i)=>{
    const y=py+118+i*32;
    text(r[0],px+34,y,11,'#5C6B85');
    text(r[1],px+pw-34,y,12,'#F4F4F4','right',true);
  });
  [result.victory?'再打一次':'再来一轮','回到火边'].forEach((lab,i)=>{
    const b=BTN.resultBtn[i];
    roundRect(b.x,b.y,b.w,b.h,14,
      i===0?'rgba(255,205,117,.95)':'rgba(51,60,87,.95)',
      i===0?'#B48232':'#566C86',1.5);
    text(lab,b.x+b.w/2,b.y+b.h/2,14,i===0?'#1A1C2C':'#F4F4F4','center',true);
  });
}

function drawOffline(){
  ctx.fillStyle='rgba(4,5,9,.9)';ctx.fillRect(0,0,LW,LH);
  const px=28,py=180,pw=LW-56,ph=340;
  roundRect(px,py,pw,ph,18,'rgba(18,20,32,.98)','#29366F',2);
  text('离火归来',LW/2,py+46,20,'#FFCD75','center',true);
  text('离开 '+Math.floor(offlineReport.seconds/60)+' 分钟',
       LW/2,py+88,12,'#94B0C2','center');
  const rows=[['拾柴',offlineReport.wood],
              ['暖意','+'+offlineReport.warm],
              ['余柴',offlineReport.woodLeft]];
  rows.forEach((r,i)=>{
    const y=py+130+i*36;
    text(r[0],px+34,y,11,'#5C6B85');
    text(String(r[1]),px+pw-34,y,13,'#F4F4F4','right',true);
  });
  if(offlineReport.ember)
    text('柴烧完了，后半程只剩余烬',LW/2,py+232,9,'#EF7D57','center');
  roundRect(px+34,py+ph-76,pw-68,52,14,'rgba(255,205,117,.95)','#B48232',1.5);
  text('收下',LW/2,py+ph-50,15,'#1A1C2C','center',true);
}

function drawCodex(){
  if(mode==='camp' && !codexOpen){
    roundRect(BTN.codex.x,BTN.codex.y,BTN.codex.w,BTN.codex.h,6,'rgba(41,54,111,.9)','#566C86',1);
    text('录',BTN.codex.x+13,BTN.codex.y+13,10,'#8A94AC','center',true);
    return;
  }
  if(!codexOpen) return;
  ctx.fillStyle='rgba(4,5,9,.92)'; ctx.fillRect(0,0,LW,LH);
  roundRect(20,60,LW-40,300,14,'rgba(18,20,32,.98)','#29366F',2);
  text('夜谈录',LW/2,86,16,'#FFCD75','center',true);
  text('旅人留下的 '+travelerLog.length+' 条只言片语',LW/2,108,8,'#5C6B85','center');
  if(!travelerLog.length){
    text('还没有旅人留下话语',LW/2,200,10,'#5C6B85','center');
  }else{
    const per=4, start=codexPage*per;
    for(let i=0;i<per;i++){
      const idx=start+i; if(idx>=travelerLog.length) break;
      const y=132+i*46;
      roundRect(34,y,LW-68,40,8,'rgba(41,54,111,.55)',null);
      text('「'+travelerLog[idx]+'」',LW/2,y+20,8,'#94B0C2','center');
    }
    const total=Math.ceil(travelerLog.length/per);
    text((codexPage+1)+' / '+total,LW/2,340,8,'#5C6B85','center');
    if(codexPage>0) text('← 上页',60,340,8,'#FFCD75','center');
    if((codexPage+1)*4<travelerLog.length) text('下页 →',LW-60,340,8,'#FFCD75','center');
  }
  text('点击空白处关闭',LW/2,384,7,'#3E4A63','center');
}

function drawDebug(){
  // 调试入口小按钮（仅营地态显示）
  if(mode==='camp'&&!dbg.open){
    roundRect(DBG_TOGGLE.x,DBG_TOGGLE.y,DBG_TOGGLE.w,DBG_TOGGLE.h,6,
      'rgba(41,54,111,.9)','#566C86',1);
    text('调',DBG_TOGGLE.x+13,DBG_TOGGLE.y+13,10,'#8A94AC','center',true);
  }
  // 加速标识
  if(dbg.speed>1){
    roundRect(LW-64,6,56,18,6,'rgba(255,205,117,.9)',null);
    text('速度 ×'+dbg.speed,LW-36,15,9,'#1A1C2C','center',true);
  }
  if(!dbg.open) return;

  // 遮罩
  ctx.fillStyle='rgba(4,5,9,.82)'; ctx.fillRect(0,0,LW,LH);
  // 面板
  roundRect(16,110,LW-32,290,14,'rgba(18,20,32,.98)','#29366F',2);
  text('调试模式',LW/2,132,13,'#FFCD75','center',true);
  text('点面板外关闭　当前速度 ×'+dbg.speed,LW/2,148,8,'#5C6B85','center');

  for(const b of DBG_POS){
    const on = (b.i===8&&dbg.speed===1)||(b.i===9&&dbg.speed===5)||(b.i===10&&dbg.speed===20);
    roundRect(b.x,b.y,b.w,b.h,8,
      on?'rgba(255,205,117,.92)':'rgba(51,60,87,.92)',
      on?'#B48232':'#566C86',1.2);
    text(DBG_BTNS[b.i].label,b.x+b.w/2,b.y+b.h/2,9,
      on?'#1A1C2C':'#F4F4F4','center',true);
  }

  // 当前关键数值
  const y0=150+4*48+16;
  text('暖意 '+fmt(S.warmth)+'　木材 '+Math.floor(S.wood)+'/'+Math.floor(FM.cap()),
       24,y0,9,'#94B0C2');
  text('火焰 L'+S.flame+'　产出 '+FM.warmthRate().toFixed(1)+'/s　柴耗 '+FM.burnRate().toFixed(2)+'/s',
       24,y0+16,9,'#94B0C2');
}

// ================= 启动 =================
let last=0,saveT=0;
function loop(ts){
  if(!last) last=ts;
  let dt=Math.min(0.05,(ts-last)/1000);
  last=ts;
  update(dt);
  render();
  saveT+=dt;
  if(saveT>10){ saveT=0; save(); }
  requestAnimationFrame(loop);
}

btnBoxes();
fit();
loadAll(()=>{
  const had=loadSave();
  const rep=settleOffline();
  if(rep){ offlineReport=rep; mode='offline'; }
  else if(!had){ save(); }
  last=0;
  requestAnimationFrame(loop);
});
window.addEventListener('beforeunload',save);
document.addEventListener('visibilitychange',()=>{ if(document.hidden) save(); });
</script>
</body></html>
"""


def build(asset_dir: str, outdir: str, out_path: str):
    A = collect(asset_dir, outdir)
    html = (HTML
            .replace("__ASSETS__", json.dumps(A, separators=(",", ":")))
            .replace("__LW__", str(LW)).replace("__LH__", str(LH))
            .replace("__BANDY__", str(BAND_Y)).replace("__BANDH__", str(BAND_H))
            .replace("__GROUND__", str(GROUND))
            .replace("__FIREX__", str(FIRE_WORLD_X - CROP_X))
            .replace("__FWA__", str(F_WARMTH_A)).replace("__FWB__", str(F_WARMTH_B))
            .replace("__FBURN__", str(F_BURN)).replace("__FGATH__", str(F_GATHER))
            .replace("__FGSTEP__", str(F_GATHER_STEP)).replace("__FCAP__", str(F_CAP))
            .replace("__FCSTEP__", str(F_CAP_STEP)).replace("__FCOST__", str(F_COST))
            .replace("__EMBER__", str(EMBER_FACTOR))
            .replace("__OFFMAX__", str(F_OFFLINE_MAX)))
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    return out_path


if __name__ == "__main__":
    d = sys.argv[1] if len(sys.argv) > 1 else "assets/lookdev"
    od = sys.argv[2] if len(sys.argv) > 2 else "assets/mobile"
    os.makedirs(od, exist_ok=True)
    p = build(d, od, os.path.join(od, "demo_mobile.html"))
    print(f"built {p}  ({os.path.getsize(p)/1024:.0f} KB)")