# B 路线施工计划：2.10.1 客户端 + 自建服务端

目标：用现有客户端跑出一个可玩闭环 **登录 → 选服 → 创角 → 进主城 → 打通第一关**，再叠加商店/任务，最后收成单机版。
本文件是给执行 agent 的交接单：每阶段有输入、任务、产物、验收，未满足验收不进下一阶段。

---

## 0. 现有资产

| 资产 | 位置 | 说明 |
|---|---|---|
| 客户端 | `D:\crackMT2\base.apk` | 2.10.1 / com.locojoy.mt2.mi / Unity 2021.3.14f1 / IL2CPP metadata v29 |
| 破解客户端 | `out/MT2_2.10.1_crack.apk` | 免小米登录 + 免协议弹窗，可指向任意服务端 |
| C# 符号 | `out/il2cpp_dump/dump.cs`、`DummyDll/` | 16,272 类型 / 103,880 方法 / 全部字段偏移 |
| Java 源码 | `out/java_src/` | jadx 反编译，2,242 文件 / 273,563 行 |
| 协议消息 | `out/protocol_messages.txt` | 1,526 个 `C2S_*`/`S2C_*` |
| 服务端骨架 | `server/stub_server.py` | 3 个 HTTP 口 + WS 握手 + 逐帧日志 |
| 客户端改包 | `tools/build_crack.ps1`、`tools/set_server.py` | 一键重打包/签名/改端点 |
| 资源下载器 | `tools/fetch_assets.py` | 按 manifest 批量镜像 bundle |
| 日志抓取 | `tools/capture_log.ps1` | 真机 logcat 一键采集 |

**关键事实**：APK 内 `data.unity3d` 只有 3,789 个对象（2,983 MonoScript、234 MonoBehaviour、179 GameObject、**仅 11 张 Texture2D**、2 个 TextAsset）。卡牌立绘、模型、音效、配置表全部由热更下载，不在包里。游戏逻辑战斗在客户端算（`Battle` 命名空间 81 个类，`AiActor` 420 方法），服务端只需下发战斗开始与校验结算。

---

## 1. 阶段 0：观测（1 天，阻塞后续）

输入：一台能跑游戏的手机、USB 调试、与电脑同网段。
任务：

1. `powershell -File tools\capture_log.ps1` 抓一次完整启动日志。
2. 从日志提取：
   - 资源清单完整 URL（`AssetBundleList.txt?t=`）
   - 实际下载域与目录前缀
   - 第一条 WebSocket 二进制帧（hex）
   - 失败点（serverlist 解析 / WS 握手 / 超时）
3. 用 `set_server.py` 把客户端指到 `server/stub_server.py`，再抓一次，拿到客户端主动发出的首包。

产物：`out/logcat_*.txt`、`docs/observed_urls.md`（URL 列表 + 首帧 hex + 时间线）。
验收：资源清单 URL 能 200 下载；首帧 hex 长度 ≥ 8 且能定位 opcode 字段。

---

## 2. 阶段 1：传输层（3–5 天）

输入：阶段 0 的首帧 hex。
任务：

1. 定帧头。已知线索：`SocketMgr.HeaderSize`、`OpcodeType`、`version`、`option`、`PackageOptionMaskCompress`，日志格式
   `[NetMessage: Size={0}, TotalSize:{1}, Version={2}, OpCode={3} Conent:{4}]`。
   假设：`[totalSize:int32][version:?][opcode:?][option:byte][payload]`，用首帧验证并修正。
2. 压缩位：`PackageOptionMaskCompress` 命中时走 LZO/LZMA（`ManagedLZO` / `ManagedLZMA` 程序集）。
3. FastBuf 编解码：字段顺序 = 消息类字段声明顺序；`WireType` 枚举见 dump（`None=-1`）。
   **不要手抄 1,526 个类**，按需从 `dump.cs` 生成：先用脚本把 `C2S_Login`、`S2C_Login` 等前 20 个类生成 Python dataclass。
4. 在 `server/` 下实现 `codec.py`（帧 + FastBuf）+ 单元测试（用阶段 0 抓到的真实帧做回归）。

产物：`server/codec.py`、`server/tests/`、`docs/frame_format.md`。
验收：真实首帧能被解出 opcode 与至少一个字段；回包能被客户端识别（不再立刻断开）。

---

## 3. 阶段 2：登录 → 选服 → 创角（3–7 天）

输入：阶段 1 的编解码。
任务：

1. `GET /` 返回服务器列表（格式按客户端 `ParseServerList` 期望；先用 logcat 看它请求的路径与参数）。
2. `GET /plt/67/users/` 返回角色列表（`open_id` + `channel_id`）。
3. WS 进游戏链路：`S2C_Login`、角色信息、`S2C_EnterGame` 等主链消息，先回最小字段集。
4. 客户端登录身份用 `mt2_crack.ini` 固定，服务端照单全收。

产物：`server/handlers/auth.py`、`docs/flow_login.md`。
验收：客户端从登录面板走到主城场景，不弹错误、不掉线 60 秒。

---

## 4. 阶段 3：主城数据最小集（1–2 周）

任务：角色属性、背包、卡牌列表、邮件、任务列表的 `S2C_*` 最小应答；空列表也要回，不能丢包。
产物：`server/handlers/player.py`、`server/data/`（SQLite 或 JSON 存档）。
验收：主城 UI 有角色数据、背包可开、卡牌可看、切场景不崩。

---

## 5. 阶段 4：关卡战斗（1 周）

任务：`C2S_DungeonsDataReq` / `C2S_DungeonsEnter` / `C2S_DungeonsCombatReq` / `C2S_DungeonsCombatEndReq`。
战斗在客户端算，服务端：下发关卡与怪物配置 → 收结算 → 校验合理性（伤害/回合上限）→ 发奖入库。
产物：`server/handlers/dungeon.py`、`docs/flow_battle.md`。
验收：能打通第一关，奖励到背包，重登不丢。

---

## 6. 阶段 5：资源镜像（2–3 天）

任务：

1. 阶段 0 的清单 URL → `python tools/fetch_assets.py --list-url ... --out out/assets`
2. 本地起静态 HTTP（可复用 stub 的 8080，加 `/assets` 路由）。
3. `set_server.py --assetbundle http://<pc>:8080/assets/` 重打包客户端。

产物：`out/assets/` 完整镜像 + `docs/asset_urls.md`。
验收：客户端资源下载进度条走完、进登录界面无缺失贴图。

> 若清单 URL 已失效：资源只能来自一键端/他人设备缓存。**先确认清单 URL 再谈镜像**，这是 B 路线唯一的硬依赖。

---

## 7. 阶段 6：单机化（2–4 天）

任务：服务端用 Go 或 Python 打包到 arm64（Termux），监听 `127.0.0.1:8080`；客户端 `Settings.txt` 指本机；资源包放本地由同一进程托管。
产物：`server/android/` + 构建脚本。
验收：飞行模式下从启动到打通一关。

---

## 8. 协作约定

- 每次改动附一条**证据**：真实帧 hex、logcat 行、抓包文件，缺证据的结论不合并。
- 目录：`server/`（服务端）、`tools/`（客户端与资源工具）、`docs/`（协议与流程）、`out/`（产物，不入库）。
- 版本：每阶段结束打 tag（`m0`…`m6`），回滚只回 tag。
- 风险清单（每项要有探测手段，不能假设）：
  - 帧头是否带 Version/加密位（看 `option` 字节分布）
  - FastBuf 是否变长编码（看字段长度与值）
  - 服务器列表 JSON 字段名（看客户端解析失败日志）
  - 客户端是否有 GM/白名单校验（先跑通主城再加功能）

## 9. 给执行 agent 的第一条指令

```text
读 docs/B路线施工计划.md。从阶段 0 开始，不要跳过观测直接写服务端。
输入：out/logcat_*.txt（真机抓取）。产出 docs/observed_urls.md 与首帧 hex。
阶段 0 验收通过前，禁止实现任何 S2C 应答。
```

---

## 当前实现对阶段编号的补充（2026-12-10）

本文保留最初的阶段拆分和验收项，避免覆盖历史施工约定。后续实际实现的阶段编号已在根目录 `STATUS.md` 中演进：当前记录为阶段 0–5 完成，阶段 5 用于外围系统、直购公共化和真机联合调试，阶段 6 为 Android/Termux 单机化。原计划中的阶段 5“资源镜像”不能仅凭阶段编号推断为完整验收；运行时资源服务只读取本地缓存，配置表/资源路径及当前代码限制见 [`当前实现与业务逻辑.md`](当前实现与业务逻辑.md)。

阶段 0 的真机观测与阶段 1 的帧格式已完成，证据分别见 [`observed_urls.md`](observed_urls.md) 与 [`frame_format.md`](frame_format.md)。后续协议/行为结论继续按 AGENTS 约定附证据；本补充不改变已完成阶段的门禁结果。
