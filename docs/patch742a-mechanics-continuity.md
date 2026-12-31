# 7.42a 机制来源连续性复核

本轮接续[独立来源与完整差异](patch742a-source-delta.md)，逐行核对旧 7.42 机制事实能否保留为 7.42a 的复用候选。来源一致、候选复用资格、用户机制裁定和正式游戏能力是不同状态；这里不开放正式准入、行动复盘、模型训练或跨版本建议。

## 输入与保留规则

基线使用最新工程补证后的 `reports/patch742-admission-20261127/assets-verified/receipt.json`，固定 SHA-256 为 `842306870d25e96bc06b982aff98efe005d82b2af3bf53c1d5566bc38dbfb805`。先复验其完整来源和全部产物，再用已登记的旧生产者重建准入内容。不能用裸 `facts-v27.json` 覆盖这份基线，否则会丢失14行工程条件、关联效果及去重标识。

旧基线有3292行：2496候选可用、700排除、96未准入；8行历史用户批准继续保存在原始行内。每个新行携带完整 `baseline_row` 及规范化内容摘要，目标补丁批准保持 false。历史排除和未准入不会因文本相同自动提升；原始 `decision=reject` 共710行，其中10行仍属原裁决待定队列；700／96按复核状态划分。原有25行 `pending_ruling` 与其他工程证据缺口分别保留，不要求用户重答已定结论。

差异输入固定使用来源资产 r2，通过 `patch_source_delta_io.read_delta()` 重建并核对完整来源、目录清单、生产者和输出。复核范围文件逐条绑定92条官方说明的 JSON 指针与原文摘要，并作为登记输入固定，调用者不能自造一份空影响范围来跳过检查。

## 判定方式

- 英雄技能比较完整中英双语能力对象；物品比较所选范围内完整英文对象。只提取几个字段相同不足以证明来源连续。
- 同时比较完整 KV 定义，保留重复键、顺序和原值，忽略注释与排版；缺失、同名歧义和无法解析均不算相同。完整文件字节相等与单个定义相等分别记录。
- 直接技能、物品说明，以及挂在英雄容器下的说明，均纳入影响范围。英雄容器范围保守覆盖其所属技能，不把155条直接关联行当成全部受影响行。
- 全局反弹说明中的海象飞踢、噩梦、回身踢，以及诡计之雾与中立生物交互，即使自身原文和 KV 没变也保留复核门禁。亡枪是说明中的已有行为参照，不记作本次新增改变。
- 水人复制与所引用技能的交互单独保留。Underlord 的传送门子技能、熊灵说明里的1888数字身份等不能仅凭相近名字声明精确映射。
- 14行工程证据除主体外还要核对其依赖；例如感染关联撕裂伤口。原有触发条件、效果去重和未证明能力必须保留，来源连续不会解除 Fence 范围或 channel 缺口。

`reuse_eligible` 只表示旧行本来候选可用、完整来源连续、登记影响范围未命中且工程依赖连续。它不表示引擎语义已认证，也不自动生成7.42a行动资产。没有历史事实行的新机制、范围外物品和未解决的身份保留在独立覆盖队列中。

## 接口与复现

共享层新增 `data.mechanics_source_blocks`、`data.mechanics_patch_continuity` 和 `data.mechanics_patch_continuity_io`；CLI 只负责参数和调用。旧7.42准入、来源等价和工程生产者不改写。

规格必须含精确 `baseline_patch=7.42`、`target_patch=7.42a`，以及基线回执、差异输出／回执和登记影响范围的绝对路径及 SHA-256。

```bash
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/build_mechanics_patch_continuity.py \
  --spec /绝对路径/spec.json --spec-sha256 <固定摘要> --output /新的产物目录
```

输出 `continuity.json`、只读 `report.html` 和 `receipt.json`。发布前再次检查来源及生产者；目标目录已存在或被其他进程抢先创建时拒绝覆盖。严格消费入口 `read_continuity()` 要求目标7.42a及用途 `source_continuity_review`，重建全部内容和 HTML，并核验精确引用闭包；改写回执或重新计算被篡改产物的摘要不能跳过验证。

## 当前实施与下一出口

本地 `reports/patch742a-mechanics-20261201/r1/` 已发布完整结果，见[验收摘要](archive/acceptance/patch742a-mechanics-20261201.json)。3292行中3068行完整来源相同，553行命中登记补丁影响范围；2069行具备来源复用资格，427行原可用事实需工程复核，另700行继续排除、71行继续补证、25行保留原裁决队列。14行工程证据和8行历史批准完整保留，目标批准为0；7个无旧事实或未覆盖主题单独登记。

工程依赖按其主体关联机制保守设门禁：感染的3条关联效果和1条目标证据依赖也涉及反射机制，因此即使原文不变仍待复核。这解释了仅检查主主体时2073条到最终2069条的差额，并不证明感染基础机制本身发生改变。

正式知识入口仍7.41f，真实模型兼容矩阵为空，6993全树身份和有效视野仍分别保留能力门禁。本轮74项新增专项通过；最终串行全库4373项pytest、22项unittest及Ruff/格式/Node检查全部通过，10097文件前后指纹一致。首次全量发现架构统计表未更新，修复后已重跑全部检查；历史失败记录保留。独立审计逐项复验1717个输入/生产者文件、两个输出及全部原始行、影响范围和复用资格。

下一步针对受影响行和无旧事实的新机制补充明确证据；证据不足不等于机制不成立。7.42a有界录像回归已按累计额度完成3场6999，成功额度用完；7164游戏内秒点、核心字段缺失0（详见本地replay-execution/acceptance-final.json），现有6999原生树导出无需重采；历史8场6993录像不能冒充6999回归。工程回归不能当作新独立模型评价，原337场已评分留出不重复评分。

## 2026-12-01阶段总结：首批41条证据审阅

按既定排期，先审阅427条工程待审中的18条仅原始文字变化及23条英雄基础属性范围；这是只读证据准备，尚未实现生产消费者或修改原标签。固定triage摘要为`9e8b7c7ca3dda9af383a77fcc85917d95e886a338deaadb4eb24566fbaac0eca`；逐行结论与来源引用见[可分发摘要](archive/acceptance/patch742a-mechanics-batch1-20261201.json)，完整本地报告为`reports/patch742a-mechanics-batch1-20261201/batch-review.json`，SHA256 `ad3d23d93f25e3448a1591557eb4d7b90c5ceb71f2c5aab8f2cd60e08568d140`。

| 范围 | 已完成的证据结论 | 仍保留的限制 |
|---|---|---|
| 18条／5技能 | 来源差异来自局部中文翻译，完整英文对象与KV块未变；来源差异标签审阅完成 | 原`raw_record_changed`不删除，不能说完整中英语义等价或本补丁已准入 |
| 全能骑士14条＋力丸8条 | 可建议按旧词表及原事实谓词缩窄英雄基础属性说明的影响范围 | 只是22条范围建议；伤害、治疗量、攻击频率、天赋交互和运行时未认证 |
| 力丸先天背刺1条 | 旧attack_modifier引用自身敏捷倍率，本次基础敏捷30→26 | 保留`official_note_scope_requires_review`，不能把23条整体排除 |

另外保留具体语义限制：干扰者与玛尔斯两条slow仍依赖历史U98裁定；如意棒法旧“四次”不能泛化到天赋减次数，破坏只阻止新层；擎天一击魔晶在多样施法时，英文以instead描述乾坤之跃伤害范围的替代，中文未显式表达；本批不认证替代范围或精确落点，也不能沿用旧“棒末端”表述；玛尔斯回复仍须神杖与竞技场内敌人死亡触发。文字变化已解释不等于这些细节全部重新认证。

复核精确覆盖41个旧row摘要、52个完整双语对象、26个完整KV块、381个JSON字段指针、32个说明引用与18个KV字段值；严格重建原continuity的1717个来源/生产者闭包。总报告56个pin无漂移，主执行者再次复验全部56个文件、41条原阻断和41个子证据指针。此为AI协作审阅，不称为双盲或不同AI批准。原3292行分区仍是2069来源候选／427工程待审／700排除／71证据待补／25既有裁决；新准入、新用户批准、运行时事件认证和生产标签修改均0。

本地复现采用现有`.venv`，设置`PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1`后按顺序运行本地目录的`review_localization.py`、`review_attribute_scope.py`和`combine_review.py`；它们核对固定旧产物与来源，生成ignored审阅报告，不改正式资产。完整来源仍需本机数据，公开摘要不能替代原始输入。未新增采集、训练、评分或改变标签、特征、划分、模型、调参与指标。

下一出口是独立工程审阅schema与严格消费者：绑定review_id、旧行摘要、来源摘要和字段指针，分别保存原标签、来源解释、范围建议与未认证项；禁止通过任意ignore列表跳过阻断。18条不提升为完整机制等价，22条仅限原谓词，力丸1条继续阻断，既有25条用户待决不扩展成41个新问题。本节记录证据准备阶段；后续[PR #69](https://github.com/xrfc/dota2-timing/pull/69)已完成[严格接口阶段总结](https://github.com/xrfc/dota2-timing/blob/40faea55b145270a7b7720575f0745d66b057aad/docs/mechanics-review-consumer.md)，原标签和正式准入仍未改变。

第二批6技能21条冷却/耗魔证据现已通过[PR #70](https://github.com/xrfc/dota2-timing/pull/70)独立实现与验收，见[第二批参数阶段总结](https://github.com/xrfc/dota2-timing/blob/7836c51723e6452b5789d16bbd887fd2de77e55a/docs/mechanics-parameter-review.md)。它固定完整双语对象、KV定义、官方说明和旧行；累计覆盖62条、仍有365条未覆盖，原427队列不减少。该主题未合并，本分支仅以固定提交引用。

第三批固定包已在[PR #71](https://github.com/xrfc/dota2-timing/pull/71)完成，见[第三批固定包总结](https://github.com/xrfc/dota2-timing/blob/d97174cc16958c217d922716c071af46eec548a8/docs/mechanics-review-packet.md)及[固定验收](https://github.com/xrfc/dota2-timing/blob/d97174cc16958c217d922716c071af46eec548a8/docs/archive/acceptance/mechanics-review-packet-20261202.json)；30完整API对象、16KV定义、9条直接说明及1726文件闭包复验通过。累计覆盖82条、尚余345条，API成长项缺口与唯一冰眼旧移速引文冲突不被改写，原427阻断保留。本分支不包含该主题代码。

第四批在同一[PR #71](https://github.com/xrfc/dota2-timing/pull/71)接续完成7主体27条，见[第四批固定包总结](https://github.com/xrfc/dota2-timing/blob/c579221a170d6997cff867b7a1f9f6cd09c24c45/docs/mechanics-review-packet-batch4.md)及[第四批验收](https://github.com/xrfc/dota2-timing/blob/c579221a170d6997cff867b7a1f9f6cd09c24c45/docs/archive/acceptance/mechanics-review-packet-batch4-20261202.json)；28完整API对象、14KV定义、7说明与双包完整复验通过。累计覆盖109条、尚余318条，原427阻断保留。沿用固定包验证器，第三批包不改；本分支不包含主题代码。

2026-12-02全部队列收尾：[PR #71](https://github.com/xrfc/dota2-timing/pull/71)第5–7批完成剩余104主体318条，累计427／未审阅0，见[全部复核阶段总结](https://github.com/xrfc/dota2-timing/blob/f10b46048a6d195264fe4ea24167d90af88f7be5/docs/mechanics-review-completion.md)、[固定验收](https://github.com/xrfc/dota2-timing/blob/f10b46048a6d195264fe4ea24167d90af88f7be5/docs/archive/acceptance/mechanics-review-completion-20261202.json)及[49条优先补证清单](https://github.com/xrfc/dota2-timing/blob/f10b46048a6d195264fe4ea24167d90af88f7be5/knowledge/mechanics/reviews/patch742a-completion-20261202/followups-r2.json)。408完整API对象、208KV定义、31去重英雄上下文、7工程行21依赖引用均复核，五包CLI及独立审查通过。本轮53来源变化、216上下文、49缺口；原481次行级阻断记录与有效427队列保留。正文早前的剩余数是当时阶段快照，本分支仅引用固定提交，不包含主题代码或正式准入迁移。

2026-12-02优先补证：[PR #72](https://github.com/xrfc/dota2-timing/pull/72)固定提交`2f1266500cea3b3dad48e483996a851f5454ed8f`在main独立开发，49条优先问题＋48条前批遗留已形成97行/41主体补证候选与63个未执行对照，见[机制补证阶段总结](https://github.com/xrfc/dota2-timing/blob/2f1266500cea3b3dad48e483996a851f5454ed8f/docs/mechanics-followup.md)、[41主体与63对照](https://github.com/xrfc/dota2-timing/blob/2f1266500cea3b3dad48e483996a851f5454ed8f/docs/reviews/mechanics-followup-20261202.md)及[固定验收](https://github.com/xrfc/dota2-timing/blob/2f1266500cea3b3dad48e483996a851f5454ed8f/docs/archive/acceptance/mechanics-followup-20261202.json)。前四批109均筛查，其余61并非通过。原427生效工程队列、原条件/历史批准与正式入口保留，所有运行对照尚未执行，本分支不包含主题生产代码。

## 2026-12-02接续：首批审阅结果接口

18条文字变化和23条属性范围的审查证据已进入独立[严格复验接口](mechanics-review-consumer.md)。来源解释、限定谓词的范围建议、原生效阻断和正式准入分别保存，旧continuity及3292行分区不修改；实际发布、浏览器与全量验收见新主题阶段总结。既有25条用户待决不扩展为新的重复提问。

## 2026-12-02接续：第二批21条参数来源复核

首批41条严格复验已在[PR #69](https://github.com/xrfc/dota2-timing/pull/69)完成，尚未合并。第二批独立核对6技能21条冷却/耗魔相关旧行的官方说明、完整双语API对象和完整KV定义；[阶段总结、接口与验收](mechanics-parameter-review.md)。两批无重叠，累计覆盖62条、尚有365条未覆盖；全部427条原工程阻断保留，不把证据覆盖当作准入。

## 2026-12-02接续：第三批20条固定参数审阅包

首批41条严格接口[PR #69](https://github.com/xrfc/dota2-timing/pull/69)及第二批21条参数复核[PR #70](https://github.com/xrfc/dota2-timing/pull/70)已完成、尚未合并。本批按计划复核8主体20条直接参数，记录API等级项覆盖缺口与冰眼一条旧引文冲突；[阶段总结与复验](mechanics-review-packet.md)。原行与阻断保留，累计覆盖82条、尚有345条未覆盖，原427生效队列不变。


2026-12-02接续：[第四批固定包](mechanics-review-packet-batch4.md)核对7主体27条范围、基础伤害、移速及数组长度变化。与前三批82条不重复，累计覆盖109条、尚余318条；有效工程复核队列仍427，覆盖不是准入。复用PR #71已登记验证器，第三批包字节不改；神杖/形态条件、战斗专注历史措辞冲突及旧补丁批准不跨版本推广。验收结果以第四批总结及其固定摘要为准。


2026-12-02全部队列接续：[总阶段总结](mechanics-review-completion.md)按用户授权对剩余318行实施第5–7批，前序109行及原continuity不覆盖。第5–7批逐行审阅、完整重建及交叉审查已完成，427个工程ID审阅集合精确闭合，保留每条原阻断、条件和历史批准；该覆盖不改变原427生效队列或正式准入。验收状态只以总阶段和固定摘要记录为准。
