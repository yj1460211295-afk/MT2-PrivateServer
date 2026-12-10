# 《我叫MT2》2.10.1 私服工程

独立工程，目标：**原客户端 + 自建服务端**，跑通 登录 → 选服 → 创角 → 进主城 → 战斗 的闭环。
与 `D:\MT2`（单机 Unity 工程 / 逆向分析工程）互不合并，资源按路径引用。

```
D:\MT2-PrivateServer
├─ README.md
├─ STATUS.md                   当前进度 / 阻塞 / 下一步
├─ AGENTS.md                   多 agent 协作约定（必读）
├─ docs/
│   ├─ 逆向分析报告.md          客户端结构、登录链路、回调协议、补丁
│   ├─ B路线施工计划.md         6 阶段施工单：观测→传输层→登录→主城→战斗→单机
│   ├─ 当前实现与业务逻辑.md    代码路由、业务模块、存档和当前限制
│   ├─ frame_format.md         真机首帧验证后的帧格式
│   └─ observed_urls.md        真机运行时 URL 与首包观测
├─ client-src/                 apktool 工程（已打补丁，可直接回编）
├─ dist/
│   ├─ MT2_2.10.1_crack.apk    已签名客户端（v1+v2+v3）
│   └─ mt2_crack.ini           登录身份配置
├─ patches/                    三处补丁的改前/改后 smali
├─ server/
│   ├─ stub_server.py          HTTP 入口、业务路由、静态资源与 WS 兼容日志
│   ├─ codec.py                11 字节帧头 + FastBuf 基础编解码
│   ├─ fastbuf_auto.py         按自动生成 schema 编解码消息
│   ├─ fastbuf_schema.json     自动提取的消息结构
│   ├─ opcodes.py              自动提取的 opcode 名称表
│   ├─ *_data.py               战斗、养成、商店、活动、公会等业务处理
│   ├─ data/mt2.sqlite3       SQLite 玩家存档（由服务端运行时创建）
│   └─ tests/                  服务端单元测试
├─ tools/
│   ├─ build_crack.ps1         改端点 → 回编 → 注入资源 → zipalign → 签名 → 校验
│   ├─ set_server.py           改 Settings.txt 端点
│   ├─ capture_log.ps1         真机 logcat 采集
│   ├─ fetch_assets.py         资源清单批量镜像
│   ├─ inject_case_res.py      大小写冲突资源注入
│   ├─ apktool-cli-2.11.1.jar
│   └─ bt/android-14/          aapt2 / zipalign / apksigner / d8
├─ il2cpp/                     dump.cs（16,272 类型）+ DummyDll + 类索引
├─ java-src/                   jadx 反编译 Java 层（2,242 文件）
├─ protocol/                   1,526 条协议消息 + 明文 Manifest
├─ resources/case-res/         回编补的两条大小写冲突资源
└─ build/                      构建中间产物（不入库）
```

## 引用的外部资产（不在本工程内）

| 路径 | 内容 | 用途 |
|---|---|---|
| `D:\crackMT2\base.apk` | 原包 | 回编参考（大小写冲突资源已抽到 `resources/case-res`，正常情况下不需要） |
| `D:\MT2\downloaded-resources\` | 配置表与热更缓存（可由 `assets_archive/` 恢复，见 STATUS） | 服务端配置 / 资源服务 |
| `D:\MT2\analysis-tools\` | il2cpp.h、script.json、战斗逆向笔记 | 深度分析 |
| `D:\MT2\singleplayer\` | Unity 单机工程 | 单机路线 |

## 快速开始

```powershell
cd D:\MT2-PrivateServer

# 1) 改端点（游戏消息实际走 HTTP /ransmit.cgi）
python tools\set_server.py --show
python tools\set_server.py `
    --http "http://192.168.1.x:8080/ransmit.cgi?serverId={0}&userid={1}" `
    --serverlist "http://192.168.1.x:8080" `
    --role "http://192.168.1.x:8080/plt/67/users/?open_id={0}&channel_id={1}"

# 2) 出包
powershell -ExecutionPolicy Bypass -File tools\build_crack.ps1
#    -> dist\MT2_2.10.1_crack.apk

# 3) 跑当前服务端
python server\stub_server.py --port 8080
# 自检只检查基础 HTTP 列表和 WebSocket 握手，不代替真机业务联调
python server\stub_server.py --port 8080 --selftest

# 4) 需要新增运行时证据时抓真机日志
powershell -ExecutionPolicy Bypass -File tools\capture_log.ps1

# 5) 编解码单测
python -m unittest discover -s server\tests
```

## 关键结论

- 客户端：`com.locojoy.mt2.mi`，Unity 2021.3.14f1，IL2CPP metadata v29，无壳、无签名校验。
- 登录回调协议：Java 侧 `UnitySendMessage("SDKCallBack","loginCb","1 <channel> <uid> <session>")`；
  补丁已切在这里（免小米账号），身份由 `mt2_crack.ini` 提供。
- 实际游戏消息通道是 HTTP POST `/ransmit.cgi`；请求和命中协议 handler 的响应体为 Base64 二进制帧。首帧和 11 字节帧头见 `docs/observed_urls.md`、`docs/frame_format.md`。`/proxy` 只保留 WebSocket 握手和帧日志兼容，不承载当前已观测的登录业务链。
- 消息由 `server/codec.py` 与自动生成的 `server/fastbuf_schema.json` 编解码，再由 `server/stub_server.py` 分发到各业务模块；模块清单及调用边界见 `docs/当前实现与业务逻辑.md`。
- 普通副本战斗在客户端运行；服务端接收战斗结束请求并生成结算。当前结算处理没有在服务端复算战斗过程或校验伤害证明，详见业务逻辑文档。
- 资源清单仍从 CDN 热更；服务端静态资源路由只从 `out/assets` 和外部 `LocalCache` 查找文件，不会自动镜像整套 CDN。
- 玩家状态由 `server/player_store.py` 写入 `server/data/mt2.sqlite3`；首次启动会从旧 `save_10001.json` 导入并保留 `.pre_sqlite.bak`。当前仍固定 `userid=10001`，尚非多账号隔离存档。
- 资源不在 APK 内：APK 只有 11 张 Texture2D，美术/音效/配置按 `AssetBundleList.txt` 从 CDN 热更。

## 约定

- 每个结论附证据（帧 hex / logcat / 抓包），假设写进 `docs/frame_format.md` 不算事实。
- 阶段门禁：阶段 0 验收前禁止实现 `S2C_*` 应答。
- 大文件不入库，见 `.gitignore`。阶段 tag：`m0`…`m6`。

## 当前实现说明

`docs/当前实现与业务逻辑.md` 按当前路由代码整理业务模块、配置与资源依赖、持久化方式和已知限制。当前阶段以 [STATUS.md](STATUS.md) 为准；施工计划中的阶段定义与后续实际演进有偏差，已在计划末尾追加说明。
