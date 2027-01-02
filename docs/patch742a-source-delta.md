# 7.42a独立来源与差异资产

本轮按[已接受排期](decisions/2026-12-01-patch742a-development.md)建立独立候选来源。#58–#62已由[整合PR #63](https://github.com/xrfc/dota2-timing/pull/63)合入main，所有分支保留。本页产物用于来源检查、差异定位与逐项复核，不切换正式知识，也不使旧模型自动支持7.42a。

## 固定来源

| 来源 | 本次覆盖 | 身份与限制 |
|---|---|---|
| 官方7.42a说明 | 原始JSON、官方补丁列表、全部92条note及其JSON指针 | 说明自身精确标明7.42a；保留全局、英雄、装备、中立装备和野怪条目 |
| 官方英雄API | 127英雄、双语256文件 | API没有补丁/build字段，`source_patch=null`、`patch_verified=false`；取得时间不能替代版本认证 |
| 官方装备API | 旧基线149项的完整原响应、聚合包、566项目录 | 149项是明确选择人口，不是全装备详情；目录与历史登记表差异不能直接称7.42a新增装备 |
| 固定游戏脚本镜像 | 130个英雄/公共文件、装备脚本1份、中立脚本1份 | 第三方GameTracking-Dota2提交`894488b02beb5c67f694c1530befc4ff1722ed75`；`steam.inf`为client/server6999，不代表整个安装逐字节认证 |
| 独立英雄登记表 | 127英雄、736技能条目 | 目标用途7.42a，机制批准0；沿用固定OpenDota身份/角色目录，保留1条混沌骑士子技能英文描述缺口 |

来源目录分别为 `knowledge/hero-capabilities/snapshots/2026-12-01/`、`knowledge/items/sources/itemdata-english-2026-12-01/`、`knowledge/game-files/snapshots/2026-12-01{,-items,-neutral}/`；官方说明及请求证据在 `knowledge/mechanics/reviews/patch-update-2026-12-01/`。[英雄登记表](../knowledge/hero-capabilities/versions/7.42a/hero-registry.json)和[构建回执](../knowledge/hero-capabilities/versions/7.42a/build-receipt.json)独立保存，旧版本不覆盖。

Windows包与镜像的`steam.inf`只差换行；Lina镜像原文为LF，明确转成CRLF后SHA与Windows声明的完整成员哈希一致。原始bytes摘要和换行转换摘要分别保留。这是单文件联系，不把镜像全部资源等同用户安装，也不据此认证6993树ID。已有6999原生树表不重复采集，地图仍引用[跨build审计的能力边界](tree-identity-crossbuild-audit.md)。

## 实测差异与复核边界

| 完整对照范围 | 相同 | 变化 |
|---|---:|---:|
| 英雄双语256文件（bytes与完整JSON统计一致） | 175 | 81 |
| 149装备完整对象 | 148 | 1（skadi） |
| 130个英雄/公共脚本文件 | 91 | 39 |
| 装备脚本 | 0 | 1 |
| 中立脚本 | 1 | 0 |

新旧英雄均127个，ID集合未增删；英文38份变化，中文43份变化，两个herolist均未变。对照的是已固定7.42候选使用的11月19日来源，不读取正式`current.json`冒充基线。新生产者同时保存完整文件bytes比较、完整JSON值差异、增删文件和原始KV文本；KV重复键、顺序及注释不被dict解析丢掉。文件相同、JSON语义相同和机制相同是三个不同结论。

旧装备快照只有聚合包和原响应哈希声明，没有对应原响应bytes；只能复验聚合包与149项清单。新快照补存149响应、目录原文及请求元数据，严格核对聚合的每个完整对象等于对应原响应、subject/ID唯一及149/566两种计数，所以文件比较出现151个新增文件，不等于151件新增装备。转正manifest将内部引用改为相对路径，登记原准备manifest摘要；原HTTP bytes未改变。

全部旧3292候选行保留review_id、整行SHA、原接受/拒绝及待审状态。92条note中88条能通过固定ID定位唯一技能、装备或英雄容器；其中155条旧事实有同subject的直接说明指针。英雄容器身份不证明正文涉及其他技能的身份。其余4条为两条全局规则、德鲁伊熊灵相关1888技能、一个野怪条目，分别保留未归属状态；不按文字相似性补映射。新目录使1942/1951两件装备可直接定位，但旧候选缺其机制行，不能遗漏为“无影响”。

所有3292行继续待审，准入0行；这是新补丁有效性的复核队列，不是3292个新的用户裁定请求。旧裁定与拒绝均保留，先依据已有来源作工程核验，仅真正的研究或语义变化另行决定。原7.42的2496/700/96分区不自动转为7.42a分区。来源检查可用，机制正式准入、行动复盘和训练均未开放。全局反射方向、诡计之雾下野怪行为等变化说明字母补丁也需要机制复核。官方入口为[7.42a说明](https://www.dota2.com/patches/7.42a)，原始响应以本地固定SHA为准。

## 接口与复现

共享`data.patch_source_delta.build_delta`严格读取显式spec、登记的旧来源及旧候选，返回差异正文、输入清单及候选验证对象。`data.patch_source_delta_io`负责不可覆盖的原子发布和确定性读回；CLI只处理参数。新模块不修改旧来源等价证明、7.42专用准入或冻结26源码。

```bash
PYTHONPATH=src .venv/bin/python scripts/build_patch_source_delta.py \
  --spec /absolute/patch-source-spec.json --spec-sha256 <固定摘要> \
  --output /absolute/new-delta-directory
```

spec固定基线`7.42`、目标`7.42a`、候选root/manifest SHA、官方说明ref及五组旧新来源manifest。当前登记五份旧manifest和旧候选registry的路径/SHA，其他基线不能改标签套入。发布前再次核对内容及目录清单，输出`delta.json`和`receipt.json`；消费调用`read_delta(..., target_patch="7.42a", repository_root=...)`，重新派生完整正文并检查生产者清单，不只相信输出摘要。

本地实际spec为 `reports/patch742a-source-preparation-20261201/publication-spec.json`，产物为 `reports/patch742a-source-delta-20261201/r2/`；976项输入/生产者引用和确定性读回均通过。输出约11.2MB，完整原始差异保留在本地报告，不复制到每个候选行。没有本地旧候选/报告的干净克隆须先按[旧候选构建说明](archive/history/patch-asset-binding.md)准备输入。

专项51项已通过，覆盖错字母补丁、基线替换、错摘要、缺/多文件、双语集合、重复JSON键、非有限数值、完整字段差异、所有note及所有候选行、输入漂移、输出竞争和联合重签伪造。独立差异核验不导入生产delta，946个源文件前后SHA一致；最终全库4299项pytest、22项unittest及Ruff/格式/Node均通过，10086文件前后无漂移。r2最终独立核验1819个文件、976项生产者/输入引用全部通过；[可分发验收摘要](archive/acceptance/patch742a-source-delta-20261201.json)。r1为补充装备语义闭包前的历史产物，保留但不冒充当前生产者。合成故障注入不代表真实来源出现同类错误。

本阶段当时的下一项是机制复核与有界录像回归；后续已完成[机制来源连续性](patch742a-mechanics-continuity.md)及[3场6999工程回归](archive/history/replay742a-regression.md)，不再把后者列为未获准或待采集。当前次序只看[计划§7](development-plan-2026-10-30.md#7-状态表唯一进度来源)；新采集数量/用途和研究目标仍需明确，未开展真实训练或重新使用原337场作独立验收。
