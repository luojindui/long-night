# 测试工具

对应 `docs/开发规范.md` 第五章的五级测试。目前实现 T1 / T2 / T3 / T4，T5（真机）人工做。

## 文件

| 文件 | 作用 |
|---|---|
| `cdp.mjs` | Chrome DevTools Protocol 驱动库（启动、求值、点击、截图） |
| `run_mobile.mjs` | 移动端 demo 自动化测试（T1 + T2 + T4） |
| `check_assets.py` | 素材静态校验（T3 的自动化部分） |

## 为什么用 CDP 而不是截图对比

无头 Chrome 里 `requestAnimationFrame` **只跑一帧**，截图只能看到首帧，判断不了逻辑。
CDP 能读运行时变量、能模拟输入、能等待，才能做真正的状态断言。

## 用法

先起本地服务器（项目根目录）：

```bash
PY=/Users/p/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/bin/python3
$PY -m http.server 8080 --bind 0.0.0.0
```

### 跑移动端测试

```bash
NODE=/Users/p/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/node/bin/node
$NODE tools/test/run_mobile.mjs http://127.0.0.1:8080/assets/mobile/demo_mobile.html
```

退出码 0 = 全过，1 = 有失败。

覆盖 16 项：资源加载、无异常、挂机态、添柴、升级按钮、进战斗、
敌人攻击最右侧队员、技能按钮、死亡帧无残留、全灭结算、回到火边满血。

### 跑素材校验

```bash
$PY tools/test/check_assets.py
```

查三类问题：

1. **精灵触边** —— 图集打包时会被裁掉（本项目踩过：攻击帧的剑被切）
2. **尺寸与元数据不符**
3. **唯一色数** —— 信息性统计

## 加新测试

在 `run_mobile.mjs` 里用 `check(级别, 名称, 布尔, 详情)`：

```js
const hp = await s.json('JSON.stringify(party.map(p=>p.hp))');
check('T2', '某条断言', hp.length === 4, `实际 ${hp.length}`);
```

点击用 `s.tapBtn('action', 1)` 或 `s.tapLogical(x, y)`，
坐标按页面逻辑分辨率（当前 360×720），不用管屏幕尺寸。

## 已知未覆盖

- T5 真机验证（安全区、滚动、触摸手感）—— 需人工
- 性能（帧率、内存）
- 存档与离线结算（功能还没做）
