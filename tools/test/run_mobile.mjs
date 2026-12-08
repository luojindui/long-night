/**
 * run_mobile.mjs — 移动端 demo 自动化测试（T1 / T2 / T4）
 *
 * 用法：
 *   node tools/test/run_mobile.mjs <url>
 *   node tools/test/run_mobile.mjs http://127.0.0.1:8080/assets/mobile/demo_mobile.html
 *
 * 退出码 0 = 全部通过，1 = 有失败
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
  // ---------------- T1 冒烟
  console.log('\n[ T1 冒烟 ]');
  const boot = await s.json(
    `JSON.stringify({loaded, total, mode, canvas:[cv.width,cv.height]})`);
  check('T1', '页面加载并初始化', boot.total > 0, `资源 ${boot.loaded}/${boot.total}`);
  check('T1', '资源全部加载', boot.loaded === boot.total);
  check('T1', '无 JS 异常', s.exceptions.length === 0,
    s.exceptions[0] ? String(s.exceptions[0]).slice(0, 90) : '');
  check('T1', '初始为挂机态', boot.mode === 'camp', `mode=${boot.mode}`);

  // ---------------- T4 交互（挂机态按钮）
  console.log('\n[ T4 交互回归 ]');
  const wood0 = await s.eval('wood');
  await s.tapBtn('action', 0);              // 添柴
  await sleep(300);
  const wood1 = await s.eval('wood');
  check('T4', '添柴使木材增加', wood1 > wood0, `${wood0} → ${wood1}`);

  for (let i = 0; i < 5; i++) await s.tapBtn('upgrade', i);
  await sleep(250);
  check('T4', '五个升级按钮可点击不崩溃', s.exceptions.length === 0);

  // ---------------- 进入战斗
  console.log('\n[ T2 状态断言 ]');
  await s.tapBtn('action', 1);              // 远征
  await sleep(800);
  const st1 = await s.json(`JSON.stringify({mode, wave, partyHp:party.map(p=>p.hp)})`);
  check('T2', '点击远征进入战斗', st1.mode === 'battle', `mode=${st1.mode}`);

  // 敌人攻击最右侧队员
  await s.eval(`
    enemies.length = 0;
    enemies.push({type:'ash_rat',cw:48,ch:48,spd:0,atk:9,gold:3,
      hp:9999,maxhp:9999,x:290,y:GROUND,state:'attack',t:1.45,anim:0});
    'ok'`);
  const hpBefore = await s.json('JSON.stringify(party.map(p=>Math.round(p.hp)))');
  await sleep(700);
  const hpAfter = await s.json('JSON.stringify(party.map(p=>Math.round(p.hp)))');
  const dmgIdx = hpAfter.findIndex((v, i) => v < hpBefore[i]);
  check('T2', '敌人攻击最右侧队员（怪从右来）',
    dmgIdx === hpAfter.length - 1, `掉血索引 ${dmgIdx}，应为 ${hpAfter.length - 1}`);

  // 技能按钮可点
  for (let i = 0; i < 4; i++) { await s.tapBtn('skill', i); await sleep(150); }
  check('T4', '四个技能按钮可点击不崩溃', s.exceptions.length === 0);

  // 死亡动画播完后不留下像素
  await s.eval(`party[0].hp=0; party[0].deathT=0; 'ok'`);
  await sleep(1300);
  const deathRes = await s.json(`(()=>{
    const s2 = img['c_guard_death'];
    const cc = document.createElement('canvas'); cc.width=48; cc.height=48;
    const cx = cc.getContext('2d'); cx.imageSmoothingEnabled=false;
    cx.drawImage(s2, 7*48, 0, 48, 48, 0, 0, 48, 48);
    const d = cx.getImageData(0,0,48,48).data;
    let n=0; for(let i=3;i<d.length;i+=4) if(d[i]>0) n++;
    return JSON.stringify({lastFramePixels:n, deathT:+party[0].deathT.toFixed(2)});
  })()`);
  check('T2', '死亡动画最后一帧无残余像素', deathRes.lastFramePixels === 0,
    `残留 ${deathRes.lastFramePixels} px`);

  // 全灭 → 结算
  await s.eval(`party.forEach(p=>{p.hp=0;p.deathT=1.2}); 'ok'`);
  await sleep(600);
  const res = await s.json(`JSON.stringify({mode, result})`);
  check('T2', '全灭触发结算面板', res.mode === 'result');
  check('T2', '结算标记为全灭', res.result && res.result.wiped === true);
  check('T2', '结算含波次/击杀/金币',
    res.result && ['wave','kills','gold','time'].every(k => k in res.result));

  // 回到火边
  await s.tapBtn('resultBtn', 1);
  await sleep(500);
  const back = await s.json(`JSON.stringify({mode, hp:party.map(p=>p.maxhp-p.hp)})`);
  check('T2', '回到火边恢复挂机态', back.mode === 'camp');
  check('T2', '回营地后队伍满血', back.hp.every(v => v === 0), `缺血量 ${back.hp}`);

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
