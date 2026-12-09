# 状态（2026-12-09）

工程定位：原客户端 + 自建服务端。单机 Unity 线不在本工程，见 `D:\MT2\singleplayer`。

## 已完成

- [x] **阶段 0（真机观测）**：抓取真机 logcat 与 138 字节 `C2S_Login` 首帧，确认实际传输为 HTTP POST `/ransmit.cgi?serverId=...&userid=...` Base64 二进制帧（`docs/observed_urls.md`、`docs/frame_format.md`）
- [x] **阶段 1（传输与编解码）**：按真机首帧重构 11 字节帧头与 FastBuf 编解码（`u16 LE` 字符串、`i16 LE` 列表计数），2,813 类与 1,536 条 opcode 自动提取自 `il2cpp/dump.cs`（`server/codec.py`、`server/fastbuf_auto.py`、`server/fastbuf_schema.json`、`server/opcodes.py`）
- [x] **阶段 2（登录与选服）**：服务器列表 JSON（`GameConfigInfo`/`GameServerInfo`）、公告与 `C2S_Login` → `S2C_Login` 角色进服主链
- [x] **阶段 3（数据同步与持久化）**：`server/battle_data.py` 与 `server/data/save_10001.json` 持久化玩家等级/经验/金币/符石/体力/VIP/卡牌/背包
- [x] **阶段 4（战斗、养成与商店充值）**：
  - 真实 TSV 关卡波次、怪物属性与战斗结算（`C2S_DuplicateCombat` / `C2S_DuplicateEndReq`）
  - 玩家/英雄经验升级、体力恢复上限、关卡星级宝箱（`S2C_PickDuplicateReward` / `S2C_GetDuplicateRemain`）
  - 英雄技能点（`S2C_GetSkillPoint`）、6 部位装备后缀修复（`SingleCiZhuiPanel`）
  - 酒馆权重抽奖十连抽与重复英雄转碎片（`C2S_DrawLotteryCard`）
  - 背包物品展示/使用/出售（`873`/`881`/`883`）、碎片合成英雄（`897`）、英雄升星（`25`）
  - 充值直通回调（`tools/patch_auto_pay.py` 绕过失效官方支付 SDK）与下单/查单发钻（`569`/`577`）
- [x] 客户端可重打包：`dist/MT2_2.10.1_crack.apk`（v1+v2+v3 已签名，`tools/build_crack.ps1` 可复现）
- [x] 服务端单元测试与自检：`python -m unittest discover -s server\tests`（17 tests OK）与 `--selftest` 通过

## 下一步

1. 阶段 5：完善好友/竞技场/公会/邮件等外围模块应答，补齐离线资源镜像（`tools/fetch_assets.py`）
2. 阶段 6：服务端打包 arm64 / Termux，客户端指向 `127.0.0.1` 单机随身运行

## 已知事实（勿重复验证）

- 游戏实际走 HTTP POST `/ransmit.cgi?serverId=...&userid=...` Base64 帧，非 WS `/proxy`。
- `Settings.txt` 已通过 `tools/set_server.py` 指向内网调试服务端，本地测试时配合 `adb` 与 `SplashActivity` 冷启动。
- 客户端 `GameSDK.login()` 与 `GameSDK.pay()` 均已通过 `tools/` 脚本补丁直通 Unity 回调，不再卡死在失效的乐动卓游官方网关。
