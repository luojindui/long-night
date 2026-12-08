/**
 * cdp.mjs — Chrome DevTools Protocol 驱动
 *
 * 无头 Chrome 里 requestAnimationFrame 只跑一帧，所以不能用截图判断逻辑。
 * 统一用 CDP：能读运行时状态、能模拟点击、能截图。
 */
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const CHROME_CANDIDATES = [
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/Applications/Chromium.app/Contents/MacOS/Chromium',
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
];

function findChrome() {
  for (const p of CHROME_CANDIDATES) if (fs.existsSync(p)) return p;
  throw new Error('找不到 Chrome，可设置 CHROME_BIN 环境变量');
}

const sleep = ms => new Promise(r => setTimeout(r, ms));

export class Session {
  constructor(ws, send, chrome, port, profile) {
    this.ws = ws; this._send = send;
    this.chrome = chrome; this.port = port; this.profile = profile;
    this.exceptions = [];
    this.consoleLogs = [];
  }

  static async open(url, { width = 420, height = 900, wait = 3500 } = {}) {
    const chromeBin = process.env.CHROME_BIN || findChrome();
    const port = 9400 + Math.floor(Math.random() * 400);
    const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'ln-cdp-'));
    const chrome = spawn(chromeBin, [
      '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
      `--user-data-dir=${profile}`, `--remote-debugging-port=${port}`,
      `--window-size=${width},${height}`, 'about:blank',
    ], { stdio: 'ignore' });

    await sleep(1400);
    let list = null;
    for (let i = 0; i < 20; i++) {
      try {
        list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
        if (list.some(t => t.type === 'page')) break;
      } catch { /* 还没起来 */ }
      await sleep(250);
    }
    if (!list) throw new Error('Chrome 启动失败');
    const page = list.find(t => t.type === 'page');
    const ws = new WebSocket(page.webSocketDebuggerUrl);
    let id = 0;
    const pending = new Map();
    const session = new Session(ws, null, chrome, port, profile);

    ws.onmessage = ev => {
      const m = JSON.parse(ev.data);
      if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
      if (m.method === 'Runtime.exceptionThrown') {
        const d = m.params.exceptionDetails;
        session.exceptions.push(d.exception?.description || d.text);
      }
      if (m.method === 'Runtime.consoleAPICalled') {
        session.consoleLogs.push(
          m.params.args.map(a => a.value ?? a.description ?? '').join(' '));
      }
    };
    await new Promise(r => { ws.onopen = r; });

    session._send = (method, params = {}) => new Promise(res => {
      const i = ++id; pending.set(i, res);
      ws.send(JSON.stringify({ id: i, method, params }));
    });

    await session._send('Runtime.enable');
    await session._send('Page.enable');
    await session._send('Page.navigate', { url });
    await sleep(wait);
    return session;
  }

  async eval(expression) {
    const r = await this._send('Runtime.evaluate', {
      expression, returnByValue: true, awaitPromise: true,
    });
    if (r.result?.exceptionDetails) {
      throw new Error('eval 异常: ' + (r.result.exceptionDetails.exception?.description
        || r.result.exceptionDetails.text));
    }
    return r.result?.result?.value;
  }

  async json(expression) { return JSON.parse(await this.eval(expression)); }

  /** 按页面逻辑坐标系点击（自动换算成屏幕坐标） */
  async tapLogical(x, y) {
    const box = await this.json(
      `(()=>{const r=cv.getBoundingClientRect();
        return JSON.stringify({l:r.left,t:r.top,w:r.width,h:r.height,LW:LW,LH:LH})})()`);
    const sx = box.l + box.w * (x / box.LW);
    const sy = box.t + box.h * (y / box.LH);
    await this.tapScreen(sx, sy);
  }

  async tapScreen(x, y) {
    await this._send('Input.dispatchMouseEvent',
      { type: 'mousePressed', x, y, button: 'left', clickCount: 1 });
    await this._send('Input.dispatchMouseEvent',
      { type: 'mouseReleased', x, y, button: 'left', clickCount: 1 });
  }

  /** 点击 BTN 结构里的元素，例如 tapBtn('action', 1) */
  async tapBtn(group, index) {
    const b = await this.json(`JSON.stringify(BTN.${group}[${index}])`);
    if (!b) throw new Error(`BTN.${group}[${index}] 不存在`);
    await this.tapLogical(b.x + b.w / 2, b.y + b.h / 2);
  }

  async screenshot(outPath) {
    const r = await this._send('Page.captureScreenshot', { format: 'png' });
    fs.writeFileSync(outPath, Buffer.from(r.result.data, 'base64'));
    return outPath;
  }

  async close() {
    try { this.ws.close(); } catch { /* ignore */ }
    try { this.chrome.kill(); } catch { /* ignore */ }
    await sleep(200);
    try { fs.rmSync(this.profile, { recursive: true, force: true }); } catch { /* ignore */ }
  }
}

export { sleep };
