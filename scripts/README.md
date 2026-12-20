# 脚本职责导航

[每局关键决定](../docs/carry-focus.md)用 `PYTHONPATH=src python3 -B -S scripts/review_carry_focus.py --check` 复核两组构造题、逐秒活动、选题、文字与离线页。默认输出构造 JSON，`--text` 和 `--html` 分别输出文字与页面。`--local` 只在原工作区核对已登记的两份匿名结果并生成受限短复盘，没有录像参数。上轮原件入口的本次许可已用完。[使用与边界](../docs/validation-and-delivery.md#一号位关键决定复验)

[一号位交战后恢复发育](../docs/carry-recovery.md)用 `PYTHONPATH=src python3 -B -S scripts/review_carry_recovery.py --check` 核对旧、新构造输入的逐秒判断、收款、文字与离线页。无参数输出 JSON，`--text` 输出文字，`--html` 输出页面。受限入口要有当次原件许可，在原工作区共用一次观察输出整段时间线和交战复盘。见[复验和限制](../docs/validation-and-delivery.md#交战后恢复发育复验)。

[一号位整段发育效率](../docs/carry-pace.md)用 `PYTHONPATH=src python3 -B -S scripts/review_carry_pace.py --check` 复验独立构造时间线、文字和页面。无参数输出 JSON，`--text` 输出文字，`--html` 输出单文件页面。收入、活动、各阶段暂停与排除原因保留在同一时钟。受限模式需要单独许可，详见[核查说明](../docs/validation-and-delivery.md#发育节奏复验)。

[交接失效后的回防](../docs/carry-defense.md)用 `PYTHONPATH=src python3 -B -S scripts/review_carry_defense.py --check` 核验构造题、离线页与源码指纹。无参数输出 JSON，`--text` 输出文字，`--html` 输出离线练习。受限入口只在另获单独许可时按[复验说明](../docs/validation-and-delivery.md#回防取舍复验)使用。

[换区后的接线分工](../docs/carry-relay.md)用 `PYTHONPATH=src python3 -B -S scripts/review_carry_relay.py --check` 复验两组构造练习。无参数输出 JSON，`--text` 输出复盘文字，`--html` 输出离线页。单独授权才可使用受限入口，见[复验与恢复](../docs/validation-and-delivery.md#换区接线复验)。

[战后选路](../docs/carry-routes.md)用 `PYTHONPATH=src python3 -B -S scripts/review_carry_routes.py --check` 核对构造练习与源码。无参数输出 JSON，`--text` 输出文字复盘，`--html` 输出离线页。受限模式仅可按[原工作区核查条件](../docs/validation-and-delivery.md#战后选路复验)使用，不能指定输入、输出或联网补齐材料。

[到场与退出复盘](../docs/carry-exit.md)用 `PYTHONPATH=src python3 -B -S scripts/review_carry_exit.py --check` 核对公开清单。无参数输出构造练习 JSON，`--html` 输出离线页。受限模式只在原许可覆盖的工作区内核对同一份材料，不接受输入路径。见[复验与恢复](../docs/validation-and-delivery.md#到场和退出交战复验)。

[一号位支援时机](../docs/carry-response.md)用 `PYTHONPATH=src python3 -B -S scripts/review_carry_response.py --check` 复验构造练习。不加参数输出练习 JSON，`--html` 输出完整离线页。受限模式只用原工作区登记的材料，边界见[复验与恢复](../docs/validation-and-delivery.md#支援时机复验)。

[一号位连续路线](../docs/carry-journey.md)用 `PYTHONPATH=src python3 -B -S scripts/review_carry_journey.py --check` 核对独立构造练习、页内样式与脚本、文字说明和源码指纹。默认输出构造数据，`--html` 输出构造页。两者均不读录像。受限入口与恢复条件见[连续路线复验](../docs/validation-and-delivery.md#连续路线复验)。

[一号位发育与支援](../docs/carry-macro.md)用 `PYTHONPATH=src python3 -B -S scripts/review_carry_macro.py --check` 核对六份公开汇总、源码指纹和[离线页](../learning/exercises/carry-macro.html)。去掉 `--check` 输出 JSON，改为 `--html` 输出自包含页面。另有[仅供本轮单场的本地核对](../docs/validation-and-delivery.md#单场核验和恢复)，不搜索录像、不联网。

运行 `.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 010 --recorded` 从登记提交核对[公开练习 010](../docs/validation-and-delivery.md#出刀复盘验收)的四个入口、固定输入和 22 条命令的输出。Windows 原生解释器可用 `py -3 -B -S scripts/verify_decision_delivery.py --release 010 --recorded`。追加 `--bundle dota-review-public-010.zip` 在全部检查通过后导出新的独立包，不覆盖同名文件。解压后读 `START.txt`，在解压目录用 `python -B -S scripts/verify_decision_delivery.py --release 010 --unpacked` 复核三份含答案的报告及根目录副本。另备 pytest 和 Node 时可用 `python -m pytest -q -rs tests` 做公开专项。独立包的 `pytest.ini` 只收集按场练习、专用浏览器验收及标准库交付测试。

[出刀与收款](../docs/carry-integration.md#交汇后的这一刀)用 `PYTHONPATH=src .venv/bin/python -B -S scripts/review_casebook.py attack-audit` 分开汇总 68 道整波原题和 42 道手编副本。`--details` 列出两个起点的原始记录与逐次确认的依据。`--html` 导出含答案的 `ATTACKS.html`。两个选项分开使用。

[整波复盘](../docs/carry-integration.md#从拉野到收款)用 `PYTHONPATH=src .venv/bin/python -B -S scripts/review_casebook.py wave-audit` 汇总 34 场。`--details` 按起点列出观察、操作、事件和四个窗口，另有改题。`--html` 导出含答案的整波报告。两个选项分开使用。

[另编 24 场](../docs/carry-integration.md#跨场练习与赛后查证)的复算命令为 `PYTHONPATH=src .venv/bin/python -B -S scripts/review_casebook.py transfer-audit`。加 `--details` 核对 384 个起点、两种预判和三种选例。单独加 `--html` 将完整的离线报告以 UTF-8 字节写到标准输出。练习页面和赛后报告分开，后者含全部答案。

[verify_decision_delivery.py](verify_decision_delivery.py) 在空目录核对[公开交付](../docs/carry-integration.md#复算已登记的公开交付)。运行 `.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 003 --recorded` 从本机 Git 取 003 的指定文件。把版本换成 002、004、005、006、007、008、009 或 010 可按相同方式核对其他登记。重建 007、008、009 或 010 的原包请同时指定版本和 `--recorded`，如 `--release 009 --recorded --bundle dota-review-public-009.zip`。省略 `--recorded` 会严格核对当前目录，已维护的文件与旧版不同时会失败。命令清单仅用于比对，实际执行参数在脚本中列明。

[预判与选例](../docs/carry-integration.md#两种预判在哪些题上不同)用 `PYTHONPATH=src .venv/bin/python -B -S scripts/review_casebook.py coaching-audit`。加 `--details` 查看 160 个原起点、时间条件、主窗依据、选例次序和替换明细。仅合成题，不接受档案目录。

[按对局进程](../docs/carry-integration.md#沿一局从接线走到回守)与单点、连续练习共用 `center`。默认只用公开源码。`/match/` 走独立合成协议。验收时只给浏览器专项设置回环调试端口，命令行报告不用浏览器、录像或第三方包。

```bash
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
.venv/bin/python -B -S scripts/review_casebook.py center --port 18773
# 在另一终端使用同一环境，复算 160 题和本场至多五条重点
.venv/bin/python -B -S scripts/review_casebook.py match-audit
.venv/bin/python -B -S scripts/review_casebook.py match-audit --details
```

报告两份输入均须保留[登记摘要](../src/dota_items/workflow/decision_match_audit.py)。明细是合成观察，不接受文件路径、用户答案或新数据。遇到错误先核对检出版本、端口、浏览器缓存的页面和参照，禁止略过校验。

公开命令支持[原生 Windows 的启动方式](../docs/carry-integration.md#沿一局从接线走到回守)。在仓库根用 PowerShell 设置 `$env:PYTHONPATH = "src"` 后执行 `py -3 -B -S tests/test_decision_public_delivery.py`。它会在没有原档案模块和 Unix 文件锁的进程里核对三份输出，再逐个起点检查 HTTP 交付。此范围不含 `--with-local`、原研究档案、正式发布和 `verify_carry_public.py`。

[复盘中心](../docs/carry-integration.md#打开一号位复盘中心)用 [review_casebook.py](review_casebook.py) 的 `center --port 18773` 可打开[三场连续五分钟](../docs/carry-integration.md#连续五分钟练习)和原两场 13 个单点练习。Windows 可双击 [open_review_center.cmd](open_review_center.cmd)。只有显式给 `center` 加 `--with-local` 才尝试同时挂接既有验签四图和中期册。中心不接收自定义资料目录。旧 `synthetic`、`view`、`serve` 和 [review_carry_maps.py](review_carry_maps.py) 各自保留。

在仓库根目录执行 `PYTHONPATH=src .venv/bin/python scripts/review_casebook.py`，末尾加下表中的一个子命令。以下命令均向标准输出写入 JSON，不需要录像或本机档案。

| 子命令 | 可以核对什么 |
|---|---|
| `match-audit` | 六段练习的 [160 个合成起点和两个对照](../docs/acceptance/decision-progression-001.json)。加 `--details` 查看四窗证据、逐条线索去向与错题。可按[指纹](../docs/acceptance/decision-progression-20261215-002/manifest.json)复核 |
| `center-audit` | 原两场 [13 个单点练习](../docs/acceptance/decision-center-synthetic-002.json)，[旧版](../docs/acceptance/decision-center-synthetic-001.json)仍保留 |
| `evidence-audit` | [已证下界、完整性、窗口和独立回执](../docs/carry-transition.md#完整观察与足够证据) |
| `continuous-audit` | 三场 900 秒的[四种筛选方法](../docs/carry-transition.md#四种筛选方法怎样比较)和[第二轮结果](../docs/acceptance/decision-continuous-synthetic-002.json) |
| `continuous-trace` | [357 条提示各层去向](../docs/carry-transition.md#哪些片段没有进入前五)、争野跨断点分母和首次访问。加 `--details` 展开按场逐条记录 |
| `feasibility-empty` | 空输入的场表为空，分母为零的比率保持未知。加 `--details` 查看新版空表 |
| `feasibility-synthetic` | [三份模拟采样的覆盖与缺口](../docs/carry-transition.md#三场证据覆盖演练)，共 9000 个合成玩家秒。加 `--details` 输出[来源矩阵与按场核账](../docs/acceptance/decision-feasibility-synthetic-002.json)。均无目录或真实读取入口 |

下列涉及本机档案的历史研究入口不在公开练习验收内。需按当前用途单独核准。

在原 140 场档案上运行 [diagnose_wave_geometry.py](diagnose_wave_geometry.py) 的 `directions --verify`，[核对方向配对与保持比例](../docs/wave-geometry.md#传播在哪些方向多答对了)。

用 [diagnose_carry_motion.py](diagnose_carry_motion.py) 的 `endpoints` 查看[伤害计分和正补死亡包的重合](../docs/carry-motion.md#伤害计分里有多少发也配上了正补死亡包)，只需六份公开汇总。 另用 `synthetic-credit` 演示[近战、多人攻击与实体换代](../docs/carry-motion.md#哪一发拿到了这只兵)，不读档案。

运行 [diagnose_wave_geometry.py](diagnose_wave_geometry.py) 的 `windows --verify` 核对[接线判断在缺证和完整窗口中的表现](../docs/wave-geometry.md#静态距离能筛出较容易漏线的片段吗)。

用 [diagnose_wave_geometry.py](diagnose_wave_geometry.py) 的 `clocks --verify` 复核[自由行进、半秒取整和旧兵阻挡](../docs/wave-geometry.md#交汇时间的差异来自哪里)。

[diagnose_wave_geometry.py](diagnose_wave_geometry.py) 的 `thresholds --verify` 核对原 140 场的[己方增援进度门槛及交汇显示精度](../docs/wave-geometry.md#前推需要多少己方增援进度)。

[verify_carry_public.py](verify_carry_public.py) 在没有录像和逐例档案时，按原开发组分别[核对五份公开汇总](../docs/carry-integration.md#只用仓库内的公开表复核)。不需要启动地图。 另加 `--metrics` 核对[已登记的公开指标和文档](../docs/carry-integration.md#公开指标怎样对账)，含位置与传播的二分类前推对照。

`PYTHONPATH=src .venv/bin/python scripts/verify_carry_public.py --resources` 只读两份公开匿名回执，核对[过渡期共同覆盖](../docs/carry-transition.md#接近资源后能核对到哪一步)的摘要、分母和交集。`income_coverage` 分三组给出[分类累计增加但金额未对上](../docs/carry-transition.md#金额差异集中在哪些观察条件)的区间数。与 `--metrics` 互斥。此命令不读开发档案。

[open_carry_maps.cmd](open_carry_maps.cmd) 在本机 Windows 运行前台四图服务。[打开、核查和退出](../docs/carry-integration.md#在-windows-打开四图复盘)

[diagnose_wave_geometry.py](diagnose_wave_geometry.py) 的 `access --workers 4 --verify` 重放[原 140 场的接线预测与漏报](../docs/wave-geometry.md#本人会不会接到下一波)，需要原始档案和两阶段发布资料。

[review_carry_maps.py](review_carry_maps.py) 的 `verify --with-single` 用于[四图离线核验](../docs/carry-integration.md#先查本机的四册资料)，省略选项只核对三册发布文件。

一号位日常查看可直接选[开局或中期复盘命令](../docs/carry-integration.md#本机复盘先选哪个入口)。已有发布包时无需重建。

[audit_lane_events.py](audit_lane_events.py) 加 `--verify` 核对八秒判断、伤害方向与[施法证据](../docs/lane-decision-assessment.md#伤害记录和施法记录各在数什么)。只读本机原发布册与开发登记。

[review_carry_maps.py](review_carry_maps.py) 的 `serve --with-single` 提供[四图复盘](../docs/carry-integration.md#从八秒判断对照整波与同兵出刀)。从第二个地址打开八秒册。只用原三图时省略选项。

[diagnose_wave_geometry.py](diagnose_wave_geometry.py) 的 `metrics --verify` 只读原 30 场公开汇总，核对[交汇方向、按场校准和配对比较](../docs/wave-state-ablation.md#公开汇总可以复核哪些指标)。

Windows 使用 [open_attack_arrival.cmd](open_attack_arrival.cmd) 打开本机五层复盘地图。`--check` 检查服务并按需启动，不打开浏览器。[端口和界面版本核对](../docs/carry-integration.md#启动器如何识别旧地图)

[review_casebook.py](review_casebook.py) 的 `synthetic --port 18771` 打开[过渡期合成练习](../docs/carry-transition.md#从同一时刻分步复盘)。使用 `PYTHONPATH=src .venv/bin/python scripts/review_casebook.py synthetic --port 18771`，只监听本机。没有复盘包也可运行，不接受 `--directory`，不保存答案。Ctrl+C 退出。在 [14:20 合成片段](../docs/carry-transition.md#野怪金币能归到哪一刀)先看可见资源，再揭晓移动，最后展开金币记录核对两次采样的差额。[另一个 14:24 片段](../docs/carry-transition.md#从出手核对到逐只实收)可按发次和目标核钱，两个片段相互独立。

[audit_transition_coverage.py](audit_transition_coverage.py) 只读核对原 140 场开发组第 600 至 899 秒的逐秒覆盖，使用 `--workers 4 --verify` 与脱敏汇总逐字节比较。[来源和说明](../docs/carry-transition.md)

同一入口另有五个互斥选项。用 `--single-candidate` 看同路队友，`--retention` 核对短时沿用，`--front-evidence` 区分[有兵可见、兵靠近本人和兵对过远](../docs/carry-transition.md#线上有兵离人还有多远)。用 `--player-slots --workers 4 --verify` 单列[匿名槽位覆盖与连续时长](../docs/carry-transition.md#原开发组的匿名槽位核查)，不推角色或输出个人记录。该选项需要原开发组的采集头、逐帧文件和身份登记，不能用公开表代替。

本机有完整开发档案时，`PYTHONPATH=src .venv/bin/python scripts/audit_transition_coverage.py --resources --workers 2 --verify` [逐帧复算](../docs/carry-transition.md#怎样复算资源核查)并核对两份匿名回执。省略 `--verify` 则在标准输出给出本次匿名汇总。仅认原 140 场，不接收路径、单场或槽位参数。

[review_carry_maps.py](review_carry_maps.py) 的 `audit` 在原发布资料间核对八秒判断、整波、出刀与到达证据。`audit-counters` 另查增量区间，分开报告端点、推定和缺证。只打印脱敏汇总，有已核字段冲突时返回失败。[范围](../docs/carry-case-links.md)

[diagnose_carry_motion.py](diagnose_carry_motion.py) 用 `public` 复查第六批开发组可计分率，`pairing` 核对第四至六批公开配对数量及两个竞争窗口。`preflight` 核对 91 份原件，未就绪返回 1，`development` 仅接受原 002、004、006 开发档案。没有验收组或重新拟合模式。[命令与局限](../docs/carry-motion.md#复验与交接)

[diagnose_wave_geometry.py](diagnose_wave_geometry.py) 以 `public --verify` 核对职业赛 30 场的汇总界限，以 `historical --workers 4 --verify` 重放 6999 的 140 场开发证据。`stops --workers 4 --verify` 先复现 140 场报告，再分开[传播接触与到期](../docs/wave-geometry.md#前推漏判发生在什么时候)。全程只读，不交叉补档。

同一入口的 `members --workers 4 --verify` 揭晓后按原生身份逐只核对[当时可见的增援与事后登记兵群](../docs/wave-geometry.md#事前和事后看的是同一批兵吗)。

`axis --workers 4 --verify` 复验原历史及成员表，再按[同一只兵的十秒观察](../docs/wave-geometry.md#同一只兵的十秒进度)分开出发点、方向和逐秒折线。

[audit_attack_windup.py](audit_attack_windup.py) 的 `--verify-order` 只读复核同刻消息。三层地图入口 [review_carry_maps.py](review_carry_maps.py)，另见[组合命令](../docs/carry-integration.md)。

[evaluate_wave_ablation.py](evaluate_wave_ablation.py) 对 30 场开发试跑进行交汇特征消融，支持事前核验、固定五折拟合和不重新训练的结果复算。[输入与命令](../docs/wave-state-ablation.md)

[evaluate_lane_forecasts.py](evaluate_lane_forecasts.py) 提供历史公开汇总复算、档案状态检查、事前冻结、按场评分和去除逐例信息的导出。[输入与命令](../docs/lane-forecast.md)

第六批使用 `download_carry_clock.py` 核验选场和录像，`carry_clock.py` 冻结开发结果、评估和重建汇总，`capture_carry_clock.py` 在冻结后读取独立验证录像。[第六批命令与恢复](../docs/carry-timing.md#第六批命令与恢复)

第五批用 `download_carry_attribution.py` 登记和核验公开录像，`carry_attribution.py` 冻结开发比较、验证及汇总，`capture_carry_attribution.py` 只在冻结后解码新名单。开发复用原始档案。[第五批命令与恢复](../docs/carry-timing.md#第五批命令与恢复)

第四批用 `download_carry_calibration.py` 核验清单与原件，`audit_carry_contact.py` 核对消息字段，`capture_carry_contact.py` 提取对线和原生事件，`carry_calibration.py` 分阶段开发、冻结、评估及汇总。[所需档案、命令与恢复](../docs/carry-timing.md#第四批命令和恢复)

第三批用 `download_carry_followup.py` 获取及核对登记录像。`carry_followup.py` 依次运行 `develop`、`capture`、`validate`、`summary`，冻结参数后才解析新比赛。[运行前提与重跑](../docs/carry-timing.md#第三批命令与恢复)

新批次用 `download_carry_timing.py` 下载与核验原件，`capture_carry_timing.py` 读取英雄、线兵、弹道与玩家计数，`evaluate_carry_timing.py` 执行开发分折、冻结和独立验证。[六版模型运行顺序](../docs/carry-timing.md#重跑与恢复)

弹道校准的下载、单场提取、开发覆盖诊断和验证命令见[校准协议](../docs/projectile-flight-calibration.md)。

`bind_survival_lane_clock.py` 从录像的开局时钟定位每次发射。`audit_survival_laning.py` 重现每场原始评分，再统计前十分钟和后续时段的概率误差与缺证范围。[命令和结果](../docs/projectile-flight-calibration.md#前十分钟的回顾核查)

一号位复盘的整波、出刀、攻击时序、盲看与证据核查命令见[本地运行说明](../docs/attack-arrival.md#跨地图复盘与六例盲看)。

`review_attack_arrival.py` 提供出刀时序冻结、原录像读取、发布、复验与本机地图入口。[命令与数据前提](../docs/attack-arrival.md)。地图和 `review_arrival_blind.py` 六例反馈按[生命记录终点](../docs/attack-arrival.md#生命记录终点能证明什么)解释旧区间，六例仍按事后分类选例。

[review_last_hit_window.py](review_last_hit_window.py) 和 [review_attack_arrival.py](review_attack_arrival.py) 的 `serve` 分别显示[采样区间与事件位置](../docs/carry-integration.md#采样区间和事件位置)。对照旧版时给相应入口添加 `--original-view`。从时序脚本打开上层整波和出刀地图时同样适用。

一号位接线后，逐秒查看残血兵、本人射程、辅助和五个敌人的最后露头。覆盖原整波档案中接到兵线且补刀计数未增加的 516 段。[出刀复盘地图与判读依据](../docs/last-hit-window.md)

[review_whole_wave.py](review_whole_wave.py) 在原前十分钟开发资料上分别运行 `freeze`、`grade`、`verify`、`serve`。整波 `serve` 在原登记包上应用[局部兵数修订](../docs/whole-wave-review.md#地图上的兵数以哪里为准)，`--original-view` 仅供复现旧页面。

[assess_lane_decisions.py](assess_lane_decisions.py) 分别冻结当秒判断、核对八秒录像，提供地图与全批汇总。用 `serve` 查看修订说明，`serve --original-view` 回放原评分页面，`serve-original` 打开站位原图。[命令和必需的本地资料](../docs/lane-decision-assessment.md#新旧页面对照)

[review_lane_trade.py](review_lane_trade.py) 预制、核验和打开原开发录像前十分钟的对线地图。默认端口 18772。[选例和证据](../docs/lane-trade-review.md) `serve` 默认说明旧版未存活标志合并了濒死和死亡。本站位图的 `serve`、上面的 `serve-original` 和其他三个地图命令的 `serve --map trade` 均可加 `--original-view` 查看原文。

[review_casebook.py](review_casebook.py) 用已登记的本地开发报告预制、核验或打开 140 场地图复盘册。日常使用 [view --port 18770](../docs/review-q17.md#先看当时再分两步揭晓) 按目录顺序分开看移动关系与后果，`serve` 原样打开历史示例及归档。`audit-coverage` 只读原 book-v2，核对[六秒走法与两档后果](../docs/review-q17.md#路线和后果分别缺了什么)。[运行与恢复](../docs/review-q17.md#全部开发比赛的地图复盘册)

[review_player_readthrough.py](review_player_readthrough.py) 从已保存的 140 场开发报告准备本地八例，主持单例试读并核对本地评分。[命令与主持说明](../docs/review-q17.md#八例玩家试读主持说明) · [地图版入口与证据](../docs/review-q17.md#八例决策秒地图)

当前研究、B5、事实报告和机制复验命令统一列在[架构入口矩阵](../docs/architecture.md#6-检查与入口)。

2026-12-01：`build_replay_fact_report.py --spec <绝对路径> --spec-sha256 <SHA> --output <新目录>`生成7.42a/6999离线事实报告；workflow负责整组非留出/精确版本预检、来源复验与原子发布，纯投影和页面在data，JS/CSS在`replay_fact_report_assets/`。[命令与字段口径](../docs/replay-fact-report.md)。

2026-12-02：`inspect_resource_identity.py`只读6999安装VPK中的7个指定资源，发布新本地身份包，支持固定SHA离线复验及当前安装再核验；不启动游戏，不开放机制能力。[命令与边界](../docs/resource-identity-742a.md)。

2026-12-02：`b5_experiment.py`提供协议检查、整批来源预检、已有派生标签准备和合成基线比较；当前入口不拟合真实录像数据、不生成建议。[命令与口径](../docs/b5-experiment.md)。

使用 [build_replay_compat.py](build_replay_compat.py) 在新目录重建固定包，运行 `review_study_recovery.py preflight` 单独核验。[换机与复验](../docs/review-study-recovery.md#ad5-固定解析环境的重建与预检)

开发准备与研究中断恢复使用 [review_study_recovery.py](review_study_recovery.py)。`recover`接纳原开发尝试，`recover-q17`核对已有拟合步，两个命令均沿用原账本。[状态表与命令](../docs/review-study-recovery.md)

[diagnose_review_camp_distance.py](diagnose_review_camp_distance.py) 用原开发折核查金额残差和不同营地距离的路线识别率，输出聚合 JSON。[输入、复验与结论](../docs/review-camp-distance.md)

[review_q18.py](review_q18.py) 提供 Q18 正式预检、收费开发和零拟合复验。运行条件见[实验方案](../docs/review-neutral-occurrence-plan.md)。

已批准的Q17使用 [review_q17.py](review_q17.py)，命令与结果见[研究记录](../docs/review-q17.md)。[diagnose_review_q17.py](diagnose_review_q17.py)只读已存开发产物，输出[误差和概率箱诊断](../docs/review-q17-diagnostics.md)。

2026-12-08当前入口以[架构入口矩阵](../docs/architecture.md#6-检查与入口)为准：`review_study.py`用于独立7.42a研究及已导出报告，`lane_decision_review_v2.py`用于旧7.41f B5。两者的数据、模型与验收身份分别绑定，不能替换使用。新增`review_study_engineering.py protocol`查看精确协议，`self-check --destination <不存在的新目录>`验证构造状态的工件／预测／展示链，见[工程接口](../docs/review-study-architecture.md#3-命令与复验)。该工程入口没有真实训练或验收命令；获准的Q17使用上方独立入口。

2026-12-01：`build_mechanics_patch_continuity.py`与`build_map_upstream_supplement.py`分别发布严格来源绑定的机制复核和上游地图补缺；来源只作工程审阅，未开放正式准入。[机制命令](../docs/patch742a-mechanics-continuity.md) · [地图命令](../docs/map742-upstream-supplement.md)。

2026-12-01：`build_patch_source_delta.py`固定7.42候选、独立7.42a来源和全部变更说明，发布完整差异与待审队列；仅开放来源检查。[命令与边界](../docs/patch742a-source-delta.md)。

2026-11-30：`build_daynight_source.py` 从八场登记旧回执生成 signed HeroID 来源派生与严格新回执，CLI只收参数；[命令与边界](../docs/viewer-wire-and-tree-identity.md#2026-11-30昼夜来源id显式派生)。

2026-11-30：`build_viewer_lifecycle.py`生成协议有效片段与原值变化采样，保留包内重置和type／队伍／版本边界，不能据此认定技能身份或视距；[命令](../docs/viewer-wire-and-tree-identity.md#2026-11-30协议有效片段与来源连续性)。

2026-11-27：`capture_viewer_wire.py`只收参数，运行逻辑在B线experiments；`build_viewer_membership.py`经严格来源复验生成去重协议成员表。命令及准入边界见[说明](../docs/viewer-wire-and-tree-identity.md)。

2026-11-27最新：`build_mechanics_evidence_assets.py --spec <JSON> --output <新目录>`从登记基线及14条补证生成新准入和保守派生，拒绝未登记基线、来源漂移和覆盖发布。命令、输出及局限见[工程证据准入](../docs/mechanics-evidence-admission.md#接口运行与验收)。

2026-11-27当前工程入口：`build_patch_decision_audit.py --spec <显式JSON> --output <新目录>`复用固定八场补证，生成当时观察卡片、时序/扰动验证、营地诊断与机制附件，原子发布且拒绝覆盖。命令与spec选择见[决策时证据](../docs/patch-decision-evidence.md#验证与工程探针)；不评分、不切换正式知识入口。

2026-11-27再续：`capture_patch_evidence.py`捕获独立目标/完整视野字段，`build_patch_evidence.py`发布营地/复活/视野补证；spec与复验见[说明](../docs/patch-evidence-followup.md)。

2026-11-27续：`capture_map_runtime.py --spec ... --output <新目录>`捕获动态或视野事实；`build_patch_review_assets.py --spec ... --output <新目录>`统一发布版本固定的候选资产。配置与边界见[候选行动资产](../docs/patch-review-assets.md)。

7.42候选适配：`inspect_patch_assets.py --spec <固定输入清单> --output <新目录>`只做地图/机制来源与录像几何诊断；不开放行动排序或训练。配置与API见[说明](../docs/patch-asset-binding.md)。

静态地标补提取：`capture_map_landmarks.py --replay-manifest <固定manifest> --manifest-sha256 <SHA> --patch 7.42 --compat <已有兼容目录> --output <新目录>`。只读取已有非留出demo，产出`capture.json`与来源回执，当前需Linux无覆盖原子发布支持。

7.41f B5使用 `lane_decision_review_v2.py`，必须显式选择 `--bundle-reference` 或旧版 `--root`。打野用 `--mode jungle`。见[口径与命令](../docs/lane-decision-review.md)。

> 2026-10-27对照包增量：当前8769改为两例[支援/刷钱对照与试标草稿](../docs/decision-comparison-2026-10-27.md)，新增双方同刻可见血量、队友库存、TP到场条件拆解与草稿下载。蓝量已定位schema版本初始化导致范围65536→8192的问题，但未修正旧数据/生产者；敌方装备/CD、完整施放、合法落点/路径及数值收益仍未齐。旧包/旧结果保留，非盲评、非正式标签，不授权训练；后文旧状态按原阶段解释。

> 2026-10-27目标同步：当前计划见[开发计划](../docs/development-plan-2026-10-30.md)（原总路线已替代）。replay_viewer.py仅供证据复盘，尚无保守/激进建议CLI；不能以旧训练脚本直接启动新任务。时点证据、案例、契约与模型按阶段开发，旧命令/冻结输入不变。

保留现有CLI路径，不为分类搬迁哈希绑定的生产者。正式业务模块在`src/dota_items/`；部分固定审计脚本仍包含编排实现，不声称已经全部薄CLI化。

从仓库根目录执行，复用`.venv`。一般使用`PYTHONPATH=src .venv/bin/python scripts/名称.py --help`；Windows先设置`$env:PYTHONPATH = "src"`，再用`.venv\Scripts\python.exe`。`--help`不是执行真实任务许可；少数历史批处理入口没有通用help，先阅读相应说明和脚本。

## 按线归属（2026-11-01，U37历史导航）

每个脚本的线登记在[`src/dota_items/architecture.py`](../src/dota_items/architecture.py)的`SCRIPTS`，`tests/test_architecture.py`检查覆盖完整且不跨线导入。新增脚本须先登记。设计见[架构](../docs/architecture.md)。

下表保留该阶段导航，不是当前完整脚本清单；当前归属以登记表为准，日常运行先看当前入口矩阵及下方常用入口。

| 线 | 脚本 |
|---|---|
| 共享底座 | `accept_replays`、`audit_saved_replays`、`bootstrap`、`build_item_registry`、`build_mechanics_facts`、`build_mechanics_facts_v2`、`build_mechanics_facts_v3`、`build_mechanics_facts_v4`、`build_mechanics_facts_v5`、`build_mechanics_facts_v6`、`build_mechanics_facts_v7`、`build_mechanics_facts_v8`、`build_mechanics_facts_v9`、`build_mechanics_facts_v10`、`build_mechanics_derived`、`check_mechanics_recall`、`build_mechanics_profiles`、`fetch_game_files_snapshot`、`check_break_against_game_files`、`audit_mechanics_against_game_files`、`build_retired_items`、`build_replay_compat`、`build_stale_upgrade_text`、`check`、`collect_purchase_guarded`、`export_collection_table`、`mechanics_cross_review`、`recover_large_replay_cleaning`、`refresh_hero_datafeed`、`run_purchase_additional`、`verify_context_replays` |
| 路线A 推荐 | `analyze_cohort_splits`、`audit_evaluation_feasibility`、`audit_purchase_cohorts`、`audit_purchase_observations`、`build_match_table`、`build_situational_reference`、`coach_app`、`collect_evaluation_cohort`、`collect_purchase_additional`、`collect_purchase_candidates`、`collect_purchase_latest`、`collect_purchase_until_daily`、`compare_purchase_sensitivity`、`diagnose_purchase_baseline`、`diagnose_whole_log_experiment`、`hero_trait_crosscheck`、`lineup_analysis`、`lineup_comparison`、`model_foundation`、`package_purchase_handoff`、`prepare_purchase_preview`、`prepare_purchase_snapshot`、`prepare_random_cohort`、`prepare_whole_log_cohort`、`probe_evaluation_sources`、`render_purchase_sensitivity`、`report_purchase_cohorts`、`report_whole_log_regularization`、`run_whole_log_experiment`、`run_whole_log_regularization`、`summarize_purchase_collection`、`train_item_timing`、`train_purchase_baseline`、`train_situational_items`、`verify_whole_log_handoff`、`whole_log_experiment`、`whole_log_regularization` |
| 路线B 意识决策 | `align_replay_ticks`、`attach_decision_mana`、`attach_team_state`、`audit_decision_mana`、`audit_replay_identity`、`audit_replay_jump_events`、`audit_replay_map_landmarks`、`audit_replay_semantics`、`audit_replay_tracks`、`build_decision_comparisons`、`build_decision_state_cards`、`collect_replay_expansion`、`decision_review`、`enhance_decision_cases`、`export_raw_replay_channels`、`probe_decision_state`、`probe_team_state`、`render_replay_semantics`、`repair_decision_mana`、`replay_viewer`、`report_replay_identity`、`revise_decision_review`、`run_replay_pilot` |

## 常用入口及前提

| 用途 | 入口 | 前提/文档 |
|---|---|---|
| 完整验收 | `check.py` | 单写者窗口；模块scope不代替all |
| 独立7.42a研究与报告 | [review_study.py](review_study.py) | [协议与命令](../docs/review-742a-study.md)；`status --root <研究根目录>`，`serve --root <已导出报告目录> --port 18742`。两种root含义不同；其他阶段按研究授权执行 |
| 单阵容/A-B | `lineup_analysis.py` / `lineup_comparison.py` | 本地冻结模型/快照；[案例说明](../docs/lineup-comparison-review-2026-10-25.md) |
| 前瞻采集 | `collect_evaluation_cohort.py` | 冻结协议、预算与窗口；[执行方案](../docs/evaluation-execution-proposal-2026-10-23.md)；本次整理不执行run |
| 录像tick导出 | `align_replay_ticks.py` | 原始/cleaned/manifest及冻结Gem兼容目录；[质量报告](../docs/replay-quality-2026-10-26.md) |
| 大文件恢复 | `recover_large_replay_cleaning.py` | 已有缓存，512 MiB显式上限，clean-only，无样本/训练 |
| 地标重读 | `audit_replay_map_landmarks.py` | 已下载录像、收据、兼容目录，独立输出 |
| 原始通道 | `export_raw_replay_channels.py` | 与清洗导出分开，不默认消除重复tick |

录像对齐/原始导出在导入时使用Gem：`PYTHONPATH=data/replay-pilot-2026-10-22/compat-v1:src`。兼容目录是本地冻结资产，不随Git克隆；不能用任意安装版本冒充。其他生产/训练命令见[数据主文档](../docs/data-prep-progress.md)、[模型主文档](../docs/model-foundation.md)和[实验维护](../docs/experiment-maintenance.md)。

## 完整脚本目录

### 环境与检查

- [bootstrap.py](bootstrap.py)
- [check.py](check.py)

### 阵容产品原型

- [lineup_analysis.py](lineup_analysis.py)
- [lineup_comparison.py](lineup_comparison.py)

### 冻结模型与实验

- [compare_purchase_sensitivity.py](compare_purchase_sensitivity.py)
- [diagnose_purchase_baseline.py](diagnose_purchase_baseline.py)
- [diagnose_whole_log_experiment.py](diagnose_whole_log_experiment.py)
- [model_foundation.py](model_foundation.py)
- [prepare_whole_log_cohort.py](prepare_whole_log_cohort.py)
- [render_purchase_sensitivity.py](render_purchase_sensitivity.py)
- [report_whole_log_regularization.py](report_whole_log_regularization.py)
- [run_whole_log_experiment.py](run_whole_log_experiment.py)
- [run_whole_log_regularization.py](run_whole_log_regularization.py)
- [train_purchase_baseline.py](train_purchase_baseline.py)
- [verify_whole_log_handoff.py](verify_whole_log_handoff.py)
- [whole_log_experiment.py](whole_log_experiment.py)
- [whole_log_regularization.py](whole_log_regularization.py)

### 录像采集、解析与审计

- [replay_viewer.py](replay_viewer.py)：本地地图播放器；[说明](../docs/replay-viewer.md)。静态页面在`replay_viewer_assets/`。

- [accept_replays.py](accept_replays.py)
- [align_replay_ticks.py](align_replay_ticks.py)
- [audit_replay_identity.py](audit_replay_identity.py)
- [audit_replay_jump_events.py](audit_replay_jump_events.py)
- [audit_replay_map_landmarks.py](audit_replay_map_landmarks.py)
- [audit_replay_semantics.py](audit_replay_semantics.py)
- [audit_replay_tracks.py](audit_replay_tracks.py)
- [audit_saved_replays.py](audit_saved_replays.py)
- [build_replay_compat.py](build_replay_compat.py)
- [collect_replay_expansion.py](collect_replay_expansion.py)
- [export_raw_replay_channels.py](export_raw_replay_channels.py)
- [recover_large_replay_cleaning.py](recover_large_replay_cleaning.py)
- [render_replay_semantics.py](render_replay_semantics.py)
- [report_replay_identity.py](report_replay_identity.py)
- [run_replay_pilot.py](run_replay_pilot.py)
- [verify_context_replays.py](verify_context_replays.py)

### 购买数据、评估采集与审计

- [analyze_cohort_splits.py](analyze_cohort_splits.py)
- [audit_evaluation_feasibility.py](audit_evaluation_feasibility.py)
- [audit_purchase_cohorts.py](audit_purchase_cohorts.py)
- [audit_purchase_observations.py](audit_purchase_observations.py)
- [collect_evaluation_cohort.py](collect_evaluation_cohort.py)
- [collect_purchase_additional.py](collect_purchase_additional.py)
- [collect_purchase_candidates.py](collect_purchase_candidates.py)
- [collect_purchase_guarded.py](collect_purchase_guarded.py)
- [collect_purchase_latest.py](collect_purchase_latest.py)
- [collect_purchase_until_daily.py](collect_purchase_until_daily.py)
- [export_collection_table.py](export_collection_table.py)
- [package_purchase_handoff.py](package_purchase_handoff.py)
- [prepare_purchase_preview.py](prepare_purchase_preview.py)
- [prepare_purchase_snapshot.py](prepare_purchase_snapshot.py)
- [prepare_random_cohort.py](prepare_random_cohort.py)
- [probe_evaluation_sources.py](probe_evaluation_sources.py)
- [report_purchase_cohorts.py](report_purchase_cohorts.py)
- [run_purchase_additional.py](run_purchase_additional.py)
- [summarize_purchase_collection.py](summarize_purchase_collection.py)

### 人工决策复盘案例（2026-10-27）

`PYTHONPATH=src .venv/bin/python scripts/decision_review.py --output reports/decision-review-2026-10-27-v2 --serve --port 8768`。生成新包须加`--build`并使用不存在的目录，不覆盖冻结证据。提供时点证据和人工建议/独立事后对照，不训练。Windows及字段限制见[数据侧说明](../docs/data-decision-cases-2026-10-27.md)。

### 两例增强与字段来源核查（2026-10-27）

`scripts/enhance_decision_cases.py --output reports/decision-enhanced-new`复用原包/反馈，生成新目录；不覆盖、不采集或训练。查看最终包：`PYTHONPATH=src .venv/bin/python scripts/decision_review.py --output reports/decision-enhanced-2026-10-27-v3 --serve --port 8769`。原五例仍在8768。字段/分母/Windows操作见[字段清单](../docs/decision-field-readiness-2026-10-27.md)。

### 决策状态探针与状态卡（2026-10-27）

- scripts/probe_decision_state.py：--freeze-plan FILE冻结原两场，或--plan FILE --match ID --output NEWDIR独立离线读取；仅允许固定ID和tick，禁止覆盖，源码/输入变化拒绝执行。
- scripts/build_decision_state_cards.py --output NEWDIR：只读完整探针收据和增强v3，保持原decision_input及历史后续文件。
- 当前页面：`PYTHONPATH=src .venv/bin/python scripts/decision_review.py --output reports/decision-state-cards-2026-10-27-v1 --serve --port 8769`。

示例、Windows、来源边界与恢复见[状态卡说明](../docs/decision-state-card-2026-10-27.md)。未扩大为任意比赛解析或训练入口。

## 2026-10-27评审追补

`scripts/revise_decision_review.py --revision examples/decision-review-followup-2026-10-27.json --output reports/decision-review-followup-new`在新目录应用绑定基础包的文本/具体问题修订，拒绝改身份和不实最后可见断言。命令前加`PYTHONPATH=src .venv/bin/python`，Windows沿用既有解释器说明。当前8769服务包为`reports/decision-review-followup-2026-10-27-v1`，不改原始输入/后续/空白模板，不训练。见[案例追补](../docs/decision-comparison-2026-10-27.md)。

### 英雄集中状态展示（2026-10-27）

`decision_review_assets`已加入地图点选／名单切换及集中状态面板；仍用上节followup-v1启动命令及8769，无新HTTP字段、采集或依赖。修改静态页须重启本地评审服务后刷新；先下载内存草稿。专项沿用`node --test tests/test_decision_review_ui.cjs`。见[面板与验证](../docs/decision-comparison-2026-10-27.md#地图选中英雄与集中状态面板2026-10-27)。

### 修复蓝量接入（2026-10-30，R1）

`scripts/attach_decision_mana.py --base reports/decision-review-followup-2026-10-27-v1 --repair reports/decision-mana-repair-2026-10-28-v1 --output NEWDIR`只替换状态卡决策时点蓝量，生成新目录，基础包不变。当前页面：`PYTHONPATH=src .venv/bin/python scripts/decision_review.py --output reports/decision-review-mana-2026-10-30-v2 --serve --port 8770`，替代8769的followup-v1。见[接入记录](../docs/decision-mana-integration-2026-10-30.md)。

全队状态（方案A）：`scripts/probe_team_state.py --freeze-plan FILE`后`--plan FILE --match ID --output NEWDIR`离线抓两场10名英雄决策时点状态；`scripts/attach_team_state.py --base reports/decision-review-mana-2026-10-30-v2 --probe reports/decision-team-state-2026-10-30-v1 --output NEWDIR`生成新包。当前8770服务包为`reports/decision-review-team-2026-10-30-v2`。

### 统一前端：赛前出装节奏（2026-10-30，M2）

`scripts/train_item_timing.py --snapshot reports/m1-match-table-2026-10-30-v1 --output NEWDIR [--revision 2]`训练并按冻结协议评估（每次真实训练须用户授权）；M1快照读取与新JSON写出由`dota_items.data.match_snapshot`提供（2026-11-01由本脚本下沉，M2b/U23脚本共用）。`PYTHONPATH=src .venv/bin/python scripts/coach_app.py --port 8780`启动统一前端（当前只有赛前出装页，绑定`reports/m2-item-timing-2026-10-30-r2`并核对哈希）。M1数据表：`scripts/build_match_table.py inventory|snapshot|verify`。见[模型卡](../docs/m2-model-card.md)、[M1数据卡](../docs/m1-data-card.md)。

### MK-T3机制事实抽取

`PYTHONPATH=src python scripts/build_mechanics_facts.py --output NEWDIR`只读取仓库内快照，生成来源可核对的证据、覆盖率、复核CSV与哈希收据。NEWDIR必须不存在；不联网、不训练。接口、来源限制及抽查方法见[机制事实](../docs/mechanics-facts.md)。

### MK-T3双AI交叉复核交接

`scripts/mechanics_cross_review.py build --output NEWDIR`导出完整清单、上下文、空白Claude模板与既有判断；`verify --packet DIR`核验输入及包文件；`compare --packet DIR --review RETURN.jsonl --output NEWDIR [--require-complete]`生成逐项对照，识别未审、独有判断、标签分歧和用户冲突，不修改事实。命令需`PYTHONPATH=src`；完整操作见[Claude交接](../docs/handoff/mk-claude-cross-review.md)。
