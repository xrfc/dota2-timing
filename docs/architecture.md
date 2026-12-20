# 项目架构：共享底座＋两条产品线（更新于2026-12-20）

## 每局关键决定

[短复盘](carry-focus.md)接在既有的两份匿名投影之后。数据层没有文件入口。用 `data.carry_focus.review(pace, recovery)` 按双方原顺序独立核对并选题。身份不确定时保留原因，`report` 为 `None`。有时间线但缺证据时保留 `sequence` 和 `contacts`，`picks` 为空。

| 环节 | 接口与约束 |
|---|---|
| 同一次观察 | [audit](../src/dota_items/data/carry_focus_audit.py) 复用 `carry_recovery.reconcile`，核身份、900 秒、两套间隔、线野计数与正向收包。覆盖全部交手、暂停、试算、目标可见性和连续末段，包括没有进入清单的观察 |
| 当时比较 | [choices](../src/dota_items/data/carry_focus_choices.py) 从已冻结的局面和建议产生候选。[questions](../src/dota_items/workflow/carry_focus_questions.py) 只接当时条件和此前线野出手，不接实收、行动结果或名次 |
| 实际走法 | [trail](../src/dota_items/data/carry_focus_trail.py) 先跟本人行动和中断，再按时间核对每一批款。[review](../src/dota_items/data/carry_focus.py) 合并重复任务和动作区间，选至多三处。按时钟输出，另记优先级、未入选原因和逐秒活动 |
| 输出 | [notes](../src/dota_items/workflow/carry_focus_notes.py) 给文字与[离线页](../src/dota_items/workflow/carry_focus_report.py)同一套解释。[工作流](../src/dota_items/workflow/carry_focus.py)的 `publication()` 只从原两组构造函数重做。受限 `local()` 校验六个既有文件、输入登记、目录权限和公开版本，再在原目录独立写出。两种输出不能混用 |

原件与身份计算仍走既有合并入口。本轮没有新增解析器字段、录像参数、服务、训练或运行时依赖。[清单与验证](validation-and-delivery.md#一号位关键决定复验)。

## 交战结束与重新出手

[恢复发育](../src/dota_items/data/carry_recovery.py)的 `with_pace` 共用一份观察重算旧时间线与新结果，`review` 只返后者。`reconcile` 逐项核身份、交手起点、观察边界、首次命中、逐秒活动和付款。输入仍为原分路、帧和事件。未确定身份时不派发问题。

| 环节 | 接口与隔离 |
|---|---|
| 暂停 | [freeze](../src/dota_items/data/carry_recovery_options.py) 用当秒及更早采样和严格早于当秒的动作。目标连接键只在内存传递。[compare](../src/dota_items/data/carry_recovery_choice.py) 按状态、队友、塔线、最近可见资源给出八组试算 |
| 揭晓 | [trail](../src/dota_items/data/carry_recovery_trail.py) 在第一次同类命中或中断处停止逐秒判断，单独追款。对照实际接近和同一只兵的进塔时间。[assess](../src/dota_items/data/carry_recovery_return.py) 反向检查紧邻命中的连续时段，保留初筛、移动尺度和排除原因 |
| 交付 | [工作流](../src/dota_items/workflow/carry_recovery.py) 公开入口仅构造[本轮练习](../src/dota_items/workflow/carry_recovery_examples.py)与旧连续练习，受限入口核前序投影和两份复盘。[文字](../src/dota_items/workflow/carry_recovery_notes.py)和[离线页](../src/dota_items/workflow/carry_recovery_report.py)共用判断解释。前序页面作为跳转依赖登记，不改其内容 |

## 从上次到账到恢复发育

[连续发育入口](../src/dota_items/data/carry_pace.py)按同一名一号位重算各阶段。[时间对齐](../src/dota_items/data/carry_pace_decisions.py)只在同一秒并列原比较和回看标记。[逐秒活动](../src/dota_items/data/carry_pace_activity.py)分开本方可见信息和实际动作。[收款账本](../src/dota_items/data/carry_pace_clock.py)按接收先后分出线野、全部正向收入两套间隔。[中断核查](../src/dota_items/data/carry_pace_interruptions.py)追到新出手，[区间核算](../src/dota_items/data/carry_pace_intervals.py)逐段检查时间和到账是否重记。

[工作流](../src/dota_items/workflow/carry_pace.py)默认只取[连续构造场景](../src/dota_items/workflow/carry_pace_examples.py)与上轮回防构造题。两组观察各自起算。[离线页](../src/dota_items/workflow/carry_pace_report.py)与[文字](../src/dota_items/workflow/carry_pace_notes.py)共享同一套解释和优先回看时点。受限入口在同一次解析上逐层校验七份先前结果，不向公开输入写入匿名材料。

## 接线失效后的回防

[回防工作流](../src/dota_items/workflow/carry_defense.py)默认只运行两组构造题。[文字说明](../src/dota_items/workflow/carry_defense_notes.py)和[离线图页](../src/dota_items/workflow/carry_defense_report.py)共用同一暂停与试算。受限分支在同一份内存观察上追加核对上轮交接投影，保持前序清单与脚本不变。

[回防入口](../src/dota_items/data/carry_defense.py)从同一份换区观察核验[原分工与失效时点](../src/dota_items/data/carry_defense_handoff.py)。[两侧压力与资源](../src/dota_items/data/carry_defense_map.py)和[卷轴与各塔路线](../src/dota_items/data/carry_defense_teleport.py)仅使用当时可见信息。[比较](../src/dota_items/data/carry_defense_choice.py)返回各假设下的选择与暂缓原因。揭晓后单独核[到场、同批兵、同塔](../src/dota_items/data/carry_defense_evidence.py)和[实收](../src/dota_items/data/carry_defense_trail.py)，谨慎衔接一次符合传塔特征的跳变。沿用原解析、可见性、身份与记账接口。新增[构造场景](../src/dota_items/workflow/carry_defense_examples.py)不依赖单场资料。

## 换区后的下一波兵

[接线工作流](../src/dota_items/workflow/carry_relay.py)把独立练习与上一阶段练习送进同一个复盘入口。[文字复盘](../src/dota_items/workflow/carry_relay_notes.py)列出换区与交接依据，[离线图页](../src/dota_items/workflow/carry_relay_report.py)用分开的表保存暂停条件、28 组试算和揭晓证据。受限分支另核五份前序结果，只写原工作区。

[接线复盘](../src/dota_items/data/carry_relay.py)沿用原赛后身份、战后路线和同一采样。先按[本人打野与换区证据](../src/dota_items/data/carry_relay_camps.py)开非重叠片段。用[同代来兵](../src/dota_items/data/carry_relay_wave.py)、[队友连续位置](../src/dota_items/data/carry_relay_heroes.py)与[本方地图](../src/dota_items/data/carry_relay_context.py)冻结每秒输入。[三路比较](../src/dota_items/data/carry_relay_choice.py)只使用这些条件。揭晓后才对照[接线与转身](../src/dota_items/data/carry_relay_evidence.py)和[后续动作与实收](../src/dota_items/data/carry_relay_trail.py)。[构造场景](../src/dota_items/workflow/carry_relay_examples.py)与上一阶段同走数据入口。

## 从交战结束到下一处资源

[战后路线](../src/dota_items/data/carry_routes.py)沿用到场信号、安静时钟与原账本。同一阵营同一秒只打开一次比较。[当下地图](../src/dota_items/data/carry_routes_context.py)从本方可见的同代兵线、塔压和接应位置建立三个候选。[判断](../src/dota_items/data/carry_routes_choice.py)只读这一秒冻结的条件。[后续核对](../src/dota_items/data/carry_routes_trail.py)检查实际接触、改道和已入账金额，不能反向输入建议。

[路线工作流](../src/dota_items/workflow/carry_routes.py)只为[独立构造题](../src/dota_items/workflow/carry_routes_examples.py)和上轮构造题生成公开清单。[文字](../src/dota_items/workflow/carry_routes_notes.py)与[图页](../src/dota_items/workflow/carry_routes_report.py)分别投影暂停和后续，移动暂停时另核首笔。受限分支沿用原采样，先核四份前序投影，结果只写工作区。

## 从到场到下一笔收入

[支援之后](carry-exit.md)只读原有时钟和三份先前投影，保留原身份、信号与两种到场时间。代码没有另取地图或解析字段。

- [逐秒暂停](../src/dota_items/data/carry_exit_context.py)查本人、队友、敌人、控制、线野与塔区。[动作条件](../src/dota_items/data/carry_exit_actions.py)先比较去路，另查暂停之后收到的事件。
- [范围和时钟](../src/dota_items/data/carry_exit_window.py)与[移动和伤害](../src/dota_items/data/carry_exit_evidence.py)核对直接交手、附近交手、追击和掩护。[后续路线](../src/dota_items/data/carry_exit_farm.py)沿用双通道账目，为同一付款保留唯一编号。[复盘入口](../src/dota_items/data/carry_exit.py)把交手分段、风险提示与首笔查询串起来。
- [工作流](../src/dota_items/workflow/carry_exit.py)只为[构造输入](../src/dota_items/workflow/carry_exit_examples.py)生成 `carry-exit/1` 公开清单。[当时判断](../src/dota_items/workflow/carry_exit_notes.py)与[事后叙述](../src/dota_items/workflow/carry_exit_story.py)分别投影给[离线页](../src/dota_items/workflow/carry_exit_report.py)。单场资料只走受限分支。

## 支援时机的两次暂停

[原生补读](../src/dota_items/sources/carry_response_replay.py)沿用原双遍时钟，10:00 起才增加位移字段、可见建筑、肉山和受限的位移施放类型。[支援复核](../src/dota_items/data/carry_response.py)按 U8 与上轮连续路线逐队、逐条对齐。可定位受击信号和途中首次可见兵各冻结一次。第二次更新接应点，继续沿用首个观察窗。

[队友与目标压力](../src/dota_items/data/carry_response_context.py)、[条件估时](../src/dota_items/data/carry_response_mobility.py)进入 [choose](../src/dota_items/data/carry_response_choices.py)，只读暂停时及此前的投影。[实际走向](../src/dota_items/data/carry_response_route.py)与 [assess](../src/dota_items/data/carry_response_choices.py)另按接触、对账、移动和改判核路线。[逐秒跟随](../src/dota_items/data/carry_response_follow.py)只供事后敏感性比较，不能进入这两个判断。

[交付入口](../src/dota_items/workflow/carry_response.py)只为[独立构造输入](../src/dota_items/workflow/carry_response_examples.py)生成 `carry-response/1` 清单。[文字说明](../src/dota_items/workflow/carry_response_notes.py)与[离线页](../src/dota_items/workflow/carry_response_report.py)都从匿名字段生成。原工作区受限入口需核对旧身份、账目及路线，私有输出禁止替换。见[边界与验证](validation-and-delivery.md#支援时机复验)。

## 从分路到中期的连续发育

[角色与路线采样](../src/dota_items/sources/carry_journey_replay.py)复用既有双遍原生时钟与本方可见性。60–599 秒只取所选英雄的分路、生命和身份对齐字段，600 秒起与复盘共用采样。正补只取 900 秒。[角色核对](../src/dota_items/data/carry_journey_role.py)调用原协议的 `infer_position_one`，另计两边的分路票数、候选人数和正补差。两种判断必须一致。跟踪键只在内存中使用。见[范围与许可](decisions/2026-12-18-carry-journey.md)。

## 发育与支援的真实证据

[只读入口](../scripts/review_carry_macro.py)把两类来源分开。默认由[工作流](../src/dota_items/workflow/carry_macro.py)校验公开方案和六个文件的内容摘要，交给[覆盖复算](../src/dota_items/data/carry_macro_coverage.py)检查共同分母、同场重叠和缺失上界。默认路径不加载 Gem。[离线页](../src/dota_items/workflow/carry_macro_report.py)只填入具名的匿名计数，不嵌入输入文件、逐秒记录或脚本。公开页不含单场输出。

显式 `--fixture` 才读取工作区内已核准的唯一文件。[采样器](../src/dota_items/sources/carry_macro_replay.py)按 build 6986 和 30 Hz 的原生时钟，从同一份内存字节解码两遍。复用固定兼容包和实体、原生时钟基础函数，未改变只接受 6999 的研究入口。[本方观察与收支](../src/dota_items/data/carry_macro_evidence.py)核对名单、实体代次和接收包区间。[宏观复核](../src/dota_items/data/carry_macro.py)按玩家分别核接线、连续收入和遇袭后的实际行动。三处共用同类接触与收款核对。`carry-macro-replay/2` 增加各走向的首项活动和遇袭时的收款到场顺序。缺项不能按零解释。单场记录不进入学习数据、训练契约、案例库或旧练习的成绩。[证据范围](carry-macro.md) · [复验](validation-and-delivery.md#真实发育复盘验收)

## 交汇后的攻击与付款

[合成记录契约](../src/dota_items/contracts/decision_attack.py)用 `carry-attack/1` 为每道副本划定独立的事件范围。[来源和时序检查](../src/dota_items/data/decision_attack_evidence.py)先按来源与发次分组，再看目标，防止同一发跨兵重用。按发生时刻核对前摇、发射、弹道与扣血，确认步决定当下可用的事实。[逐只核算](../src/dota_items/data/decision_attack_ledger.py)保留致死、正补、付款和整波四项结果，并把每笔拟归到本人攻击的款项送回[原攻击归属核对](../src/dota_items/data/attack_credit.py)验证。缺失的事实不从金额或时刻推定。

[合成题构造](../src/dota_items/workflow/decision_attack_examples.py)复核首次交汇，截去此前题目的结果和收齐记录，只继承交汇及以前已知的背景。后续根据[手写记录](acceptance/decision-attack-examples-001.json)展开，按两个起点分别截断。[汇总](../src/dota_items/workflow/decision_attack_audit.py)分开统计原题与副本，核对两类明细的独立指纹。

[本机入口](../src/dota_items/workflow/decision_match.py)沿用原揭晓顺序。`POST /match/attacks` 和 `POST /transfer/attacks` 只接受同一页签、版本、题号、选择和已完成的整波题。生成[补充内容](../src/dota_items/workflow/decision_attack_report.py)前后都查页签是否已换题。静态资源只有通用逻辑，补充内容只有当前起点。已解锁的原题在前，用户自行切换到独立练习。[浏览器](../src/dota_items/workflow/review_casebook_ui/match-attack.js)比对原题身份、状态与已揭晓的全部记录，重算交汇、每只敌兵的上游引用、每个确认步的出刀与金额。[同一组界面](../src/dota_items/workflow/review_casebook_ui/match-attack-view.js)用于包含答案的离线页与本机揭晓。自测选择留在页面内存，不进入读请求。

## 整波核对只在揭晓后运行

[逐步核对](../src/dota_items/data/decision_wave_chain.py)的 `snapshots` 接受公开的 `Start`、起点状态、指令和结果。复用既有 `windows` 对来源、实体、生命段、三种时间和收齐记录的检查。按最早交汇的全部配对保留目标身份，先按同一目标查重，再查时间、地点和批次。当前只讨论合成事件。没有新增训练特征、预测或排序规则。

[汇总](../src/dota_items/workflow/decision_wave_audit.py)分别读取两个题库的整波题。只向单题提供所属章节的记录，核对相邻秒重叠部分的一致性。另由[改题构造器](../src/dota_items/workflow/decision_wave_examples.py)在完整副本上重新生成收齐记录，然后按各起点的时限投影。改题事件号只在该例内有效，无练习票据。输入、输出和两类明细分别校验。

[浏览器核对](../src/dota_items/workflow/review_casebook_ui/match-wave.js)只接收已揭晓的本题观察和事件。[按兵与按时刻查看](../src/dota_items/workflow/review_casebook_ui/match-wave-view.js)及[位置示意](../src/dota_items/workflow/review_casebook_ui/match-wave-scene.js)在本机练习和[整波报告](../src/dota_items/workflow/decision_wave_report.py)共用。独立报告还会核对所有标准窗口的两套结果。[离线封装](../src/dota_items/workflow/decision_report_html.py)负责嵌入和内容安全策略。两个含答案的报告及其明细均不挂载到盲看服务。

## 独立题库共用一套揭晓规则

[原题库](../src/dota_items/workflow/decision_match.py)和[跨场题库](../src/dota_items/workflow/decision_transfer.py)共用 `MatchBook` 的观察、操作、结果和总结协议，各自持有场次表、输入和票据。回环服务按路径注入各自的[场号与阵营](../src/dota_items/contracts/decision_match.py)。[观察构造](../src/dota_items/workflow/decision_transfer_cases.py)和[操作与后续事件](../src/dota_items/workflow/decision_transfer_events.py)分开读入。练习不载入手列参照。遗漏风险的入口只从主动请求的本场总结中已核对的候选产生。

[离线核对](../src/dota_items/workflow/decision_transfer_audit.py)先核对方案和源码指纹，锁定全批次的观察、原判断与时间估计，再展开操作和实况。用空参照锁定三种方法的前三和前五，读入手列参照后再核对展示内容与各层指纹。[按场比较](../src/dota_items/data/decision_transfer_metrics.py)用分数算差，单独计首秒、相邻秒、弃答和未定义场次。分组只供诊断。原规则不依赖这些新统计。

[报告生成器](../src/dota_items/workflow/decision_transfer_report.py)把赛后明细和页面共用的时间逻辑写进独立文件，脚本和样式以内容摘要限定，离线打开即可逐题复算。它含答案，不作为练习服务器的资源。[008 清单](acceptance/decision-progression-20261217-008/manifest.json)继承 007 的 13 条命令摘要，加上跨场简表、明细和报告，按[独立验证流程](validation-and-delivery.md#跨场练习验收)发布。

## 同一场的分步揭晓

[六段规则表](../src/dota_items/workflow/review_casebook_ui/match-contract-v1.json)供页面和 Node 读入，逐项对照 Python 契约。规则表只含稳定字段。分步观察、离线证据和页面结果各有独立检查。[维护与反例](carry-integration.md#核对六段协议)保留导航、输入边界及缺证说明。

普通票据逐层只投影本题事件，跨题时间线只在显式总结和离线账本中展开。[离线证据复核](../src/dota_items/data/decision_match_proof.py)独立使用公开事件和本方状态，按每个截止时钟核对主问题的明确结论。它不调用生成窗口的函数、不读取手写参照。预判先冻结，证据核对后才能记分，排序内部还会独立筛去证据不符的主问题。

[离线返线复核](../src/dota_items/data/decision_match_return_proof.py)从每个窗口内已确认的位置、兵线和定向收款重建同一趟行程，同时复验中间结论与最终结果。证据不足时不允许用封窗记录给出确定的否定答案。支援以第一条耗时和目的地均成立的路线核对参战。浏览器选择赛后片段时也从已揭晓事件重新检查主问题。

[六段协议](acceptance/decision-progression-plan-001.json)走路线 B，使用 `carry-journey/1` 与 `carry-journey-report/1`。保留原中心、连续练习和 600–899 秒捕获协议。独立合成来源的三个时钟只按登记校准，不能外推到其他录像。

| 层 | 可以读到什么 | 边界与验证 |
|---|---|---|
| [标准库契约](../src/dota_items/contracts/decision_match.py) | 观察者与来源、章节、绝对起点、目标、批次、英雄实体与生命段、发生／接收／可确认时钟 | 题号绑定来源与版本，事件键跨相邻起点不变。暂停只推进包时钟。同包不编造先后 |
| [世界与采样](../src/dota_items/workflow/decision_match_world.py) | 目录只含预排身份和时刻。首看取本人和可见单位、过去露头、资源和条件。指令和结果各有读取入口 | [离路来源](../src/dota_items/workflow/decision_match_exit.py)由[桥接器](../src/dota_items/workflow/decision_match_bridge.py)按原 DecisionCase 与 PracticeBook 验签，首看不取后窗。世界按绝对时刻生成一次，重叠只作裁切 |
| [纯数据](../src/dota_items/data/decision_match.py) | 首看试判只接状态。[状态](../src/dota_items/data/decision_match_state.py)、[跨窗核对](../src/dota_items/data/decision_match_continuity.py)和[账本](../src/dota_items/data/decision_match_ledger.py)先验字段与时钟，行动最晚 +10，结果 +30 | 6/8/20/30 秒窗按最早能确认时刻截断，事实先后看发生时钟。只有完整封口且无中断才用缺席作否定。[离路九问](../src/dota_items/data/decision_match_return.py)按同一趟核。缺动作、结果、完整性分别处理 |
| [分步服务](../src/dota_items/workflow/decision_match.py) | 沿用[单次票据](../src/dota_items/workflow/decision_case.py)的页签、递增版本和选择。每步验证后才换票 | 预排起点 → 观察 → 指令 → 结果。赛后单独请求本场重点或含全场依据的总结。答案不在请求契约中。配套[命令入口](../scripts/review_casebook.py) |
| [浏览器](../src/dota_items/workflow/review_casebook_ui/match.js) | 控制当前题与已揭晓层。map、guide、view 只用已放行的层 | checks、outcomes、review 独立重算四窗、证据键与排序，不能只验传输摘要。简版重点只给定位，不从单一时刻推断结论。总结含全场三层明细 |
| [离线评估](../src/dota_items/workflow/decision_match_audit.py) | 只给事前状态与全部预排问题上锁，再开放后窗。按本场[排序](../src/dota_items/data/decision_match_ranking.py)，最后读手写核对表[评分](../src/dota_items/data/decision_match_scores.py) | 核验登记内容、首看、全体证据和排序摘要。只读工程核对表，真实资料不在输入内 |
| [时间估计](../src/dota_items/data/decision_match_timing.py)与[页面计算](../src/dota_items/workflow/review_casebook_ui/match-coach.js) | 只接当前起点、观察和模拟等待秒数。各段向上取到十分之一秒，分开记路程、条件和余量 | 先锁定零等待的估计。玩家预判和延时滑块只存当前页面，不改变操作、窗口和回执 |
| [新对照](../src/dota_items/workflow/decision_match_coaching.py)与[页面核对](../src/dota_items/workflow/review_casebook_ui/match-coach-view.js) | 两种预判都锁定后再读后窗。两种顺序都锁定后再读手写表。按相同起点和实际展示条数比较 | 只在已揭晓的整场总结中从去重后候选重排。原五条、赛后位置页和自由盲看不携带新顺序 |

开局只比较两人起始和当前的位置。目标在视野中时，单位类型、阵营和兵批应符合题意。只见到另一代不能替代当前目标。对重复收款，先在同题、同人同代、同一生命段和已确认范围按目标实体及代次分组，再查地点、兵批与先后。杂项标签不准掩盖第二笔款。金额仍合计。核对单发致死收款还须确认收款所在秒的观察已收齐。支援参与须核实际伤害且已排除更早的结束记录。后段缺口不抹去早先已足够的证据。

赛后选例先核本人指令是否对应这道题，再核能否连接到具体事件。相邻问题可以共用一条记录。总结带回 16 个预排起点的三层依据，前端复算时间交集、关联和入选顺序。只请求重点时仅返回时刻和对应排名，不能代替完整总结复核。作答仅保存在当前题的页面内存中。只有题目标识可进入地址，切换后清空选择、估时和理由。

界面、契约及对应校验一起发布。[006](acceptance/decision-progression-20261216-006/manifest.json)保留 11 条原命令。[007 的边界](acceptance/decision-progression-20261216-007/manifest.json)增加预判、分题练习和两条复算命令。此前的 [005](acceptance/decision-progression-20261216-005/manifest.json)、[004](acceptance/decision-progression-20261216-004/manifest.json)、[003](acceptance/decision-progression-20261216-003/manifest.json)、[002](acceptance/decision-progression-20261215-002/manifest.json) 和[初版](acceptance/decision-progression-20261215-001/manifest.json)仍可对照。故障降级到原入口的命令见[交付与恢复](validation-and-delivery.md#六段公开练习验收)。

[中心投影第二版](carry-transition.md#能证明到哪一步)将旧单点来源身份与页面版本分开。结果层增加可见单位与阈值证据。[decision_sufficiency](../src/dota_items/data/decision_sufficiency.py)判断两档伤害及正补不变，[decision_evidence](../src/dota_items/workflow/decision_evidence.py)分开核对练习与捕获。[decision_pilot_projection](../src/dota_items/data/decision_pilot_projection.py)只在内存按名单选取观察和回执字段，先校验原始内容。无真实读取入口。

合成捕获只导入 [transition_validation](../src/dota_items/workflow/transition_validation.py) 的内存校验。它核对两遍校时、完整帧清单、前缀时钟、原协议和槽位。旧的 `transition_coverage` 与 `transition_player` 继续提供同名函数，读取档案前仍要通过原始来源和摘要验证。公开命令无需加载档案、注册表或 Unix 文件锁。[独立测试](../tests/test_decision_public_delivery.py)限制导入并核对固定输出，也能直接验证三个入口的实际 HTTP 交付。

## 复盘中心的读写边界

### 连续练习和来源演练

以下均在路线 B，沿用原服务。合成轨迹、人工写的工程参照、筛选器和评分器独立维护。

操作和结果可在不同秒结束。12 月 15 日起，[行程判定](carry-transition.md#估时和接线如何核到同一对象)在结果层从返线到收款发生逐秒检查是否又离线，按首次目标营访问核对估时。[浏览器](../src/dota_items/workflow/review_casebook_ui/center-trips.js)独立复核访问、争野和接线，事前观察和操作层的字段不变。

| 模块 | 输入与职责 | 禁止越过的边界 |
|---|---|---|
| [workflow.decision_world](../src/dota_items/workflow/decision_world.py)、[decision_stream](../src/dota_items/workflow/decision_stream.py) | 三条 600–899 秒确定性轨迹。分别投影事前观察、操作和结果，注入同一 `PracticeBook` | 事前只看己方视角和已有历史。分段不读取场景名或预期 |
| [contracts.decision_trace](../src/dota_items/contracts/decision_trace.py)、[data.decision_trips](../src/dota_items/data/decision_trips.py) | `Signal` 区分发生、可选接收和确认，`Trace` 校验区域及样本。行程按发生顺序和营地访问绑定原事件键 | 固定线区为合成地图专用。相同编号的营地不等于同一次访问 |
| [data.decision_segments](../src/dota_items/data/decision_segments.py)、`decision_highlights` | 从实际变化提取边界和代表时刻，保留初版作对照 | 仅赛后筛选，顺序和动作选项不受结果影响 |
| [data.decision_metrics](../src/dota_items/data/decision_metrics.py)、[data.decision_flow](../src/dota_items/data/decision_flow.py)、[workflow.decision_audit](../src/dota_items/workflow/decision_audit.py) | 四种方法交出名单后才使用固定参照做一对一匹配，`continuous-audit` 输出汇总。`continuous-trace` 核对每层筛选、计时与争野，`--details` 按场列出每条原始提示的去向 | 与原 13 时刻的 `center-audit` 分开，无真实标签 |
| [contracts.decision_pilot](../src/dota_items/contracts/decision_pilot.py)、[data.decision_pilot](../src/dota_items/data/decision_pilot.py)、[workflow.decision_pilot](../src/dota_items/workflow/decision_pilot.py) | 独立顺序摘要绑定 140 个合成编号与有序前三项。逐场验证十个槽位、额度、原时钟和接收账本。仅 `decision_pilot_fixture` 构造内存来源 | `feasibility-empty`、`feasibility-synthetic` 无目录参数，不枚举真实开发名单。只输出匿名计数 |
| [data.decision_requirements](../src/dota_items/data/decision_requirements.py)、[data.transition_receipts](../src/dota_items/data/transition_receipts.py) | 覆盖命令加 `--details`，按场输出 12 条规则的来源、同秒具备的前提、完整可判数和各账本失败原因。检查匿名组合和所有分母后整份写出 | 接收回执不能替代发生或逐只归属。无适配时未知，弱问题单列 |
| [decision-trips.js](../src/dota_items/workflow/review_casebook_ui/decision-trips.js)、[center-trips.js](../src/dota_items/workflow/review_casebook_ui/center-trips.js)、[center-timeline.js](../src/dota_items/workflow/review_casebook_ui/center-timeline.js) | 原七例和中心共用消费端的行程边界。中心再核对目标、时钟和事后摘要，按秒及事件浏览 | `/continuous/` 和短练习各有独立目录、请求和票据。浏览器不接收评分参照，不提交回答 |

全部增量属于路线 B。沿用 [`transition-decision/2`](carry-transition.md#事前身份与揭晓边界) 及其验证，清营与回线之间新增迟到死亡断点。保留原七个案例和原独立服务。下表说明 [`center` 和 `center-audit`](carry-integration.md#打开一号位复盘中心) 的复用点。

| 位置 | 接口和职责 |
|---|---|
| [contracts.decision_context](../src/dota_items/contracts/decision_context.py) | `Situation` 绑定事前摘要、记录秒、分工依据、可见装备与技能槽，限定 `synthetic-review-center/1`。标准库类型，不接触来源。 |
| [data.decision_options](../src/dota_items/data/decision_options.py) | 复用 `decision_conditions`，静态 `guide()` 和当下 `options()` 分开。选项不会触发操作或结果读取。 |
| [data.decision_review](../src/dota_items/data/decision_review.py) 和 [data.decision_highlights](../src/dota_items/data/decision_highlights.py) | 只消费同一已校验案例。核对兵群、换区、争夺与实收后生成提示，再按玩家去重、限数。评估另收外部练习答案，排序器无权访问。 |
| [workflow.decision_practice](../src/dota_items/workflow/decision_practice.py) 和 [workflow.decision_center](../src/dota_items/workflow/decision_center.py) | 顺序表、局面、操作、结果四个合成入口。复用 `DecisionBook.reveal`，只在票据轮换前扩展已选层。`PracticeBook.retrospective` 独立处理明确的赛后请求，`practice_audit` 生成[练习表](acceptance/decision-center-synthetic-001.json)。 |
| [review_casebook.py](../scripts/review_casebook.py) | 同一回环服务和固定文件表。目录与说明走 GET，局面、操作、结果走原 POST。`/highlights` 只收选例键和两种赛后用途。选重点返回标识和时刻，总结另含理由类别和对应窗口的承伤、收入与事件时刻。可选本机入口复用 `read_viewer` 和 [map_handler](../scripts/review_carry_maps.py)。两个启动器共用 [workflow.review_windows](../src/dota_items/workflow/review_windows.py)。 |
| [浏览器](../src/dota_items/workflow/review_casebook_ui/center.js) | 练习页面复用 `decision-schema.js`、`decision-income.js` 和 `decision-panels.js`。扩展层独立验证事前条件、事后事实和提示，排序只在 Python 执行。前端选择与估时不传回服务。共享反例覆盖[分类金额](review-q17.md#同起点的两档金币怎样核对)和[逐条投影](../tests/decision_center_contract.cjs)。 |

[sources.attack_arrival_v2](../src/dota_items/sources/attack_arrival_v2.py) 是独立的[内存读取器](attack-arrival.md#从收到受伤事件到能够确认)。不导入业务数据模块，练习、筛选及旧发布均不依赖它。原生顺序证据不足时无需阻塞其余复盘环节。

## 其他模块与维护入口

路线 B 的 `workflow.wave_geometry.directions` 复核原交汇和停算汇总后，用 `data.wave_history.summarize_directions` [按实况核对每个方向](wave-geometry.md#传播在哪些方向多答对了)。

路线 B 的 `workflow.carry_motion.endpoints` 只读登记的六份开发汇总。`data.carry_endpoint_overlap` 复用原竞争表，核对[正补死亡包和伤害计分的交集](carry-motion.md#伤害计分里有多少发也配上了正补死亡包)。

路线 B 的 `workflow.attack_credit.examples` 只构造合成记录，`data.attack_credit.review` 按指定玩家、发次和目标核对[实际伤害与正补归属](carry-motion.md#哪一发拿到了这只兵)。只用于事后揭晓，不读原档案或修改历史配对。

路线 B 的 `workflow.wave_geometry.windows` 先复验原接线表。`data.wave_access` 分开核对[接线未知的计数界限与完整窗](wave-geometry.md#静态距离能筛出较容易漏线的片段吗)。

路线 B 的 `data.wave_history.summarize_clocks` 在相同可核对片段比较[交汇时间](wave-geometry.md#交汇时间的差异来自哪里)。`workflow.wave_geometry.clocks` 与进度门槛诊断共用原停算表核对。

路线 B 的 `data.wave_history.summarize_thresholds` 核对原简化传播的[增援进度门槛](wave-geometry.md#前推需要多少己方增援进度)。`workflow.wave_geometry.thresholds` 先对照原历史与停算汇总。

路线 B 的 [verify_carry_public.py](../scripts/verify_carry_public.py) 使用 `workflow.lane_forecast_study` 的协议指纹与 `data.lane_forecast_bounds` 的原方法，随后核对 `workflow.carry_motion` 和 `workflow.wave_geometry` 的公开结果。[五项核对](carry-integration.md#只用仓库内的公开表复核)只比较固定的公开文件，和原本机发布包复验分开。 另用 `--resources` 调用 `workflow.transition_resources.public_resources`，只读固定的两份公开回执。

同一脚本的 `--metrics` 由 `workflow.carry_public_metrics` 核对[公开指标](carry-integration.md#公开指标怎样对账)与文档，`data.wave_comparison` 在汇总表范围内计算前推和三分类的分带、阵营及配对差异。另有合成时刻的比较测试，不改原预测器或发布内容。

路线 B 的 [Windows 四图入口](../scripts/open_carry_maps.cmd) 使用 `review_carry_maps.py` 的可选前台服务，保留原目录、回执和页面校验。[入口、前提与退出方式](carry-integration.md#在-windows-打开四图复盘)

路线 B 的 `workflow.carry_map_views` 为[八秒判断](lane-decision-assessment.md#新旧页面对照)、整波、出刀和到达核对原始发布回执与[修订展示资源](carry-integration.md#采样区间和事件位置)。每次请求仍须校验原件。跨图入口使用对应的当前脚本。

路线 B 的 [audit_lane_events.py](../scripts/audit_lane_events.py) 使用登记的 `workflow.lane_forecast_inputs.knife` 读取原册，`data.lane_event_audit` 复现原评分、比对两册共同计数并汇总[事件证据](lane-decision-assessment.md#伤害记录和施法记录各在数什么)。

路线 B 的 `data.wave_access` 在原开局结果绑定后核对[接线与位移证据](wave-geometry.md#本人会不会接到下一波)。`workflow.wave_geometry.access` 复用原历史复验，未来位置仅用于事后复核。

路线 B 的 `data.wave_axis` 复用 `data.wave_membership` 同一只兵的完整轨迹。只有 `workflow.wave_geometry.axis` 复验原历史与成员两份汇总后才能发布[十秒坐标分项](wave-geometry.md#同一只兵的十秒进度)。

路线 B 的 `modeling.awareness.wave_metric_audit` 复核原职业赛交汇分档、纠错对数及描述性门槛。`workflow.wave_geometry.metrics` 先认证原公开报告。[核验范围](wave-state-ablation.md#公开汇总可以复核哪些指标)

路线 B 的 `workflow.review_casebook.audit_coverage` 用原发布摘要限定离线复盘册。纯函数 `data.review_route_coverage.summarize` 关联目录、场景、走法与后果，核验共同分母后只输出[缺证汇总](review-q17.md#路线和后果分别缺了什么)。 `data.review_route_coverage.observation_windows` 保留各档原值，`validate_outcome` 限定 v2 发布契约。原件摘要验证完成后再核对记录。`read_viewer` 附加的[界面目录](review-q17.md#跨窗口原值与首页选择)只取原比赛与片段顺序。

路线 B 的 `data.carry_competition` 只使用已认证的公开开发汇总，核对[配对数量并限定两窗交叉数](carry-motion.md#从发射到伤害哪些记录能配上)。`workflow.carry_motion.pairing` 绑定 004 至 006 的发布摘要，不加载逐场资料。

路线 B 的 `data.carry_case_links` 在揭晓后核对四层发布记录，调用 `data.carry_counters` 比较两个窗口共有的累计正补数。两者都不访问文件。原开发名单和逐文件摘要由[离线复核入口](carry-case-links.md#怎样复查)核验。

路线 B 的[过渡期覆盖核查](carry-transition.md)使用 `workflow.transition_coverage` 绑定开发采集与逐秒时钟，用 `data.carry_transition` 核查可见性和开局代理的可计算性。可选的 `data.carry_retention` 先按时间顺序固定短时沿用，再与后续首次双人判定核对。所有步骤均截止于第 899 秒，正式角色与模型不读取该诊断。

`workflow.transition_resources` 复用 `workflow.transition_player` 的槽位登记和前缀帧读取，额外校验接收时钟及事件头。`data.transition_resources` 按阵营复用 `data.decision_case.visible_unit`，只从当时快照统计可见接触。`data.transition_receipts` 单独按槽位、资源类与接收区间核对伤害和累计金币。输出[匿名汇总](carry-transition.md#接近资源后能核对到哪一步)，不写回合成案例、角色、正式标签或模型。

[指定槽位观察](carry-transition.md#角色未知时还能追踪谁)单列为 `transition-player/1`。`contracts.transition_player` 定义身份和逐秒状态，`data.transition_player` 只取本方可见的本人并检查相邻样本，`workflow.transition_player` 复用 `workflow.transition_coverage.transition_clock` 和 `aligned_frames` 校验两遍采集、完整时钟与实际读取的帧前缀。内存接口由调用方先认证来源。匿名核查入口复用 `development_bindings` 和 `registered_capture` 验证原开发组，核对英雄登记及帧文件摘要后按场一次读取十个槽位。仅返回 `carry-transition-players/1` 的覆盖与时长汇总。未接入角色、地图、实际行动、结局或模型。

路线 B 的[合成决策案例](carry-transition.md#事前身份与揭晓边界)单独使用 `transition-decision/2`。在 `contracts.decision_case` 固定事前身份、观察、目标与几何，`contracts.decision_trace` 把同一时钟下的操作和结果作为两个可选输入。每次揭晓用 `require_consistent_clocks` 复核当前已提供的时间记录，不能为检查后一层预读资料。`data.decision_case` 投影本方观察及一对多关联，调用 `data.decision_conditions` 核对逐项条件、`data.decision_events` 识别可观察变化、`data.decision_windows` 分窗统计。`workflow.decision_case` 按访问阶段调用独立读取函数，`workflow.decision_demo` 提供固定合成场景。`scripts/review_casebook.py synthetic` 仅发布明确列出的 `decision*` 资源与事前目录。浏览器独立检查阶段、实体、时钟、证据和窗口。`decision-schema.js` 以当前已揭晓的起点和位置复核可见接触、位移、进出营地及行为摘要，`decision-panels.js` 解释各项条件和观察期限。未接入旧复盘包、模型或正式观察生产者。

合成入口的结果允许单独携带[野怪类别记录](carry-transition.md#野怪金币能归到哪一刀)。扩展字段 `neutral_evidence` 由 `Results.neutral_intervals` 产生，仅随 `data.decision_case.outcome_view` 揭晓，独立版本 `synthetic-neutral/1`。区间端点绑定同一实体与相邻采样，接收时钟参加跨层一致性校验。浏览器重算差额，拒绝把按目标归属的金币再计一遍。无此来源时沿用原响应。

[独立发次与实收](carry-transition.md#从出手核对到逐只实收)沿用同一合成入口。操作可带 `contracts.decision_trace.AttackWitness`，只指明本次出手记录。结果可选 `NeutralRecord`。揭晓后由 [data.decision_income](../src/dota_items/data/decision_income.py) 适配 `data.attack_credit` 单列的中立目标协议，再凭直接引用和原分类账核实逐只实收。[浏览器](../src/dota_items/workflow/review_casebook_ui/decision-income.js)按已揭晓字段独立复算 `attack_income`。旧线兵协议、旧收入字段和无此扩展的响应保持不变。没有真实录像入口或新增依赖。

路线 B 的攻击时序地图将原生逐包观测、条件耗时计算和本地档案分发分别登记。前十分钟截止，原生证据使用固定回执。[输入输出契约](attack-arrival.md)

一号位接线后的出刀复盘属路线 B。读取器绑定原生录像与己方视野，数据模块逐秒比较残血、伤害和几何距离，工作流按冻结回执分发当秒证据和录像核验。[契约与复验](last-hit-window.md)

2026-11-28组合更新：M1契约／纯推理已入本次集成；原26个U191来源保持冻结，当前工程复盘使用版本化入口。[迁移与低耦合边界](integration-closeout-2026-11-28.md#集成中的实际冲突)。下文历史评审计数只代表当时，当前统计由登记表生成。

当前产品优先级：路线B一号位意识决策复盘；路线A暂停，保留代码和历史能力。近期代码、证据成果及结构评审集中见[2026-12-07阶段总结与架构债](development-review-2026-12-07.md)；[11月27日总结](development-review-2026-11-27.md)保留为历史快照。本页描述当前结构，历史每轮验收保留在各专项文档。

路线 B 的行动比较、因素表和逐段复核格式见[决策总架构](decision-framework.md)。

2026-12-02新增[7.42a复盘研究](review-742a-study.md)：`sources.review_study_capture`是独立原始捕获器，`sources.review_study_clock`记录并核验原生包末时钟，供两遍捕获共享时间轴；`sources.review_study_decoder`在6999字段解码器构造前绑定原生ServerInfo，capture/3与projection核验两遍schema证据；`contracts.review_study`固定研究口径，`data.review_study_*`处理记账、投影、工件和结论；`modeling.awareness.review_study*`仅处理训练与纯预测；`workflow.review_study_*`串接有界采集、准入、一次验收和报告。CLI为`scripts/review_study.py`，不改26个冻结来源；显式`recapture`重读开发原件、保留旧来源，不冒充旧capture兼容。页面首次响应仅含事前信息，实际动作和结果通过独立载荷揭示。

2026-12-03的技能条件小包独立于模型输入：`contracts.review_method`约束当时观察及来源资格，`data.review_study_methods`仅判断具体手段的当前冷却限制，`workflow.review_study_methods`通过公共准备校验读取原帧并验证来源。报告复用现有理由、条件及改判字段，不把技能限制写成整条路线不可行。研究专用的6999基础闪烁资格JSON随结论规则冻结；它不修改全局正式机制入口或模型效果资格，捕获及投影生产者不依赖这三模块。

路线 B 的 `modeling.awareness.review_q18` 校验折内分数来源并构造同金额预测对。`workflow.review_q18_rehearsal` 以拟合替身和临时账本演练 20 个位置，与正式入口共用 `data.review_q18_ledger` 的扣费与回执校验。正式输入由 `workflow.review_q18_inputs` 验证，`modeling.awareness.review_q18_fit` 训练内折树和系数，`review_q18_evaluation` 做配对评分。[方案与复验](review-neutral-occurrence-plan.md)

本页是**当前唯一的架构入口**，替代[模块维护](modular-maintenance.md)的入口职责（该页保留各层API细节与历史验收）。机器可读的归属表在[`src/dota_items/architecture.py`](../src/dota_items/architecture.py)，由`tests/test_architecture.py`强制执行。执行顺序和进度只看[开发计划](development-plan-2026-10-30.md)§7。

2026-12-01事实报告：共享`data.replay_facts`负责纯投影，`data.replay_fact_view`负责离线展示；B线`workflow.replay_fact_report`注入精确版本、非留出和用途政策，薄CLI为`build_replay_fact_report.py`。共享模块不导入workflow；严格读回重建完整输出并核验所有来源/生产者。旧解析器、复盘入口和冻结产物不修改。[接口与边界](replay-fact-report.md)。

2026-12-02新增[模型与视频学习技能](ml-experiment-guide.md)，位于 `.agents/skills/`，仅为助手指导、参考与模板，不是运行时模块，不进入生产者依赖或模块登记。实际训练仍在原代码层；候选学习卡与正式机制入口分别维护。

**决定与建议的区分**：分成两条线、把意识决策作为差异化方向，是用户的决定（[U37](decisions/2026-11-01-two-tracks.md)）。下文的模块归属、依赖规则、迁移策略和目录约定是助手的设计，用户没有逐项确认，可以修改。

---

## 1. 产品结构

```text
                ┌─────────────────────── 呈现层（统一外壳，赛前页 / 复盘页）───────────────────────┐
                │                                                                                │
   路线A 推荐（比赛级ML）                                          路线B 意识决策（差异化）
   阵容/出装节奏、针对装、对线打法、                                防被抓、是否参团、集合抓人；
   复盘里的“同线上表现出装时间对照”                                 只用当时可知的录像证据
   数据：OpenDota比赛JSON，样本大                                   数据：录像→阵营时间线，样本少、解析贵
                │                                                                                │
                └───────────────┬────────────────────────────────────────────┬───────────────────┘
                                │            共享底座（S）                  │
        来源读取与采集预算 · 存储与哈希 · 契约 · 录像解析与清洗 · MK机制知识（事实→规则→推导）
        英雄/装备登记表 · 通用评估（按比赛分组的bootstrap）· 生产者迁移 · 工作区/doctor
```

| 用户产品（U3、U13） | 由哪条线产出 |
|---|---|
| A 赛前·针对装 | 路线A（M2b） |
| B 赛前·对线打法 | 路线A（原M3，比赛级统计） |
| C 赛后复盘 | **两线合并展示**：出装时间对照来自路线A；防被抓/参团/抓人判断来自路线B |

两条线可以共用一个复盘报告，但模型、数据和验收各自独立：A线的结论不能当B线的证据，反过来也一样。

## 2. 两个维度：层 × 线

每个模块同时有一个**层**（技术职责，包目录）和一条**线**（归属哪个产品方向）。

### 2.1 层（沿用，已有测试）

| 层 | 位置 | 边界 |
|---|---|---|
| 来源 | `sources` | 解析外部实体与版本；不导入data/modeling/workflow |
| 证据/投影 | `data` | 时序、身份、可知性、质量、冻结快照；不导入modeling/workflow |
| 契约/传输 | `contracts`、`handoff` | 只用标准库；不导入任何业务层 |
| 学习/推理 | `modeling` | 消费批准快照；不导入data/sources；M1和新版数值推理隔离训练依赖，原冻结研究链保留其版本边界 |
| 编排 | `experiments`、`workflow` | 协调下层；叶子模块不得反向导入 |
| 规则原型 | `recommendation` | 自有契约与规则；不调用训练模型 |
| 入口/展示 | `scripts/`及`*_assets/` | CLI、本地HTTP、静态页 |

强制：`test_track_boundaries`等。

### 2.2 线（2026-11-01新增）

<!-- track-table: generated by dota_items.architecture.track_table(); python scripts/architecture_stats.py --write -->
| 线 | 名称 | 模块数（活跃/仅维护） | 脚本数 |
|---|---|---|---|
| `shared` | 共享底座 | 162 / 23 | 82 |
| `recommend` | 路线A 推荐 | 18 / 36 | 38 |
| `awareness` | 路线B 意识决策 | 384 / 3 | 151 |
<!-- /track-table -->

依赖规则：

1. **共享底座不导入任一条线**。
2. **A线与B线互不导入**，需要复用的东西先下沉到共享底座。
3. 每个`src/dota_items`模块和每个`scripts/*.py`都必须在`architecture.py`里登记；新增文件没登记，测试会失败。
4. `architecture.py`只用标准库，业务代码不得导入它（它是规则，不是运行时依赖）。

依赖测试覆盖静态导入（含相对导入和函数内部导入）；动态按路径加载、产物读取和用途传播另需审查，不能把静态检查通过解释为所有耦合都已消除。

### 2.3 状态：active / maintenance

- `active`：当前开发可扩展。
- `maintenance`：只为复现、校验冻结产物而维护（如整局11装备实验、购买队列、7.41f规则原型、机制抽取v1/v2）。修bug可以，新功能另建新版本模块，不在原模块上叠加。

状态是助手按现有文档与代码用途划分的，不是用户决定；判断有误时直接改`architecture.py`并在CHANGELOG说明。

## 3. 模块归属概览

完整列表以`architecture.py`为准，这里只列分组。

| 区域 | 共享底座 | 路线A | 路线B |
|---|---|---|---|
| sources | OpenDota、采集预算、采集历史、Gem解析（`gem_*`）、研究原始捕获／时钟／解码适配（`review_study_*`） | — | 决策时点状态抓取（`decision_state_capture`、`decision_mana`）、坐标身份 |
| data | `source_io`、校验/清洗/上下文/observer、pipeline、`patch_time`、生产者迁移、装备登记、**MK机制**（`mechanics*`） | 比赛级表`match_table`/`match_snapshot`、购买队列与快照、可行性审计、英雄特性v1 | `decision_*`、`replay_*`、`tick_alignment`及`review_study_*`研究账本／投影／结论 |
| contracts/handoff | 通用任务、数值、阵容、录像／版本身份契约及handoff | — | `contracts/death_risk`、`action_outcomes`及`review_study/review_conclusion/review_method` |
| modeling | `_validation`、`evaluation` | 规格、批处理、训练、估计器、制品、推理、`item_timing`、`situational_*`、阵容分析、购买实验 | `awareness/death_risk_eval`、M1的`action_features/models/values/evaluation`、研究`review_study*` |
| experiments | 包本身 | `whole_log`（仅维护） | `awareness/death_risk_tables`（死亡风险表的生成条件和读取检查） |
| recommendation | — | 7.41f规则原型（仅维护） | — |
| workflow | coach工作区（prepare/observe/doctor） | — | `review_study_*`采集／准备／模型／技能／报告与应用编排 |
| scripts | 环境、检查、录像入库、MK构建与复核 | 8780 coach_app、训练/快照/采集 | 回放器、决策评审页（8768–8770）、状态探针、tick对齐 |

### 3.1 7.42候选证据链（当前实现）

[轨迹补证](viewer-projectile-motion.md)由 B 线 sources 读取原始弹道，两个共享数据模块分别计算方向与实体编号对照，B 线 experiments 核验冻结输入并原子发布。

最新[viewer补证](viewer-wire-and-tree-identity.md)：共享`map_capture_environment`提供固定解析环境准备，B线`experiments.awareness.viewer_capture`负责运行发布，`sources.viewer_wire_capture`只观察协议写入，`data.viewer_membership/tree_identity`分别重放成员与核验树身份。新CLI不再动态加载旧CLI；旧实现保留，仅以登记的new-capture-only迁移生成新产物。

| 职责 | 当前代码入口 | 输出与边界 |
|---|---|---|
| 原始捕获（B） | `sources/map_*capture.py`、`map_objective_evidence.py`、`map_vision_evidence.py`、`map_tree_probe.py` | 保留实体、tick、完成包序号、原始字段；不把观测直接认定为机制 |
| 身份和来源（共享） | `data/source_io.py`、`patch_asset_evidence.py`、`patch_evidence_io.py`、`map_tree_probe_io.py` | 有界读取、摘要/依赖集合校验；调用方注入留出与用途门禁 |
| 地图与机制（共享） | `data/patch_camp_semantics.py`、`patch_objective_cycles.py`、`patch_terrain.py`、`mechanics_evidence_{source,admission,projection}.py` | 候选区域、阶段、区间和带条件派生；正式知识仍7.41f |
| 决策时视图（B） | `data/patch_decision_{source,view,context,validation}.py` | 来源→观察者/time/tick投影→静态区域组合→核验；不能注入未来动态营地状态 |
| 编排和发布（捕获/时点属B，机制属共享） | `scripts/capture_tree_probe.py`、`capture_patch_evidence.py`、`build_patch_decision_audit.py`、`build_mechanics_evidence_assets.py` | 固定输入、调用下层、发布独立产物；目前仍有动态复用旧CLI的债务 |

API与专项验收依次见[绑定](patch-asset-binding.md)、[行动资产](patch-review-assets.md)、[补证](patch-evidence-followup.md)、[时点接口](patch-decision-evidence.md)、[机制准入](mechanics-evidence-admission.md)、[原始探针](patch-tree-probe.md)。这些是不同能力的证据链，不能因最后一个环节通过就自动开放7.42模型。

2026-11-30新增昼夜来源派生：共享 `data.daynight_source` 做纯转换，`data.daynight_source_io` 做精确旧来源及新回执核验，B线 `experiments.awareness.daynight_source` 注入用途门禁并发布，`build_daynight_source.py` 仅收参数。仅登记新派生产物，未修改旧解析器或冻结源码；详见[接口](viewer-wire-and-tree-identity.md#2026-11-30昼夜来源id显式派生)。

2026-11-30协议片段：共享 `data.viewer_lifecycle` 复用冻结成员重放并保留原始包内重置，`data.viewer_lifecycle_io` 负责严格来源／输出闭包，B线 `experiments.awareness.viewer_lifecycle` 注入用途检查并发布；薄CLI为 `build_viewer_lifecycle.py`。段不等于物理来源，单位／type语义仍待认证。

2026-12-02安装资源身份：共享`sources.vpk_reader`只读取有界VPK字节；共享`data.resource_identity`解析保留命名域的静态证据，`data.resource_identity_io`绑定安装元数据／分卷／成员／生产者并发布与复验；薄CLI为`inspect_resource_identity.py`。不修改旧机制生产者与正式入口，详见[资源身份阶段](resource-identity-742a.md)。

### 3.2 已知的归属取舍

- **MK机制知识放在共享底座**：A线用它推导针对装触发条件，B线用它判断敌方抓人能力与逃生手段。
- **录像解析与清洗（`sources.gem_*`、`data.cleaning/context/observer/pipeline`）放在共享底座**：B线是主要使用者，但coach工作区和A线也能消费；`decision_*`、`replay_*`才是B线专属。
- **英雄特性v1（`data.hero_traits`）归A线**：它服务M2b的交叉检查；MK-T5推导出v2后，通用的英雄机制档案应放共享底座。
- **`scripts/coach_app.py`（8780）目前归A线**：B线页面要并入统一外壳时，需要先把外壳（路由、静态资源、安全设置）抽成共享模块，再由两条线各自注册页面。B线已有独立页面，但统一外壳尚未完成；保留为计划§8的集成债务，不再使用“等待第一张页面”的旧触发条件。

## 4. 数据流

```text
路线A：OpenDota比赛JSON ─ source_io ─→ match_table（M1快照，10人×比赛）─→ modeling（item_timing、situational_*）─→ 8780赛前页 / 复盘出装对照
路线B：录像.dem ─ Gem解析 ─→ cleaning/context（共享）─→ 全知/天辉/夜魇时间线 ─ tick_alignment ─→ decision_evidence/state（当时可知）─→ 决策点与客观标签（D0起）─→ 风险/结果模型与行为参照（D2起）─→ 复盘页
共享知识：Valve快照 → MK事实层 → 规则层 → 推导层 ─┬→ A：针对装触发条件
                                                 └→ B：抓人能力、逃生手段、技能就绪规则
```

B线的硬约束（继承U2、U6和`long-term-coach-goals.md`§5）：评价某一时刻的决策，只能用该玩家当时能获取的信息，包括视野、信息年龄和查看成本；全知字段和未来事件只能作为标签，不能作为输入。

## 5. 迁移策略：为什么不搬文件

路线 B 的 `workflow.carry_map_views.presentation` 先校验登记的原脚本与回执，再按脚本名加载具有当前摘要的展示文件。早期站位图使用 `lane.js`，其余四图使用 `app.js`。每次服务请求仍校验磁盘原件。新[展示适配](lane-decision-assessment.md#第二轮核查与兼容展示)不更改原 `lane_assessment_inputs` 或 `lane_decision_assessment` 的生产身份。 出刀和时序两页还登记原版与新版 HTML 的摘要。时序图与 `workflow.arrival_blind.feedback_view` 使用[相同的时间边界](attack-arrival.md#生命记录终点能证明什么)，合成对照检查显示差异。六例投影用 `has_current_position` 标明能否定位当前可见敌人，不能从露头间隔反推。

冻结产物的指纹记录了源码路径，例如：

- `modeling/provenance.py`的`IMPLEMENTATION_FILES`（模型制品校验）；
- `sources/gem_replay.py`的`adapter_fingerprint`（解析器适配版本）；
- `data/task_snapshot.py`、`data/lineup_preflight.py`、`data/replay_semantics.py`（快照与审计收据）；
- `data/pipeline.py`、`experiments/whole_log`对整个包的哈希记录。

把文件挪到`recommend/`、`awareness/`这样的新目录，会让本地已冻结的模型、快照、收据全部校验失败，按项目规则也不能靠忽略哈希来绕过。所以这次重构采用**原地归类**：

1. 目录不动，用`architecture.py`登记每个文件的线和状态，并用测试强制执行依赖规则。
2. **新代码**：按层放进现有包，并在`architecture.py`登记归属。B线已有`modeling/awareness/death_risk_eval.py`评估子包，后续模型按职责扩展，不混进A线文件；这不表示行动比较模型已完成。
3. **真正需要搬迁的文件**（候选见下表），必须先在`producer_migration`登记旧指纹到新实现的迁移，再搬；这类搬迁每次单独提出，不批量做。

| 物理整理候选（未执行） | 原因 | 前提 |
|---|---|---|
| `mechanics_facts` v1–v7合并为一个版本化模块 | 版本多，逻辑分散（v4起是叠加层） | v1/v2冻结包的生产者迁移登记 |
| `scripts/decision_review.py`拆出build与HTTP | 用例与入口同文件（10-28已登记的脚本债务） | 兼容导出与实现指纹清单 |
| 统一外壳从`coach_app.py`抽到共享模块 | B线页面并入 | 外壳契约、兼容路由和来源迁移先明确 |
| `modeling.foundation`兼容门面退役 | 只剩旧导入路径 | 确认本地无旧调用方 |

## 6. 检查与入口

- 全量检查不变：`scripts/check.py --scope all`。新增的`test_docs_links.py`检查所有非归档Markdown的相对链接（`data/`、`reports/`等本地证据路径除外），和`test_architecture.py`一起进入各scope的共享测试。

当前入口以这张表区分用途；端口是既有约定，不表示服务当前正在运行。脚本导航引用本表，旧阶段命令保留在各专项文档。

| 入口 | 补丁／产物范围 | 用途及当前状态 |
|---|---|---|
| [review_carry_focus.py](../scripts/review_carry_focus.py) | 两组构造题，或原工作区已登记的匿名报告 | [每局关键决定](carry-focus.md)。[复验](validation-and-delivery.md#一号位关键决定复验) |
| [review_carry_recovery.py](../scripts/review_carry_recovery.py) | 独立构造练习及受限原工作区 | [一号位交战后恢复发育](carry-recovery.md)。[复验](validation-and-delivery.md#交战后恢复发育复验) |
| [review_carry_pace.py](../scripts/review_carry_pace.py) | 独立构造练习及受限原工作区 | [一号位整段发育效率](carry-pace.md)。[复验](validation-and-delivery.md#发育节奏复验) |
| [review_carry_defense.py](../scripts/review_carry_defense.py) | 独立构造练习及受限原工作区 | [交接失效后的回防](carry-defense.md)。[复验](validation-and-delivery.md#回防取舍复验) |
| [review_carry_relay.py](../scripts/review_carry_relay.py) | 独立构造练习及受限原工作区 | [换区后的接线分工](carry-relay.md)。[复验](validation-and-delivery.md#换区接线复验) |
| [review_carry_routes.py](../scripts/review_carry_routes.py) | 独立构造练习及受限原工作区 | [战后等兵、清线与换区](carry-routes.md)。[复验](validation-and-delivery.md#战后选路复验) |
| [review_carry_exit.py](../scripts/review_carry_exit.py) | 独立构造练习及受限原工作区 | [比较追击、掩护、转塔、撤出与后续收款](carry-exit.md)。[复验](validation-and-delivery.md#到场和退出交战复验) |
| [verify_decision_delivery.py](../scripts/verify_decision_delivery.py) | 已登记的纯合成练习 | [独立公开副本](carry-integration.md#复算已登记的公开交付)逐版核对范围和命令。010 检查四条回环路径和三份离线报告，可导出新 ZIP 或核验解压目录。007、008 和 009 可按登记版本重建。 |
| [build_replay_fact_report.py](../scripts/build_replay_fact_report.py) | 7.42a/6999三场事实 | 全知事实报告与严格读回。[接口](replay-fact-report.md) |
| [build_mechanics_review.py](../scripts/build_mechanics_review.py) | 7.42a首批41行 | 按登记的证据构建审阅结果。[接口](mechanics-review-consumer.md) |
| [build_mechanics_parameter_review.py](../scripts/build_mechanics_parameter_review.py) | 7.42a第二批21行 | 核对冷却、耗魔与原作用域。[接口](mechanics-parameter-review.md) |
| [verify_mechanics_review_packet.py](../scripts/verify_mechanics_review_packet.py) | 7.42a第3–7批 | 复验固定包和来源。[接口](mechanics-review-completion.md) |
| [verify_mechanics_followup.py](../scripts/verify_mechanics_followup.py) | 7.42a补证97行 | 复验候选和待执行对照。[接口](mechanics-followup.md) |
| [inspect_resource_identity.py](../scripts/inspect_resource_identity.py) | 7.42a/6999安装包 | 提取或复验指定成员及外卷身份。[接口](resource-identity-742a.md) |
| [b5_experiment.py](../scripts/b5_experiment.py) | B5独立实验协议 | 来源预检、样本准备与合成模型比较。[接口](b5-experiment.md) |
| [outcome_viewer.py](../scripts/outcome_viewer.py) | 旧B5玩家样例 | 展示证据与动作取舍，分步揭示实况。[接口](b5-trial-notebook.md) |
| [review_lane_trade.py](../scripts/review_lane_trade.py) | 路线 B，对线机会地图 | `workflow.lane_trade_sources` 绑定原开发集，`data.lane_trade_waves` 从当时证据选例，`workflow.lane_trade_book` 打包、校验，`workflow.review_player_map_terrain` 重建静态底图。[入口和命令](lane-trade-review.md) |
| [review_study.py](../scripts/review_study.py) | 独立7.42a/build6999研究协议与报告 | 已完成140场开发及分步报告；`status`查看研究账本，`serve --root <已导出报告目录>`查看报告（默认18742）。其他子命令按研究授权执行，当前不启动新训练或开启60场；[协议与命令](review-742a-study.md) |
| [review_casebook.py](../scripts/review_casebook.py) | 路线 B，[合成中心](#复盘中心的读写边界)及开发比赛只读复盘 | `center` 默认只用合成记录。[复算、追溯与覆盖演练](#连续练习和来源演练)使用 `center-audit`、`continuous-audit`、`continuous-trace`、`feasibility-empty` 和 `feasibility-synthetic`。后三个命令支持 `--details`。`match-audit`、`coaching-audit`、`transfer-audit`、`wave-audit`、`attack-audit` 分别复算原六段、预判、跨场、整波与[出刀练习](#交汇后的攻击与付款)，均支持 `--details`。后三项可用 `--html` 生成[离线报告](#整波核对只在揭晓后运行)。`workflow.review_casebook.read_book` 校验原归档。`read_viewer` 对指定发布版本提供另行校验的[分步揭晓界面](review-q17.md#先看当时再分两步揭晓)。 |
| [review_player_readthrough.py](../scripts/review_player_readthrough.py) | 路线 B，本地玩家试读 | 选例与评分冻结，单例页面以原 serve 为来源；应答、揭示进度和原话引用仅保存在本机。地图版 `--map` 按原帧、底图和展示包分工，独立冻结。[覆盖与主持说明](review-q17.md#八例玩家试读主持说明) |
| [review_study_recovery.py](../scripts/review_study_recovery.py) | 路线B，开发准备及研究中断恢复 | `workflow.review_study_environment` 提供独立进程预检，`prepare` 在登记前调用。`prepare`与`recover`共用同一开发尝试接纳规则，`recover-q17`只核验或关闭已有拟合步骤。[状态表与命令](review-study-recovery.md) |
| [evaluate_lane_forecasts.py](../scripts/evaluate_lane_forecasts.py) | 路线 B，兵线预测 | `workflow.lane_forecast_study` 分离历史档案与独立试跑，`data` 生成决策特征与原版标签，`modeling.awareness` 按比赛分折比较。[范围、复验和结果](lane-forecast.md) |
| [review_carry_maps.py](../scripts/review_carry_maps.py)、[review_arrival_blind.py](../scripts/review_arrival_blind.py) | 路线 B，本机已发布档案 | 默认三图。可选[四图复盘](carry-integration.md#从八秒判断对照整波与同兵出刀)用 `data.carry_case_links.local_review` 重放原命中、核验 `audit-counters` 汇总，`workflow.carry_chronology` 只从内存提取本例链接。单独保留六例试读以及 [两条匿名审计](carry-case-links.md)。 |
| [review_attack_arrival.py](../scripts/review_attack_arrival.py)、[audit_attack_windup.py](../scripts/audit_attack_windup.py) | 路线 B，目标兵秒 | `data.attack_arrival_order` 在旧规则外核对动画歧义，`workflow.attack_windup` 验证冻结来源。[时序](attack-arrival.md) |
| [review_whole_wave.py](../scripts/review_whole_wave.py) | 路线 B，整波兵线地图 | workflow.whole_wave_inputs 绑定原 140 场与己方视角，data.whole_wave_review 固定判断并核验下一波，workflow.whole_wave_book 封包、复验及生成逐波索引。服务入口在原包上另行绑定[局部计数修订脚本](whole-wave-review.md#地图上的兵数以哪里为准)。 |
| [assess_lane_decisions.py](../scripts/assess_lane_decisions.py) | 路线 B，对线当秒判断与事后核验 | workflow.lane_assessment_inputs 绑定原开发来源并按时钟读取；data.lane_decision_assessment 固定判断及评分；workflow.lane_assessment_book 分两次原子封包并复验。[使用与边界](lane-decision-assessment.md) |
| [diagnose_review_camp_distance.py](../scripts/diagnose_review_camp_distance.py) | 路线 B，只读开发诊断 | `workflow.review_camp_distance_inputs` 核验原折与预测，`data.review_camp_distance` 处理地图与当秒坐标，`modeling.review_camp_distance_metrics` 计算残差与覆盖率。[接口与证据](review-camp-distance.md) |
| [diagnose_review_q17.py](../scripts/diagnose_review_q17.py) | 路线B，只读开发诊断 | 重放已保存的外折组件并复算误差与可靠性分箱，输出 JSON。[接口与结果](review-q17-diagnostics.md) |
| [evaluate_wave_ablation.py](../scripts/evaluate_wave_ablation.py) | 路线 B，交汇方向的六变量消融 | `workflow.wave_ablation_inputs` 核对冻结包，`modeling.awareness.wave_ablation` 逐组拟合并复算配对结果，`wave_ablation_sides` 核查阵营差异。[协议、结果和复验](wave-state-ablation.md) |
| [diagnose_wave_geometry.py](../scripts/diagnose_wave_geometry.py) | 路线 B，兵线空间诊断 | `workflow.wave_geometry` 分开两个资料组。`modeling.awareness.wave_retreat_bounds` 计算公开配对计数界限，`data.wave_history` 核对历史预测及停算原因。揭晓后 `data.wave_tracks` 量取轨迹，`data.wave_membership` 按[增援身份与视角](wave-geometry.md#事前和事后看的是同一批兵吗)核对两次选兵。 |
| [diagnose_carry_motion.py](../scripts/diagnose_carry_motion.py) | 路线 B，发射前运动覆盖 | `workflow.carry_motion_readiness` 只核对原件与版本。`workflow.carry_motion` 核对时钟并绑定同一批档案，`data.carry_launch_motion` 只看发射前两包，`data.carry_motion_scores` 最后按场配对。[口径与证据](carry-motion.md) |
| [audit_transition_coverage.py](../scripts/audit_transition_coverage.py) | 路线 B，过渡期证据 | `workflow.transition_coverage` 核验 6999 原开发组时钟，`data.carry_transition` 计数可见性与角色缺口，`data.carry_front_coverage` 另列[安全路、本人距离和兵对距离](carry-transition.md#线上有兵离人还有多远)。`--player-slots` 独立走 `workflow.transition_player`，按玩家秒核对[匿名连续性](carry-transition.md#原开发组的匿名槽位核查)。`--resources` 逐帧核对资源、伤害与实收。 |
| [review_q18.py](../scripts/review_q18.py) | 路线 B 正式开发 | `preflight` 绑定开发输入并核对原乘积，`develop` 逐次扣费，`verify` 零拟合复验。[协议与结果](review-neutral-occurrence-plan.md) |
| [review_q17.py](../scripts/review_q17.py) | 真实Q17开发对照 | `preflight`核实输入，`develop`经父授权及累计拟合账本执行；[协议、命令与输出](review-q17.md) |
| [review_study_engineering.py](../scripts/review_study_engineering.py) | 新版本接口的构造状态／合成证据 | `protocol`查看精确描述，`self-check --destination <新目录>`验证工件、预测与展示修订；不接受真实研究输入、不提供训练／验收命令；[接口与验证](review-study-architecture.md) |
| [lane_decision_review_v2.py](../scripts/lane_decision_review_v2.py) | 旧B5的7.41f冻结通道 | 兵线／打野事前证据与分步后果评审包，不能替代7.42a研究入口；[旧复盘说明](lane-decision-review.md) |
| [replay_viewer.py](../scripts/replay_viewer.py) | 输入包明确绑定的录像证据 | 地图证据查看，不能仅凭可查看就授予模型或行动建议资格；[查看器说明](replay-viewer.md) |
| [decision_review.py](../scripts/decision_review.py)、[gank_review.py](../scripts/gank_review.py) | 各自绑定的历史评审包／B0样本 | 人工证据评审、历史抽查（8768–8771），不作为新版研究的统一入口 |
| [coach_app.py](../scripts/coach_app.py) | 既有A线赛前产物，版本以绑定为准 | 赛前页（8780）；A线暂停，B线尚未并入该外壳 |

研究中的 `--root` 在 `status`等阶段指研究根，在 `serve`指已导出的报告目录，不能混用。工程入口单独使用新建的`--destination`，不接管真实研究根。

### 当前架构债的导航

[12月7日复核](development-review-2026-12-07.md#3-架构债清单与完成标准)登记AD1–AD8。用户随后授权先处理AD1–AD3，新增版本契约／只读父研究视图、候选编排、独立工件身份与纯数值推理；[完整模块API及工程验证](review-study-architecture.md)说明各层职责。Q17两项真实开发对照已完成，原60场仍封存。AD4–AD8的当前优先级、解析环境复验和入口回归见[11个PR的合并审查与架构债](integration-review-2026-12-09.md)。

## 7. 局限

- 归属表只检查导入关系，不检查数据用途：A线脚本读取B线产物的文件，测试发现不了，靠评审把关。
- `maintenance`状态是助手判断，没有逐项问用户。
- 原地模块分类不改变冻结生产者；后续新增工程模块不搬迁旧源码。各主题实际代码与验收见阶段总结和专项接口文档。

共享层 `data.viewer_grid` 只计算同格诊断；B 线 `sources.viewer_projectiles` 读取弹道消息，`experiments.awareness.viewer_grid` 核验来源、编排及发布。[接口与运行命令](viewer-wire-and-tree-identity.md#2026-11-30-临时视野的候选格网与弹道半径)

2026-12-01独立补丁来源：共享 `data.patch_source_delta` 固定旧候选、来源清单及完整差异，`data.patch_source_delta_io` 原子发布并重派生消费，`build_patch_source_delta.py`为薄CLI。仅来源检查，不依赖A/B或改变正式准入；[接口与边界](patch742a-source-delta.md)。

2026-12-01上游地图补缺：共享 `data.map_upstream_supplement` 固定当前data/来源并保留营地配置、命名目标点及几何差异；`data.map_upstream_supplement_io` 严格发布与重建消费，薄CLI为 `build_map_upstream_supplement.py`。旧Workshop schema和运行时地图不替换；[接口与证据](map742-upstream-supplement.md)。

2026-12-01机制来源连续性：共享 `data.mechanics_source_blocks` 保留KV结构，`data.mechanics_patch_continuity` 将最新工程准入与完整差异逐行关联，`data.mechanics_patch_continuity_io` 固定影响范围、重建来源并原子发布；薄CLI为 `build_mechanics_patch_continuity.py`。不修改冻结旧生产者或开放正式能力；[接口与边界](patch742a-mechanics-continuity.md)。

2026-12-02机制审阅：共享`data.mechanics_review_evidence`核对登记的逐行原文和结构证据，`data.mechanics_review`保留原行/阻断并生成独立审阅结论，`data.mechanics_review_io`固定登记与全部来源/生产者，薄CLI为`build_mechanics_review.py`。原continuity与准入生产者不变；[接口与阶段证据](mechanics-review-consumer.md)。

2026-12-02第二批机制参数证据：共享 `data.mechanics_parameter_review` 验证6技能21旧行的官方说明/API/KV数值；`data.mechanics_parameter_review_io` 重建上游、发布与严格读取，CLI只收参数。保留完整旧行、原阻断和封闭能力，不依赖尚未合并#69；见[阶段总结](mechanics-parameter-review.md)。

2026-12-02第三批固定机制审阅包：共享 `data.mechanics_review_packet` 重核8主体20旧行的完整来源差异；`mechanics_review_packet_io` 校验固定包与历史continuity闭包，`verify_mechanics_review_packet.py` 为薄CLI。人工assessment与可重建evidence分开，不提供动态发布或正式准入；见[阶段总结](mechanics-review-packet.md)。

2026-12-02第四批接续：`data.mechanics_review_packet_cases`登记7主体27行固定选择器，现有纯构建器按显式批次重算，IO按登记路径/SHA绑定批次；第三批包不变，来源、人工解释与覆盖统计分别核对。见[第四批总结](mechanics-review-packet-batch4.md)。

2026-12-02全部机制审阅收尾：共享 `data.mechanics_review_sources` 提供完整API/KV与整英雄上下文差异，保留重复键和原数组位置；`data.mechanics_review_closure` 验证固定318行选择、原作用域和7工程依赖。IO仍使用登记固定包和严格上游读取，所有能力关闭；[阶段总结](mechanics-review-completion.md)。

2026-12-02：共享活跃模块 `data.mechanics_followup` 验证固定补证候选、前批筛查与精确来源引用；CLI `verify_mechanics_followup.py` 为只读入口。候选与未执行测试不流入正式准入，不依赖未合并审阅模块；详见[阶段接口](mechanics-followup.md)。

2026-12-02新增B5实验：`contracts.b5_experiment`固定任务身份；`data.b5_experiment_io`读取登记来源、`data.b5_experiment`投影标签；`modeling.awareness.b5_experiment`只接Example做五折比较；`experiments.awareness.b5_experiment`编排与发布，薄CLI为`b5_experiment.py`。模型不读来源文件，data不依赖experiments；旧生产者不改、不搬迁。[协议、接口与局限](b5-experiment.md)。
