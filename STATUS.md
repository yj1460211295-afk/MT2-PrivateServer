# 状态（2026-12-09）

工程定位：原客户端 + 自建服务端。单机 Unity 线不在本工程，见 `D:\MT2\singleplayer`。

## 已完成

- [x] 客户端逆向：Unity 2021.3.14f1 / IL2CPP v29 / 无壳 / 无签名校验（`docs/逆向分析报告.md`）
- [x] 登录链路打通：`GameSDK.init/login` 直通回调 + 跳过协议弹窗（`patches/`）
- [x] 客户端可重打包：`dist/MT2_2.10.1_crack.apk`（v1+v2+v3 已签名，`tools/build_crack.ps1` 可复现）
- [x] 服务端骨架：4 个入口 + WS 帧日志（`server/stub_server.py`）
- [x] 编解码骨架：帧头假设 + FastBuf 原语，8 个单测通过（`server/codec.py`）
- [x] 协议资产：1,526 条 `C2S_*`/`S2C_*`（`protocol/protocol_messages.txt`）
- [x] 符号资产：16,272 类型 / 103,880 方法（`il2cpp/dump.cs`、`DummyDll/`）
- [x] Java 源码：2,242 文件（`java-src/`）
- [x] 资源下载器：`tools/fetch_assets.py`（清单容错、断点续传）

## 阻塞（阶段 0 验收）

- [ ] 真机 logcat：需要以下三项才能继续
  - 资源清单完整 URL（`AssetBundleList.txt?t=`）
  - 第一条 WS 二进制帧 hex
  - 失败点（serverlist 解析 / WS 握手 / 超时）
- 处理方式：`powershell -File tools/capture_log.ps1` → 填 `docs/observed_urls.md`、`docs/frame_format.md`

## 下一步

1. 用真帧修正 `server/codec.py`，把首帧加入 `server/tests` 回归
2. 阶段 2：服务器列表 JSON、角色列表、进入游戏主链
3. 阶段 3：角色/背包/卡牌最小数据同步
4. 阶段 4：`DungeonsCombatReq` / `DungeonsCombatEndReq` 校验与发奖
5. 阶段 5：资源镜像（`fetch_assets.py`）+ 本地静态托管 + 客户端指向
6. 阶段 6：服务端打包 arm64 / Termux，客户端指 `127.0.0.1`

## 已知事实（勿重复验证）

- 官方登录后端仍应答：`GET /plt/67/users/?open_id=1&channel_id=206700700` → `{"code":1001,...}`。
- `Settings.txt` 的 `AssetbundleUrl` 路径已 404，真实资源地址运行时拼装，必须从日志取。
- `mt2_crack.ini` 的 uid/session 只对自建服有效，官方服会拒。
- 客户端 `data.unity3d` 内只有 11 张 Texture2D，无美术资源。
