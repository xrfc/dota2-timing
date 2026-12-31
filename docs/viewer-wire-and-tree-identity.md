# 树身份与临时视野来源：长度写入补证（2026-11-28）

2026-12-01：[6999原生树表与6993录像核验](tree-identity-crossbuild-audit.md)已完成本轮检查。2394棵原生表已收到，与旧6989坐标双射通过；6993全表兼容仍未知，不重复导出6999。本页昼夜ID、协议片段、候选格网及[弹道／实体核验](viewer-projectile-motion.md)与树表共五项成果，已在本地整合，组合验收已通过，已通过PR #63合入main，见[整合说明](archive/history/evidence-integration-20261201.md)。各日期章节的验收属于原独立分支。

当前排期按[计划§7](development-plan-2026-10-30.md#7-状态表唯一进度来源)：组合验收后建立独立7.42a来源／差异资产，再做有界录像回归；新增采集额度待明确，M2–M4合成工程可并行。树身份与有效视野各自保留能力门禁，不阻塞其他7.42a开发。下文11月28日及11月30日的“未取得／尚未实测”均为当时状态。

2026-11-28按[当轮授权](decisions/2026-11-27-viewer-wire.md)，复用已有八场精确7.42/build6993工程录像。上一轮的86个栖树局部关联仍成立；本轮补齐临时viewer的协议逻辑长度和有效标志消费，并为完整树身份建立严格入口。**完整树映射、游戏意义上的有效视距、技能来源归因和完整FOW仍未认证。** 正式知识保持7.41f，行动复盘及训练门禁不变。

## 已完成与未完成

| 项目 | 当前证据 | 边界 |
|---|---|---|
| 容器长度 | 八场594次长度写入，在固定Gem把长度写入FieldState前截取 | 是解码后的协议值，不声称直接保存了每个字段的原始bit流 |
| 当前协议成员 | 270234次字段写入、80个容器实体身份；按长度、valid、队伍与实体进入/离开状态重放 | slot会复用，不是80个技能来源；有效标志也不证明视距或具体法术 |
| 有效标志变化 | 51799次true→false、51581次false→true | 是槽位标志变化，不是等量技能施放或独立来源生命周期 |
| 独立核验 | 109448个包/实体状态，2677603次成员出现；原探针19529快照的2844048字段值一致 | 统计分母为重复观测，不是独立游戏样本 |
| 完整树身份入口 | 解析完成标记、精确补丁/声明build、原生ID双向实体检查及XYZ一一对应校验 | 11月28日尚无全表；12月1日已取得6999表，6993的86局部关联仍不能推广其余2308棵 |
| 维护耦合 | 解析环境准备提到共享data接口，B线experiments负责运行和发布，CLI只收参数 | 旧CLI仍保留供冻结产物复现；没有批量搬迁或忽略旧哈希 |

八场实际长度最大值为27–63；没有观察到缩短正例。因此缩短/清空/再扩展由合成回归验证，不冒充实战证据。仅依据逻辑长度还不够，范围内的槽也可能`m_bValid=false`或字段未完整观察。对这种槽保留原值和未知，不把容量、残存字段或缺失值变成有效视野。

## 代码接口与迁移

- `data.map_capture_environment.prepare_capture_environment(spec_path, pins, match_allowed=...)`：准备固定来源、解析器与依赖；调用方必须注入比赛用途检查。与旧`capture_map_runtime.prepare()`的准备结果和输入清单做等价回归。
- `sources.viewer_wire_capture`：只接录像和明确match/build；临时包裹固定解析器的`read_fields`和`FieldState._set_compact`，采集长度及成员写入；无论成功或异常都恢复hook，不修改解析器源码和解码结果。记录完成包、tick、最终暂停感知时钟，以及仅team/version变化的事件。
- `data.viewer_wire_io`：旧锚点登记、真实身份与留出检查先于正文；严格核对新生产者闭包和迁移声明、依赖、大小与摘要。旧回执不能冒充新捕获。
- `data.viewer_membership`：纯重放，容器长度与存储容量分离。长度缩短移除越界成员，再扩展不复活已删槽的旧字段；包内写入完成后才产生快照。无序、缺写入、无创建基线、缺失时钟和未解释的容器中间层写入拒绝消费。
- `experiments.awareness.viewer_capture`：私有解析器副本、捕获、前后来源复验和原子发布。`capture_viewer_wire.py`仅为CLI；不再动态导入另一个CLI。
- `data.tree_identity`：纯解析/对账，不根据数组排序、邻近坐标或缺省值补原生ID。

迁移登记`pinned-capture-preparation/1`位于`data/viewer_wire_io.py`，只接受旧`capture_map_runtime.py`摘要`b5b16f78d4c4330e9909c98a7ab5bc31e1fb2fde4cdb3ffc3a27e1fde032504b`。模式为**new-capture-only**：原生产者不改，新捕获固定新接口摘要，旧产物不重贴标签。这不是允许任意旧哈希过关的通用迁移。

## 运行与存储

采集spec为`viewer-wire-spec/1`，其余字段与上一轮登记锚点相同：`exact_patch`和`anchor.capture/receipt`（绝对路径与SHA256）。仅接受已登记八场来源，必须使用新进程、新输出目录：

```bash
PYTHONPATH=src .venv/bin/python scripts/capture_viewer_wire.py \
  --spec reports/patch742-viewer-wire-20261127/spec.json \
  --output reports/patch742-viewer-wire-20261127/capture-new

PYTHONPATH=src .venv/bin/python scripts/build_viewer_membership.py \
  --capture /absolute/capture.json --capture-sha256 <sha256> \
  --receipt /absolute/receipt.json --receipt-sha256 <sha256> \
  --output /absolute/new-membership-directory
```

八场最终捕获为`capture-<match_id>-r2/`、派生为`members-<match_id>-r2/`。捕获合计50884281字节；派生63023597字节。派生以不可变`member_states`表存槽位原值和资格，帧内`member_state_ids`按逻辑成员顺序引用；相同内容完全展开参照607632263字节，去重节省89.63%。参照是同信息编码计量，不是压缩包或另一个可直接消费格式。不要在下游持久化重复展开快照。

## 完整树ID的缺失来源与可执行准备

**本节保留2026-11-28的准备记录。** 12月1日已收到7.42a／6999实测交付，实际通过 `script_reload_code` 触发，`version` 未被识别；版本依据改用交付中的 `steam.inf`、Steam清单与日志。实际脚本和完整性检查见[跨build核验](tree-identity-crossbuild-audit.md)。下面的示例与“尚未执行”不能作为当前待办，6993缺口仍保留。

现有Workshop `mapdata.json`的2394棵树只含坐标与team，没有原生ID或实体编号。本地新增覆盖账本逐棵保留`native_tree_id=null`；86处另记局部栖树关联，完整原生映射状态为false。新增字符串表清单只是覆盖调查，没有把资源名称或数组序号解释成空间身份。

已准备[只读导出辅助脚本](../tools/workshop/export_tree_identity.lua)，在已有精确7.42的Workshop原地图、清树前手动运行；不启动客户端，不创建/摧毁/复活树。辅助脚本枚举`ent_dota_tree`，读取实体坐标和`GetTreeIdForEntityIndex`，再用`GetEntityIndexForTreeId`做反向检查，最后打印带BEGIN/END和总数的记录流。build是调用者依据控制台version输出填写的声明，不冒充脚本测得的版本。

在现有addon的VScript环境中加载该文件后，调用返回函数，例如`export_tree_identity("7.42", 6993)`；6993仅为例子，须填写实际client build并另存version输出。读取端`parse_tree_export(text, exact_patch="7.42", expected_build=实际build)`再交给`reconcile_tree_identity(map_trees, rows)`，要求所有树的XYZ精确覆盖且ID、实体、坐标均唯一。跨build仍需额外录像对账，字母补丁不继承；完整坐标覆盖也不证明观察者树位平面语义。

辅助脚本尚未在游戏内执行，本环境也没有Lua运行时；已测试Python解析与完整性门禁，不能把合成正例当实际原生导出。用户是否仍持有精确7.42 Tools环境已询问，在来源补齐之前保留完整映射缺口。API依据为[Valve原始更新说明](https://www.dota2.com/reborn/updates/?l=english)及[当前API声明](https://docs.moddota.com/lua_server/)；它们支持转换接口的用途，不证明当前本地地图ID的顺序。

## 自检与后续

首版复核发现只有team/version变化时可能不输出，已保留r1为中间记录，补回归后八场重跑r2。发布时复验全部来源和解析器副本，结果见[可分发验收摘要](acceptance/viewer-wire-20261127.json)；独立重放及旧字段对账见本地`reports/patch742-viewer-wire-20261127/independent-audit.json`。41项新增测试及旧探针/架构专项共165项通过；最终全库结果和文件指纹另存同目录`full-check.json`。

2026-11-28当时的后续（11-30进展见下节）：优先接收/核验原生树ID表，并继续临时viewer格网单位、radius单位、type含义和具体来源归因；已有协议成员状态不重复列作尚未提取。当前29种候选type原值未解释，不能按经验编号配技能。有效英雄视距、完整FOW、昼夜HeroID_t显式解码迁移、动态阶段/目标计时和剩余机制条件继续按计划推进；不以新工程通过数代替训练和行动效果验收。

## 2026-11-30：昼夜来源ID显式派生

按2026-11-30当时计划①，新增 `legacy-daynight-hero-id/1`，模式为 **new-derived-output-only**。这次只把固定八场旧 `map-vision-evidence/1` 的 `m_pGameRules.m_nTemporaryDayNightSource` 从 legacy uint32 明确派生为 signed zigzag int32；保留原值、字段是否出现、原tick／暂停感知时间、三种临时昼夜旗标。旧捕获、旧回执和兼容解析器逐字节保持不变。它不是重解析录像，不把旧回执改称新生产者。

依据是此前已固定的[Gem类型表](https://github.com/whanyu1212/gem-dota/blob/8aec34336f204b36367d9627ee02cf34f4de53d6/src/gem/schema/field_decoder/type_resolver.py#L123)和[Manta正负值测试](https://github.com/dotabuff/manta/blob/d4e46471014a651801c045c001816168a93e4e5e/field_decoder_test.go#L46)。转换为 `(raw >> 1) ^ -(raw & 1)`，不是简单除二：42→21，9→−5；0、负数保留原数值，不自行解释哨兵含义。八场中的实际数值范围和合成负值／边界测试分别报告。

实现分层：

- `data.daynight_source.project_daynight_source`：纯派生，严格检查7.42/build6993、字段类型／编码元数据、结束状态与逐帧时钟。缺失或null保持未知；非零来源且旗标全false仍记为关闭旗标下的原值，不推出持续施法。
- `data.daynight_source_io`：登记八份旧回执SHA及固定legacy类型表／scalar解码器SHA，真实身份／用途检查先于捕获正文；沿公共读取复验旧依赖闭包。新回执固定新生产者集合，消费者确定性重派生核验每个值，拒绝重复解码、字段篡改和迁移声明缺失。
- `experiments.awareness.daynight_source`：注入用途门禁，发布前复验全部输入，原子写入新目录；CLI仅收参数。没有动态加载旧CLI或修改冻结模块。

```bash
PYTHONPATH=src .venv/bin/python scripts/build_daynight_source.py \
  --capture /absolute/registered-vision/capture.json --capture-sha256 <sha256> \
  --receipt /absolute/registered-vision/receipt.json --receipt-sha256 <sha256> \
  --output /absolute/new-daynight-directory
```

来源必须是代码登记的 `reports/patch742-evidence-20261127/vision-r1/<match_id>/` 八份回执，不能只换路径或把其他补丁套入。输出为 `daynight.json` 与 `receipt.json`。消费使用 `read_daynight_source(output_ref, receipt_ref, pins=..., repository_root=..., match_allowed=...)`，必须提供用途判断；全知诊断仍不能作为观察者特征。

本地正式本轮产物为 `reports/daynight-source-20261130/r2/`；初版目录保留为中间记录。独立核验将旧uint32重新编码成varuint字节，再调用固定Gem `signed_decoder`，逐帧对照新ID、旧原值、旗标、字段出现状态和时间，并通过严格消费者读回；输入前后摘要复验。八场共 **17,368帧**：17,360帧来源已知、8帧未知；已知解码值仅0／48／135。三种旗标全false共17,219帧，其中3,404帧来源非零；至少一种旗标true共141帧。没有真实负数正例，负数与int32边界仅由合成回归覆盖。352个来源／生产者／产物文件前后复验一致。可分发摘要见[本轮验收](archive/acceptance/daynight-source-20261130.json)。

未完成项仍是：全局HeroID_t解析器与draft的 `hero_id // 2` 联动迁移、NetTimeOfDay归一化与昼夜相位、具体施法实体／技能归因和有效视距。当前仅消费旧原值而不进入draft路径，避免重复折半；这不意味着全局解析器已经修正。原生树ID、viewer单位／类型以及剩余动态阶段／机制条件继续按计划推进。

验收：新增47项回归通过；最终 `scripts/check.py --scope all` 全部通过（Ruff、格式、pytest、学习／知识unittest及Node检查）。验收前后802个源码／配置文件指纹一致，含未跟踪新源码；26个冻结来源检查通过。首轮发现混合编排测试遗漏scope登记已补，十个本机HTTP测试的沙箱socket限制在受控验收环境重跑通过；初轮日志保留，详见验收摘要。

## 2026-11-30：协议有效片段与来源连续性

在已完成的长度／成员重放之上，新增 `viewer-protocol-lifecycle/1`。它按实体index＋serial＋槽位划分**协议有效观察片段**，保存首次／末次观察、关闭边界、原始grid／radius／type轨迹及队伍／版本。valid失效、长度缩短、实体离开、队伍／版本／type变化都会打断连续性；原始包内先失效再恢复的写入即使没有改变包末成员表，也不能丢掉边界。位置或半径改变本身不视为新来源。

八场7.42/build6993实测：

| 核验内容 | 结果 |
|---|---|
| 完成包／实体观察 | 109448次 |
| 协议有效槽位观察 | 1232014次，每次恰落入一个有效片段 |
| 有效片段 | 52487段 |
| valid关闭 | 51799段 |
| valid仍true时type变化 | 399处，关闭旧段并开始新段 |
| 捕获结束仍未见关闭 | 289段，右删失，关闭时间保留null |
| type原值覆盖 | 29种；未赋予技能名称 |
| 严格读取及独立核验输入 | 370文件，前后摘要无漂移 |

这些数值是重复协议观察与切段计数，不是技能施放次数。slot不变、type不变也可能被同类来源复用，因此连续片段不保证物理来源身份。八场实际关闭原因仅valid失效或type变化；包内false→true、缩短再扩展、队伍／版本变化等边界以合成测试覆盖，不能声称已有对应实战正例。暂停期间允许相同game_time；跨度只表示已观察时段，既不推算未观察的过期时间，也不把末次更新时间当实际结束。

实现与调用：

- `data.viewer_lifecycle.project_lifecycle`：复用冻结 `viewer_membership` 的包末成员重放，再核对原始写入保留片段边界。只追加新模块，旧生产者字节不变。
- `data.viewer_lifecycle_io.read_lifecycle`：先复验已登记八场的真实身份／用途、旧捕获及来源闭包，再核验新生产者集合，并确定性重建检查全部输出；新旧回执不能互换，不能重贴旧产物标签。
- `experiments.awareness.viewer_lifecycle.run`：注入用途门禁、复验输入并原子发布新目录；`build_viewer_lifecycle.py`只收参数，不动态加载旧CLI。

```bash
PYTHONPATH=src .venv/bin/python scripts/build_viewer_lifecycle.py \
  --capture /absolute/capture-<match_id>-r2/capture.json --capture-sha256 <sha256> \
  --receipt /absolute/capture-<match_id>-r2/receipt.json --receipt-sha256 <sha256> \
  --output /absolute/new-lifecycle-directory
```

输出 `lifecycle.json` 与 `receipt.json`；片段引用集中存储的原值变化采样，未改变的原值不重复展开。本地本轮产物为 `reports/viewer-lifecycle-20261130/r1/`。独立核验使用此前固定SHA的成员表，在每个原始事件包／实体检查片段覆盖及轨迹，再查原始valid／type写入证明关闭边界；不只依赖同一派生器自我读回。[可分发验收摘要](archive/acceptance/viewer-lifecycle-20261130.json)。新增31项回归，含来源失配／用途拒绝、无覆盖发布、输入漂移、伪造派生体与回执。

上游复查：2026-11-30的GitHub API返回 `leamare/dota-map-coordinates` 唯一master仍指向[f793787e（7.41）](https://github.com/leamare/dota-map-coordinates/commit/f793787ecf402f52c9e698da260b02f041256898)，没有开放PR或release。Gem的 `src/gem/data` 最新仍是已知11-24的7.42泉水坐标更新，不是完整树身份表。查询范围及工具限制见[证据](archive/acceptance/map-upstream-20261130.json)；未替换正式或本地候选地图。

当时的后续缺口为原生树表、viewer坐标／半径单位和29种type／具体技能来源。12月1日更新：6999原生表已取得，6993完整兼容仍未知。新片段提供时间边界和原值轨迹，不认证有效视距或完整FOW。[PR #58](https://github.com/xrfc/dota2-timing/pull/58)当时独立交付、未合并，本主题不依赖它；本轮已一同纳入本地整合。全局解析器／draft迁移仍另做。

最终串行全库验收通过：4122项pytest、22项学习／知识unittest、Ruff／格式与Node检查；含未跟踪新源码的802文件指纹前后一致，26冻结来源检查通过。日志及摘要见验收记录。

## 2026-11-30 临时视野的候选格网与弹道半径

本轮用三场已有 7.42/build6993 工程录像探索格网步长与平移，再固定公式检查其余五场。对世界坐标的 X、Y 分别取 `floor(world / 64) + 148`，原始格号 g 对应世界坐标区间 `[64*g − 9472, 64*(g+1) − 9472)`。−9472 是按录像观察得到的格子下边界，与 Workshop 采样边界分开记录。落到同格只把中心缩小到一个 64×64 区间。

英雄参照取另一个捕获通道中存活、活跃且身份明确的英雄本体，重新核对 cell/vec/world 换算。只对齐同一非负游戏时间和同一 tick；英雄采样没有包序号。viewer 使用有变化的容器快照中的协议有效槽位，同一 tick、类型和格子去重。每项只问是否有至少一名英雄落在此格，不挑选最近英雄、不跨时刻补位置。工程实现与本次选择的对照条件如下。

| 比较范围 | 不同 tick／类型／格子观察 | 候选公式同格 | X 平移一格 | 交换 X/Y | 步长 32 | 步长 128 |
|---|---:|---:|---:|---:|---:|---:|
| 全部八场 | 79494 | 4651 | 713 | 194 | 31 | 187 |
| 固定公式后复核的五场 | 34421 | 2240 | 357 | 101 | 19 | 95 |

八场逐场均出现同方向差异。4651 次同格中有 4485 次来自原始类型 2，其他类型的独立证据很弱。采样重复、英雄与技能共享活动区域，且任一英雄都可命中，所以这些数字不能作为定位准确率、法术标签或独立最终评价。

从同一原录像按原始包序读取 1365 条直线弹道创建消息（直接 471，或 72 封装的 471），记录显式 origin、fow_radius、handle 和包内序号。以服务器 game_dir 复核 build、FileInfo 核比赛号、终局包序号复核 tick。半径统计只比较同包、同 tick 的已变化容器；快照省略的容器没有进入候选集。127 条缺坐标或半径非正／缺失，1054 条没有同格候选，23 条有多个同格候选。剩余 161 条只有一个同格槽位，其中原始半径相等 31 条、不等 130 条。同包同格仍可能对应不同对象，当前无法推导单位倍数或有效视野圈。下一项应寻找可与具体施法实体或移动弹道轨迹对应的独立标识，并核查半径变化。

每场用新进程运行，例如：

```bash
PYTHONPATH=src .venv/bin/python scripts/audit_viewer_grid.py \
  --match-id 9103393259 --output reports/viewer-grid-new/9103393259
```

入口从已登记的八份 wire 回执读取，复验原录像、依赖及消费端源码，重建成员表，在独立目录原子发布 grid.json 和 receipt.json。已有产物位于本地 `reports/viewer-grid-20261130/r1/`。独立核对从冻结成员表和世界坐标半开区间逐条重算匹配，核对全部弹道分组、槽位及 344 份输入。详见[逐场摘要](archive/acceptance/viewer-grid-20261130.json)。[协议片段 PR #59](https://github.com/xrfc/dota2-timing/pull/59)与[昼夜来源 PR #58](https://github.com/xrfc/dota2-timing/pull/58)独立交付。

11月30日复查本地 Workshop 原始 zip 清单时，材料仅含既有坐标，2394 棵初始树的原生 ID 表尚缺；当时已取得的 86 个局部关联不变。12月1日交付已补齐6999全表和实际版本证据，6993仍须独立核验，详见[树表报告](tree-identity-crossbuild-audit.md)。已有五份地图 JSON 保持原版本与来源身份。

2026-12-01 更新：[八场直线弹道与临时视野轨迹](viewer-projectile-motion.md)复用已登记的协议片段，对齐发射、销毁、英雄位置与槽位样本。1365条创建均找到销毁，24条同包结束；1216条可比较发射得到83对候选，仅2对有一次后续变格。104次同tick英雄快照中97次可唯一定位英雄实体，49同格／48不同格，仍不足以认证技能归属或有效视距。原生树表状态以本页开头的6999交付核验为准。
