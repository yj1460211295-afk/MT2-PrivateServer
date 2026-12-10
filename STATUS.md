# 状态（2026-12-10）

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
- [x] **阶段 5（全外围系统、直购公共化与真机联合调试，2026-12-10）**：
  - **统一点击直购公共化**：`server/pay_common.py` 收口全部直购/充值回调与多模块注册表，客户端 `tools/patch_auto_pay.py` 回传 `1 <productId>|<createTime>` 绕过 `settledOrders` 固定常量拦截；覆盖基础档位、7 类福利直购、战令、节日礼包、限时弹窗礼包、连充（`1800/4664/4754`）。
  - **福利与活动**：修正 `4880/4881` 两段式核销与 `OpResult_Err=5` 错误码、修正 `4883` 剩余可购次数语义；修正聚宝盆 `stone_gain=-1` 信息态与 10 档收口；修正节日商人剩余可购次数、单日/累计充值消费金额；修正嘉年华/积分/幸运转盘与老虎机概率权重、扣费与次数上限。
  - **战令系统**：补齐 `4913` 额外/兑换配置（40+6 条）与 `4679` `extraRewards` 解决面板崩溃无反应；修正 `4677` 分钟单位与剩余购买次数、`payState=1` 购买解锁、`4688` 买等级与 `4704/4706` 一键领奖。
  - **商店与公会**：新增 `server/shop_data.py` 实现杂货铺（`1351`）、勇气商店（`307`）、神秘商店（`1363`）与 VIP 专属商店（`4150`）；修复公会商店/奖章商店 `ItemProperty.type=22` 与 `guildcoin_shop_config` 编号，移除 `1573/307` 旧桩遮蔽。
  - **副本、扫荡与养成**：战斗英雄补齐 `energyMod=10000` / `energyRecover=50` 恢复怒气产生；精英副本大囧龟按 `trench_elite_config` 恢复每日 3 次上限并分离普通/精英进度；普通/精英扫荡 `889->896` 接入真实掉落池与扫荡券 `936`；新增 `server/flame_battle_data.py` 完整实现冰封王座（`1105~1156`、`1601`、`2308`）与 `dupType=17` 隔离；同步 `User.exp_pool` / `exp_pool_limit` 与 `881` 经验药水使用；修正每日任务 `parameter` / `parameter2` 进度方向与 `305` 体力购买动态阶梯价。
  - **路由防呆与离线资源归档**：新增 `server/tests/test_route_coverage.py`（AST 扫描防止悬空 handler 与遗漏路由）；将外部配置表、热更缓存与逆向符号压缩归档至 `assets_archive/`（跨机拉取后直接解压即可运行）。
- [x] 客户端可重打包：`dist/MT2_2.10.1_crack.apk`（v1+v2+v3 已签名，`tools/build_crack.ps1` 可复现）
- [x] 服务端单元测试与自检：`python -m unittest discover -s server\tests`（184 tests OK）与 `--selftest` 通过

## 跨机资源恢复（`assets_archive/`）

换电脑拉取仓库后，按需解压归档包即可补齐外部开发数据与资源：

```powershell
# 1) 还原 il2cpp 逆向符号 (dump.cs + DummyDll) 到本仓 il2cpp/
tar -xzf assets_archive/il2cpp.tar.gz -C .

# 2) 还原 706 张配置表与 292 个热更资源包到外部目录 D:\MT2\downloaded-resources\
New-Item -ItemType Directory -Force -Path D:\MT2\downloaded-resources\files | Out-Null
tar -xzf assets_archive/extracted-config-tables.tar.gz -C D:\MT2\downloaded-resources
tar -xzf assets_archive/LocalCache.tar.gz -C D:\MT2\downloaded-resources\files
```

## 下一步

1. 阶段 6：服务端打包 arm64 / Termux，客户端指向 `127.0.0.1` 单机随身运行

## 已知事实（勿重复验证）

- 游戏实际走 HTTP POST `/ransmit.cgi?serverId=...&userid=...` Base64 帧，非 WS `/proxy`。
- `Settings.txt` 已通过 `tools/set_server.py` 指向内网调试服务端，本地测试时配合 `adb` 与 `SplashActivity` 冷启动。
- 客户端 `GameSDK.login()` 与 `GameSDK.pay()` 均已通过 `tools/` 脚本补丁直通 Unity 回调，不再卡死在失效的乐动卓游官方网关。

## 代码与业务逻辑文档（2026-12-10）

按当前服务端路由和模块实现新增 [`docs/当前实现与业务逻辑.md`](docs/当前实现与业务逻辑.md)，整理 HTTP/WS 入口差异、opcode 分发、业务模块、配置表/资源路径和存档边界。

代码对照补充：当前玩家标识仍固定 `userid=10001`；玩家状态已由 `server/player_store.py` 持久化到 `server/data/mt2.sqlite3`，旧 `save_10001.json` 首次导入后保留为 `.pre_sqlite.bak`。普通副本结束应答固定 `passed=True`，并未在服务端复算战斗或校验伤害证明；支付是本地商品结算流程，没有官方支付凭证校验。阶段 6 迁移还需处理硬编码 Windows 配置表路径（包括 `limit_lottery_data.py` 的单独路径）与资源目录。

## 首批代码优化（2026-12-10）

- 修正空背包重载补回默认物品、普通抽卡余额不足仍发奖的问题；集中资源扣减，并接入配置中的免费次数/冷却及普通抽卡券。
- 更正上述“固定 passed=True”历史描述：普通副本现按上报 result 结算，无开战记录拒绝发奖，当前会话重复结算返回原响应。`out/stub_server_live.log:415,420` 证明 protocolKey 在开战和结算之间变化，关联键改用 userid/key。仍未复算战斗或支持多账号隔离。
- 缩小 HTTP 状态锁，加入请求体长度/超时限制；提交失败恢复玩家状态和战斗上下文，发送失败保留已提交结果。
- 缓存 FastBuf 枚举集合，修正路由测试把程序异常判为通过的问题，清理重复背包定义与分支。
- 临时数据库验证：214 tests OK；18082 端口 selftest 通过；既有真机帧回放匹配第 16 关、仅发一次奖励。详细证据、编码微基准及实现边界追加在 [`当前实现与业务逻辑.md` 第 7 节](docs/当前实现与业务逻辑.md#7-首批代码优化与边界回归2026-12-10)。本轮尚未做新的真机 UI 联调。
