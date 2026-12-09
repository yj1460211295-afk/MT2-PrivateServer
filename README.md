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
│   ├─ frame_format.md         帧格式（待真机首帧验证后填）
│   └─ observed_urls.md        运行时真实 URL 观测表（待填）
├─ client-src/                 apktool 工程（已打补丁，可直接回编）
├─ dist/
│   ├─ MT2_2.10.1_crack.apk    已签名客户端（v1+v2+v3）
│   └─ mt2_crack.ini           登录身份配置
├─ patches/                    三处补丁的改前/改后 smali
├─ server/
│   ├─ stub_server.py          4 个入口 + WS 帧日志
│   ├─ codec.py                帧头 + FastBuf 编解码（假设版，待真帧修正）
│   └─ tests/                  编解码单测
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
| `D:\MT2\downloaded-resources\` | 261 个 bundle、706 张配置表 | 资源镜像 / 单机线 |
| `D:\MT2\analysis-tools\` | il2cpp.h、script.json、战斗逆向笔记 | 深度分析 |
| `D:\MT2\singleplayer\` | Unity 单机工程 | 单机路线 |

## 快速开始

```powershell
cd D:\MT2-PrivateServer

# 1) 改端点（指向你的服务端）
python tools\set_server.py --show
python tools\set_server.py --ws "ws://192.168.1.x:8080/proxy" `
    --http "http://192.168.1.x:8080/ransmit.cgi?serverId={0}&userid={1}" `
    --serverlist "http://192.168.1.x:8080" `
    --role "http://192.168.1.x:8080/plt/67/users/?open_id={0}&channel_id={1}"

# 2) 出包
powershell -ExecutionPolicy Bypass -File tools\build_crack.ps1
#    -> dist\MT2_2.10.1_crack.apk

# 3) 跑服务端骨架
python server\stub_server.py --port 8080
python server\stub_server.py --port 8080 --selftest

# 4) 抓真机日志（阶段 0 的输入）
powershell -ExecutionPolicy Bypass -File tools\capture_log.ps1

# 5) 编解码单测
python -m unittest discover -s server\tests
```

## 关键结论

- 客户端：`com.locojoy.mt2.mi`，Unity 2021.3.14f1，IL2CPP metadata v29，无壳、无签名校验。
- 登录回调协议：Java 侧 `UnitySendMessage("SDKCallBack","loginCb","1 <channel> <uid> <session>")`；
  补丁已切在这里（免小米账号），身份由 `mt2_crack.ini` 提供。
- 战斗在客户端算（81 个 Battle 类、`AiActor` 420 方法），服务端只需下发关卡、校验结算。
- 传输层：WebSocket `/proxy`，自定义帧头（`SocketMgr.HeaderSize`/`OpcodeType`/`version`/`option`/
  `PackageOptionMaskCompress`）+ FastBuf 序列化（字段顺序 = 类字段顺序）。
- 资源不在 APK 内：APK 只有 11 张 Texture2D，美术/音效/配置按 `AssetBundleList.txt` 从 CDN 热更。

## 约定

- 每个结论附证据（帧 hex / logcat / 抓包），假设写进 `docs/frame_format.md` 不算事实。
- 阶段门禁：阶段 0 验收前禁止实现 `S2C_*` 应答。
- 大文件不入库，见 `.gitignore`。阶段 tag：`m0`…`m6`。
