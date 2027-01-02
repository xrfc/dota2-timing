# Workshop 原生树表与 build 6993 录像核验（2026-12-01）

按[本轮请求](decisions/2026-12-01-tree-identity-audit.md)，接收 Windows 的 **7.42a／ClientVersion 6999／Steam build 27041011** 导出，不重复采集。2394 棵树的原生 ID、实体反查和 XYZ 表已取得，与历史 7.42／6989 地图的坐标完整双射通过。**6993 的全树原生 ID 兼容性仍未认证**，正式知识、训练和行动复盘准入不变。

## 交付包与来源强度

本地 `data/Dota2_TreeIdentity_20261201_191938_279.zip` 为134426字节，SHA256为 `9484f2b04f46b58c2544581ac3f175b6176349b598fd823aac5da920f1b46f93`。

- 17条目全部通过ZIP CRC；清单所列16个包内文件哈希全部匹配，清单自身由ZIP哈希覆盖。
- 控制台提取出的2396条BEGIN／ROW／END与 `tree_identity.txt` 逐字节相同；引擎日志正文逐行一致。首次失败尝试没有树记录，未拼接多次输出。
- 原Lua与仓库字节一致；实际7.42a副本仅改一行精确补丁断言及提示。现有 `parse_tree_export` 以 `exact_patch="7.42a", expected_build=6999` 成功读取；冒称7.42／6993被拒绝。旧源码和产物未修改。
- 2394个ID、实体编号和XYZ各自唯一，2394次反查一致，ID范围0–2393；与旧地图2394组XYZ完整双射。`replay_build_equivalence_verified`、`observer_bitplane_semantics_verified`仍为false。
- `steam.inf`给出client/server 6999，引擎日志另有 `server_version: 6999`、`build_version: 6999`。`version`、`script`命令均未识别，实际成功入口为 `script_reload_code run_tree_identity_742a`，纠正了先前提示词中未实测的调用方式。
- 空addon、0机器人、PRE_GAME采集时序与操作记录支持未清树流程；脚本没有逐树测量砍树状态。7.42a标签有交付的官方补丁/本机资源摘录，完整资源成员未打包，不能声称Linux重新读取了Windows资源。

包内声明的当前官方 `dota.vpk` SHA为 `7fc24ff13fcbe6840e5b9d76beb23f681368ecd2aa8b32a1e31e3cda959bd304`，与固定6989 manifest一致。VPK未打包，本机核验的是声明与历史记录一致，**没有重新计算Windows VPK的字节哈希**。未取得可独立归属6993的VPK或其可信完整SHA；地图文件相同也不能自动证明不同引擎构建的运行时ID相同。

## 录像身份和事件覆盖

八场复验已登记压缩包、解压摘要和 `CDemoFileInfo` 比赛号；原始Header与ServerInfo游戏目录均为 `/opt/srcds/dota/dota_v6993/dota`，与既有6993身份一致。Header的 `build_num=10982`、`patch_version=48`及S1事件 `hltv_versioninfo.version=1`不能当ClientVersion或精确补丁标签。沿用manifest中的7.42登记，不据这些整数重新推断字母补丁。

| 比赛号 | 本轮读取范围 | 静态树位置证据 |
|---|---|---|
| 9103393259 | 原始身份、S1描述/事件、ServerInfo | 无直接树ID＋树原点事件 |
| 9103393854 | 同上 | 同上 |
| 9103395615 | 同上，另严格读取原树探针和齐天大圣轨迹 | 150个栖树ID；位置来自英雄身体 |
| 9103406291 | 原始身份、S1描述/事件、ServerInfo | 无直接树ID＋树原点事件 |
| 9103406692 | 同上 | 同上 |
| 9103406760 | 同上 | 同上 |
| 9103407326 | 同上 | 同上 |
| 9103408009 | 同上 | 同上 |

本轮新扫S1消息205／207：每场365种事件描述，八场合计4018条事件，无未知event ID或描述变更。含tree的描述只有 `nommed_tree(PlayerID)` 和 `tree_cut(tree_x, tree_y)`，实际实例均为0；后者本身也没有树ID。此前八场S2扫描的493510条消息、0条TREE_CUT沿固定来源闭包复验，未冒称本轮重扫S2。零事件不证明没有砍树，也不排除未识别名称或其他通道的语义。另取八场HLTV版本事件并核对每场98个已加载Gem文件，均与固定回执源码摘要一致。

## 按原生ID直接对照

从冻结的 `probe-final-r3/9103395615` 重放齐天大圣字段差分，核对实体index＋serial、canonical绑定、存活状态、包/tick/游戏时钟，以及 `cell*128 - 16384 + vec` 坐标换算。先用原始 `m_nPerchedTree` 查新表 `native_tree_id`，之后才比较位置；不按数组行号或最近点选树，不把6999会话实体编号当6993录像实体编号。

| 分母 | 结果 | 范围 |
|---|---|---|
| 2914条存活本体样本、163个索引片段 | 150个原始ID全部在新表中存在 | 有表项，不等于直接树原点观测 |
| 全部原始位置 | XY、XYZ精确相等均0；XY距离0.1683–33.1529 | 英雄身体与树原点有偏移，不能当作ID冲突 |
| 旧稳定标准：同一原始XY、至少3 tick且0.5游戏秒 | 87段／86 ID／2623样本 | 事后工程筛选，不是引擎规则 |
| 稳定段沿旧 `64*round(v/64)` 假设比较 | 87/87相符；原始XY精确相等仍0 | 支持有限局部关联，不认证全表 |
| 不作稳定筛选的全部样本 | 2906/2914满足取整假设，8条不满足 | 必须保留例外，取整不是实际解码 |

8条例外分别为ID 1170和833，各4条、持续0.2秒。1170在tick47666–47672（约1359.57–1359.77秒），英雄Y比树高32.03125；833在tick78018–78024（约2371.30–2371.50秒），英雄Y比树低32.75。这是取整假设不成立的样本，不是已证实树ID冲突。

**2244/2394**棵没有原始栖树ID观测；稳定标准只涉及86棵，故**2308/2394**棵没有稳定段支持。直接6993树原点／原生ID→实体反查证据为**0**，已证实ID冲突也为**0**，不能合并为“全表无冲突”。

另有一次 `m_nTreeDisguise=1665`，身体距对应树166.28；该字段不保证身体在树原点。`m_nAcornTree`的61次非哨兵赋值涉及60个值，2627–5851，不能套用0–2393静态表。探针451个已观察类中没有静态树实体记录，有65个临时树实体身份，不能用临时树补齐静态表。

## 来源线索与后续

八场ServerInfo均有111363字节 `game_session_manifest`，SHA256一致：`c3fff93f75c862fe29a63f34e43ba6586e89c1d69e9a1982dc611652ad0406da`。固定解析器没有该不透明载荷的解码实现，它的SHA不是 `dota.vpk` 的SHA。

9103395615的SpawnGroup_Load在tick8明确加载 `worldname=dota`；头部 `map_name=start` 是初始地图，不能误判为对局没有载入dota。加载清单有后续ManifestUpdate，首段载荷不能当完整地图来源。协议 `BotWorldState.EventTree` 虽定义树ID和位置，本轮普通录像没有可用路由，类型定义不是实测数据。

下一步可沿已有录像调查资源清单编码和直接树身份来源，再决定显式兼容准入。**不要求重复导出6999**。直接来源补齐前，保存完整6999候选表和6993局部诊断，完整树状态回放、行动复盘及训练仍未开放。

## 复现与验收

本轮仅新增本地审计和文档，沿用现有 `data.tree_identity` 与严格探针API，无生产模块、依赖、冻结源码或正式知识修改。主审和独立扫描归档于本地 `reports/tree-identity-audit-20261201/`，原ZIP保留。

```bash
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 .venv/bin/python \
  reports/tree-identity-audit-20261201/audit.py \
  --output reports/tree-identity-audit-20261201/run-new
```

输出目录须不存在。主审284项输入前后复验；独立实现的150 ID、2914样本、87稳定段和8条例外统计一致。S1补扫和HLTV核验是单独脚本，不能把上面主审命令描述成包含这些新扫描。可分发摘要与全量验收见[验收记录](archive/acceptance/tree-identity-crossbuild-20261201.json)；日志、ID表和逐样本位置不随Git分发。
