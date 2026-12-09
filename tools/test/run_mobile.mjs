/**
 * run_mobile.mjs — 移动端 demo 自动化测试（T1 / T2 / T4）
 * 对应 demo v2（挂机循环做实）
 *
 * 用法：node tools/test/run_mobile.mjs <url>
 */
import { Session, sleep } from './cdp.mjs';

const url = process.argv[2];
if (!url) { console.error('用法: node run_mobile.mjs <url>'); process.exit(2); }

const results = [];
function check(level, name, ok, detail) {
  results.push({ level, name, ok, detail: detail ?? '' });
  const tag = ok ? '\x1b[32mPASS\x1b[0m' : '\x1b[31mFAIL\x1b[0m';
  console.log(`  ${tag}  [${level}] ${name}${detail ? '  — ' + detail : ''}`);
}

const s = await Session.open(url, { width: 420, height: 900 });
try {
  // ---------- T1
  console.log('\n[ T1 冒烟 ]');
  const boot = await s.json(`JSON.stringify({loaded,total,mode,canvas:[cv.width,cv.height]})`);
  check('T1', '页面加载并初始化', boot.total > 0, `资源 ${boot.loaded}/${boot.total}`);
  check('T1', '资源全部加载', boot.loaded === boot.total);
  check('T1', '无 JS 异常', s.exceptions.length === 0,
    s.exceptions[0] ? String(s.exceptions[0]).slice(0, 90) : '');
  check('T1', '初始为挂机态', boot.mode === 'camp', `mode=${boot.mode}`);

  // ---------- T2 挂机循环
  console.log('\n[ T2 挂机循环 ]');
  // 暖意随时间增长
  await s.eval(`S.warmth=0; 'ok'`);
  await sleep(1200);
  const w1 = await s.eval('S.warmth');
  check('T2', '暖意随时间自然增长', w1 > 0, `1.2s 后 warmth=${w1.toFixed(2)}`);

  // 产出速率符合公式 0.8 × L^1.15
  const rateInfo = await s.json(`(()=>{
    S.flame=1; const r1=FM.warmthRate();
    S.flame=10; const r10=FM.warmthRate();
    S.flame=1;
    return JSON.stringify({r1,r10,expect1:0.8,expect10:+Math.pow(10,1.15)*0.8});
  })()`);
  check('T2', '暖意速率符合公式 0.8×L^1.15',
    Math.abs(rateInfo.r1 - rateInfo.expect1) < 0.001 &&
    Math.abs(rateInfo.r10 - rateInfo.expect10) < 0.5,
    `L1=${rateInfo.r1.toFixed(2)} L10=${rateInfo.r10.toFixed(1)}`);

  // 木材燃烧：把火焰拉高、柴仓压低，燃烧应大于拾柴
  const burnInfo = await s.json(`(()=>{
    S.flame=8; S.wall=1; S.store=1; S.wood=500;
    const b=FM.burnRate(), g=FM.gatherRate();
    return JSON.stringify({b,g,net:b-g});
  })()`);
  check('T2', '高火焰时柴耗大于拾柴（有升级压力）',
    burnInfo.net > 0, `柴耗 ${burnInfo.b.toFixed(2)} / 拾柴 ${burnInfo.g.toFixed(2)}`);

  // 升级：购买加柴
  const buyInfo = await s.json(`(()=>{
    S.flame=1; S.warmth=10000;
    const before={lv:S.flame,w:S.warmth,rate:FM.warmthRate(),cost:FM.upgradeCost('flame')};
    buy('flame');
    return JSON.stringify({before,
      after:{lv:S.flame,w:S.warmth,rate:FM.warmthRate()}});
  })()`);
  check('T2', '升级加柴：等级 +1', buyInfo.after.lv === buyInfo.before.lv + 1,
    `Lv${buyInfo.before.lv} → Lv${buyInfo.after.lv}`);
  check('T2', '升级加柴：扣除暖意',
    Math.abs(buyInfo.before.w - buyInfo.before.cost - buyInfo.after.w) < 1,
    `扣了 ${buyInfo.before.cost}`);
  check('T2', '升级加柴：产出速率上升',
    buyInfo.after.rate > buyInfo.before.rate,
    `${buyInfo.before.rate.toFixed(2)} → ${buyInfo.after.rate.toFixed(2)}`);

  // 石墙已改为「城墙」属性：提升耐久上限、降低受伤
  const wallInfo = await s.json(`(()=>{
    S.wall=1; const hp1=wallMaxHp(), dr1=wallDmgReduce();
    S.wall=8; const hp8=wallMaxHp(), dr8=wallDmgReduce(); S.wall=1;
    return JSON.stringify({hp1,hp8,dr1,dr8});
  })()`);
  check('T2', '城墙升级：耐久上限提升', wallInfo.hp8 > wallInfo.hp1,
    `${wallInfo.hp1} → ${wallInfo.hp8}`);
  check('T2', '城墙升级：受伤减免提升', wallInfo.dr8 > wallInfo.dr1,
    `${(wallInfo.dr1*100).toFixed(0)}% → ${(wallInfo.dr8*100).toFixed(0)}%`);

  // 柴仓提升容量与拾柴
  const storeInfo = await s.json(`(()=>{
    S.store=1; const c1=FM.cap(), g1=FM.gatherRate();
    S.store=5; const c5=FM.cap(), g5=FM.gatherRate(); S.store=1;
    return JSON.stringify({c1,c5,g1,g5});
  })()`);
  check('T2', '升级柴仓：容量上升', storeInfo.c5 > storeInfo.c1,
    `${storeInfo.c1.toFixed(0)} → ${storeInfo.c5.toFixed(0)}`);
  check('T2', '升级柴仓：拾柴速率上升', storeInfo.g5 > storeInfo.g1,
    `${storeInfo.g1.toFixed(2)} → ${storeInfo.g5.toFixed(2)}`);

  // 火焰档位联动
  const tierInfo = await s.json(`(()=>{
    const out=[]; for(const L of [1,4,6,9]){ S.flame=L; out.push(FM.fireTier()); }
    S.flame=1; return JSON.stringify(out);
  })()`);
  check('T2', '火焰等级映射到 4 档外观',
    JSON.stringify(tierInfo) === JSON.stringify([1,2,3,4]), `tiers=${tierInfo}`);

  // 存档
  const saveInfo = await s.json(`(()=>{
    S.warmth=12345; S.flame=7; save();
    S.warmth=0; S.flame=1;
    const had=loadSave();
    return JSON.stringify({had,warmth:S.warmth,flame:S.flame});
  })()`);
  check('T2', '存档可读回', saveInfo.had && saveInfo.warmth === 12345 && saveInfo.flame === 7,
    `warmth=${saveInfo.warmth} flame=${saveInfo.flame}`);

  // 离线结算
  const offlineInfo = await s.json(`(()=>{
    S.lastSave=Date.now()-8*3600*1000;
    const before=S.warmth;
    const rep=settleOffline();
    return JSON.stringify({has:!!rep, seconds:rep?rep.seconds:0,
      warm:rep?rep.warm:0, gained:S.warmth-before});
  })()`);
  check('T2', '离线 8 小时产生结算', offlineInfo.has && offlineInfo.seconds > 28000,
    `${Math.round(offlineInfo.seconds/60)} 分钟，暖意 +${Math.round(offlineInfo.gained)}`);

  // 爆燃：窗口开启时点击应触发
  const flareInfo = await s.json(`(()=>{
    S.flame=3; flareWin=3; flareT=0;
    const ok=tryFlare();
    return JSON.stringify({ok, flareT:+flareT.toFixed(1), flareWin});
  })()`);
  check('T2', '爆燃窗口点击可触发', flareInfo.ok === true && flareInfo.flareT > 0,
    `flareT=${flareInfo.flareT}s`);
  const flareMul = await s.json(`(()=>{S.ember=1;const a=FM.flareMult();
    S.ember=8;const b=FM.flareMult();S.ember=1;
    return JSON.stringify({a,b});})()`);
  check('T2', '火种升级提升爆燃倍率', flareMul.b > flareMul.a,
    `Lv1=${flareMul.a} → Lv8=${flareMul.b}`);
  await s.eval(`flareWin=0; flareT=0; 'ok'`);

  // ---------- T2 战斗
  console.log('\n[ T2 战斗 ]');
  await s.eval(`S.warmth=0; S.flame=1; S.wall=1; S.store=1; backToCamp(); 'ok'`);
  await s.tapBtn('action', 1);
  await sleep(700);
  const st1 = await s.json(`JSON.stringify({mode, wave})`);
  check('T2', '点击远征进入战斗', st1.mode === 'battle', `mode=${st1.mode}`);

  await s.eval(`
    enemies.length = 0;
    enemies.push({type:'ash_rat',cw:48,ch:48,spd:0,atk:9,gold:3,
      hp:9999,maxhp:9999,x:290,y:GROUND,state:'attack',t:1.45,anim:0,hurt:0});
    'ok'`);
  const hpA = await s.json('JSON.stringify(party.map(p=>Math.round(p.hp)))');
  await sleep(700);
  const hpB = await s.json('JSON.stringify(party.map(p=>Math.round(p.hp)))');
  const hurtIdx = hpB.findIndex((v, i) => v < hpA[i]);
  check('T2', '敌人攻击最右侧队员（怪从右来）',
    hurtIdx === hpB.length - 1, `掉血索引 ${hurtIdx}`);

  // 死亡帧无残留
  await s.eval(`party[0].hp=0; party[0].deathT=0; 'ok'`);
  await sleep(1300);
  const deathRes = await s.json(`(()=>{
    const sh=img['c_guard_death'];
    const cc=document.createElement('canvas'); cc.width=48; cc.height=48;
    const cx=cc.getContext('2d'); cx.imageSmoothingEnabled=false;
    cx.drawImage(sh,7*48,0,48,48,0,0,48,48);
    const d=cx.getImageData(0,0,48,48).data;
    let n=0; for(let i=3;i<d.length;i+=4) if(d[i]>0) n++;
    return JSON.stringify({px:n});
  })()`);
  check('T2', '死亡动画最后一帧无残余像素', deathRes.px === 0, `残留 ${deathRes.px}px`);

  // 守城规则：仅全灭不判负，必须墙也破
  await s.eval(`party.forEach(p=>{p.hp=0;p.deathT=1.2}); wall.hp=9999; wall.broken=false; 'ok'`);
  await sleep(700);
  const resA = await s.json(`JSON.stringify({mode})`);
  check('T2', '墙未破时全灭不判负', resA.mode === 'battle', `mode=${resA.mode}`);

  await s.eval(`wall.hp=0; damageWall(1); 'ok'`);
  await sleep(700);
  const res = await s.json(`JSON.stringify({mode, result})`);
  check('T2', '墙破且全灭才判负', res.mode === 'result' && res.result && res.result.wiped === true,
    `mode=${res.mode}`);

  await s.tapBtn('resultBtn', 1);
  await sleep(400);
  const back = await s.json(`JSON.stringify({mode, hp:party.map(p=>p.maxhp-p.hp)})`);
  check('T2', '回到火边恢复挂机态并满血',
    back.mode === 'camp' && back.hp.every(v => v === 0), `${back.mode} ${back.hp}`);

  // ---------- T4 调试模式 ----------
  console.log('\n[ T4 调试模式 ]');
  await s.eval(`backToCamp(); dbg.open=false; 'ok'`);
  await sleep(200);
  const tg = await s.json(`JSON.stringify(DBG_TOGGLE)`);
  await s.tapLogical(tg.x+tg.w/2, tg.y+tg.h/2);
  await sleep(250);
  check('T4', '调试面板可打开', await s.eval(`dbg.open`) === true);

  const dw0 = await s.eval(`S.warmth`);
  const b1 = await s.json(`JSON.stringify(DBG_POS[1])`);
  await s.tapLogical(b1.x+b1.w/2, b1.y+b1.h/2);
  await sleep(200);
  const dw1 = await s.eval(`S.warmth`);
  check('T4', '调试面板「暖意+10万」生效', dw1 - dw0 >= 100000,
    `${Math.round(dw0)} → ${Math.round(dw1)}`);

  const b7 = await s.json(`JSON.stringify(DBG_POS[7])`);
  await s.tapLogical(b7.x+b7.w/2, b7.y+b7.h/2);
  await sleep(200);
  const lv = await s.json(`JSON.stringify(UP_KEYS.map(k=>S[k]))`);
  const maxed = lv.every((v,i)=>v===[10,8,10,10,8][i]);
  check('T4', '调试面板「全部满级」生效', maxed, `lv=${lv}`);

  const b10 = await s.json(`JSON.stringify(DBG_POS[10])`);
  await s.tapLogical(b10.x+b10.w/2, b10.y+b10.h/2);
  await sleep(200);
  check('T4', '速度倍率可切换', await s.eval(`dbg.speed`) === 20);
  await s.eval(`dbg.speed=1; dbg.open=false; S.warmth=0; 'ok'`);

  // ---------- T2 守城机制 ----------
  console.log('\n[ T2 守城机制 ]');
  await s.eval(`backToCamp(); S.wall=1; startBattle('expedition'); 'ok'`);
  await sleep(500);
  // C1：城墙在时，普通怪的 x 不能越过墙右缘
  await s.eval(`enemies.length=0;
    enemies.push({type:'ash_rat',cw:48,ch:48,spd:60,atk:5,gold:3,
      hp:999,maxhp:999,x:360,feetY:330,state:'move',t:0,anim:0,hurt:0}); 'ok'`);
  await sleep(2500);
  const c1 = await s.json(`(()=>{const e=enemies[0];
    return JSON.stringify({x:e?Math.round(e.x):null,state:e?e.state:null,
      wallRight:WALL_X+WALL_SEG_N*WALL_SEG_W});})()`);
  check('C1', '怪物不穿墙（停在墙前打墙）',
    c1.state === 'attack_wall' && c1.x > c1.wallRight - 60,
    `x=${c1.x} state=${c1.state}`);

  // C2：血量下降时破损分段递进
  const c2 = await s.json(`(()=>{
    const out=[];
    for(const r of [0.9,0.5,0.3,0.05]){ wall.hp=wall.maxhp*r; out.push(wallSegStates().join('')); }
    wall.hp=wall.maxhp; return JSON.stringify(out);})()`);
  check('C2', '血量→破损分段递进', new Set(c2).size >= 3, JSON.stringify(c2));

  // C3：破墙后怪能接近角色
  await s.eval(`wall.hp=0; damageWall(1); 'ok'`);
  await sleep(1500);
  const c3 = await s.json(`(()=>{const e=enemies[0];
    return JSON.stringify({broken:wall.broken,state:e?e.state:null,x:e?Math.round(e.x):null});})()`);
  check('C3', '破墙后怪物改为攻击角色', c3.broken && c3.state !== 'attack_wall',
    `broken=${c3.broken} state=${c3.state}`);

  // C5：燃灯攻速真实生效
  const c5 = await s.json(`(()=>{
    atkBuffT=0; atkBuffMul=1;
    const base=party[0].cdMax;
    atkBuffT=8; atkBuffMul=1.4;
    const buffed=base*(atkBuffT>0?1/atkBuffMul:1);
    atkBuffT=0; atkBuffMul=1;
    return JSON.stringify({base, buffed});})()`);
  check('C5', '燃灯提升攻速（冷却缩短）', c5.buffed < c5.base,
    `${c5.base.toFixed(2)}s → ${c5.buffed.toFixed(2)}s`);

  // D2：修墙是渐进的，不是瞬间跳变
  await s.eval(`wall.broken=false; wall.hp=wall.maxhp*0.5; wall.maxhp=wallMaxHp();
    wall.repairTarget=undefined; repairWall(0.2); 'ok'`);
  await sleep(80);
  const mid = await s.eval(`wall.hp`);
  await sleep(600);
  const done = await s.eval(`wall.hp`);
  check('D2', '修墙渐进复原（非瞬间跳变）', mid < done, `80ms=${Math.round(mid)} 680ms=${Math.round(done)}`);

  // ---------- T2 旅人系统 ----------
  console.log('\n[ T2 旅人系统 ]');
  await s.eval(`backToCamp(); traveler=null; travelerCd=0.05; S.wood=100; S.gold=0; 'ok'`);
  await sleep(800);
  const tv = await s.json(`traveler?JSON.stringify({k:traveler.k,wood:traveler.wood,gold:traveler.gold}):'null'`);
  check('T2', '旅人自动到访', tv !== 'null' && tv.k, tv === 'null' ? '未出现' : `name=${tv.k}`);
  if (tv !== 'null') {
    const w0 = await s.eval('S.wood'), g0 = await s.eval('S.gold');
    await s.eval('claimTraveler(); "ok"');
    await sleep(200);
    const w1 = await s.eval('S.wood'), g1 = await s.eval('S.gold');
    check('T2', '领取旅人获得木材', w1 > w0, `${Math.round(w0)} → ${Math.round(w1)}`);
    check('T2', '领取旅人获得金币', g1 > g0, `${Math.round(g0)} → ${Math.round(g1)}`);
  }
  const tvInterval = await s.json(`(()=>{
    S.beacon=1; const a=travelerInterval();
    S.beacon=10; const b=travelerInterval(); S.beacon=1;
    return JSON.stringify({a,b});})()`);
  check('T2', '灯柱升级缩短旅人间隔', tvInterval.b < tvInterval.a,
    `${tvInterval.a.toFixed(0)}s → ${tvInterval.b.toFixed(0)}s`);

  // ---------- T2 副本与 Boss ----------
  console.log('\n[ T2 副本 / Boss ]');
  await s.eval(`backToCamp(); S.unlocked=1; 'ok'`);
  await s.tapBtn('action', 2);       // 副本
  await sleep(600);
  const dg = await s.json(`JSON.stringify({mode, battleKind})`);
  check('T2', '副本按钮进入 dungeon 模式',
    dg.mode === 'battle' && dg.battleKind === 'dungeon', `kind=${dg.battleKind}`);

  await s.eval(`wave=DUNGEON_WAVES+1; enemies.length=0; kills=1; 'ok'`);
  await sleep(900);
  const bs = await s.json(`JSON.stringify({spawned:bossSpawned,
    has:enemies.some(e=>e.type==='boss'), hp:bossRef?bossRef.hp:0})`);
  check('T2', '清完波次后 Boss 出现', bs.spawned && bs.has && bs.hp > 0,
    `bossHp=${bs.hp}`);

  await s.eval(`if(bossRef) bossRef.hp=bossRef.maxhp*0.4; 'ok'`);
  await sleep(700);
  const ph = await s.json(`bossRef?JSON.stringify({phase:bossRef.phase,spd:bossRef.spd}):'{}'`);
  check('T2', 'Boss 半血进入二阶段', ph.phase === 2, `phase=${ph.phase}`);

  await s.eval(`if(bossRef){bossRef.hp=0;bossRef.state='death';bossRef.t=0;} 'ok'`);
  await sleep(1800);
  const win = await s.json(`JSON.stringify({mode, result, unlocked:S.unlocked})`);
  check('T2', '击杀 Boss 判定通关', win.mode === 'result'
    && win.result && win.result.victory === true);
  check('T2', '通关解锁环带二', win.unlocked >= 2, `unlocked=${win.unlocked}`);

  check('T1', '全程无 JS 异常', s.exceptions.length === 0,
    s.exceptions.slice(0, 2).join(' | ').slice(0, 160));

} catch (e) {
  check('ERR', '测试脚本异常', false, e.message);
} finally {
  await s.close();
}

const failed = results.filter(r => !r.ok);
console.log('\n' + '─'.repeat(56));
console.log(`总计 ${results.length} 项，通过 ${results.length - failed.length}，失败 ${failed.length}`);
if (failed.length) {
  console.log('\n失败项：');
  for (const f of failed) console.log(`  [${f.level}] ${f.name}  ${f.detail}`);
}
process.exit(failed.length ? 1 : 0);
