# 验证与交付

## 一号位关键决定复验

[整局构造题](../learning/exercises/carry-focus.html#pace-a-all) · [用法与判断](carry-focus.md) · [公开清单](acceptance/carry-focus-20261220-001.json) · [许可与边界](decisions/2026-12-20-carry-focus.md) · [提交和全量结果](https://github.com/xrfc/dota2-timing/pull/173)

### 复原公开练习

在仓库根目录执行。前三种输出分别是两组独立构造题的 JSON、文字和离线页，最后一条复算并和已登记版本逐字节核对。四条都只需标准库，不读工作区报告或录像。

```bash
PYTHONPATH=src python3 -B -S scripts/review_carry_focus.py
PYTHONPATH=src python3 -B -S scripts/review_carry_focus.py --text
PYTHONPATH=src python3 -B -S scripts/review_carry_focus.py --html
PYTHONPATH=src python3 -B -S scripts/review_carry_focus.py --check
```

实现 `decb8ea2`，页面和清单 `70422282`。在后一个提交按 `source_sha256` 取出 158 个来源，加页面与清单共 160 文件。保留相对路径及原字节。含可点回的两份旧页面和对应清单。在独立目录用 Python 3.12.14、3.13.5 各运行四种模式，JSON 150004 字节、文字 11808 字节、页面 63471 字节，散列均一致。分别改候选模块、脚本资源、样式、两张旧页、新页和清单的副本，七次都拒绝，恢复原字节后再次通过。

### 复查筛选和跳转

```bash
PYTHONPATH=src python3 -B -S scripts/review_carry_recovery.py --check
PYTHONPATH=src python3 -B -S scripts/review_carry_pace.py --check
PYTHONPATH=src python3 -B -S scripts/review_carry_macro.py --check
PYTHONPATH=src .venv/bin/python -B -m pytest -q tests/test_carry_focus*.py tests/test_carry_recovery*.py tests/test_carry_pace*.py tests/test_carry_defense*.py tests/test_architecture.py
PYTHONPATH=src .venv/bin/python -B -m pytest -q tests/test_docs_links.py
PYTHONPATH=src .venv/bin/python -B learning/tests/browser_check.py
PYTHONPATH=src .venv/bin/python -B scripts/check.py --scope all
```

| 对照 | 已核范围 |
|---|---|
| 从每秒到每局 | 七组构造输入的 80 个交手秒、575 个交手后暂停。另有 369 个跨阶段问题，321 个有动作，48 个缺后续动作。逐人合并任务、检查名额、单调时钟和实际账本。遮住当秒动作与以后信息，互换双方，核身份未定、零至三处、重复交手与重叠任务 |
| 收入和恢复 | 逐组去掉正向款、另把金额乘 99，同步重算计数器。前后对比候选计数、名单、优先级、暂停题面、倾向、依据和行动，均不变。另查旧出手后到账、同秒多笔、无款、先打资源再支援、死亡、跳变、再接战及窗尾。原 140 场的六份公开汇总只按历史口径单独复验 |
| 短复盘交付 | 上述关联专项 459 项通过。完整离线浏览器流程通过。另用 Chromium 在 320、390、560、768、1024、1440 像素逐秒与两套构造原记录比较，共 10800 个活动和收款显示点、114 次选项操作。最宽与最窄页面共查 70 次跨页定位，未见联网请求。另在桌面和窄屏核对本轮文档中的 12 个不同页面入口，时间、视角和暂停状态一致 |
| 已登记来源 | 只在原工作区核对同一受限目录、所有者、非共享普通文件与读写权限，复验六份输入、两份清单引用、逐秒对时、未入选交手、打到线野与到账。受限浏览器检查仅在本地运行，不外传截图和逐例日志。仓库测试用构造输入模拟缺件、错配、过宽权限和写入冲突 |

### 原工作区怎样看结果

**同一场的一次重解析已经完成。不要再执行原件命令。** 已有结果位于受限的 `reports/recovery-20261220/anonymous/`。直接在本机打开 `carry-focus.html` 或 `focus.md`。同目录 `carry-pace.html` 和 `carry-recovery.html` 对应整段与交战原记录。公开构造页与本机页不可混放。

需要复核既有匿名结果时，仅在原工作区使用 `PYTHONPATH=src python3 -B -S scripts/review_carry_focus.py --local`。命令不读原件，不接受输入路径。先复算公开版本，核对一次核验后留存的 `focus-input.json`、两份 JSON、两份文字及两份原页。输出短复盘的 JSON、文字、页面和 `focus-receipt.json`。目录仅本人可进入，文件仅本人可读写，已有不同内容拒绝覆盖。回执约束同一工作区的版本一致性，不能证明外来文件的来源。没有原始登记就停止，不能靠重建登记绕过核对。

单场内容、命中情况、数量、时刻与判断只留本地。公开代码、清单、构造练习、文档、持续集成和 PR 都不含这些结果。下节保留上轮实现记录，原件入口仅作历史说明。

## 交战后恢复发育复验

[离线练习](../learning/exercises/carry-recovery.html) · [对照说明](carry-recovery.md) · [观察约定](decisions/2026-12-20-carry-recovery.md) · [公开清单](acceptance/carry-recovery-20261220-001.json) · [提交与检查](https://github.com/xrfc/dota2-timing/pull/173)

### 公开材料

在仓库根目录用标准库执行。默认输出 JSON，文字和页面输出到标准输出。没有原件读取、网络或训练步骤。

```bash
PYTHONPATH=src python3 -B -S scripts/review_carry_recovery.py --check
PYTHONPATH=src python3 -B -S scripts/review_carry_recovery.py
PYTHONPATH=src python3 -B -S scripts/review_carry_recovery.py --text
PYTHONPATH=src python3 -B -S scripts/review_carry_recovery.py --html
```

实现为 `4bcad425`，公开清单和页面为 `d393159e`。从后一个提交按清单 `source_sha256` 提取 143 个输入，另取清单与页面，共 145 个文件。含前一轮页面，供跳回相同的原收款间隔。Python 3.12.14、3.13.5 在独立副本分别运行以上四条命令。JSON、文字、HTML 各 1,014,456、45,686、350,080 字节，哈希均一致。分别在副本改动判断模块、样式、前序页面、本轮页面和清单，五次均拒绝，恢复后通过。项目原文件不动。

### 从交手起点核到账本

```bash
PYTHONPATH=src python3 -B -S scripts/review_carry_pace.py --check
PYTHONPATH=src python3 -B -S scripts/review_carry_macro.py --check
PYTHONPATH=src .venv/bin/python -B -m pytest -q tests/test_carry_recovery*.py tests/test_carry_pace*.py tests/test_carry_defense*.py tests/test_architecture.py tests/test_docs_links.py
PYTHONPATH=src .venv/bin/python -B learning/tests/browser_check.py
PYTHONPATH=src .venv/bin/python -B scripts/check.py --scope all
```

| 检查 | 能复核的范围 |
|---|---|
| 遮去未来 | 构造支援、离场、战后选路、交接、回防、整段发育、恢复发育共七组。逐组重算 4、25、20、1、5、8、17 个交手秒及 120、95、128、22、40、20、150 个暂停。逐一屏蔽当秒事件和未来数据后重做判断。阵营互换、两侧独立、未达身份门槛和只替换当秒后续动作另测 |
| 改一个条件 | 同时间有款与无款、队友靠近与实际在打、目标换代、视野断档、掉血的是另一座塔、瞬间移动与连续小步。试算直走或多走两成，立刻走或再等 2、4、6 秒。预估进塔与揭晓后的同代进塔分开 |
| 账本和交接 | 从原时间线复查参与、首次命中、时间分配和每一批收入。覆盖同刻多笔、同秒分批、早于命中的款、重接战同秒、旧命中延迟付款和末秒截断。不同来源、错配时钟、账目变化、文件冲突和权限过宽均检查 |
| 浏览器 | 离线 Chromium，1440、1024、768、560、390、320 像素。先选后揭晓，改变试算不改实际记录。查时间条、触摸和键盘、更换观察方、刷新、重做与跳回原间隔。完整结果按提交记录在草稿 PR |

登记后在本工作区核对恢复发育、上一轮整段发育、回防和架构，309 项均通过。完整离线浏览器流程通过。另逐个检查本轮文档中跳转到离线练习的九个不同时间链接，落点与暂停状态一致。全库串行验收与远端结果按上述 PR 的具体提交查看。

### 受限的两份报告

**历史入口，本次已使用。** 原合并命令为 `scripts/review_carry_recovery.py --fixture`。[同场一次核验](decisions/2026-12-20-carry-focus.md)已从新进程用它共用一次观察，按旧规则复核身份和七份既有投影，前后验证公开登记，核两份结果一致再写出。没有输入路径、改窗、增加样本、下载或输出到公开页面的选项。当前只按上节复核既有匿名报告，不再运行这个入口。

输出固定在 `reports/recovery-20261220/anonymous/`。两份的文件名分别为 `pace.json`、`pace.md`、`carry-pace.html` 和 `recovery.json`、`recovery.md`、`carry-recovery.html`。目录权限 `0700`，文件 `0600`。写入前先检查全部目标，拒绝链接、宽权限和内容不同的已有文件。相同内容不重写。受限报告与单场事实、时间、数量和判断均只留工作区。自动测试全部使用构造输入或替身。真实材料状态见[当前进度](development-plan-2026-10-30.md#2026-12-20-一号位关键决定)。

## 发育节奏复验

[时间线](../learning/exercises/carry-pace.html) · [完整口径](carry-pace.md) · [假设与许可](decisions/2026-12-19-carry-pace.md) · [构造清单](acceptance/carry-pace-20261219-001.json) · [草稿 PR](https://github.com/xrfc/dota2-timing/pull/173)

### 从公开文件复原

在仓库根目录使用 Python 3.11 以上标准库。默认构造两套不同的观察，各自独立运行，不需要安装解析器或读取任何个人资料。下列命令依次验证登记内容、输出完整 JSON、文字笔记和自含离线页。

```bash
PYTHONPATH=src python3 -B -S scripts/review_carry_pace.py --check
PYTHONPATH=src python3 -B -S scripts/review_carry_pace.py
PYTHONPATH=src python3 -B -S scripts/review_carry_pace.py --text
PYTHONPATH=src python3 -B -S scripts/review_carry_pace.py --html
```

公开构造实现为 `cab650cb`，页面与清单固定在 `1be5b3eb`。用 `git archive` 从这个提交只导出清单的 `source_sha256` 中的 133 个文件、清单和页面。两套 Python 3.12.14 和 3.13.5 在这个 135 文件的副本中分别运行以上命令。JSON、文字、HTML 分别为 2,434,046、439,468、446,336 字节，三份 SHA-256 均与登记一致。对副本的页面、JavaScript、任务核查源码和清单逐项改动，四次均被拒绝，逐项恢复后重新通过。原登记版本保持不变。

### 时序、视野和兼容

```bash
PYTHONPATH=src python3 -B -S scripts/review_carry_macro.py --check
PYTHONPATH=src .venv/bin/python -B -m pytest -q tests/test_carry_pace*.py tests/test_carry_defense*.py tests/test_architecture.py tests/test_docs_links.py
PYTHONPATH=src .venv/bin/python -B learning/tests/browser_check.py
.venv/bin/ruff check --no-cache .
.venv/bin/ruff format --no-cache --check .
PYTHONPATH=src .venv/bin/python -B scripts/check.py --scope all
```

- 原 140 场的六份公开汇总按旧脚本和原登记口径复验。新时间线不用这些汇总拼接个人记录，不依赖受限文件。
- 用支援、离场、战后选路、换区交接、回防和本轮六组完整构造输入分别回归。最早的路线练习缺地图目标字段，不能按空列表处理。离场账本只引用该片段用到的批次，按原筛选规则从完整账本复原后比较。其余片段引用逐笔核回同一账本。后续到位不能把落地后的横移算成回防接近。
- 每组用原始构造事件按接收时点重建正向批次。复核角色、视野与位移，遮掉未来帧和当前秒以后的动作重建暂停视图，按两种时钟各覆盖 900 秒。另查阵营互换、隐身目标、同刻异类、多笔同秒分批、延迟到账、区间中途对账失败、身份更换、死亡、混合命中、回补与复活。以固定种子检查 240 组稀疏和密集随机批次。
- 任务前后分段之和回到原活动表。只有受击的片段不能进主动任务的优先列表。对任务后的同代可见资源逐项替换视野、敌情、控制、建议、位移和身份，不能跨中断多算。更换 11:00 起的出手、后续金币和轨迹不影响该次暂停可见信息。
- [离线浏览器测试](../learning/tests/browser_check.py)含 1440、1024、768、560、390、320 六种宽度，覆盖触屏、键盘、重载、深链接、暂停、逐秒、两种收入和角色缺证。在同一页面额外逐秒遍历。每种宽度核对 2 个合格视角 × 2 个时钟 × 900 秒的 3,600 个显示状态、合计 159 个区间（含首尾）、158 次批次显示和 3,352 次选路说明，含重复显示的同一证据。仅请求本地 HTML。原学习区其余页面也完成浏览器回归。
- 首次组合回归 232 项通过，1 项失败。已把新决策登记到决策索引。补齐索引后同一命令 233 项全部通过。另检查本轮 17 份文档的 113 条相对引用，在手机宽度打开 17 个不同的页面定位。串行全量前后比较提交、树、索引、状态、跟踪文件与未跟踪源码的指纹，具体结果与环境缺项按提交登记在草稿 PR。

### 旧报告对时

本轮在原工作区为六份既有匿名复盘建立只读时间索引，路径为 `reports/pace-20261219/archive-index.md`。它与 `--fixture` 输出分开。只读取各阶段原有 JSON，文件按固定路径逐个核对。未打开录像、凭据、来源登记或逐秒原档，没有下载或调用解析器。索引没有加入公共清单。

- 对照六组完整构造输入时，先从原路线账本恢复独立的收款秒，核金额、状态、接触、已记录命中和每个账期。再与完整时间线逐项比较。旧报告能确认的命中必须也是完整时间线的命中。首次能核到命中的时间可以更晚。替换角色、切断时轴、挪动接战时钟、修改收款等七种不相符的输入均被拒绝。
- 受限索引沿用旧报告原用途。先对齐身份、接战和退出、每次战后选路的安静时钟、换区命中与交接来源。检查原收款标号和跨片段重复引用。生成后从文字反读每个活动段、每个实收秒和五分钟分段，核起止、计时与金币总额。验证原报告链接、文件权限和 Git 排除。具体资料、覆盖与判断只留原工作区。
- 另有纯构造阅读索引 `reports/pace-20261219/practice-index.md`。在 320 和 1440 两种屏宽各打开 402 个不同的跳转位置，核对时间、批次区间、暂停页和身份视角。它只指向公开练习。两份索引仅供本地阅读。公开复原流程可以独立运行。

### 受限原工作区

原录像读取不属于以上任何公开命令。只有取得覆盖本问题的单场许可，才可在原工作区使用 `scripts/review_carry_pace.py --fixture` 对应流程。没有任意路径、写入公开页面、下载回退或二次取样选项。读取前后校验公开清单。一次既有双遍时钟解析须同时复现宏观、身份路线、支援、到场退出、战后选路、换区接线和回防七份先前结果。新复盘沿用相同观察、U8 身份字段和 10:00 至 25:00 前的范围，重新核对回防投影。

匿名输出只留在 `reports/pace-20261219/anonymous/`，包括 `pace.json`、`pace.md` 和 `carry-pace.html`。目录 `0700`，文件 `0600`。同内容重复保存不重写，冲突、链接和过宽权限拒绝。自动测试用独立构造替身。单场的时刻、数量、触发与否、判断和图页不进 Git、PR 或 CI。是否已实测见[本轮记录](decisions/2026-12-19-carry-pace.md)。

## 回防取舍复验

[完整练习](../learning/exercises/carry-defense.html) · [三条路线的比较](carry-defense.md) · [用户要求与许可范围](decisions/2026-12-19-carry-defense.md) · [当前源码清单](acceptance/carry-defense-20261219-002.json) · [草稿 PR](https://github.com/xrfc/dota2-timing/pull/173)

### 从公开副本复原回防练习

用 Python 3.11 以上标准库从仓库根目录运行。[脚本](../scripts/review_carry_defense.py)固定读取两组构造题，没有路径参数。默认输出完整 JSON，其他模式互斥。无需账号、原始录像、已生成的私有报告或网络。

```bash
PYTHONPATH=src python3 -B -S scripts/review_carry_defense.py --check
PYTHONPATH=src python3 -B -S scripts/review_carry_defense.py
PYTHONPATH=src python3 -B -S scripts/review_carry_defense.py --text
PYTHONPATH=src python3 -B -S scripts/review_carry_defense.py --html
```

构造版固定在 `b5d97982`。用 `git archive` 仅导出清单内 123 份源码和资产、离线页、清单本身。Python 3.12、3.13 分别从 125 个文件的副本运行，JSON、文字与 HTML 的 SHA-256 均一致。分别改变副本中的页面、脚本、选择规则源码和清单，四次均拒绝，恢复后通过。不能绕开失配或直接覆盖已登记版本。

首次提交 `144570c4` 的两组远端任务均报回防命令行脚本的 I001。本地已有 Ruff 缓存未发现。用 `.venv/bin/ruff check --no-cache .` 复现，原因是导入排序，已在 `e0feb049` 修正。[初版清单](acceptance/carry-defense-20261219-001.json)保持不变。需要复原初版时，从 `b5d97982` 导出初版登记的文件。新检出使用 [002](acceptance/carry-defense-20261219-002.json)，仅 CLI 和指定清单路径的工作流两份源码指纹变化。新增回归锁定首版清单与两版的输出一致性。规则、构造输入、文字和 HTML 均未变。受限核对用的是初版，修正时没有重读录像。

按 002 从 `e0feb049` 重新导出 125 个文件，在相同的两个 Python 版本上分别复验，输出比对与四类改动检测均通过。完整检查使用新的 Ruff 缓存目录，另用 `.venv/bin/ruff format --no-cache --check .` 复核格式。

### 时序、视野与交互

```bash
PYTHONPATH=src .venv/bin/python -B -m pytest -q tests/test_carry_defense*.py tests/test_carry_relay*.py tests/test_architecture.py tests/test_docs_links.py
PYTHONPATH=src .venv/bin/python -B learning/tests/browser_check.py
PYTHONPATH=src .venv/bin/python -B scripts/check.py --scope all
```

- 首次合并架构专项时，文档的路线 B 模块计数未同步，已按登记表更新并复验。旧阶段的投影、清单和指纹不变。
- 14 道新构造题、187 个暂停。每秒移除未来位置、当秒及后续动作与收款索引，重建原分线、触发条件和全部 48 组试算。核对阵营镜像、敌方不可见位置、同一时刻不同后续、原人恢复、代际更换、塔与进圈时限中断。上轮 14 个换区起点复验，修正已出手队友被误判改道的四段。
- 卷轴数量、栏位、激活与冷却、近期施放、蓝量和已知状态分别缺证。另用 200 组固定随机位置与速度检查落地后路程、直行和绕行。覆盖最近塔危险、后段才遇敌、刚丢视野、塔快撑不住、同段竞争位移、近处多座塔、新任务和第二次断点。对每个付款逐条核本人、接收顺序、同批并列、接触和命中，不能跨落地时刻借旧动作。
- 浏览器回归覆盖 320、390、560、768、1024、1440 六种宽度，核无网、触屏、换段、直达秒、只改一项、重选和清空揭晓。另在 320、1440 宽度用键盘切题，逐一渲染 187 个暂停和揭晓，并对照每种宽度下的 8,976 组试算与 Python 结果。没有网络请求。属于程序验收，未做真人效果评估。
- 串行全量检查前后比对分支、提交、树、索引、状态与跟踪及未跟踪源码指纹。全量结果、环境跳过和 GitHub 两类检查按提交记录在草稿 PR 中。

### 受限回防核查

前序汇总没有保存所有候选落点的逐秒证据。只有再次获得对应单场、范围与用途的明确许可，才可在原工作区用新进程运行 `PYTHONPATH=src .venv/bin/python -B scripts/review_carry_defense.py --fixture`。该分支使用已登记解析器、同一材料、同一身份规则与已有字段。先后复核公开清单，对比宏观、连续路线、支援、到场退出、战后选路及换区接线六份旧投影。没有下载回退。工作区固定输出到 `reports/defense-20261219/anonymous/`，内有 `defense.json`、`defense.md` 和 `carry-defense.html`，目录 `0700`，文件 `0600`。链接、权限和已有文件差异验证使用构造替身，不读取录像。

本轮按许可分步调用同一工作流。原件只作一次既定的双遍时钟解析。先复现六份旧结果，后续只复用内存观察。核对完整入口与旧投影入口的一致性，另检本方视野、时间截断、分线与排除原因、时限、可核的动作和账目。缺证时保留空结果，不能把未触发的分支计作实战验证。已核匿名输出、重复保存、索引及无网页面的读取。进程已关闭，本次许可用完。单场的内容、是否触发、数量、判断和截图均不进入仓库、PR 或 CI。

## 换区接线复验

[何时改道](carry-relay.md) · [授权边界](decisions/2026-12-19-carry-relay.md) · [公开清单](acceptance/carry-relay-20261219-001.json) · [草稿 PR](https://github.com/xrfc/dota2-timing/pull/173)

### 仅用仓库内容恢复练习

在仓库根目录使用 Python 3.11 以上标准库。默认输出完整 JSON。公开入口固定使用[分线构造题](../src/dota_items/workflow/carry_relay_examples.py)与[战后构造题](../src/dota_items/workflow/carry_routes_examples.py)，不需要原始录像、个人配置或历史报告。

```bash
PYTHONPATH=src python3 -B -S scripts/review_carry_relay.py --check
PYTHONPATH=src python3 -B -S scripts/review_carry_relay.py
PYTHONPATH=src python3 -B -S scripts/review_carry_relay.py --text
PYTHONPATH=src python3 -B -S scripts/review_carry_relay.py --html
```

从 `b96a5deb` 以 `git archive` 导出清单的 112 份源码和资产、清单本身与生成的 HTML。Python 3.12 与 3.13 分别核过 JSON、文字和 HTML 摘要。仅改副本脚本一行，校验拒绝，恢复后通过。空副本没有注册材料，受限入口拒绝写出。校验失败应检查版本和资产来源，不能直接覆盖旧指纹。

### 交接与揭晓检查

```bash
PYTHONPATH=src .venv/bin/python -B -m pytest -q tests/test_carry_relay*.py tests/test_carry_routes*.py tests/test_architecture.py tests/test_docs_links.py
PYTHONPATH=src .venv/bin/python -B learning/tests/browser_check.py
PYTHONPATH=src .venv/bin/python -B scripts/check.py --scope all
```

- 对全部 679 个构造暂停限制位置读取上限，拒绝当秒和未来事件，清空收款索引，重建当前条件和 28 种试算。另核同前缀不同结局、视野遮挡、代际替换、己塔变化、无合格一号位和镜像阵营。
- 用距离最近点与二分法独立核 12,000 条构造直行轨迹，覆盖已进圈、侧向掠过、不能及时进圈和移动跳变。对两组练习逐段按原始事件次序核本人 28 笔及 10 笔付款的秒、类别和金额。停留变短不能让原本可行的绕野路线失效。
- 复验交接落空、第二组剩余时间、本人转身与实际站位、队友和本人分别命中、同批收入、重选后首笔及整段小计。截断秒另核。公开题和本地报告的页面范围、输出权限、覆盖拒绝使用构造替身检查。
- 320、390、560、768、1024 和 1440 六种宽度检查离线、触摸、键盘与直达时刻。另在 320 和 1440 宽度逐一打开文档中 22 个直达位置，每种宽度分别渲染 679 个暂停与揭晓，核 19,012 组时间与交接设置的建议、理由、交接落空说明及清空旧结果。
- 串行全量验收比较前后分支、提交、索引、状态、跟踪及未跟踪源码指纹。最终计数和远端结果按提交记入草稿 PR。

### 受限录像分支的恢复条件

本轮在构造对照之外另获同一场原范围重解析许可。上轮匿名结果没有保存足够的逐秒来兵及全部队友位置。不能用汇总计数补造接线轨迹。

只有获得对应单场、目的和范围的单独许可，才可在原工作区新进程使用 `PYTHONPATH=src .venv/bin/python -B scripts/review_carry_relay.py --fixture`。命令没有路径参数或下载回退。先后核本轮与前序清单。沿用原解析流程和身份与时间口径，检查宏观、连续路线、支援、到场退出、战后路线五份旧投影逐字节相同，再生成本地匿名复盘。命令固定输出 `reports/relay-20261219/anonymous/` 内的 `relay.json`、`relay.md`、`carry-relay.html`，目录 `0700`、文件 `0600`。拒绝软链接、硬链接、宽权限文件和已有结果差异。单场内容、统计、结论及截图不进入仓库、PR 或 CI。

本轮在公开实现完成后，按上述许可分步调用同一工作流。对原件只执行一次既定的双遍解析，后续检查只在原工作区复用内存快照。核当前与前序清单、原件与解析器指纹，验证五份旧投影逐字节一致。从完整入口与已核对的战后投影分别重建本轮结果。另检本方视野及未来遮挡、用最近点和二分法复核进圈时限、核队友运动与实际接近、截断和收款顺序。相同输出重复保存不改原文件。匿名页在原工作区离线检查，不留截图。

以上只说明复核程序与记录的一致性。工作区额外阅读索引与个人复盘材料均受同一限制，不在仓库发布。再次重解析需要新的相应许可。

## 战后选路复验

[比较方法](carry-routes.md) · [授权与实现选择](decisions/2026-12-19-carry-routes.md) · [独立构造清单](acceptance/carry-routes-20261219-001.json) · [草稿 PR](https://github.com/xrfc/dota2-timing/pull/173)

### 从仓库恢复三条路线的对照题

仓库根目录使用 Python 3.11 以上标准库。默认输出 JSON。下列命令互相独立，只使用[新构造题](../src/dota_items/workflow/carry_routes_examples.py)和[原退出构造题](../src/dota_items/workflow/carry_exit_examples.py)。校验失败先查源码、清单和页面是否同一版本，不能把新指纹直接填回旧清单。

```bash
PYTHONPATH=src python3 -B -S scripts/review_carry_routes.py --check
PYTHONPATH=src python3 -B -S scripts/review_carry_routes.py
PYTHONPATH=src python3 -B -S scripts/review_carry_routes.py --text
PYTHONPATH=src python3 -B -S scripts/review_carry_routes.py --html
```

核查前约定见 `6fe72c95`，初始对照见 `13ac1954`，塔外等待和分段收款见 `e00c6618`，完整入口、回撤与来兵复查见 `b09691e7`。从该提交仅导出清单列出的 100 份源码与资产、构造 HTML 和清单本身。Python 3.12 与 3.13 在副本分别核过 JSON、文字和 HTML 的字节摘要。只改副本脚本一行，校验拒绝。恢复后通过。缺少前序材料的副本拒绝受限入口，未生成私有目录。

### 原工作区的限定核查

本轮仅获准重解析同一份已登记测试录像，核对原 10:00 至 25:00 前的兵线推进、接应与换区路径。角色沿用前序依据。下述命令记录恢复方式，不延长本轮许可。单场内容、结论、统计、文件和截图均不得进入公开仓库、PR 或 CI。

1. 另有覆盖相同材料、重解析和问题的有效授权时，才可在原工作区新进程运行 `PYTHONPATH=src .venv/bin/python -B scripts/review_carry_routes.py --fixture`。核当前和前序公开产物、解析器、依赖、资源与原件。使用原双遍时钟，不接受任意路径，无网络回退。
2. 以同一次读取的内存材料重算[宏观记录](carry-macro.md)、[连续发育](carry-journey.md)、[支援时机](carry-response.md)和[到场退出](carry-exit.md)四份投影，逐字节对照旧报告。只剩匿名退出投影时，`data.carry_routes.from_exit` 只能作有限核查，缺少连续位置就不估来兵或还原路线。
3. 本轮实际分步调用同一工作流。读取时核前序清单和当时登记的计算代码，封存输出前后再核最终清单与前序清单。用同一次解析的内存结果独立重算，核匿名 JSON、文字和页面一致。另遮掉各秒之后的位置、当秒及之后的动作和收入，扰动不可见单位。按原接收顺序核付款、交手、跳变和去重，另用直线最近点和二分法复核来兵进圈估时。该过程只验证记录与程序的一致性。
4. 输出限 `reports/routes-20261219/anonymous/` 下的 `routes.json`、`routes.md` 和 `carry-routes.html`。目录权限 `0700`、文件 `0600`，拒绝软链接、硬链接、权限过宽和已有内容冲突。相同内容重验不覆盖。

### 战后选路回归

构造题含 10 个新起点和 6 个接续起点。除下列固定回归外，交付时还在 320 和 1440 宽度打开文档中 13 个不同的直达位置，逐一渲染公开题的 743 次暂停与揭晓。每个宽度核 8916 组任务与等待设置的建议及理由，确认允许集合、显示时刻和重选清空。以上是同批练习的界面检查次数。

```bash
PYTHONPATH=src .venv/bin/python -B -m pytest -q tests/test_carry_routes*.py tests/test_carry_exit*.py tests/test_architecture.py tests/test_docs_links.py
PYTHONPATH=src .venv/bin/python -B learning/tests/browser_check.py
PYTHONPATH=src .venv/bin/python -B scripts/check.py --scope all
```

覆盖三路都可选与先脱险、同代进圈与替换、先于兵进入塔区、同目标绕行、己塔压力、接应方向、直退风险、同秒与延迟付款、截断、揭晓与重新暂停。以 320、390、560、768、1024、1440 六种宽度检查离线交互、键盘、触摸、直达时刻和无外部请求。串行全库验收比较前后分支、提交、索引、状态、跟踪和未跟踪源码指纹。最终计数及远端检查按提交记入草稿 PR，玩家使用验证另列。

## 到场和退出交战复验

[方法与练习导航](carry-exit.md) · [边界](decisions/2026-12-18-carry-exit.md) · [公开清单](acceptance/carry-exit-20261218-001.json) · [草稿 PR](https://github.com/xrfc/dota2-timing/pull/173)

### 独立复算到场练习

在仓库根目录使用 Python 3.11 以上标准库。默认 JSON 和 HTML 只来自[独立构造输入](../src/dota_items/workflow/carry_exit_examples.py)。校验失败时先检查公开页、源码和清单的版本，不能直接把当前值写回清单。

```bash
PYTHONPATH=src python3 -B -S scripts/review_carry_exit.py --check
PYTHONPATH=src python3 -B -S scripts/review_carry_exit.py
PYTHONPATH=src python3 -B -S scripts/review_carry_exit.py --html
```

核查约定见 `0c191d07`，到场、交手和收款逻辑见 `b73cd2e9`，门槛对照见 `d8d7bdbd`，公开交付见 `f2632530`。从 Git 仅导出清单中 92 个源码和资产文件、离线页及清单本身。Python 3.12 与 3.13 在独立目录重算练习、文字和 HTML。改变副本脚本内容会拒绝校验，恢复后通过。没有原工作区的私有输入时，受限入口拒绝生成报告。

### 限原工作区的证据复核

仅在[授权](decisions/2026-12-18-carry-exit.md)仍覆盖同一份材料与问题时，原工作区可运行 `PYTHONPATH=src .venv/bin/python -B scripts/review_carry_exit.py --fixture`。没有自选输入、自动下载或外部输出路径。以下为恢复说明，不自动延长读取许可。

1. 新进程先核本阶段和[上轮](#支援时机复验)以前的公开清单。核原件、兼容解析器、资源、依赖和双遍时钟，逐字节对照原宏观记录、角色和路线、支援与收款投影。缺少登记文件或任一前序输出不符就停止，不另寻样本。
2. 另用受限审计去掉每次暂停当秒及以后事件、未来位置和收入索引，扰动隐藏的对手、目标与单位，核对暂停结果。按原接收顺序独立复核局部交手的边界、首笔并列、后续路线秒数和账目。复用同一材料与解析器，不作外部评估。
3. 输出仅在 `reports/exit-20261218/anonymous/`，含 `exit.json`、`exit.md`、`carry-exit.html`。目录权限 `0700`、文件 `0600`。拒绝软链接、硬链接、权限过宽或内容不同的旧文件。新进程独立重算与字节对照，不覆盖旧报告。不要把原件、统计、时间、逐例结论或截图发到 Git、CI 或公开作业。

### 到场和收款回归

```bash
PYTHONPATH=src .venv/bin/python -B -m pytest -q tests/test_carry_exit*.py tests/test_architecture.py tests/test_docs_links.py
PYTHONPATH=src .venv/bin/python -B learning/tests/browser_check.py
PYTHONPATH=src .venv/bin/python -B scripts/check.py --scope all
```

专项覆盖未到场、原已在场、只到原点、同目标动作、隐藏与未来证据、危险持续、同秒收款、窗口截断、跳变、死亡、对账与只读交付。浏览器以 320、390、560、768、1024、1440 六种宽度离线回归，另核键盘、触摸、切换信号清空结果与三种安静时长。全量验收前后串行比较 Git 与未跟踪源码指纹，最终报告随草稿 PR 的对应提交登记。工程验证不能替代实际玩家的使用反馈。

## 支援时机复验

[复盘方法](carry-response.md) · [许可边界](decisions/2026-12-18-carry-response.md) · [公开清单](acceptance/carry-response-20261218-001.json) · [草稿 PR](https://github.com/xrfc/dota2-timing/pull/173)

### 复现五个构造情景

在仓库根目录运行。默认 JSON 和 HTML 都只从[独立练习](../src/dota_items/workflow/carry_response_examples.py)产生。只需 Python 3.11 以上的标准库。检查不通过时，先核对当前代码、清单和离线页是否来自同一版本，不能直接刷新指纹盖过差异。

```bash
PYTHONPATH=src python3 -B -S scripts/review_carry_response.py --check
PYTHONPATH=src python3 -B -S scripts/review_carry_response.py
PYTHONPATH=src python3 -B -S scripts/review_carry_response.py --html
```

核查约定见 `8bb9e450`，补读与双暂停比较见 `8017acef`，逐秒跟随、离线页和验收清单见 `9f0a5753c6db9502edf6b8f512ca97f7a805ccfb`。从该交付提交用 `git archive` 导出 [清单](acceptance/carry-response-20261218-001.json) 本身、`source_sha256` 的 81 个文件和 `outputs` 中的网页，到一个新空目录，合计 83 个文件。原工作区无须切换提交。在导出目录重复以上命令，检查构造 JSON、文字说明和 HTML 指纹。Python 3.12 与 3.13 在无第三方包和无本地资料时均可复现。改动脚本会拒绝通过，缺少本地登记的受限模式停止且不写报告。清单只检查一致性，不能认证被整体替换的文件。

### 原工作区的受限复核

只适用于[本轮许可](decisions/2026-12-18-carry-response.md)覆盖的同一份原件与时段。本文记录方法，不延长或扩大许可。只有在许可仍有效且先前核验文件完整的工作区，才可用 `PYTHONPATH=src .venv/bin/python -B scripts/review_carry_response.py --fixture`。没有独立输入路径、自动下载或任意输出选项。

1. 新进程先查本轮和前两轮公开清单，再核原件、元数据、解析器、资源、依赖与双遍游戏时钟。只在原有时段补读。逐字节比对上轮[宏观复盘](#单场核验和恢复)及[连续路线](#受限核查与恢复)，含角色和账目。缺少登记、旧输出或环境不一致时停止，不能自动另找材料。
2. 独立删除暂停后的投影、当秒开始以后的事件和收款索引，再扰动本方不可见的英雄、单位和目标，重算受击与首次碰兵条件，查信号序列、首次进圈和改判时刻。对照仍共用原解码器、角色规则与观察窗口，不能当作外部盲评。
3. 生成受限目录下的 `response.json`、`response.md` 和 `carry-response.html`。目录 `0700`、文件 `0600`。只接受相同内容的安全旧文件，不替换不同内容、硬链接或软链接。用独立进程重读后核验字节。禁止将原件、单场摘要、逐次判断和截图带入 Git、CI 或公开交付。

### 支援时机回归

```bash
PYTHONPATH=src .venv/bin/python -B -m pytest -q tests/test_carry_response*.py
PYTHONPATH=src .venv/bin/python -B learning/tests/browser_check.py
PYTHONPATH=src .venv/bin/python -B scripts/check.py --scope all
```

专项测试检查等时等额的相反选择、位移与控制、可见性、时间截断、迟到的付款、改判与转向、原目标丢失、发布隔离和输出权限。浏览器回归需要已装好的 Playwright 与 Chromium，按 320、390、560、768、1024、1440 像素覆盖触控、键盘、选项对比、筛选、暂不判断、揭晓前不展示后果和离线请求。使用仓库配置的浏览器路径。最终全量验收串行执行，前后核对包括未跟踪源码的指纹。全量状态和未执行项在草稿 PR 中列明，专项数字不另加到全量。

## 连续路线复验

[从对线末期跟到中期](carry-journey.md) · [范围与许可](decisions/2026-12-18-carry-journey.md) · [源码与产物指纹](acceptance/carry-journey-20261218-001.json) · [草稿 PR](https://github.com/xrfc/dota2-timing/pull/173)

### 只用公开文件

在仓库根目录执行。前两条只需要 Python 3.11 或更高版本的标准库。第三条输出可直接本地打开的独立网页。所有命令只运行[构造练习](../learning/exercises/carry-journey.html)，不会搜索录像。

```bash
PYTHONPATH=src python3 -B -S scripts/review_carry_journey.py --check
PYTHONPATH=src python3 -B -S scripts/review_carry_journey.py
PYTHONPATH=src python3 -B -S scripts/review_carry_journey.py --html
```

- [实现前约定](decisions/2026-12-18-carry-journey.md)在 `dd6a631e`，角色与读数在 `4798b5b4`，接触、付款和路线在 `0387e7c3`，离线复盘与清单在 `db3dae3013802ec0949ec5fb1621c8f88faf983a`。需要还原时，把该提交用 `git archive` 解到新空目录，从那里运行第一条命令。不要混用不同版本的页面和指纹。
- 复验独立生成两次构造输入，重算结构化结果、文字说明和 HTML，同时检查 69 个源码与资源文件。页面用哈希限定页内脚本和样式，按原字节比较。清单只接受构造结果。它能检查漂移，无法认证整套被替换的仓库。
- 从该提交只导出登记的 69 个文件、清单和 HTML，在没有 `data/` 或 `reports/` 的目录分别以 Python 3.12、3.13 关闭第三方包复验，构造输出一致。改动页内脚本来源后检查拒绝通过。缺少登记文件时受限入口停止，无结果和异常堆栈输出。原有六份汇总另走[真实发育复盘验收](#真实发育复盘验收)。

### 受限核查与恢复

本轮许可只适用于原工作区的同一份材料和约定时段。公开文件不含任何真实单场轨迹、摘要或结论。恢复公开练习不需要、也不能用它恢复本地记录。许可或文件不可用时到此为止，不另取录像。

1. 获准时仅在原工作区的新进程运行 `PYTHONPATH=src .venv/bin/python -B scripts/review_carry_journey.py --fixture`。此选项不能和其他输出模式合用。先验新旧公开交付，再核对[原始登记与兼容环境](#单场核验和恢复)、上轮私有清单对同一原件及元数据的指纹。按原生时钟两遍读取，重叠时段需重现上轮匿名结果。
2. 早段 60–600 秒只用于角色分路，正补字段只读 900 秒。600–1499 秒逐秒跟踪同一人。按队独立重算分路与正补差，核对身份、接触、每笔收入、断档、泉水停留和到场前后的顺序。另用截断到暂停点的过去重算可见条件，再单独改变本方不可见的坐标，检查暂停依据和路线是否漂移。这些交叉检查共用同一解码器。
3. 命令仅在工作区被忽略的受限目录生成 `carry-journey.html`、`journey.md`、`journey.json`，终端只给出状态。目录权限为 `0700`，文件为 `0600`。既有文件内容不一致、目录过宽或路径含软链接时拒绝写入。程序不下载、上传或修改原件。不要把文件或单场结论放进 Git、CI、公开练习或 PR。

### 路线回归

```bash
PYTHONPATH=src .venv/bin/python -B -m pytest -q tests/test_carry_journey*.py tests/test_carry_macro*.py tests/test_architecture*.py tests/test_docs_links.py
.venv/bin/python -B learning/tests/browser_check.py
```

自动检查覆盖分路缺失、平票和正补边界，支付与观察时刻先后、同秒多事件、断档、死亡、可见性与金额冲突。离线浏览器回归需 Playwright 和 Chromium，覆盖 320、390、760、768、1280、1440 像素宽。核对触控、键盘、先隐藏后果、前后跳转、活动筛选、身份未定和离线请求。专项测试包含旧回归，不与全量套件重复相加。全量检查及交付状态见[草稿 PR](https://github.com/xrfc/dota2-timing/pull/173)。真实使用体验和教学效果未做用户验收。

## 真实发育复盘验收

[能力和口径](carry-macro.md) · [决定和许可](decisions/2026-12-18-carry-macro.md) · [本轮交付](https://github.com/xrfc/dota2-timing/pull/173)。原开发组和本地单场走两个入口。默认命令只需 Python 3.11 或以上的标准库。从根目录运行。

```bash
PYTHONPATH=src python3 -B -S scripts/review_carry_macro.py --check
PYTHONPATH=src python3 -B -S scripts/review_carry_macro.py
```

- 第一条按[已登记方案](acceptance/carry-macro-plan-001.json)复算六份公开汇总，检查[依赖和产物指纹](acceptance/carry-macro-20261218-001/manifest-002.json)，逐字节比较[结果](acceptance/carry-macro-20261218-001/coverage.json)与[离线页](../learning/exercises/carry-macro.html)。第二条打印汇总，另加 `--html` 则打印同一页面。可直接打开仓库内的 HTML，样式在页内，切换时长、组别和备选行动不用脚本。
- [方案](acceptance/carry-macro-plan-001.json)始于 `dc7aa777`。首版实现和[首版清单](acceptance/carry-macro-20261218-001/manifest.json)在 `bdfd92ca`。`d58aae27` 增记[顺序检查](carry-macro.md#怎样判断收款和到场的先后)。`1835214f` 实现新版，沿用相同的公开计数，更新页面和清单。要还原任一版，在仓库里用 `git archive 1835214f` 或 `git archive bdfd92ca` 解包至**新的空目录**，再从该目录运行第一条命令。没有该对象时用完整提交取回相应目录，不能混用两版清单。清单核查读到的文件是否与登记版一致，不认证一套被整体替换的仓库。
- 两版各用只含 67 个文件的副本复验。包括 56 份 Python 源文件、样式、方案、六份输入、两个输出和清单。没有 `data/` 和 `reports/`，Python 3.12 与 3.13 关闭第三方包后结果一致。改变样式再验，被拒绝。缺少本地文件时单场命令退出，无结果或异常堆栈泄出。

### 单场核验和恢复

本次取样许可已用。只允许在原授权工作区对原件作本轮工程核验。默认入口和 CI 不读取原件。打开本机 `reports/macro-20261218/carry-macro-local.html` 可同时查看匿名单场和原开发组，两组各算各的分母。只有需要核对同一份文件的解析过程时才用下列入口。第一条输出匿名 JSON，第二条输出含两个来源的 HTML。不会下载、搜索或更换录像。

```bash
PYTHONPATH=src .venv/bin/python -B scripts/review_carry_macro.py --fixture
PYTHONPATH=src .venv/bin/python -B scripts/review_carry_macro.py --fixture --html
```

1. 获取时按发行方的文件记录核对解压后的字节数和 SHA-256。新版先检查公开源码和产物，再固定读 `reports/macro-20261218/private/` 中的 `fixture.json` 和 `fixture.dem`。本机记录可以发现漂移，无法认证被一起替换的文件对。原件、来源清单或许可不可用时，仍能查公开汇总，不能自动下载替代材料。
2. Gem 0.10.0 若出现 `BufferReadError` 或提前结束，不得视作完整解码。按[登记环境](review-study-recovery.md#ad5-固定解析环境的重建与预检)的 `scripts/build_replay_compat.py --output` 方式在新目录构建独立的 `compat-v1`，含 fixed8 和 64 位标识修复，固定清单、190 个 Python 源文件和 102 份包资源。不改 site-packages。新进程使用这份已验证的本地副本，先读服务器构建号再选实体解码方案。
3. 两遍核对原生时钟、暂停、回调和终局，只在 `[600, 1500)` 秒取复盘所需的观察。另用相同采样和接收包独立复算接线、走向、对账、生命、到场与收款次序，改变各方不可见单位的坐标后逐项比较各玩家的可见观察。这是对同一解码结果的交叉检查，没有第二个独立解析器参与。
4. 以 `50fff00c` 的[单场核对口径](carry-macro.md#单场核对口径)为起点，补充检查分开记。工程入口的版本限制不能认证原研究的 build 6999，不能给任何槽位补一号位标签。新版匿名输出 `carry-macro-replay/2`、独立核对、相关判断和本地清单均留在工作区。旧版没有先后次序，读取时不能把缺项当作零。原始文件和可回查的信息不进入仓库或发布包。

### 工程回归

```bash
PYTHONPATH=src .venv/bin/python -B -m pytest -q tests/test_carry_macro*.py tests/test_architecture.py
.venv/bin/python -B learning/tests/browser_check.py
```

首版专项含架构检查共 72 项通过。新版加测先后、同秒、边界、缺口及旧公开口径。上述首条命令另加 `tests/test_docs_links.py tests/test_carry_public_metrics.py tests/test_verify_carry_public.py tests/test_transition_resources_public.py`，共 216 项通过。学习区浏览器检查覆盖原 96 个兵线窗口和新页。两种页面另在离线浏览器中从 320 到 1440 像素各查六种宽度，核对切换、展开、锚点、溢出和网络请求。工程测试用构造输入。全仓串行验收和远端检查按[草稿 PR](https://github.com/xrfc/dota2-timing/pull/173)的提交核对。

## 出刀复盘验收

先读[010 使用说明](acceptance/decision-progression-20261218-010/START.txt)和[四十三点生命的例子](carry-integration.md#从-43-点生命到-38-金)。[核对约定](acceptance/decision-attack-plan-001.json)固定在 `6c333d43`。代码与副本取自 `33ace6ef`，[清单](acceptance/decision-progression-20261218-010/manifest.json)和校验器为 `989167ab`。限公开合成练习。原题的 12 张回执与另编副本的攻击各自核算。

### 导出和恢复出刀练习

当前从仓库根用 `--recorded` 重建 010。它从本机登记提交检查 201 份源码及相关文件、13 份输入和 11 份固定输出，复算 22 条命令并核对四个本机入口。需要对应 Git 对象。全部通过后导出新文件，不覆盖同名包。要回到旧版，请按下节的[009 恢复命令](#导出和恢复整波练习)另行导出。

**本轮复验。** 省略 `--recorded` 是原版按当前目录逐字节检查的入口。登记发育复盘模块后，当前 `architecture.py` 与 010 不同，严格校验会拒绝该副本。用以下命令已重建原 232 个文件并核对整包摘要，和下表一致。旧清单和校验器均未修改。

```bash
.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 010 --recorded --bundle dota-review-public-010.zip
```

先与下表核对 ZIP 的 SHA-256。解压后在含 `START.txt` 的目录运行。第一条只需 Python 3.11 或更新版本的标准库，可核验三份报告、根目录副本、清单、命令和入口。后两条仅用于开发验收，分别需要 pytest 和 Node.js 22 或更新版本、再加 Playwright 及相应的 Chromium。浏览器必须使用独立的临时配置。普通测试在没有专用端口时会明确跳过 8 项，第三条会启动专用浏览器并补跑这 8 项。

```bash
python3 -B -S scripts/verify_decision_delivery.py --release 010 --unpacked
PYTHONPATH=src python3 -B -m pytest -q -rs tests
PYTHONPATH=src python3 -B tests/decision_cdp.py --launch
```

在源码或解压目录中单独核对。以下以 Bash 为例。首条是分组汇总，第二条给出每只兵的引用记录和不同截止时刻的结果，第三条输出单文件离线页。Windows 可以按使用说明设置 `PYTHONPATH`，用 `py -3` 代替 `python3`，直接打开包中含答案的报告。

```bash
PYTHONPATH=src python3 -B -S scripts/review_casebook.py attack-audit
PYTHONPATH=src python3 -B -S scripts/review_casebook.py attack-audit --details
PYTHONPATH=src python3 -B -S scripts/review_casebook.py attack-audit --html > review-010-attacks.html
```

| 文件 | SHA-256 |
|---|---|
| 010 清单 | `104b6e90eaf3af6ef03a7e8e5ed66db9918d9d65d55c1a9bd3b6c892f99cfae0` |
| [汇总](acceptance/decision-attack-001.json) | `fac41c0b783d90ae5d7f2c2d0865a389ca7d25febd5bb81da8962bca5f74d16b` |
| `attack-audit --details` | `5596d4d23399f8ed44fc92074ba4d5dade788f4fa7d894af5aca1d3fc74eb3d4` |
| `ATTACKS.html` | `0f2809ed539758936b39347da65f4ce334e0794eab995562df7d7fd1edffc3c7` |
| `WAVES.html`、`REPORT.html` | 与 [009 的两份报告](#导出和恢复整波练习)逐字节相同 |
| `dota-review-public-010.zip`，232 个文件，8,019,355 字节 | `56b2df4658509f7c50262326e744af8d298cc846e030a870e951446eab752ac1` |

### 从记录复算付款与出刀

在源码或解压目录中设置 `PYTHONPATH=src`。以下代码只取各自窗口的最后一步，分别打印起点偏移秒数、原题回执笔数和金额、另编副本的目标数、能连回本人攻击的目标数和其中能追到整波的目标数。

```python
from dota_items.workflow.decision_attack_audit import attack_audit, verify_report

report = attack_audit(details=True)
verify_report(report)
for i in (0, 1):
    receipts = [r for c in report["originals"] for r in c["starts"][i]["receipts"]]
    frames = [c["starts"][i]["frames"][-1] for c in report["examples"]]
    targets = [t for f in frames for t in f["targets"]]
    paid = [t for t in targets if t["payment"]["status"] == "yes"]
    whole = [t for t in paid if t["whole"]["status"] == "yes"]
    assert all(r["attack"] is None and r["crossing"] == "matched" for r in receipts)
    print(i, len(receipts), sum(r["amount"] for r in receipts), len(targets), len(paid), len(whole))

steps = sum(v["end"] + 1 for c in report["examples"] for v in c["starts"])
assert steps == 7587
```

结果是 `0 12 456 46 15 10` 和 `1 12 456 46 16 11`。相邻起点复用同一背景，不相加。原题里缺具体攻击依据，不能把副本的 15 个目标挪到原题。另见[重复付款示例](carry-integration.md#同一时刻有两只兵死亡)。

### 010 的复核范围

- [逐发检查](../tests/test_decision_match_attack.py)核对同刻争夺、断帧、代次、位置、缺少直接引用、死亡和到账先后。[报告与入口检查](../tests/test_decision_match_attack_report.py)让浏览器脚本逆序接收记录，按每个截止重算，再剔除未来记录重算。共 7,587 个截止，结果与 Python 一致。[本机公开交付检查](../tests/test_decision_public_delivery.py)逐个核对原题的 136 个起点。未揭晓、换题、错页签、错版本或超出当前选择均不得取得其他题的补充记录。
- Linux 上以 Python 3.12 从目录导出、3.13 从登记提交恢复，两份 ZIP 逐字节一致。解压后用两版 Python 各核对全部命令和入口。另在含中文和空格的路径下禁止套接字和子进程，复算新三条命令与另外两份报告，文件前后摘要相同。另从成品 HTML 读取事件，以 SQLite 独立核对 733 组当时可见记录对应的 7,587 个截止，逐目标付款和前段归属一致。009 从登记版本恢复后与原包相同。
- 独立包普通测试 730 项通过，8 项专用浏览器测试由 HeadlessChrome 160.0.8195.19 单独运行，全部通过。核对三条练习路径和三份离线报告，宽度 320、390、768、1280、1440。包含触控、键盘、相邻起点、异常响应与重试。解压测试记录位于本机忽略目录 `reports/attack-public-20261218/` 的 `unpacked-*.log`、`cdp-unpacked/` 和 `independent.log`。全仓和远端验收随[草稿 #173](https://github.com/xrfc/dota2-timing/pull/173)记录。
- 未做原生 Windows、实体手机、真人教学或真实录像验收。没有解封 60 场、重新拟合、改动原题评分或部署。

## 整波复盘验收

[009 使用说明](acceptance/decision-progression-20261217-009/START.txt)和[核对方法](carry-integration.md#从拉野到收款)适用于两个题库。输入只含合成设定。[事后核对约定](acceptance/decision-wave-plan-001.json)固定在 `d3256177`。以 `c4de95ac` 的源码和改题为准，[清单](acceptance/decision-progression-20261217-009/manifest.json)和校验器为 `8048ac81`。这版不重新给预判或选例计分。

### 导出和恢复整波练习

以下是历史版的恢复方式。需本机已有登记的 Git 对象。第一行按登记内容生成 009 原包，不覆盖同名文件。第二行只核对，第三行重建 008。查看摘要时对照下表。

```bash
.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 009 --recorded --bundle dota-review-public-009.zip
.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 009 --recorded
.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 008 --recorded --bundle dota-review-public-008.zip
```

解压后在含 `START.txt` 的目录运行。第一条用 Python 3.11 或更新版本的标准库，逐文件检查两份含答案的报告、根目录副本、登记内容和全部命令。第二条另需 pytest 和 Node，第三条再需 Playwright 和 Chromium，使用临时浏览器配置。这些附加工具只用于开发验收。

```bash
python3 -B -S scripts/verify_decision_delivery.py --release 009 --unpacked
PYTHONPATH=src python3 -B -m pytest -q -rs tests
PYTHONPATH=src python3 -B tests/decision_cdp.py --launch
```

在源码或解压目录中单独复算整波。从上到下分别得到首秒与相邻秒的分组统计、逐事件和逐窗口记录、可独立打开的 HTML。最后一行以 Bash 为例，Windows 建议直接用包内已核验的报告。

```bash
PYTHONPATH=src python3 -B -S scripts/review_casebook.py wave-audit
PYTHONPATH=src python3 -B -S scripts/review_casebook.py wave-audit --details
PYTHONPATH=src python3 -B -S scripts/review_casebook.py wave-audit --html > review-009-waves.html
```

| 文件 | SHA-256 |
|---|---|
| 009 清单 | `ea36dccf6f3283b50118d03d2dda6aa107c72c1d24f2f08391578072ecda3116` |
| [汇总](acceptance/decision-wave-001.json) | `a26bf857ed0f9956eb55a2e7783c33f371fcdc7e478b54470df6beb25c78c4e6` |
| `wave-audit --details` | `f9b3a1d2a3987479980d28c97f639c0a609029dcc89a3967306d955ef191cf92` |
| `WAVES.html` | `22c94aae22c440cd415b82a6be61e3e81ce2288fd129f812a12ad87d4923eb14` |
| `REPORT.html`，保留 008 原文件 | `98fb8758adf4d0949e4f4bd92b7bc10dd5a2209b0a532e86f3cb8a133e827888` |
| `dota-review-public-009.zip`，213 个文件，5,817,786 字节 | `456e680ce35bf6aaec7d1322b80abaee84281d8a62b5b1ea7f3d2dddfbe32808` |

### 怎样重算逐步保留的题数

要复算[逐项保留表](carry-integration.md#有交汇有收款还差哪一步)，在源码或解压后的根目录设置 `PYTHONPATH=src`，用 Python 3.11 或更新版本执行下段。只取原题、首秒、30 秒窗。这些原题中，确认交汇的样本若也有进营交战，顺序都能核对。改题中另有反例。最后一项直接取整段证据，不能用“本人到位”和“有付款”的交集替代同目标核对。

```python
from dota_items.workflow.decision_wave_audit import wave_audit

cards = wave_audit(details=True)["cards"]
records = [(c["key"], c["starts"][0]) for c in cards]
paid, reached, crossed, pulled, linked = set(), set(), set(), set(), set()
for key, view in records:
    w = view["windows"][-1]
    assert w["step"] == 900
    if w["credit"]["status"] == "yes":
        paid.add(key)
    if w["chain"]["status"] == "yes":
        linked.add(key)
    if w["pull"]["status"] != "yes" or w["fight"]["status"] != "yes":
        continue
    pulled.add(key)
    if w["crossing"]["status"] != "yes":
        continue
    t = {e["id"]: e["occurred"] for e in view["events"]}
    at = t[w["crossing"]["pairs"][0][0]]
    assert max(t[z] for _, z in w["pull"]["routes"]) < at
    assert min(t[z] for _, z in w["fight"]["pairs"]) < at
    crossed.add(key)
    if w["position"]["status"] == "yes":
        reached.add(key)

assert linked <= reached & paid
print(len(records), len(pulled), len(crossed), len(reached), len(linked))
print(len(paid), sorted(paid - linked))
```

首行依次为 68、35、30、19、9。第二行列出 12 题有对应回执，以及其中缺整段证据的三个题号 `408-2140`、`408-46`、`410-2140`。连字符后为首秒起点，单位为秒。

### 整波复盘的反例和环境

- [事件测试](../tests/test_decision_match_wave_chain.py)逐题核对收齐记录、实体代次、换命、错地点和批次、缺帧、最早交汇的全部配对、同一步付款、重复付款及延迟确认。两只敌兵即使组成四组配对也只收两笔。练习能看到的位置按二维坐标比较，500 恰好在内，超过即排除。
- 开发时发现两个实现都可能把进营后已换代的编号继续当成原兵。加入独立反例，检查进营到交战、交汇到付款之间和两端的编号变化、同一步异地以及单位类别矛盾。正常换代仍能通过。修正后原题、改题、汇总和逐条明细不变。
- [独立实现对照](../tests/test_decision_match_wave_report.py)在 136 个原题起点与 50 个改题起点，逐个核对 744 个标准窗口，另在包含这些窗口的 6,157 个起点与截止步组合比较 Python 与 Node。打乱原始记录顺序和只提供已确认部分，结果都一致。报告检查还覆盖缺题、篡改、额外字段、内容摘要以及盲看服务器的文件范围。
- 本次另对每个起点从 0 到 900 步逐步比对两个实现，167,586 次结果一致。用临时 SQLite 查询从独立页的事件表重新关联每一段，744 个标准窗口的局部付款与整段付款逐笔相符。这是程序复核，同一题的多个时限不能当作多份样本。
- [浏览器操作](../tests/decision_wave_browser.cjs)在 1440、1280、768、390、320 五档宽度，核对离线无请求、试题切换、截止前后一步、原题对照、重复回执、两只敌兵以及两个练习入口的揭晓和重开。在 1440 和 320 两档还逐个展开 186 个起点的六个步骤，核验全部 744 个标准窗口的原始合计、交汇归属和整段收款。交汇身份冲突和重复付款分别核对。
- 本次另在仓库版和解压版各走完 136 个原题起点。揭晓前没有发起结果请求。两项练习合计 544 个窗口，逐一对照独立页的阶段判断、三行金额、可见记录和整段引用。离线页在 320 和 1280 两档分别核对 25 道改题、两个起点和四个时限，共 200 次从改题切回原题再返回，起点和时限均保持。
- 导出自 Linux Python 3.12.14 的工作区和 3.13.5 的登记提交。186 份源码、测试与配套文件，11 份输入、10 份固定输出。两份 ZIP 逐字节相同。分别解压后通过 19 条命令和四条回环路径，3.13.5 外层另设 C 区域且关闭 UTF-8 模式。用登记提交恢复 007 和 008，均与原包逐字节相同。未改旧清单。
- 解压目录普通检查 657 项通过。7 项专用浏览器测试单独在 HeadlessChrome 160.0.8195.19 运行，全部通过。在含中文和空格的目录解压，禁用套接字与子进程，复算整波简表、明细及两份离线页，摘要全部相符，213 个文件前后未变。临时日志和截图在忽略目录 `reports/wave-public-20261217/delivery/` 下，含 `unpacked-verify.log`、`unpacked-verify313.log`、`unpacked-pytest.log`、`unpacked-browser.log` 和 `cdp-extracted/`。仓库全量和远端检查随[草稿 PR #173](https://github.com/xrfc/dota2-timing/pull/173)记录。未在原生 Windows、实体手机或真人教学中验收，未核对真实录像。

## 跨场练习验收

12 月 17 日按[本轮要求](decisions/2026-12-17-carry-transfer.md)，从 `6983be6d` 继续同一主题。仅用另外 24 场合成题。先提交[比较方案](acceptance/decision-transfer-plan-001.json) `90de053c`，再提交观察、指令、结果、手列参照和展开代码 `b5fbef69`。实现 `6df9e8b2` 与报告 `aac8b1ea` 均在计分之后。[008 清单](acceptance/decision-progression-20261217-008/manifest.json)及校验器在 `65f9a2d4`。时间估计与分题复习均未通过预设的跨场条件。[主题总结](carry-integration.md#跨场练习与赛后查证)列出可复核的反例、分母、决定和后续。工程验收与跨场结果分开。

### 生成与核验独立练习包

以下为 008 当时的命令。第一行仅适用于该版目录。当前仓库请对第一行也追加 `--recorded`，从登记提交重建 008，或按第二行只核对。导出命令只写新文件。第三行须有旧版的本机 Git 对象。无需重置工作区或读取本机档案。

```bash
.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 008 --bundle dota-review-public-008.zip
.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 008 --recorded
.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 007 --recorded --bundle dota-review-public-007.zip
```

核对 ZIP 的 SHA-256，解压后在包含 [START.txt](acceptance/decision-progression-20261217-008/START.txt) 的目录运行以下命令。第一行只需 Python 3.11 或更新版本的标准库。Windows 可用 `py -3` 替换 `python3`。第二行需要 pytest 和 Node.js 22 或更新版本，第三行另需 Playwright 与对应 Chromium，使用独立的临时浏览器。做题时不要先打开含答案的 `REPORT.html`。

```bash
python3 -B -S scripts/verify_decision_delivery.py --release 008 --unpacked
PYTHONPATH=src python3 -B -m pytest -q -rs tests
PYTHONPATH=src python3 -B tests/decision_cdp.py --launch
```

| 核对层 | 实际记录 |
|---|---|
| 登记范围 | 171 份源码、测试和配套文件，9 份输入、9 份固定输出。007 的 4 份输入、8 份输出和 13 条命令摘要全部沿用。8 份依赖完整仓库夹具的测试仍在仓库执行，不再随独立包携带。清单 SHA-256 为 `2adf6eb72823d0de1327e4c4fc55025a15884d1376b35b54ed2a50ea3949035c` |
| [跨场命令](carry-integration.md#在本机复算跨场结果) | [简表](acceptance/decision-transfer-001.json)为 `9aea55081cd059e5a744aa6b3191218e1b0d63d8bdc95acabcc573d33470d270`。明细 5,337,373 字节，含 2,954 条去重记录的 7,047 次投影及 2 次超窗确认。报告 1,822,654 字节，SHA-256 为 `98fb8758adf4d0949e4f4bd92b7bc10dd5a2209b0a532e86f3cb8a133e827888` |
| 四个回环入口 | 标准库逐题核对观察、作答后揭晓、选例和总结。单点 13 个起点、7 个展示位置。连续 900、10。原六段 160、43。跨场 384、112。旧题与新题分别检查入口、场号、票据和阵营 |
| 独立交付 | Linux Python 3.12.14 工作区和 3.13.5 登记提交各导出一次，194 个文件的整包逐字节相同。共 4,194,305 字节，SHA-256 为 `18ef00301499378fd81871e7db71b946170e1e64e379da41b5940073b93f3ad3`。解压后用两个解释器分别复算 16 条命令和全部入口，3.13.5 外层另设 C 区域、关闭 UTF-8 模式。根目录报告与命令输出逐字节相同 |
| 旧版恢复 | 007 用 `--recorded` 读取当时的校验器并核对指纹，重建的 180 个文件及整包与[原修正版](#复跑-007)逐字节一致。006 在原登记提交复算 11 条命令及三个入口 |

### 跨场专项检查

- [先后次序与计分](../tests/test_decision_match_transfer.py)核对输入与源码、不同截止时刻、逐场权重和两法独对，覆盖缺证、冲突、反向结果、空场、分母差异与分组删除。[服务检查](../tests/test_decision_match_transfer_service.py)对照 Python 与 Node 的 24 场、384 个起点、9,408 个等待设置。手列参照不进入练习请求。
- [交付校验器](../tests/test_decision_delivery_verifier.py)专项 43 项通过，含换行、间接路径、篡改和历史包。先在空目录核准来源与范围，再执行固定命令。`--unpacked` 另查说明、测试配置和报告。自检依赖可信的校验器，不能代替从包外核对 ZIP 摘要。
- 解压副本用 Python 3.12.14 与 Node 24.22.3 跑公开专项，594 项通过，6 项浏览器单独执行。仓库与解压副本各自用 Linux HeadlessChrome 160.0.8195.19 实跑同一批 6 项，均通过。三条练习路线和[离线报告](../tests/decision_transfer_report_browser.cjs)覆盖 1440×960、1280×900、768×1024、390×844、320×740。另查 4 类失效、8 类异常响应和 5 组只改后续的可访问性与请求隔离对照。报告切换 33 个范围，在宽屏和窄屏逐题走完 384 个起点。未使用个人浏览器。
- 原页面滚动容器给键盘焦点留有边距，初次检查把内部边距算作整页溢出。核对页面宽度后，分别检查整页、导航和实际跨场内容。没有取消窄屏检查。
- 在 `65f9a2d4` 上用共同基线 `9c8029d8` 和 `git merge-tree` 组合 #170 `0eaa68f4`、#171 `22aac4a6`、#172 `c6139e7a`。独立导出的目录中，旧地图四条浏览路径、接口、跨场和交付相关的 214 项通过。未合并分支。

本机日志和截图在忽略目录 `reports/transfer-public-20261217/`。在云端环境重新连接期间中断的三次调用未计入，以完整复跑的 `unpacked2.log`、`pytestUnpacked2.log`、`back007b.log` 为准。整库最终提交、前后指纹和远端检查以 [PR #173](https://github.com/xrfc/dota2-timing/pull/173) 的本轮记录为准。浏览器专测独立于原有 CI。没有原生 Windows 或实体手机上的 008 复验，没有真人教学、真实样本、模型或胜率验收。

### 整波对照图验收

`76ea685e` 在 008 登记之后补充[一页离线对照](../learning/exercises/transfer-waves.html)。单独交付，原包、清单和命令输出无变化。文件 SHA-256 为 `ea515fc394fc056da549dbf4886fab072c2905f2d866d525b9f92c94a856c978`。[来源检查](../tests/test_decision_transfer_wave_lesson.py)先核对 008 的 `transfer-audit --details` 摘要，再逐一比较 96 个窗口及其原始时钟、批次、坐标和回执。每处交汇只有一对同批次兵，回执发生和确认在同一整秒，当前题内纵坐标一致，方可用横轴展示。练习服务器不提供本页。

```bash
PYTHONPATH=src .venv/bin/python -B -m pytest -q tests/test_decision_transfer_wave_lesson.py
.venv/bin/python -B learning/tests/browser_check.py
```

第一行 2 项通过。第二行另需 Playwright 与 Chromium。首轮发现“早 4 秒”缺少空格，修正后连同原有学习页通过。[离线页面检查](../learning/tests/browser_check.py)在五档视口各走完 96 个起点，每档核对 85 个有站位的窗口和 11 个缺少距离依据的窗口。对每个可量的窗口分别试 0、500、501、1000 单位，核对实况与证据未动。另查键盘、触控模拟、还原、切题、清除旧图、页面宽度及没有外部请求。此项随原有 Linux 3.12 学习页流程执行，008 练习服务的专用浏览器验收仍须另跑。

## 预判与分题复习验收

2026 年 12 月 16 日，按[本轮决定](decisions/2026-12-16-carry-timing-practice.md)承接 #169 的 `f3714a8`，仅使用公开合成题。没有读取真实逐例、增加数据用途或训练模型。段位、补丁筛选与研究划分未变。方案 `9376d79`、实现 `0d63500`、[007 清单](acceptance/decision-progression-20261216-007/manifest.json)及校验器 `caf1b39` 分开登记。主问题、候选和原始失败留在[主题总结](carry-integration.md#两种预判在哪些题上不同)。集成日志和截图在本机忽略目录 `reports/coaching-public-20261216/`。

### 复跑 007

以下保留 007 发布时的原命令。第一、四、五行针对当时的 007 工作目录。当前仓库使用第二、三行核对历史登记，重建 007 原包使用[带 `--recorded` 的导出命令](#生成与核验独立练习包)。浏览器专项使用已装有 pytest、Node 及 Playwright Chromium 的项目环境，和仅用标准库的公开校验分开。

```bash
.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 007
.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 007 --recorded
.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 006 --recorded
PYTHONPATH=src .venv/bin/python -B tests/decision_cdp.py --launch
.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 007 --bundle dota-review-public-007.zip
```

- 007 的 164 份登记文件中，141 份沿用 006 的字节，14 份更新，9 份新增，含授权及[启动指引](acceptance/decision-progression-20261216-007/START.txt)。另有 4 份输入和 8 份固定输出。原 3 份输入、7 份输出及 11 条命令的摘要不变。新增 [coaching-audit](acceptance/decision-coaching-001.json) 及其 `--details`。新清单 SHA-256 为 `a9f3d833e62c56cfef5dfe191e68658ef76b7550b4518aa616747617d93620a1`。
- 在 Linux 用 Python 3.12.14 从工作目录、3.13.5 从登记提交各复算 13 条命令。独立解压后再用 3.12.14 完整复算。每次都验证单点 13 个起点、7 个展示位置，连续 900 个起点、10 个展示位置，按对局进程 160 个起点、43 个展示位置。006 在原提交也能复算 11 条命令和三个入口。无需重置工作区。旧版的 Windows 验收不能替代本轮原生验证。
- 初版包共 2,333,243 字节，SHA-256 为 `1222138fb1a01f969b2806ae44cf2cdae897d6eb43a77a69b2a2d4125e3fa364`。标准库验证与浏览器均通过，扩大到直接收集整个测试目录时复现[旧试包的 8 个导入错误](#复盘代码维护验证)。遗漏了独立包的测试发现范围。保留初版作对照。
- `ba974db` 在包内的 `pytest.ini` 列出 `test_decision_match*.py`、`test_decision_cdp.py` 和 `test_decision_public_delivery.py`。独立包需另备 pytest 和 Node 才能运行这部分开发测试。与初版逐文件比较，仅校验器及这份配置改变。主仓库的发现范围未变，8 个依赖仓库夹具的文件仍在全仓执行。修正后从解压目录收集到 570 个节点，566 个通过，4 个另跑。
- 修正版两次导出的 180 个 ZIP 成员及整包逐字节相同。文件 `dota-review-public-007.zip` 共 2,333,669 字节，SHA-256 为 `aca6f7742ca983e6ec6a0dec6534979a7af4df8b9cb78547e52a4507306dd271`。导出前复核副本，按白名单写入，另带清单、校验器、根目录的启动指引和 pytest 配置。不会扫描并打包其他目录内容。文件已经存在、命令与预期不符、清单或副本被改时，均不得生成替代包。校验依赖随代码取得的可信校验器，包外可用这里的摘要再次核对。

### 007 的专项反例

| 检查 | 实际结果与限制 |
|---|---|
| [计时边界](../tests/test_decision_match_timing.py) | 六类题各查天辉、夜魇、恰好、内外一单位、缺速和零速。另用 2,000 组几何值验证第一个能到达的十分之一秒。初版在撤路未知但确定超时的构造仍答未知，现保留撤路未知并按时间排除。零等待的汇总及全部明细逐字节未变 |
| [双端与证据](../tests/test_decision_match_coaching.py) | Python 与 Node 核对 160 个起点的 3,920 个等待值，加 120 个独立构造的 2,904 个等待值。核对 10 场完整候选和 51 组额外排序。保持 401 的 16 个观察及操作，只改后续事件，结论可从全是变为全否，原预判未变。新增构造未并入成绩 |
| [评分顺序](../src/dota_items/workflow/decision_match_coaching.py) | 固定观察、原证据和原排序的摘要。新估计须先于实况，分题排序须先于手写表。篡改原登记、后改估计或混用两种评分协议时拒绝。时间与评分专项 54 项、校验器专项 27 项通过，各次重跑不累加 |
| [浏览器](../tests/decision_match_browser.cjs) | Linux HeadlessChrome 160.0.8195.19。解压副本 4 项实跑通过，两条路线均覆盖 320、390、768、1280、1440 像素宽度。核对只猜、跳过、锁定、延时 7 秒和 8 秒、主窗证据与返回、分题切换和空场。另查 5 组后窗改写、4 种失效响应和 8 种异常响应。无新增作答请求或持久存储 |
| 并行维护兼容 | 在 `caf1b39` 上以共同基线 `9c8029d` 用 `git merge-tree` 计算 #170 `0eaa68f`、#171 `22aac4a`、#172 `c6139e7` 的组合树并单独导出。含旧地图四条浏览路径、合成接口与新练习的 198 项通过，文档链接与标题 8 项通过。未合并分支。更早的 #167 交接与该组合有 7 份文档冲突，未纳入 |

**整仓复验。** 首轮 `db664a5` 的 10,979 个跟踪文件、索引与分支前后指纹相同。pytest 9,820 项通过、23 项跳过，唯一失败为架构文档统计仍为 269 个活跃模块，实际已登记 271 个。运行 `PYTHONPATH=src .venv/bin/python scripts/architecture_stats.py --write`，仅刷新路线 B 的这一行。架构及文档专项 42 项通过，修复见 `ba974db`。

整仓验收按 `.venv/bin/python scripts/check.py --scope all` 串行执行，记录前后分支、提交、索引、工作树及未跟踪源码的指纹。以本轮 PR 报告完整次数和最终提交。专项不能替代整仓验收。下一步见[计划 §7](development-plan-2026-10-30.md#2026-12-16-一号位预判与分题复习)，判读方法见[学习笔记](../learning/docs/project-ml-notes.md#多答对十题来自哪一场)。

## 复盘代码维护验证

2026 年 12 月 16 日，以 `0f47738` 为维护前版本，仅运行公开练习、合成输入及工程检查。本机过程记录在忽略目录 `reports/debt-maintenance-20261216-01/`，上一轮盘点在 `reports/code-debt-20261216-01/`。阅读[六段练习](carry-integration.md#连续练习和跨题复习)后，可用仓库现有解释器从下列专项复跑。

```bash
PYTHONPATH=src .venv/bin/python -B -m pytest -q tests/test_decision_match*.py tests/test_decision_public_delivery.py
```

**D1**　维护前 HTTP 与逐题投影两项均失败。修正后逐个核对 160 个起点，本题事件、640 窗和完整总结的同题投影相符。原异常时钟测试从接线题取后题收款，隔离后改为显式注入。原浏览器对照复用后期题，引入复习提示后，死亡和买活对照的正文及可访问树不一致。现在五个原始对照与五个变体分别用独立标签页，仍检查正文、选项、网络、地图和可访问性树。

D1 复验 31 项通过，包含真实浏览器的桌面与触摸路径。行动层和结果层在维护前分别有 18 和 58 个起点混入邻题，修复后均为 0。显式复习与离线核对仍能查看原有交叠。

**D2**　修正前逐次颠倒一个已知主判定，122 次中有 42 次通过，40 次影响得分，37 次改变选例。首次修正只检查引用，仍能把 80 个肯定结论中的 42 个改成带封窗回执的否定。现用[当时可确认的事件](carry-integration.md#怎样复核窗口结论)独立复核。在完整 160 起点的出厂封存前逐次替换，122/122 和 80/80 均拒绝。另测 33 组有效变体，先暴露一例过早到场遮挡后续有效到场，修正后无误拒。相关 366 项通过。专项保留在 `tests/test_decision_match_proof.py`，逐次注入记录为本机 `d2-202.log`。

**D2、D3 追加反例**　003 的 8 个已证实返线成功起点，各选 4 项检查点之一改为未达或未知，并同时把最终结果改为未达。64/64 能计分和排序，另在 401 场 11:55 的完整报告中复现。逐次移除收款前未被直接引用的站位记录，116/124 漏过。再把 19:00 和 19:01 参战依据换成较晚到场，或给 410 的两道对线题各加一份同发命中，四例均漏过。以上是改写副本后的失败，不代表原始样例有同等数量的错误。

修正后，离线返线复核先从已确认的观察重建全过程，再核对各检查点与主问题。独立排序也从揭晓层重算必要依据。专项旧例把 409 的步行改到队友离开的同时，只剩 15 秒，短于距离除以速度所得 16.46 秒。保留这一不可达例，另移队友撤离到原步行时刻，验证时间充足时主问题仍能参与排序。Python 先在原测试暴露冲突，补入对照后 JS 还漏四例，见[两端排序测试](../tests/test_decision_match_action_chain.py)。

[验据专项](../tests/test_decision_match_proof.py)及其他进程和架构回归合计 513 项通过，3 项浏览器另跑。33 批有效变体保留。独立对照 560 组的两端排序一致。160 个原起点和 4 个追加可见抵达的有效例均能计分。其余 396 组全部拒绝计入主问题并排除相应主问题选例，含 122 次倒置、80 次以封窗掩盖成功、64 次同时改写过程和结果、124 次删帧、4 次改用更晚抵达及 2 次重复命中。122 和 80 还逐次跑了完整公开报告。各组仅用于核对工程，不是独立对局。

**D3**　新增 10 组支援场景，首次 6 组失败。修正到场后，迟到的取消仍能进入风险片段。修正该路径后 440 项通过，此数含当时尚未拆开的浏览器语法回退。追加抵达同刻取消及成功后另一次传送取消，支援与证据专项共 33 项通过。独立改变第 2 至 10 秒步行、同目标和不同目标的取消，反序输入后 27 组 × 4 起点 × 4 窗共 432 窗符合预期，JS 总结复核一致。

**D4**　原 6 组对照中，90→75、90→缺值→75 都能进入离线评分和整场总结。首个跨生命段对照漏看了第 2 段已有的 72，改成只给前后两段开局或支援的稀疏证据。修复前另有 5 项未拦截。修复后 249 项通过。以每个 0 至 110 的整数和缺值替换相邻或隔一次读数，离线评分反序输入，选例及 JS 整场总结另查，224 组均与手算上下界相符。

**D5**　Chrome 159 复现接线、补刀和支援在短窗与全窗之间无提示跳转。增强后的页面验收先在旧标题失败，修正后 5 档视口键盘或触摸各走 6 段，检查先后两个入口、返回窗口、可访问名称和无新增请求。另用 160 份公开投影在浏览器中直接调用渲染函数，遍历 360 个检查点、4 窗、2 入口，共 2,880 次打开和返回。超窗成功确认提示各为 109、76、0、0；只计有可确认时刻的项，和所有判断状态差异分开统计。

**D6**　未设端口时，维护前四个浏览器节点执行四次 `node --check` 后全部通过，维护后四项明确跳过。三份不同的场景脚本仍由 `scripts/check.py` 分开查语法。专项 61 项通过、4 项跳过，含 19 项发布门槛检查。另用独立 Chrome 159.0.8154.59 实跑 4 项，两个流程各核对 1440×960、1280×900、768×1024、390×844、320×740，恢复场景单验，另开 10 个标签页组成 5 组隔离对照。

本机已启动独立临时配置、调试端口仅绑定回环且已设置 `DECISION_TEST_CDP_PORT` 时，从仓库根运行以下命令。省略端口会失败。验收前后核对版本，按用例名核对实际通过数，并按页面报告的宽高核对视口。回收浏览器由启动者负责。

```bash
PYTHONPATH=src .venv/bin/python -B tests/decision_cdp.py
```

已有 Playwright 和 Chromium 的环境可单独执行 `PYTHONPATH=src python tests/decision_cdp.py --launch`，新建临时配置并在结束时关闭。本机无 Playwright，实测覆盖外接端口模式。GitHub 拒绝修改工作流，当前登录缺少 `workflow` 权限。[原 CI](../.github/workflows/ci.yml) 保持不变，未接入本项。发布时须单独核对上述命令的成功记录。

**D6 在 Windows 独立复验**　003 的独立包可启动和复算，但直接在 Windows 收集仓库浏览器测试时，五个测试文件经旧归档夹具导入了 Unix 的 `fcntl`，没有测试运行。Linux 的[独立进程回归](../tests/test_decision_cdp.py)在修正前也检出该依赖。现把 CLI 加载、票据和回环客户端提到[独立测试文件](../tests/decision_loopback.py)。连续练习的浏览器检查移至 `test_decision_match_service.py`，发布时仍按身份逐项核对四个节点。无端口的 WSL 专项 175 项通过，Windows 原生专项 27 项通过，两组均另有 4 项明确跳过。

已在 Windows Python 3.12.0、pytest 9.1.1、Node 24.14.0 与 Chrome 159 验证。专用浏览器开启回环端口后，在 PowerShell 设置 `$env:PYTHONPATH = "src"` 和 `$env:DECISION_TEST_CDP_PORT` 为该端口，再运行 `py -3 -B tests/decision_cdp.py`。四个节点通过，两条路径各五个视口、恢复场景和五组首看对照都已执行。完成后关闭专用浏览器，取消该端口环境变量。旧地图的归档测试仍用 WSL，未宣称 Windows 全仓通过。

**D7**　以 `3faba71` 复核 [002](acceptance/decision-progression-20261215-002/manifest.json)。初次手抄的范围摘要多一位，核验在组装前失败，改为从原清单按组排序计算。随后 142 份源码、界面与测试、3 份输入和 7 份输出全部匹配。只复制这 152 份文件到临时目录，用 `-B -S` 复跑 11 条命令，标准输出逐条按字节一致，回环通过 13、900、160 个起点。直接用当时维护目录核旧清单则只有 123/142 匹配，正确阻止执行。校验器、架构、导航及公开交付专项 55 项通过，覆盖路径替换、命令注入、换行变化、漏项、间接文件和失配不执行。

**D8**　先在支援题加入 `blind`、`away`、`rotate` 或 `escape`，JS 拒绝而离线评分接收，修正后四种均拒绝，同目标取消仍允许。逐项比对显示文字又发现首版表格漏列 `reach`，现有 5 种上下文和 14 种目标提示。510 项通过、3 项无端口跳过。浏览器初跑 1 失败、3 通过，原因是前进按钮仍调旧函数。统一显示和点击的去向后，发布验收 4/4 通过。手写的后发步行和正补回退序列不使用 Python 产生的答案。

**006 维护版**　[清单](acceptance/decision-progression-20261216-006/manifest.json)绑定 `d8b4040`，SHA-256 为 `23ea7822fe94c52646e1987542213d2846de037feb49c143320823b4a6a7d2cf`。和 005 比对，仅登记的浏览器客户端、两条练习的测试和命令测试共四份有变化。另三个仓库内的旧入口测试调用同一截图函数。服务与界面实现、公开输入、七份固定输出和 11 条命令的摘要均未改变。

005 有 325 对同名截图，303 对逐字节相同，11 对只有最右侧四像素不同，另 11 对差异在步骤栏。其中 Windows 的 `target-event-enter-1440.png` 缺步骤栏文字。两端各实走三次，六次中一次刚滚动即取图也出现这项缺失。六个按钮都能命中，当前步骤均为第五步。等待字体加载及两次绘制回调后，再过 350 毫秒复查，这 12 次取图的步骤栏均可见。保留原始异常图。

006 用[公共浏览器测试客户端](../tests/loopback_browser.cjs)等待字体和两帧，沿用单次命令超时。另在桌面检查按钮次序、命中位置与当前步骤。[回归](../tests/test_decision_cdp.py)检查截图必须在绘制之后，脚本异常或无确认时停止。组件专项 55 项通过、4 项浏览器另跑。无截图目录时实走五档，连续练习通过。独立反例第一次插入的元素仍是普通文档流，未遮住按钮。改用模态弹窗，验证按钮已无法命中后，测试按预期报错。

以下为当时的 006 源码目录和历史登记命令。更新到 007 后只需用带 `--recorded` 的命令复核 006。独立包 `reports/debt-maintenance-20261216-01/dota-review-public-006.zip` 的 170 份文件含单独说明和 pytest 配置，整包 SHA-256 为 `a3b0657fb0b19124fab86c58c3bb2807a1e0225f6365c5f71a6fa21b853ec60a`。

```bash
.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 006
.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 006 --recorded
```

**006 独立复验**　两份解压目录逐文件相同，重新构建的压缩包也逐字节相同。Windows 与 WSL 均通过全部 11 条命令和三个入口，测试按名称核对 516 项，各 512 通过、4 项浏览器另跑。原生 Chrome 159 通过这 4 项，两条练习各五档，共 325 张截图。小屏采用浏览器模拟。复走 006 连续练习六次，逐次核对三个时间点，六个按钮和当前步骤均正确。18 张对照图都有步骤栏。与正常对照相比，1440 宽的步骤栏像素一致，1280 宽的原生图仅 25 个像素相差一个色阶。该项只核对指定的步骤栏区域。

**005 维护版**　[登记清单](acceptance/decision-progression-20261216-005/manifest.json)绑定 `8ea3ebf`，SHA-256 为 `92518fd5660e33d55380b072bc30827f7e87b69cf934ab5837ae5b8837a59411`。与 004 比较，155 份源码、界面和测试中只改动[回环服务](../scripts/review_casebook.py)与[测试](../tests/test_decision_match_service.py)。三份输入、七份固定输出和 11 条命令摘要保留。用登记提交核对这一版。

```bash
.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 005 --recorded
```

004 的问题出现在提前拒绝练习请求时。客户端分开发头部和正文，服务在正文到齐前关连接，Windows 有时拿不到错误响应。现在先返回 400、403 或 404。只对长度唯一、无传输编码、1 至 1,024 字节的正文做限时丢弃，总计最多 250 毫秒。不解析内容，不发票据。合法请求原有内容检查和超时保持不变。

新加 13 项确定性测试，覆盖分段、等待时限、提前断连、长度不明或超限。旧实现 7 项失败，修正后服务专项 124 项通过、3 项浏览器另跑。用同一张练习票据重复发送缺少来源的请求，Windows 原生 3,000 次和 WSL 1,500 次均返回 403，之后合法请求两端均为 200。这项结果只适用于本轮测试。

本机 `reports/debt-maintenance-20261216-01/dota-review-public-005.zip` 共 170 份文件，整包 SHA-256 为 `81a947c3ca3c000e283ced560bb6c4ae16d50b5e86040ff3f79e180f446466c5`。解压后按包内说明先核对指纹和三个入口。无专用浏览器端口时，包内 `python -B -m pytest -q` 显式跳过四个节点。发布前另用 `python -B tests/decision_cdp.py` 核对这些节点。

**005 独立复验**　两个解压目录的 170 份文件逐字节一致，重新构建的压缩包相同。Windows 原生和 WSL 都通过全部 11 条命令及三个入口。逐项比对两份测试报告，515 个节点相同，两端各通过 511 项、跳过相同的 4 项。另一次原生浏览器进程在进入第三项后中止，退出码 143，原因未定。保留日志和 190 张截图。用独立进程记录原命令的进度和退出码，重新运行整组，Chrome 159 的 4 个节点全部通过，逐名覆盖上述跳过项。两条路径的五档视口共保留 325 张截图。小屏是浏览器模拟。临时配置无法枚举 IndexedDB，记录的打开尝试为零，未确认库清单。

**004 试验版**　[登记清单](acceptance/decision-progression-20261216-004/manifest.json)绑定 `fbd00ff`。同 003 对照，155 份源码、界面与测试中 141 份原样保留，12 份调整，新增行程复核和回环测试两份。三份输入、七份固定输出及 11 条命令摘要不变。清单 SHA-256 为 `2c72d0d10e94da3291f76594180f65c1792a8e402baa14b3599b2172dc18cf56`。WSL 复核当前目录、登记提交和独立包，Windows 原生解压复算，均逐条通过并核对 13、900、160 个起点。仓库内用以下命令复算。

```bash
.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 004 --recorded
```

本机 `reports/debt-maintenance-20261216-01/dota-review-public-004.zip` 为 170 份文件。整包 SHA-256 为 `2004f6b087521f2f78147d21ba1281425c27d2828125a7a1910b3cc73f678a9e`，重新组装逐字节一致。165 份登记文件之外有清单、校验器、许可证、说明及独立的 pytest 配置。目录内默认不依赖第三方包即可运行练习和标准库校验。测试需另有 pytest 和支持 WebSocket 的 Node。

首个试包嵌在已有仓库下，pytest 继承父目录，收集的四个节点多出目录前缀。加入独立配置后指定公开练习与门禁测试通过，但直接收集整个测试目录会因未携带完整仓库依赖在 8 个文件报错。004 试包保留这 8 份登记源码，配置列出可在包中复跑的三个范围，包含 502 个公开节点。请勿把包内专项当作全库检查。项目环境仍执行这 8 个完整仓库文件。

004 的独立 WSL 测试 498 项通过、4 项浏览器另跑。原生 Windows 测试 497 项通过、4 项跳过，缺少来源的请求应收到 403，实际出现一次连接中止。单项重跑通过，连续 500 次中再次出现一次连接重置，另外 499 次为 403。并行的包内浏览器进程在连续练习前中止，未计为通过。保留 004 作为定位问题的版本。

**003 维护版**　[清单](acceptance/decision-progression-20261216-003/manifest.json)固定 `9d684f5` 实现和 153 份源码、界面与测试。三份输入、七份固定输出和十一条命令摘要与 002 一致。用下列命令从登记提交复核旧版。

```bash
.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 003 --recorded
.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 002 --recorded
```

WSL Python 3.12.3 在工作区和登记提交均通过。Windows Python 3.12.0 原生解压后运行 `py -3 -B -S scripts/verify_decision_delivery.py --release 003`，同样通过。三次都核对 11 条命令及 13、900、160 个起点。另以解压包启动原生 Windows 服务，用 Chrome 159 走完五档六段，每档定位 38 次，留存 190 张截图。原组合 179 项通过，包含 816 宽度、900 个连续起点、3,583 次异常投影和 3,367 次链接检查，留存 274 张截图。触控使用桌面模拟。公开汇总原三条命令分别通过。清单登记、导航和架构等专项 105 项通过。

本机包 `reports/debt-maintenance-20261216-01/dota-review-public-9d684f5.zip` 共 167 份文件，SHA-256 为 `0ef13f1a5cc2e999edef0a1c6d79992753d13457ddd01d496cf225b4b607167b`。清单记录 163 项，另附清单本身、独立校验器、说明和许可证。无私人配置、录像和用户作答。包与截图不提交。

**整库记录**　推送前版本 `06f75f0` 的第一次全量将系统临时目录设在仓库内，触发 15 项机制来源检查。输入追踪看到了临时生成的输出。恢复系统默认临时目录，同一提交原样复跑这 15 项通过，随后全量通过。pytest 9,735 项通过、4 项跳过，另跑浏览器 4 项通过。unittest 两组共 22 项，Node 19 组 412 项，Ruff 与 6,967 份文件格式、依赖及差异检查通过。前后 Git 状态、索引和 10,962 份项目文件指纹一致。工作流恢复原状后的提交单独在草稿中登记。

## 工程交付完成标准

2026-10-28文档维护新增。适用于后续功能切片；下面的历史验收仍按各自日期解释，不追溯改写。本标准不是本轮功能验收通过的声明。

每次交付逐项记录“通过／未通过／未验证／不适用及理由”，未完成的必要项不得以测试数量抵消：

1. **范围与契约**：说明使用者、场景、输入/输出、非目标及可关闭条件；研究选择区分已批准与待确认。
2. **功能与异常**：正常路径可重复；缺测、坏输入、版本不匹配等相关失败路径有明确行为；未知不伪装成0或确定结论。
3. **来源与兼容**：代码、配置、数据/包版本及来源能对应；旧产物不覆盖；Schema或生产者变动说明兼容/迁移与回退方式。
4. **自动验证**：运行与变更风险匹配的正反例/回归及静态检查；最终工程集成按仓库规则串行全量验收并记录前后指纹。仅专项通过不得写成全量通过。
5. **实际使用**：涉及UI必须实际检查点击、视觉、英雄/时间切换、证据展开及事后隔离；HTTP成功、JS逻辑测试或截图单项均不替代完整交互验收。非UI变更注明不适用。
6. **可复现与恢复**：给出已验证的入口、环境及必要本地产物前提；涉及长任务/持久化时验证相应超时、中断恢复或安全失败。未做干净环境验证就明确标注，不声称克隆即可复现私有数据。
7. **文档与交接**：相关入口和契约同步，已知限制、未完成项、下一步与授权边界清楚；实现、测试、提交、推送、部署分别报告。

软件正确性、游戏语义正确性、模型独立效果与建议实用性分别验收。人工案例不标为模型能力；训练成功不标为建议有效；无独立证据不宣称提高胜率。

### 阶段总结模板

- 目标与授权：任务/阶段、要解决的问题、用户已定与待定事项。
- 范围与版本：数据人口、段位/补丁/筛选排除、配置、输入及代码身份；未涉及项注明不适用。
- 实际交付：用户现在可以做什么、入口/产物位置、具体变化；设计提议与已实现分开。
- 验证与证据：命令或实际操作、结果、摘要/日志/审计位置；分别标记自动检查和真实使用验收，不相加重复测试数。
- 结论与局限：工程、游戏语义、模型效果和产品能力分别说明；未完成项、证据缺口及其影响。
- 复现与恢复：环境、必要本地产物、已验证入口、版本迁移/回退方式；本地数据不随Git分发时写清前提。
- 决定与学习点：选择理由、局限、备选及相关决定/笔记链接；不将助手默认值写成用户决定。
- 接续与交付状态：下一项、接手入口、是否需要新授权；提交/推送/PR/合并/部署分开记录。

每阶段在原主题文档落实上述内容，并登记[总结索引](stage-summaries.md)；已存在的数据卡、模型卡和验收可通过链接引用，不复制完整日志。阶段结束或交接时向用户简要报告并链接总结；必要UI验收等未做时标记“待验收”，不写成完整结束。

纯文档维护检查内容一致性、相关链接与差异即可；不因此运行训练或冒称全量代码验收。现有文档测试检查索引及文件路径，未检查锚点、外链或忽略的本地数据完整性，不能作为正文事实验证。当前任务顺序只在[计划§7](development-plan-2026-10-30.md#7-状态表唯一进度来源)维护。


## 2026-10-18 截距/正则化对照就绪核查

- 不运行真实对照；禁止fit的只读核验已确认旧952场来源、公共交接包及当前train/validation适配兼容，原摘要/快照哈希不变。
- 唯一必要修复是compare_purchase_sensitivity.py接通显式public-reader/1；默认严格不变，不改候选、指标或选择规则。
- 5项新CLI合成回归，连同原敏感性及生产者迁移共30 passed；修改文件Ruff/格式通过。
- 全量稳定窗口日志与前后保护收据保存于reports/sensitivity-readiness-2026-10-18/；最终结果及提交/CI在交付回复核实。
- 方案、唯一实验入口、验收条件及真实运行待确认项见[敏感性方案](archive/history/purchase-log-sensitivity-plan-2026-10-15.md)。
- 保持旧952输入及新增1038用途不变；不真实训练/评估、不改认证、不上传运行产物、不合并main。

## 2026-10-18 续接：评估输入契约

- 起点8cf8640c3823bfc4945dfc4272641bf63fa4c6e9；[前轮CI](https://github.com/xrfc/dota2-timing/actions/runs/39096921356)三个任务均success，含Linux3.12浏览器验收。
- 当前单执行者，无其他开发/测试任务；私人memory保留不暂存。
- 新增52项纯合成评估回归，连同模块化13项专项共65 passed；无真实数据读取、拟合或效果评估。
- 全量scripts/check.py退出0：827 pytest + 10学习Python + 12知识Python + 6 JavaScript = **855项通过**；Ruff及342文件格式检查通过。
- 首轮稳定窗口832项Git可见文件和7,710项既存data/reports文件SHA-256一致。
- 验证标签/概率/组/参数边界、mask拒绝、空值语义、列表支持、大整数组ID及历史指标/整组bootstrap数值parity。
- 不改冻结purchase_baseline、模型schema、训练制品实现清单或数据生产者；测试自动纳入modeling scope。
- 本地收据与日志：reports/evaluation-validation-2026-10-18/；文档记录补齐后再跑最终稳定窗口。
- 发布仅feat/purchase-data-prep，不合并main；新提交和CI证据在本轮交付回复中提供。未改账号/认证配置、安装依赖或改变研究用途。

## 2026-10-18 串行集成验收与开发分支交付

用户指定父会话为协调者，并授权测试通过后同步GitHub。两侧开发者已确认停止全部仓库写入和产物任务。

- 全量`scripts/check.py`退出0：775 pytest + 10学习Python + 12知识Python + 6 JavaScript = **803项通过**。
- 全库Ruff、341个文件格式检查及JS语法检查通过；`git diff --check`通过。
- 验收窗口831项Git可见文件（含未跟踪文件）SHA-256前后一致；7,705项既存data/reports文件不变。
- 父会话此前独立复跑236项专项通过，与全量重叠，不额外计入总数；新增两侧测试共81项。
- 数据报告只读渲染既有审计；模型inspect只校验制品与展示摘要，不执行真实训练、预测或效果评估。
- 发布范围含本地10/16–10/17模块化/公共读取成果及10/18只读审查工具；共享文档同步。
- 目标仅`origin/feat/purchase-data-prep`，不合并main、不创建Release；原始数据、模型运行产物、reports和私人memory不发布。
- 发布文件凭据模式检查未发现命中；这不是全面安全审计。远端CI与实际推送结果以本轮交付回复为准，不能沿用af239e9的绿色结果。

本地日志与保护收据：`reports/integration-2026-10-18/`。验收说明补入后再次执行全量稳定窗口检查。
没有安装依赖、改变标签/划分/新增1,038场用途、真实训练、选模、补采或客户端核验。以下为历史验收。

## 2026-10-17 公共读取收尾验收

- 全量scripts/check.py退出0：694 pytest + 10学习Python + 12知识Python + 6 JavaScript = **722项通过**。
- Ruff、335文件格式检查和JS语法通过；数据scope 431项通过（与全量重复，不另加总）。
- 验收期间Git可见文件含未跟踪文件的SHA-256前后一致；7,684项既存data/reports文件原字节不变。
- 旧952快照兼容重建仅7项登记实现指纹变化，其余字段、类型和列表顺序一致；划分571/191/190不变。
- 新队列审计业务字段完全一致，来源证据核验通过；新包与旧快照/摘要原字节一致。
- 模型侧train/validation只读适配成功，不执行fit、选模或test效果评估。
- 新增来源读取、迁移拒绝、声明一致性回归；默认严格校验仍拒绝旧实现，显式迁移不冒充精确旧源码复现。

当前接口见[公共读取与迁移](public-source-reader.md)，交接目录reports/public-reader-2026-10-17/handoff/。
本地证据：reports/public-reader-2026-10-17/中的check-final.log、verification.json、
acceptance-before/after.json、snapshot-migration.json、audit-comparison.json、handoff-verification.json。
下面凌晨679项等为历史阶段验收。未真实训练、采集、改数据用途/划分，未安装依赖、提交或推送。


## 2026-10-17 模块化维护验收（本地）

- 全量入口scripts/check.py退出0：**651 pytest + 10学习Python + 12知识Python + 6 JavaScript = 679项通过**。
  Ruff、330文件格式检查及JavaScript语法检查通过，无本次测试跳过。
- 模块scope分别通过：data 388、modeling 186、recommendation 115；三者包含重复公共回归，不能相加作独立测试总数。
- 验收窗口记录全部Git可见文件（含未跟踪文件）前后SHA-256，结果一致；详情见本地verification.json与acceptance-before/after.json。
- 7,656项既存data/reports文件保持原字节；旧952快照绑定的13项实现指纹不变。
- 新旧频率/逻辑回归参数、任务、预处理及18条合成预测逐字节一致；历史合成制品仍可加载预测，且原文件哈希不变。
- 新cohort审计相对10/16兼容审计仅生产者哈希一项变化。新包通过来源重建与包完整性验证，snapshot与旧包/原快照原字节一致。
- 已盘点189份Git可见Markdown，相对链接目标检查0失效；这不等于对所有历史内容重新做事实认证或外链可用性验证。

证据目录：reports/refactor-2026-10-17/，包括check-final.log、check-data/modeling/recommendation.log、
verification.json、preservation.json、document-audit.json、audit-differences.json及新handoff/。
源码保全归档source-before.tar.gz覆盖当时src/scripts/tests/docs/configs/.github与根文件；学习开发指南原文另存learning-development-before.md。
当前结构及剩余兼容债务见[维护指南](modular-maintenance.md)，机器可读摘要见[验收摘要](acceptance/modular-maintenance-2026-10-17.json)。

不真实训练、不选模、不改标签/划分/数据用途，不联网采集，不真实demo重解析或客户端核验；
无安装依赖、提交、推送、合并。未运行浏览器截图或远端CI，软件通过不代替真实语义/效果验收。


## 2026-10-16 本地报告校验增量

`PYTHONPATH=src .venv/bin/python scripts/check.py`通过：380项pytest、22项学习/知识测试、6项JavaScript测试，共408项；Ruff、289文件格式检查、JS语法检查通过。`git diff --check`通过。
新增7项回归仅为合成数据软件验证，不是模型效果评估。真实对照未运行、新增数据未评估；本轮未提交、推送、合并或上传数据。

## 2026-10-15 只读报告续接（本地）

新增敏感性结果Markdown导出与指标学习说明，不改变研究口径。
统一检查通过：373项pytest、学习10项、知识12项、JS6项，共401项；Ruff及289文件格式检查通过。
合成数据CLI冒烟及拒绝覆盖检查通过；没有读取真实比赛或运行真实对照训练。
回归验证原JSON不被修改、ΔBrier方向、来源哈希展示及拒绝测试集评估结果。
本次未推送；上轮fa6719a的GitHub Actions 38716941522已核验success。

## 2026-10-15 开发快照交付

用户明确授权维护文档并推送当前开发；目标为`xrfc/dota2-timing`的`feat/lineup-contracts`，不合并main、不创建Release。
已核验GitHub账号xrfc与仓库所有者一致；fetch后原本地分支与远程分支一致。

- 统一入口`PYTHONPATH=src .venv/bin/python scripts/check.py`通过：372项pytest、学习Python10项、知识12项、JavaScript6项，共400项；Ruff与287文件格式检查通过。
- 汇总采集收据记录新增1,038场候选；原始JSON、CSV、模型运行目录受.gitignore排除，不是本次GitHub数据备份。
- 包含旧952场观测快照/基线/诊断实现、采集预算和去重、逐场表格导出、训练/验证对照模块及测试。
- 未运行真实敏感性对照，未对新增数据建模评估；没有客户端、浏览器或真实回放重解析验证。
- 暂存JSON解析与敏感凭据模式检查通过，未发现原始玩家账号数值字段；差异空白检查仅命中上游Parse.java源码快照的6处尾空格，为保持来源哈希未改写，其他文件通过。
- 本地检查不代表远端CI通过；推送结果由交付回复提供准确提交链接。

以下为历史交付记录。

## 2026-10-15 验证集诊断（本地，未发布）

359项pytest、全仓Ruff及276文件格式检查通过；原缓存重建与确定性重算一致。
4项新增回归覆盖隔离、身份、概率、mask及分母。未重训练、未补采、未推送或合并。
见[诊断报告](archive/history/purchase-log-diagnostics-2026-10-15.md)与[验收摘要](acceptance/purchase-log-diagnostics-952-2026-10-15.json)。

## 2026-10-14 玩家重叠增量（本地）

新增12项测试，全项目329项通过；Ruff/格式检查通过。固定7场重跑并精确复现，
来源哈希与诊断不输出账号检查通过。train/validation重叠9人、train/test重叠4人，
已接入阻塞而非修改原划分。未提交、推送或训练。详见[就绪清单](pretraining-readiness.md)。

## 2026-10-14 训练前预检（本地）

新增12项测试，全量317项通过（工程289、学习Python10、知识12、JS6），Ruff与格式通过。
固定10场离线预检保留7场预演、3场排除，split=5/1/1、39英雄词表、80列，全标签未知。
重复离线结果精确一致，来源/代码哈希核对通过；旧训练入口拒绝预演文件的回归通过。
固定上游解析器源码证据不等于部署版本或真实成装认证；完整待办见[训练前就绪清单](pretraining-readiness.md)。
未提交、推送或训练；以下10月13日交付仍为当时远端状态。

## 2026-10-13 整体检查与分支交付

用户明确授权检查项目、同步文档并推送。开发分支 `feat/lineup-contracts`，起点 `1a78aad`；
本轮fetch实查起点与origin同分支一致，远端main为 `c6a5e1f`。不合并main、不创建发布。

- 全量 `PYTHONPATH=src python3 scripts/check.py` 通过：工程277、学习Python 10、知识12、JS 6，共305项；Ruff和格式检查通过。
- 六个推荐开发案例复跑：四例正常输出，两例不支持范围返回3；仍不是M06独立质量验收。
- 新隔离工作区demo/doctor通过：6场合成比赛，doctor.errors为空；pip check通过。
- 学习页面重建成功（12项学习任务仍0项验收）；全仓169份Markdown本地链接检查通过。
- 暂存检查仅有3份上游来源文本的末尾空行提示，保留原快照与哈希；排除blank-at-eof后差异空白检查通过。
- 文档统一最新范围、累计13场/聚焦7场、语义限制与下一步；不覆盖历史验收收据，不改学习任务验收状态。
- 新增公开源码快照保留来源/时间/哈希与MIT许可；原比赛JSON、账号、回放、reports、工作区和密钥不提交。
- 本轮没有重解析真实回放、客户端验证、浏览器视觉验收或训练模型。历史CI通过不代表本次远端CI。

交付包含此前本地未提交的报告修正、审计v1–v3、测试、脱敏证据与文档同步。
代码与文档提交 [`9e1a067`](https://github.com/xrfc/dota2-timing/commit/9e1a067) 已成功推送至开发分支。
首次Git缺少凭据助手；使用托管xrfc身份与单命令gh凭据助手完成，未修改全局配置。
本段为推送后收据；本次远端CI未在本地测试结果中冒充通过。
下方各轮“未推送”仅描述该轮历史状态。

## 数据可行性审计检查（2026-10-13，后续轮次）

新增审计CLI、只读诊断模块及23项专项测试。`PYTHONPATH=src python3 scripts/check.py`
通过：工程241、学习Python 10、知识12、JavaScript 6，共269项；Ruff/237文件格式通过。
实际获取公开主宰列表后固定前三场，3次详情获取均成功；真实审计中3场均有日志且均不足30分钟。
来源/选择/文件哈希见[机器记录](acceptance/data-feasibility-2026-10-13.json)，
可运行命令和语义边界见[使用说明](data-feasibility.md)。
首次网络读取遇到环境NO_PROXY的IPv6条目解析问题，仅对子进程设置
`NO_PROXY=localhost,127.0.0.1 no_proxy=localhost,127.0.0.1` 后重试成功，未修改全局配置。
未训练、未客户端核验、未推送/合并或运行远端CI；原数据准入保持held。

## 本地报告修正检查（2026-10-13）

起点 `feat/lineup-contracts / 1a78aad`；仅本地修改，无提交、推送或合并。
先复现原版本全量242项通过；新增4条条件传递/报告回归在修复前失败，修复后通过。
最终运行 `PYTHONPATH=src python3 scripts/check.py`，工程218、学习Python 10、
知识12、JavaScript 6，共246项通过；Ruff与233个文件的格式检查通过。
本环境没有 `python` 命令，且已有venv未提供可用的项目可编辑导入，故使用
`python3` 和显式 `PYTHONPATH=src`；启动器本身能够加载src，无需为本轮修改全局环境。

六个开发案例与Git起点引擎逐字段比较，仅 `engine_version` 变化；知识和策略未修改。
18份报告存于 `reports/review-2026-10-13/`，身份/哈希见
[机器记录](acceptance/lineup-review-2026-10-13.json)，发现与处理见
[内部审查](acceptance/recommendation-review-2026-10-13.md)。
不构成M06独立质量验证；未做浏览器视觉检查、真实回放重解析、训练或远端CI。

## GitHub推送前整体检查（2026-10-11）

用户授权整体检查后推送GitHub；目标为 `xrfc/dota2-timing` 的 `feat/lineup-contracts`，
不合并main、不发布版本。检查起点 `05ef781`，包含契约 `112056a`、规则闭环 `47b8f7f`
及文档同步；后续只补交付记录，不修改代码、知识或策略。

- 远端main仍为 `c6a5e1f`；[PR #6](https://github.com/xrfc/dota2-timing/pull/6)仍是另一个文档分支，不是本次推荐实现。
- `python3 scripts/check.py`：214项工程、10项学习Python、12项知识、6项JavaScript，共242项通过；Ruff检查和231个文件格式检查通过。
- 6个推荐输入的退出码、支持状态及候选顺序与原收据一致；11项代码/知识/规则哈希未变。
- 164份Markdown的2005处本地链接目标均存在；外链与锚点未在此项检查中验证。
- 学习页面重建、依赖 `pip check`、独立合成工作区的demo及doctor通过；6场合成数据机械验证通过，没有真实解析或训练。
- 静态复核推荐契约、文件加载、规则核心、报告及CLI边界和对应引擎测试，未发现阻塞本次分支推送的问题；不是全库逐行审计或机制质量认证。
- 推送前差异为64个文件，最大文件约123KB；未包含回放、模型、环境或凭据文件。未改动两项真实回放workflow的配置触发路径。

本地检查结论：可作为**实验规则分支**交付。远端CI以推送后精确提交的
[Actions记录](https://github.com/xrfc/dota2-timing/actions?query=branch%3Afeat%2Flineup-contracts)为准，
不借用PR #6的通过结果。客户端机制核验、推荐HTML视觉检查、独立案例质量评审仍未完成。
下方“未推送”等措辞描述各历史检查轮次，不覆盖本次明确授权。

## 推荐质量阶段文档维护检查（2026-10-11）

本轮仅修改13份Markdown文档，基于本地实现 `47b8f7f` 同步状态与质量评审流程：

- 扫描164份已跟踪或新增Markdown，检查2005处本地链接目标，无缺失；57处外部链接和3处锚点未在本次链接检查中验证。
- 核对原推荐验收记录中的9个代码/测试文件及知识、策略文件，共11项SHA-256全部匹配；未修改旧收据。
- 重建 `learning/output/index.html` 及清单；执行 `python3 scripts/check.py --scope learning`，10项学习Python、12项知识和6项JavaScript测试全部通过。
- 冒烟执行质量评审页列出的4个文本报告命令，均返回0并生成非空报告；这只证明命令可用，不是报告质量评审。
- `git diff --check` 通过。本轮未重跑全量工程测试、浏览器验收或游戏客户端核验；下方242项是上一轮记录。

生成的学习页面仍独立维护学习任务，不将M阶段或流程计划计为个人学习完成。

## 本地推荐实现与证据归属（2026-10-11）

实现位于本地 `feat/lineup-contracts / 47b8f7f582c6ca81de8baf53fbf0b6cf01082983`，
未推送或合并。该实现上一轮运行的统一检查为214项工程、10项学习Python、12项知识、
6项JavaScript测试，共242项，另有Ruff、demo/doctor、安装入口和依赖检查。
结果及文件身份见[固定验收记录](acceptance/lineup-2026-10-11.json)；本次文档维护不冒充重新执行全量工程测试。

该收据的 `base_commit=112056a…` 是验收时未提交改动的父提交；逐文件哈希对应最终
`47b8f7f`，应同时检查文件身份，不能仅凭base_commit认为当时只有契约实现。
6个已运行案例属于开发回归；HTML生成与转义已检查，浏览器视觉检查、客户端机制核验和
独立推荐质量评估尚未完成。下一阶段出口以[质量评审流程](recommendation-quality-review.md)为准。

本日只读核对：远端main为 `c6a5e1ff5eaa597d6c68567ef00f3acc973a64c9`；
[PR #6](https://github.com/xrfc/dota2-timing/pull/6)仍开放，base为main，head为
`f4feae798d7d660755c37f1f192dbaf652f4e5a3`（`docs/741f-development-mainline`）。
其[检查](https://github.com/xrfc/dota2-timing/actions/runs/38065310259)成功，
但对象是该文档PR，不包含本地推荐器，不能用作本地提交的远程CI证明。

推荐入口复现见[使用说明](lineup-recommendation.md)；以下按日期保留原基础设施证据。

## 知识迁入与冷启动候选检查（2026-10-10）

本轮检出基线 `d0be282`；以下属于迁移后的本地检查，不冒充远端 CI 或真实语义核验：

- 统一检查通过：122 项工程 pytest、10 项学习生成器测试、12 项知识边界测试、6 项 JavaScript 测试；Ruff 检查和格式检查通过。
- 127 位英雄、734 个技能、中英文详情共254份；原始来源与迁移前工作稿逐字节一致；候选导出734条，均未准入训练。
- 迁移后的事件脚本使用显式外部路径重新执行，18 项核对通过；读取保存的 Gem JSON，不重解析二进制，也不覆盖已提交的历史结果。
- 已初始化的空临时工作区 doctor 通过，验证比赛数为0；这不是八场回放审计。
- 学习页面重新生成；相对路径检查通过。精确计数和来源范围见[本轮记录](../knowledge/maintenance-verification.json)。

本轮改动不触碰新比赛采集／固定回放回归的配置触发路径。远端合并结果与 CI 以本轮 [PR #5](https://github.com/xrfc/dota2-timing/pull/5) 及精确提交的 Actions 为准；知识说明和训练用途见[冷启动文档](knowledge-cold-start.md)。

## 历史主干验证（2026-10-09）

代码基线：[main / 725f35c](https://github.com/xrfc/dota2-timing/commit/725f35c25d74243a8ca52b17e7956107fd9dfa40)。PR #2 → #1 → [#3](https://github.com/xrfc/dota2-timing/pull/3) 依次合并，主干文件树与已验证的修复提交 `942ebfd` 一致；包版本仍为 0.4.0。

| 验证 | 结果与证据 | 边界 |
|---|---|---|
| 本地完整检查 | `python scripts/check.py`：122 项 pytest、10 项学习 Python、6 项 JS 全通过，Ruff 检查/格式通过 | 测试中的训练器是协议桩，不是实际模型 |
| 本地工作区 | doctor 检查 6 场 synthetic 比赛通过；4/1/1 观察快照，无模型或训练运行 | 合成闭环，不证明真实语义 |
| main 工程 CI | [37926671655](https://github.com/xrfc/dota2-timing/actions/runs/37926671655)：Linux Python 3.11/3.12、Chromium 浏览器检查、Windows portable 全通过 | Windows 不含真实 Gem 解析 |
| main 保存回放回归 | [37926671611](https://github.com/xrfc/dota2-timing/actions/runs/37926671611) 成功并保存回归制品 | 复用原 raw 导出，不是二进制重解析；绿色不解除训练 held |
| 固定证据留存 | 4 个原始制品 SHA-256/大小/ZIP CRC，8 场 demo 与 raw 哈希核验通过；8 场保存结果通过新身份校验 | 本地副本，不是异机备份；[留存清单](acceptance/7.41f-2026-10-06-preservation.json) |
| 合并触发的新比赛采集 | [37926671670](https://github.com/xrfc/dota2-timing/actions/runs/37926671670) 已主动取消 | 不属于本次分支整合验收，不用其结果代替固定样本 |

缓存修复先增加回归用例，最初 12 项中的 10 项在修复前失败；最终新增 18 项检查，覆盖 normalized 改动、清单缺失/旧版本、来源返回、跨玩家引用及合法/伪造英雄别名。更广的来源合并、迁移、资源管理并未因此完成。

真实数据仍为原固定批次 3 场机械审计通过、5 场隔离，完整训练准入保持 held；游戏画面对照和实际模型未完成。下一步是当前 main 对八场原 demo 在新工作区重解析并比较，再进行人工语义核验。以下 47、66、75、87 等数量及旧环境描述仅属于其注明日期的历史验证，不能当作当前结果。

## 1. 历史基线证据

| 层级 | 已有结果 | 结论范围 |
|---|---|---|
| 工程测试 | 全量 47 项通过，其中工作流 22 项 | 测试覆盖的契约、失败路径与文件操作通过 |
| 静态检查 | Ruff check、format --check 通过 | 风格与静态规则通过 |
| Linux CI | Python 3.11 / 3.12，安装 dev + replay，pytest、两个报告路径及 doctor 通过 | 这些环境可安装并运行现有测试/合成示例 |
| Windows CI | Python 3.12，安装 dev，工作流测试和 demo 通过 | 不含真实 Gem 回放解析或 GPU |
| 安装产物 | 本地 wheel 和 CLI 冒烟已通过 | 包入口可运行 |
| 历史真实回放 | v0.2 的 8822520406：10 玩家、362 购买事件及引用核对 | 历史购买解析证据，非本次重新解析 |
| 新位置/经济语义 | 尚未完成真实对照 | 不宣称新时序已通过真实数据验收 |
| 模型效果 | 尚无模型和独立评估 | 不报告准确率、胜率或决策改善 |

工程基线：[364d9ad](https://github.com/xrfc/dota2-item-timing/commit/364d9adf07373e925c9d420b5804403f866c432e)，[成功 CI](https://github.com/xrfc/dota2-item-timing/actions/runs/36997970952)。这是原基础设施基线的验证记录；后续修改的验证单独列出。

2026-10-02 文档核验：14 份 Markdown、99 个仓库相对链接、7 个 JSON 契约示例通过检查；24 次 CLI 调用通过，覆盖帮助、重复 demo、doctor/status、数据集构建、JSON 导入/去重/标注/事实复盘和旧报告入口。检查在临时工作区使用现有 Python 依赖执行，没有重新安装 Gem 或解析真实 demo。当时运行代码与上述基线一致。

2026-10-03 仓库整理核验：共享存储模块迁移后，工程 47 项测试及 Ruff 检查通过；学习生成器 10 项标准库测试和教学/个人记录规则 6 项 JavaScript 测试通过。所有当前 Markdown 相对链接与组件源码路径存在，正式包不包含学习代码。学习测试详见 [learning/](../learning/README.md)；该次云端环境禁止浏览器所需的进程通信，本地未完成真实浏览器核验；独立 Chromium 检查由 Ubuntu CI 执行，其结果以当次工作流为准。

## 2. 开发者复现命令

仓库根目录，Python 3.11+：

```bash
python scripts/bootstrap.py --replay --data --dev
python scripts/check.py
.venv/bin/python -m dota_items.cli report examples/match.synthetic.json --player-slot 0 --output reports/smoke
python coach.py --workspace coach-workspace/validation demo
python coach.py --workspace coach-workspace/validation doctor
python coach.py --workspace coach-workspace/validation status
```

Windows 的解释器路径为 `.venv/Scripts/python.exe`。只核对 JSON 工作流可省略 --replay；真实 demo 测试另需 Gem 和合法可用的回放文件。

期望结果：pytest 无失败；demo 的 dataset.split_matches 为 train=4、validation=1、test=1，report 路径存在，doctor.ok 为 true。重复 demo 应复用相同数据集 ID 并生成新的报告。实际源码与 CI 配置发生变化时，以当次检查为准。

## 3. 自动测试覆盖

| 测试文件 | 主要覆盖 | 没有证明的内容 |
|---|---|---|
| [test_pipeline.py](../tests/test_pipeline.py) | 首次购买、重复/赛前事件、缺失与非法值、HTML 转义、事实指纹 | 装备实际可用时间、统计建议质量 |
| [test_source.py](../tests/test_source.py) | 原响应缓存、错误 match_id、重试等待、错误不暴露 key | OpenDota 实时可用性和缓存完整性策略 |
| [test_replay_ingestion.py](../tests/test_replay_ingestion.py) | 压缩/头部/zip、购买适配、索引、缓存、批次继续 | 全补丁的真实 Gem 语义与解析性能 |
| [test_coach_workflow.py](../tests/test_coach_workflow.py) | 合成闭环、标签/筛选/比赛划分、去重冲突、搬迁/损坏、写锁、时序与证据、训练/登记/预测协议、超时/失败、未来引用拒绝 | 真正训练、全流程故障恢复、模型内部无未来泄漏 |

新增工程测试范围：

- [推荐契约](../tests/test_recommendation_contracts.py)及[推荐引擎](../tests/test_recommendation_engine.py)：输入与引用、支持范围、阵容替换、知识损坏、离线运行、报告转义；不证明独立推荐质量。
- [缓存与身份](../tests/test_cache_identity.py)：双输出完整性、热缓存来源、新 catalog 追踪、raw 玩家与别名绑定。
- [数据准备](../tests/test_data_preparation.py)：清洗、缺失与任务 mask、样本快照和 train-only 预处理。
- [真实验收](../tests/test_real_acceptance.py)：采集/审计规则与隔离；不能替代独立游戏画面对照。
- [观察上下文](../tests/test_observer_context.py)：上下文引用、可见性与截止时间边界。
- [训练准入](../tests/test_training_admission.py)：默认 held、样本/玩家/特征/任务绑定及拒绝路径。

模型测试通过临时脚本生成受控产物和预测，仅用于验证协议。没有深度学习训练，也不能把接口桩指标用于报告效果。当前自动测试不能替代真实 demo 的固定回归集。

## 4. 真实回放验收矩阵

每个样本至少记录原文件/demo/raw/normalized 哈希、parser/adapter/代码版本、补丁、平台、角色来源、核验记录。此矩阵区分“有导出”与“已人工确认语义”：

| 能力 | 当前状态 | 所需证据 |
|---|---|---|
| 购买 key/tick/引用 | 8 场 raw 引用审计；一场 346 条与 OpenDota 完全一致 | 其他比赛事件对照和人工游戏事件核验 |
| 购买漏检/合成/送达 | 未完成 | 独立人工事件集合，误检/漏检分母与语义分类 |
| 暂停感知时钟 | 真实导出与 Gem 转换一致；发现暂停边界状态冲突 | 暂停前/中/后的游戏画面核验及冲突处理规则 |
| 位置与坐标语义 | 导出/受控测试通过；真实待验 | 坐标、时间、死亡/复活与采样覆盖对照 |
| gold / net_worth / 补刀反补 / xp_progress | 已有真实分钟对照，存在数值差异与 XP 语义冲突 | 采样边界、游戏 UI、XP 语义及缺失片段 |
| 截断/不完整回放 | 部分提示；资格规则未实现 | 完整/缺失/截断样本和训练排除结果 |
| 跨补丁/平台 Gem 能力 | 未形成矩阵 | 精确版本和范围逐项记录 |
| 真实模型复盘 | 未实现 | 独立评估、错误案例与适用范围 |

模板见[操作指南](workflow.md)。先选择有权使用的少量固定回放发现问题，再扩样本；“看了 20 条没有异常”不能作为总体准确率或完整性结论。

## 5. 交付验收

2026-10-03 新增的数据准备学习任务见 [L01–L12](../learning/docs/roadmap.md)，逐场/逐样本的正反例要求见[开发流程验收矩阵](../learning/docs/development-workflow.md)。这些是学习任务的完成条件，不包含在历史 47 项或当前 122 项工程测试通过的声明中；填写模板也不代表执行了验收。

### 当前基础设施交付

- 快速开始在干净环境能复现，输出明确标为 synthetic。
- 导入失败保留逐文件结果，重复比赛不增加新工作区逻辑样本数。
- 固定数据集保持比赛级 split 与文件指纹；修改源标签不改变旧快照。
- 训练/预测未实现时模板失败并说明原因；不能伪造成功产物。
- 运行失败保留配置/日志，失败 run 不允许登记。
- 预测引用不得来自另一玩家、整局汇总或决策之后。
- 文档标明 doctor、旧缓存和模型适用性检查的边界。

### 下一轮可靠性出口

还需完成：真实字段验收、质量覆盖与完整性状态、完整来源/环境清单、解析限额、故障注入、陈旧任务识别、备份恢复演练。细化任务见 D01–D11、V01–V04。

### 模型阶段出口

定义任务和数据窗口后，保存同一快照上的基线比较、独立测试、校准/缺失子组表现和按比赛计算的不确定性。模型产物登记成功不能代替这一出口。

## 6. 文档和变更检查

纯文档变更核对以下内容即可，不为文字增加镜像实现的测试：

1. 所有仓库相对链接和代码路径存在；历史外部链接明确版本。
2. 非占位命令在临时工作区运行，预期输出字段与退出码正确。
3. JSON 格式示例与 Pydantic 契约或导入校验器一致。
4. 标清真实数据、适配器路径、dataset/run/model ID 等必须替换的占位值。
5. 完成度、任务状态、接口版本、CI 证据保持一致；已知缺口不写成已实现。

运行行为变更时按相关风险增加有意义的正反例测试，并执行项目要求的静态/自动检查。数据/schema 变化需说明迁移与回退；提交到开发分支，不把 CI 通过等同自动发布或合并。


## 2026-10-22：整局实验编排层结构整理

用户确认本轮仅一个执行者，串行完成跨模块整理；未安装依赖、未真实训练、未提交或推送。
当前入口及API见[实验层维护](experiment-maintenance.md)。旧CLI兼容，研究协议与历史产物不变。

- 最终全量：1043 pytest＋22学习/知识＋6 JS＝1071项通过，Ruff及406文件格式检查通过。
- 前后865份源码／文档指纹一致；2014份旧输入／交接文件不变。
- 真实只读准入通过，training_executed=false，交接身份不变。
- 首轮既存采集测试格式问题已仅格式化修复，AST无语义差异；最终全量重跑退出码0。
- 日志与指纹：reports/experiment-refactor-2026-10-22/。验收后只补文档，不改源码；再查链接与代码指纹。

历史验收条目继续保留，不代表本轮结果。

## 2026-10-23 近期开发统一交付验收

用户已明确确认本轮统一整理全部近期改动、其他开发暂停，授权提交、推送和创建PR；不自动合并。
保持唯一目录、feat/purchase-data-prep及现有.venv，没有切分支、安装依赖、重采或重训。

- `.venv/bin/python scripts/check.py`退出0：1096项pytest工程测试、10项学习unittest、12项知识unittest、6项JavaScript测试，共1124项通过。
- Ruff check通过；430个Python文件format --check通过；JavaScript语法检查通过。
- 919个tracked/untracked交付范围文件在全量检查前后SHA-256一致，集合无变化；排除本地memory和ignored产物。
- 6份本轮入口/主文档共81个相对路径目标存在；未穷尽验证所有锚点和外链。历史归档5份字节哈希与manifest一致。
- 录像上一轮70项专项属于本次工程套件覆盖，不再与1124重复相加。真实模型实验结果是既有证据，本次未重跑真实训练。

本地验收日志和指纹：`reports/github-delivery-2026-10-23/{check.log,pre-check.json,post-check.json}`，不上传真实数据或本地运行制品。
全量检查结束后仅追加本验收文字及日期摘要链接，不改受测代码；提交前复查受测代码指纹和diff空白检查。

本轮更新内容见[近期摘要](archive/history/recent-progress-2026-10-23.md)。GitHub提交目标为`xrfc/dota2-timing`的
`feat/purchase-data-prep`，PR面向`main`，包含此前未合入main的开发提交。实际提交SHA、PR及CI状态以GitHub为准；本地通过不冒称远端CI已通过。
保留旧PR #6，不自动关闭/合并；data/reports链接是本地证据路径，在GitHub可能不可访问。

## 2026-10-26 结构导航、近期功能与PR统一交付

用户本轮明确确认其他开发者暂停写入，由当前执行者统一整理、全量验收、提交推送并更新既有PR #7；不自动合并。没有切分支、创建worktree、安装依赖、真实训练或执行新采集。

### 整理范围

- 根README替换历史状态堆叠，原文逐字节保存在`docs/archive/2026-10-26/`，附SHA-256。
- docs索引覆盖全部非归档Markdown，scripts导航覆盖全部Python入口；保留旧文件/CLI路径，不移动冻结指纹绑定的源码或制品。
- 同步三份主文档、结构/贡献指南和CHANGELOG，区分前瞻采集已冻结但等待窗口、模型原型已实现但推荐质量未证实、13场录像完成限定对齐但未获训练准入。
- 纳入近期未提交的评估审计/采集入口、阵容分析/A-B原型及测试、录像扩量/通道导出/大文件恢复/地标和tick对齐。两个阵容测试归入modeling scope；本地memory加入忽略，不发布。

### 本地实测

- `.venv/bin/python scripts/check.py`退出0：**1205 pytest + 10学习 + 12知识 + 6 JS = 1233项通过**，本地无跳过。
- Ruff check通过；462个Python文件format --check通过；JS语法检查通过。
- 955份tracked及可发布untracked文件在全量检查前后集合和SHA-256完全一致。
- 全仓230份Markdown路径审计：2358个仓库链接目标、32个本地制品链接存在；8份归档文档按原文基址豁免，6份历史原文哈希一致。外链和锚点未穷尽检查，不称所有文档语义均获认证。
- 阵容原型部分测试需要私有本地冻结模型，CI干净克隆将跳过相关项；当地真实制品验证不冒充远端等量覆盖。其他合成推理/契约测试继续保留。
- 检查后仅追加本验收文字，再复核文档路径与受测代码哈希；没有修改受测源码。

日志和前后指纹：`reports/github-delivery-2026-10-26/`。data/reports、原始录像、玩家明细、模型、环境和memory不上传；这些本地证据链接不能在GitHub直接打开。

PR目标：[现有PR #7](https://github.com/xrfc/dota2-timing/pull/7)，`feat/purchase-data-prep` → `main`。PR仍包含此前未合入main的开发提交，不只本轮整理；本地通过不代表最新提交的远端CI已通过。提交SHA、推送与CI终态以GitHub实际状态为准，不关闭旧PR #6、不自动合并。

## 2026-10-27 决策证据与案例原型串行集成

用户已确认其他开发者停写，指定当前执行者负责本轮集成与验收；不含提交、推送、合并、新训练或采集。

- 合入原回放器死亡/死亡过渡/隐藏/未知/缺测分类，保留旧API聚合与绘图阈值；补页面采样点计数回归。
- 交付三场五个时点的只读证据及人工建议卡，后续采样单独请求；条件性激进不满足核实门槛则不立即执行。
- 共享文档及统一Node检查串行接入；此前未提交工作保留，没有改写v1/v2历史案例包。
- 统一检查使用既有`.venv/bin/python scripts/check.py`。本轮终态、逐套结果、受测tracked/untracked交付文件前后集合与SHA-256、冻结输入及案例包保护、真实HTTP和案例兼容核验统一见`reports/decision-review-acceptance-2026-10-27-v1/`，以`acceptance.json`为准；无通过收据不把专项升级为全量。
- 真实浏览器视觉/点击验收仍被导航策略阻塞，HTTP/DOM桩不能替代；游戏语义评审、COACH-03任务冻结、新模型和独立复盘质量未完成。

操作及字段边界见[本轮数据侧交付](data-decision-cases-2026-10-27.md)。此记录在全量检查前写入并纳入指纹，不在验收后改写受测文档。

## 2026-10-27 字段清单、增强两例与训练草案

用户授权按建议交付三项成果，沿用本轮单执行者串行开发与停写验收。复用旧来源与封存包，新输出独立版本；不采集、不重解析、不训练、不生成标签或改split。新增来源投影/生产器及专项回归，页面增加兼容的行动比较和单英雄筛选，文档同步。

统一工程检查、前后tracked/untracked指纹、旧案例与raw保护、两例原decision_input兼容、事件截止/隐藏眼雾/未来端点隔离和真实HTTP记录见`reports/decision-enhanced-acceptance-2026-10-27-v1/acceptance.json`及同目录日志；以终态收据为准，文档先于全量窗口写入。浏览器视觉/点击仍未认证，HTTP/DOM不代替游戏语义验收。

交付入口：[字段可用性](decision-field-readiness-2026-10-27.md)、[研究任务草案](archive/history/decision-training-task-draft-2026-10-27.md)。未提交、推送、安装依赖或远端合并。

## 2026-10-27 血蓝/CD/TP最小提取与状态卡

用户授权按建议开发并维护全部相关文档。单执行者先冻结原两场录像/兼容解析器/源码哈希，再独立完整读取并各留3条指定状态，后样本仅核对；不联网、不修改.venv/旧capture2/缓存/标签/split，不训练/提交/推送。原当前输入与历史后续包保留。

新状态卡/source探针与API/命令/主文档/协作边界/准入同步后，冻结源码文档运行统一检查。真实采样收据、前后输入/源码保护、原决策输入兼容、HTTP、链接及全量终态统一见reports/decision-state-acceptance-2026-10-27-v1/acceptance.json；以终态为准，不预报通过。mana单位、完整施放/路径/收益和浏览器视觉仍未独立认证。详见[状态卡交付](decision-state-card-2026-10-27.md)。此条在验收前写入并纳入指纹。

## 2026-10-27地图点选与英雄集中状态面板

本轮仅重组评审页既有数据，保护封存包/原输入/after与来源字节；使用当前任务单执行者停写窗口。交互回归覆盖缩放命中、过滤、无坐标名单、身份与tick连接、历史清空/恢复、切案例重置、后续隔离及无隐式请求。全量、真实案例逐英雄状态、HTTP、文档链接、前后全部源码与旧证据指纹见`reports/decision-hero-inspector-acceptance-2026-10-27-v1/acceptance.json`，以终态为准。浏览器视觉未验证，不将DOM桩作为真实渲染证据。详见[集中面板](decision-comparison-2026-10-27.md#地图选中英雄与集中状态面板2026-10-27)。

## 2026-10-28架构与任务整理验收

用户取消其他开发者停写确认前置要求；AGENTS、协作协议和当前引用已同步，实际冲突检查与既有改动保护不变。审查范围、处置与未解决债务见[审查报告](archive/history/architecture-review-2026-10-28.md)。

- 统一入口`.venv/bin/python scripts/check.py`最终退出0：Ruff通过、503文件格式通过；1327 pytest、10学习Python、12知识Python、6学习JS、5回放UI逻辑、11决策UI逻辑通过，共1371项。
- 架构/维护/检查范围专项33项通过，包含在全量中，不重复计数。首次直接pytest因缺PYTHONPATH收集失败；补`PYTHONPATH=src`后通过，统一入口本身已处理该环境问题。
- 首轮统一检查仅因教学文档代码块格式返回1；只格式化该文档后完整重跑，不将首轮报告成全绿。
- 最终检查前后988个输入指纹一致，含未跟踪源码/测试；本段为验收后文档记录追加，不修改受测代码。
- 五份主审查/导航文档159个本地链接目标存在；未做全库锚点校验。`git diff --check`通过。
- 日志与收据：`reports/architecture-review-2026-10-28/check-final.log`、`acceptance.json`、`final-before.json`、`final-after.json`。
- 未做浏览器视觉验收、真实训练、新采集、依赖安装、提交或推送。既有业务脚本下沉和修复资源接入是后续工作，不冒称本轮完成。

## 一次性适配的验收边界

仅按[两步决定](decisions/2026-12-15-carry-public-progression.md)作一次本机核验，范围和恢复边界见[主题总结](carry-transition.md#一次受限的真实覆盖核验)。公开入口仍只接收空输入与合成输入。适配分开验证签收的来源引用、有序开发名单、注册表与十槽、双遍校时、窗口摘要、受限投影及发布。窗口外只用获准的身份、校时和完整性字段。死亡弱问题核相邻生命状态，未把 DEATH 回执当作已归属的死亡。禁止使用魔法值或将未知值补零。

- 在本机用 140 项乱序假名单及 002 独立预期复验。身份阶段 10 组扰动均拒绝，预登记的三个窗口摘要与此前冻结值逐项相同。另验系统限制对新进程、额外写入、超额和超时的拒绝。统计阶段 17 组故障输出均为零字节，包括前两份已测后第三份摘要不符、执行中超时、错序、过期、计数与分母冲突。正常组与 002 逐顺位及总计核对。最终入口拒绝宽权限、硬链接、过期和已有输出四种情况，正常一组通过。受限读入及资源相关五文件 249 项重跑通过。
- Linux 下先限定亲和核、进程数、CPU、实时时限、文件尺寸和崩溃转储，独占创建隔离输出，Landlock 拒绝另开写入。第一步外层 shell 的掩码命令写错并有警告，内部读取前已设置 077 且核对了目录 0700 和文件 0600，没有重试。两步从同一预算扣减。发布前后分别核固定结构、数字类型、顺位与合计、各项分母、无来源及无逐条内容。真实入口未发布，匿名核验结果不进入版本库。一次授权不能作为复跑许可。
- 后续可独立复跑 `.venv/bin/python -m pytest -q tests/test_decision_{pilot,pilot_boundary,inventory}.py tests/test_transition_{player,resources}.py` 与合成报告。复验后仅清除本次新凭据，不复制原件、不定时清理或自动续期。

**另批的清单核对。** 仅对虚构的绑定清单做了顺序与倒排两个正例、缺失与不完整两个对照、11 个错误输入，另验证了读取前超时和禁止写入。实际只核了一次原序首场，限单进程五分钟。仅用原序、绑定回执、首场准备清单及版本，未取得可继续查证的原生字段清单，已停止。没有新建真实留档。不得据此打开捕获、事件或录像。后续须看[单独的研究决定](carry-motion.md#需要重新解析时的最小方案)。

## 六段公开练习验收

**范围。** 连同 [#168](https://github.com/xrfc/dota2-timing/pull/168) 的 `1af633d` 实现，在 `58c7239` 先登记练习与手写表，再验证[六个可操作问题](carry-integration.md#六段练习逐题核对)。只用仓库中的程序和公开合成输入。默认中心不依赖个人资料。第二版证据检查仍按[原流程](#中心第二版证据验收)复跑，旧报告不覆写。各组有重合，不能加成一次验收。

**分阶段结果与首次失败。**

- 开局、一刀、整波。首组 13 通过、2 失败，分别查到漏掉首次露头和站位关联错兵批。修后 15 项通过。票据与旧入口组合 121 项通过。邻题手算首轮 30 通过、1 失败，406 号场已死的 342 号兵出现在下一题。改为依据当前幸存名单取目标并保留可核的露头时刻。另有 3 个下界反例，营地已知时间 42 回到 34、传送通道只过 118/120 个模拟步、没有传送的回防者 6 秒要走约 12390 单位。分别重建缺口、改正指令与通道的先后、改从己方高地附近起步。逐题独立核算 44 项通过。
- 离开安全路。先以原 PracticeBook 复验 20 个相邻起点。第一批桥接变体 11 组中的 9 组检出问题，涉及回到原站的确认时刻、500 与 700 距离边缘和换代。补核再次进入营地、双目标、换序、缺伤害和过期时钟，分趟与原来源组合 91 项通过。新增协议的几何只含 9 号营，额外来源几何拒收，原双营题另验。
- 发育支援与推进回守。两处支援均分开核传送、到场、参与和实收。后期另核撤离与死亡，已死的预排起点保留。记录 1143 秒暂停前后模拟时钟差 30、包时钟差 120，不能拿包号直接折秒。伤害在 +8 秒又 4 步发生，+10 秒又 4 步才确认，不计入 8 秒结果。要证明还在交战，另需无更早终止的依据。来源专项首轮 30 项失败，补齐错题指令、缺发次、提前封口及生命段检查后，专项组合 189 项通过。
- 评估。先运行预登记协议，再读独立手写表。[结果](carry-integration.md#先锁问题再看结果)保留两个输给简单方法的比较。排序与评分专项 46 项通过，含小型问题穷举。曾能在评分函数返回后改写明细预判和窗口金额而保留旧摘要，改为对整份后窗上锁并在返回前复核。正式命令和隔离专项 19 项通过。
- 页面。首次五轮暴露滚动条计宽误差、键盘原生控件与首页等待、定位选择器和仅中断时缺证文案问题。第六轮专用 Chrome 在 1440×960、1280×900 键盘和 768×1024、390×844、320×740 模拟触控各实走六题、两处复习、空场、重点与总结、断连恢复。3 项通过，保存 135 张图，抽看桌面和窄屏。没有真机验收。

**交叉复核。** 在同一套题继续构造反例，不据已知得分改阈值。以下均是公开合成证据。

| 怎么破坏输入 | 最初会发生什么 | 修正与复验 |
|---|---|---|
| 同帧调整两只敌兵的记录顺序，换阵营、重复致死，或在先前露头后转入战争迷雾 | 首轮 24 项有 21 项失败。可能按首条挑错兵或丢掉已知位置 | 先找出同一时刻交汇的全部合法兵对，再按实体身份比较距离。不同兵独立判定，观察中断不凭空产生新身份。第二轮 28 项通过 |
| 支援落点、出手目标、阻断、指令顺序及过窗回执只改一项 | 早先能由首条指令代替真正相关操作。列表有时只列施法，19:01 的对照会回到 19:00 | 52 个原始变体、全部十场各自核对 Python 与 JS。补齐题内指令、定位和异步切题。行动条件另经 75 个定向断言和 160 × 13 个选项检查。双人换路原有 8 项缺历史位置，补齐后均通过 |
| 一只兵多付一笔，改写第二笔的地点、兵批或先后，或让它晚一个模拟步确认 | 7 个正面误判。只改金额合计和账本再送评估，另有 4 种仍能通过。只改生产端后有 3 项失败，更新独立核对后一度还有 2 项失败 | 同目标先核所有已知回执，再核地点、时间和兵批。只见金额不足以确认同一发的唯一归属。指令、回执与完整性记录都能点回。补齐了过窗与死亡前后两种有效对照。新题组合 390 项通过 |
| 换掉首看单位类型或兵批，同一时刻混入同索引不同代的射击记录，越出浏览器接受的数值范围 | 反例与对照首轮 25 失败、98 通过。仅摘要一致仍可误收 | [首看投影](../src/dota_items/data/decision_match_state.py)和浏览器按可见目标的类型、代次、兵批和阵营核对。重叠视野、同帧冲突、两阵营均验。新题专项最终 413 项通过 |

**验收命令。** 在仓库根目录使用现有环境，沿用[原专项和公开命令](#一号位证据与连续行为复验)。服务由一个执行者管，回环调试端口和截图目录只给浏览器专项。先跑原组合，再跑附加检查。普通无端口的测试不能充当浏览器验收。

```bash
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY all_proxy
export NO_PROXY='*' no_proxy='*'
.venv/bin/python -m pip check
.venv/bin/python -m pytest -q tests/test_decision_*.py tests/test_transition_*.py tests/test_attack_arrival_v2.py tests/test_architecture.py
.venv/bin/python -B -S scripts/review_casebook.py evidence-audit
.venv/bin/python -B -S scripts/review_casebook.py match-audit
.venv/bin/python -B -S scripts/review_casebook.py match-audit --details
.venv/bin/python -B -S tests/test_decision_public_delivery.py
# 另给下面两组设置各自专用的 DECISION_TEST_CDP_PORT 和 DECISION_TEST_SCREENSHOTS
.venv/bin/python -m pytest -q -s tests/test_decision_{stream,center,center_service,browser,service,counterexamples}.py tests/test_casebook_viewer.py tests/test_decision_match_service.py::test_continuous_browser_when_enabled
.venv/bin/python -m pytest -q -s tests/test_decision_{sufficiency,target_identity,continuous_motion,match_service,match_privacy}.py
unset DECISION_TEST_CDP_PORT DECISION_TEST_SCREENSHOTS
git diff --check
# 两次工作区、索引、HEAD 和文件指纹核对之间单独运行
.venv/bin/python scripts/check.py --scope all
```

**实测交付。** 代码 `cfe29e0` 的[固定报告](acceptance/decision-progression-001.json)和[验收清单](acceptance/decision-progression-20261215-001/manifest.json)分开登记。清单列出 132 个源码、界面和测试文件，三份输入，两条命令的输出摘要。每个文件与提交内容复核，重算时简表按字节、明细按 SHA-256 核对。报告、架构与任务约束组合 87 项通过。

- 首次计算与定稿相比，开局补了此前两人的站位，观察摘要和 160 个身份随之更新。后窗新增整批摘要。支援参与的 32 项与 4 个错题、逐发收款的 35 项与 2 个错题增加了完整性依据。各层成绩、选例和预排未变。预判 74/116，低于同题固定肯定 78/116。前五 22/43，低于均匀 25/43。未将失败改成达标。
- 与 `27f5696` 对比，原连续练习 900 个起点逐条一致，无新增、消失或改变。原十一份输出里十份按字节不变，单点仅中心投影版本更新。两份附件的 Python 与 JS 观察值保存在本机，不作为公开测试的依赖。`verify_carry_public.py` 的三种运行使用现有环境，不加 `-S`。
- 只含 565 个公开文件的副本包括源码、脚本、标准库验收和三份登记。`-B -S` 启动命令行服务器，临时端口验证了三个目录。另以 HTTP 逐层核对 13、900、160 个起点的观察、指令和结果，15 场各自核对重点与总结，展示分别为 7、10、43。新题的每个起点都与相应总结依据一致。十一份合成输出逐字节等于原检出。服务结束后副本无新增、改动或留存的监听。
- Chrome 158 原组合 179 项通过，147.34 秒，含原单点 816×920、900 个连续起点、3583 个异常连续投影、314 个异常单点投影、3367 次链接核查、120 次额外运动端点点击及独立变体的 96 次链接核查。附加组 93 项通过，55.34 秒。五个尺寸各走完六题、两处复习和 38 次操作或结果定位，另核空场、跳回、总结、换场、刷新、前进后退、断连与恢复。4 类迟到、8 类错误响应和 5 组只改未来的对照均通过，检查首看文本、顺序、业务字段、地图和完整无障碍树。
- `release-center` 和 `release-match` 各留 274 和 160 张图及其摘要。抽看桌面、816、390、320 宽度的地图、换线、收款、回撤和总结。键盘和模拟触控均用临时配置，两个调试端口皆已关闭。浏览器未能枚举 IndexedDB，监测到零次尝试打开，不能据此声称枚举成功。没有在真机或非 Chromium 浏览器验收。

**独立复算。** 在仓库根使用 Bash，沿用上文代理设置，另建本机目录，不改 Git 工作区与已有验收件。脚本通过相对路径找随附的输入。归档中的 `src/dota_items` 覆盖服务、前端及标准库依赖。以下命令不依赖仓库内的报告目录内容。使用[跨平台补修](#公开命令在-windows-与-wsl-的复验)的 `3faba71`。复现第一版时可将提交换成 `cfe29e0`，该版的合成捕获复算需要 Unix 文件锁模块。

```bash
set -euo pipefail
root="$PWD"
mkdir -p "$root/reports"
copy=$(mktemp -d "$root/reports/decision-public.XXXXXXXX")
git archive 3faba71 src/dota_items scripts/review_casebook.py tests/test_decision_public_delivery.py \
  docs/acceptance/decision-{continuous-reference,progression-plan,progression-reference}-001.json \
  | tar -x -C "$copy"
(
  set -euo pipefail
  cd "$copy"
  export PYTHONPATH=src
  "$root/.venv/bin/python" -B -S tests/test_decision_public_delivery.py
  for command in center-audit continuous-audit continuous-trace feasibility-empty feasibility-synthetic evidence-audit match-audit
  do
    "$root/.venv/bin/python" -B -S scripts/review_casebook.py "$command" | sha256sum
    case "$command" in
      continuous-trace|feasibility-empty|feasibility-synthetic|match-audit)
        "$root/.venv/bin/python" -B -S scripts/review_casebook.py "$command" --details | sha256sum ;;
    esac
  done
)
```

**串行验收。** `pip check` 通过。前述决策、过渡期、攻击到达和架构组合再加 `tests/test_docs_links.py tests/test_task_contracts.py`，共 1504 项通过，112.03 秒。普通 pytest 未指定浏览器端口，浏览器以独立实测为准。整库在代码、测试和本文档齐备后单独运行。前后分别记录 HEAD、分支、状态、索引和全部跟踪及未忽略的未跟踪文件摘要。按相同提交查功能分支交付回执及本机 `progression-full/` 的前后清单与日志，文件漂移时不接受该次结果。

**启动示例复验。** `bc6355c` 首轮整库 pytest 有 9658 项通过、1 项失败。文档在解释器和脚本之间插入了标准库复验用的 `-B -S`，不符合入口命令检查。单跑 `tests/test_carry_command_examples.py` 复现 1 失败、1 通过。将[首个启动示例](carry-integration.md#沿一局从接线走到回守)与 README 统一后，原测试 2 项通过。按原文在 18773 端口启动，三个目录各取到 13、900、160 个起点，两个本机档案入口均关闭，退出后没有监听。隔离验收仍使用 `-B -S`。首轮清单与日志在 `progression-full/`，重跑另存 `progression-full-b/`。

**恢复。** 工作站留证在未跟踪的 `reports/decision-longrun-20261215-02/`，各轮用不同文件，保留未通过日志。回退时在项目内新隔离目录用 `git archive 1af633d src scripts/review_casebook.py docs/acceptance/decision-continuous-reference-001.json` 导出配套旧版，仍可独立启动 `center` 与原报告。服务和页面不可混用不同检出，不能绕过摘要验证。

### 公开命令在 Windows 与 WSL 的复验

`c91c6cb` 的整库 pytest 9659 项通过，用时 547.92 秒，前后 10948 个文件和 Git 状态一致。unittest 两组分别 10、12 项，Node 19 组共 412 项通过。该提交的[分支检查](https://github.com/xrfc/dota2-timing/actions/runs/49496357171)和[草稿检查](https://github.com/xrfc/dota2-timing/actions/runs/49496408316)均通过。当时的 Windows 流程没有执行合成覆盖命令。

**实际失败。** 原包在 WSL 通过 11 份合成报告及全部 HTTP 检查。换到原生 Windows Python 3.12.0，服务、三个目录和前四份报告均可运行，`evidence-audit` 经 `decision_pilot` 导入了档案注册表，因缺少 Unix 的 `fcntl` 退出。随即在隔离进程中禁止导入档案模块和文件锁，连 `feasibility-empty` 也能复现。服务启动不能代替逐条命令复验。

**共用验证。** `3faba71` 将校时、前缀帧和槽位核对放入 [transition_validation](../src/dota_items/workflow/transition_validation.py)。原档案入口复用同一组函数，仍须认证原件。对比改动前后的函数语法树，除改用契约中的同值前缀常量外，三个函数的逻辑及其余十六个函数一致。[无档案回归](../tests/test_decision_public_delivery.py)固定空输入、合成明细与证据报告三个输出摘要。首轮专项中 494 项通过、1 项指出架构数量表未更新。按登记重算后 495 项通过。[现有工作流](../.github/workflows/ci.yml)的 Linux 整库检查包含这组回归。原生 Windows 的标准库测试在本机运行。当前推送凭据无权更新工作流，已从未推送的两个提交中撤回额外的 Windows 步骤，远端 Windows 作业仍按原范围执行。原来只有 Linux 或 WSL 支持的档案操作、训练入口和历史复核脚本均未扩大范围。

**版本与命令。** [002 清单](acceptance/decision-progression-20261215-002/manifest.json)登记 142 个源码、界面与测试文件，三份公开输入、七份固定输出和十一条命令的摘要。[001 清单](acceptance/decision-progression-20261215-001/manifest.json)仍绑定原代码。公开副本 566 个文件，所有十一种合成输出与第一版按字节一致。两份本机评审附件、原连续练习 900 个起点及三种 `verify_carry_public.py` 输出也同前一版。Windows 安装了 Python 3.12 时可在仓库根用 PowerShell 复验。

```powershell
$env:PYTHONPATH = "src"
py -3 -B -S tests/test_decision_public_delivery.py
py -3 -B -S scripts/review_casebook.py evidence-audit
py -3 -B -S scripts/review_casebook.py match-audit
```

**实际解压。** 从 `3faba71` 的公开副本收集这十一条命令和中心服务用到的模块、页面、入口、验收代码、三份登记，加上许可证、说明与摘要清单，共 102 个文件。包内没有原档案模块或受限资料。在空目录解压，以 WSL 系统 Python 3.12.3 和 Windows 本机 Python 3.12.0 各自禁用 site、启动服务、读取三个目录、核对 11 份字节摘要。再以 HTTP 实走 13、900、160 个起点的每一层，15 场各取重点与总结，展示分别为 7、10、43。每轮都验证服务退出和文件不变。首次包的 Windows 失败日志保留。

**实包页面。** 在 Windows 的独立进程启动同一份解压代码，用回环 Chrome 158 依次核对五档、六题、两处复习、空场、总结、迟到、异常和断连恢复，每档核查 38 个操作和证据链接。每轮有 155 张图与前述仓库版对应。首次补修后 150 张逐字节相同，按 `3faba71` 重新打包复验后 152 张相同。两轮的差异都只在模拟触控时最右边的四列滚动条像素。专属服务和浏览器均已关闭。原有 IndexedDB 枚举和真机限制仍在。

**示例检查。** 增加 PowerShell 代码块后，原测试会把它的结束标记当成新代码块的开头，误读正文，漏读下一段 Bash。组合首轮 74 项通过、1 项失败，另构造短文档复现。现在先匹配完整代码块，并分别核对两类参数。保留错误解释器的反例，四项入口测试都通过。[新进程和依赖边界的学习记录](../learning/docs/project-ml-notes.md#启动成功以后还要验什么)解释这两种核对的区别。

**再次集成。** 从上方 Bash 代码块实际执行 `git archive 3faba71`，重算十一条输出并与 002 清单核对，全部一致。组合使用上方 pytest 命令再加 `tests/test_docs_links.py tests/test_task_contracts.py tests/test_carry_command_examples.py`，1510 项通过，137.47 秒。`pip check` 通过。本机 `progression-full-c/` 是撤回额外工作流步骤之前的记录，pytest 9663 项通过，569.83 秒，前后 10950 个文件和 Git 状态一致。提交重新绑定后，复核了 002 清单的每个文件。本次交付的整库验收单独执行，见 [#169](https://github.com/xrfc/dota2-timing/pull/169) 和本机 `progression-full-d/` 的两份清单。专项、浏览器与整库的计数不能相加。

## 中心第二版证据验收

基线为 2026 年 12 月 15 日 `27f5696`，依赖未合并的 [#168](https://github.com/xrfc/dota2-timing/pull/168)。[最小反例及口径](carry-transition.md#能证明到哪一步)和[学习笔记](../learning/docs/project-ml-notes.md#什么时候缺了数据仍能回答问题)分别记录事实和推论。阶段只涉及合成输入、程序与公开汇总，无新增真实数据卡或模型卡。以下实测组有交集，分别记数。

- **首次失败。** 两组重复收款中线兵一组误触发，两个换代变体均误接。手写运动测试首轮 16 项失败、14 通过。表格交叉核查首轮在 302 的 7 与 6 处失败。合成读入新增专项初版 22 失败、2 通过，包含尚未实现的接口。另造帧迭代期间篡改回执，联合窗口能从 4 变为 0，改为读完窗口后重新核验并使用已核来源。保留原始失败日志。
- **重算。** 先跑[原命令](#一号位证据与连续行为复验)，再跑 `PYTHONPATH=src .venv/bin/python -B -S scripts/review_casebook.py evidence-audit`。见[代码、输入和输出指纹](acceptance/decision-evidence-20261215-001/manifest.json)。单点 `center-audit` 只有 `schema` 更新至 /2。[新报告](acceptance/decision-center-synthetic-002.json)与旧版并存。连续审计、两版追溯、四种捕获演练和三个 `verify_carry_public.py` 输出共十份逐字节相等。另从基线单独导出源码，对 900 起点的提示及来源、行为段、后续兵群、争夺、行程、估时和窗口金额逐项比较，无变化。未对已见参照调参。
- **专项。** Python 3.12.3、Node 24.22.1。证据、行程、中心、服务、占位、筛选与架构组合 245 项通过。合成读入及资源等组合 249 项通过。独立小账本按 12 个规则的各个证据路径分别移除一项，另有强规则正反例。相同秒的多个来源并存，重复标号与跨代回跳另核。
- **浏览器。** 独立回环 Chrome 158，原组合 176 项通过。900 起点、3583 次异常连续投影、314 次异常单点投影、3367 次原链接和 120 次额外运动端点点击。另有 16 个独立变体的 96 次检查。五档及单点 816 档，抽看 1440 和 390 宽截图。首组退出时关闭连接的脚本返回非零，核实专用进程和端口都已退出。WSL 临时配置有数据库锁警告，未依赖浏览器持久化。附加组首次 58 通过、1 失败。8 秒末值未知时首屏只给 30 秒的 +0，现另列 8 秒未知。补入五组收款及换代案例后，独立 Chrome 重跑下列三文件共 83 项通过，含 13 次事件定位。触控为模拟，未验证真机。

- **全仓首次检查。** `dab9b52` 有 9244 项通过、1 项失败。新增决定漏列入决定索引，已补链接。前后 10901 个文件指纹一致，首次检查留在 `full-phase1/`。修正后 `1af633d` 的串行整库检查在 `full-phase1b/` 通过，9245 项、424.11 秒，学习 10 项、知识 12 项、Node 19 组与 48 条地图路由通过，前后 10901 个文件指纹一致。
- **留证。** 本机 `reports/decision-longrun-20261215-02/` 保留 `before/`、`phase1-check/`、`chrome1/`、`chrome2/`、`chrome3/` 和各专项日志。截图及临时件不进入 Git。升级时服务和页面配套，不能混用 /1 旧投影。对照旧版用 `git archive 27f5696` 单独导出源码与原参照。按[计划](development-plan-2026-10-30.md#7-状态表唯一进度来源)继续公开六段练习。当时真实步骤待决定，后续见[一次性适配](#一次性适配的验收边界)。

```bash
# 沿用下节环境，浏览器验证时额外设本次 Chrome 的专用端口和截图目录
.venv/bin/python -m pytest -q -s tests/test_decision_{sufficiency,target_identity,continuous_motion}.py
.venv/bin/python -m pytest -q tests/test_decision_{pilot,pilot_boundary,inventory}.py tests/test_transition_{player,resources}.py
PYTHONPATH=src .venv/bin/python -B -S scripts/review_casebook.py evidence-audit
```

整库串行验收与前后指纹以对应提交的 PR 回执为准。以上专项不代替整库或真实验证。
## 一号位证据与连续行为复验

2026 年 12 月 15 日。按[任务书](https://github.com/xrfc/dota2-timing/blob/39532f1/docs/handoff/decision-evidence-next.md)在 `9c8029d` 上复现，[修复前后的最小对照](carry-transition.md#估时和接线如何核到同一对象)、[筛选的首次失败及八个漏例](carry-transition.md#哪些片段没有进入前五)、[三场只读提案](carry-transition.md#真实前三场只读验证的授权提案)分别留在原主题。只用合成和公开汇总。下表不同运行有重叠，禁止相加。

| 范围 | 复验结果 |
|---|---|
| 本机工程 | WSL，Python 3.12.3、Node 24.22.1，复用 `.venv`，`pip check` 通过。加入穷举对照后，任务书八文件 252 项，另四文件 144 项，跨模块 56 文件 1467 项。文档与架构另验。覆盖截止前后、同秒事件和迟到确认、同代与换代、反向顺序、归属、计数、预算及异常无部分输出 |
| 逐秒消费 | 单点 13 例拒绝 310 次异常改写，连续 900 起点拒绝 3583 次。另在专用浏览器把同一批三层投影送进[页面核查](../tests/decision_links_browser.cjs)，两种行动各试 900 个起点，1746 次可估时，1104 张有可比时刻的表。点击 2067 个行程链接、174 个争野链接、1126 个估时链接，共 3367 次，核对原始标识、类型、时间与营号。16 个独立变体另查 96 次点击。此项绕开逐步网络请求，另用下面的完整流程核实揭晓顺序 |
| 独立浏览器 | 专用配置 Chrome 158.0.8127.108，回环服务联合 176 项通过。[连续入口](../tests/decision_continuous_browser.cjs) 1440×960、1280×900 用键盘，768×1024、390×844、320×740 模拟触控，每档 59 次 POST。每档走完六步，核对两种行动、12:25–12:29、原始事件、行程隔离、重入、死亡、未知、断连重试、拒显篡改响应、重设、来源、摘要返回和空场。[单点入口](../tests/decision_center_browser.cjs)另加 816×920，每档走完 13 例、84 次 POST。没有作答字段进入请求或页面储存 |
| 专用反例 | [单题练习册](../tests/test_decision_counterexamples.py)逐一比对 14 个争野变体和 9 个接线变体的重点与摘要。390×844 另实看 4 个争野变体及 500、575 两组各 3 个操作截止点。有时钟未知和无时钟缺帧均可回到双方记录和中断位置，不能判为同一次争夺。保留 41 金不代表可以接线 |
| 公开运行 | 从代码提交 `c430c7a` 仅导出 `src/dota_items`、`scripts/review_casebook.py` 和固定参照，禁用第三方包和本机档案。系统 Python 3.12.3 `-B -S` 以 2749 次本机 POST 核对 913 例三层揭晓和 5 场重点与总结。17 个展示片段的摘要证据与逐步读取完全一致，303 仍空。8 种输出与本工作区相符。537 份导出文件清单前后相同，摘要为 `e62b30d2750dc1541301718c558fa13a79979e574a37798bd6f5c1a303d629a2` |
| 报告和分母 | [下方原七个命令](#连续决策的工程复验)的输出与开发前逐字节相符，四种算法未改原得分。新增[逐层报告](acceptance/decision-continuous-trace-001.json)与[逐项覆盖报告](acceptance/decision-feasibility-synthetic-002.json)分别可复算。展开明细的 221、136、0 条提示分场核摘要。覆盖演练按场及总计独立检查状态、邻秒、来源、完整规则、弱问题及三个资源账。实测单核三场合成详版约 1.47 秒、58222 字节，不能据此推算真实耗时 |

**复跑方式。** 从仓库根用 Bash 运行，允许监听本机回环。先跑常规专项。浏览器一组使用独立 Chrome 用户配置及临时调试端口，端口只绑定回环。可传 `--remote-debugging-port=0` 及专用 `--user-data-dir` 启动 Chrome，再从此配置的 `DevToolsActivePort` 首行读取端口。仅在浏览器组设置 `DECISION_TEST_CDP_PORT` 与可选的 `DECISION_TEST_SCREENSHOTS`。未设端口时不会启动实际交互。

```bash
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY
export NO_PROXY='*' no_proxy='*'
.venv/bin/python -m pytest -q tests/test_decision_{journeys,stream,center,center_service,metrics,pilot,income}.py tests/test_attack_arrival_v2.py
.venv/bin/python -m pytest -q tests/test_decision_{flow,inventory,counterexamples}.py tests/test_transition_resources.py
.venv/bin/python -m pytest -q tests/test_{decision*,transition*,carry_public*,verify_carry_public,attack*,review_casebook*,whole_wave*,casebook*,architecture,task_contracts,check_scopes,review_study_projection,artifact_versions,action_outcomes_contract,b5_experiment_contract,replay_collection_contract}.py
.venv/bin/python scripts/review_casebook.py continuous-trace
.venv/bin/python scripts/review_casebook.py continuous-trace --details
.venv/bin/python scripts/review_casebook.py feasibility-empty --details
.venv/bin/python scripts/review_casebook.py feasibility-synthetic --details
# 仅此组要求独立调试端口
.venv/bin/python -m pytest -q -s tests/test_decision_stream.py tests/test_decision_center.py tests/test_decision_center_service.py tests/test_decision_browser.py tests/test_casebook_viewer.py tests/test_decision_service.py tests/test_decision_counterexamples.py tests/test_decision_match_service.py::test_continuous_browser_when_enabled
unset DECISION_TEST_CDP_PORT DECISION_TEST_SCREENSHOTS
.venv/bin/python scripts/check.py --scope all
```

**留证和恢复。** 本机忽略目录 `reports/decision-reliability-20261215/` 下 `baseline/` 是修复前对照，`browser-all/` 有 274 张原始截图、`index.html`、`screens.sha256` 和浏览器日志，`verify/` 和 `regression-final/` 保存复算、专项和跨模块记录。不发布截图或浏览器配置。已抽看桌面与窄屏，五档检查本机索引。来自 WSL 路径的独立 Chrome 配置有缓存和历史库锁警告，测试不依赖持久化。没有测实体手机、跨浏览器兼容、真实录像、训练或玩家学习效果。客户端和服务须一起更新，版本不符时重新打开同版本服务，从原局面重来。合成命令拒绝真实目录，不存在转读真实档案的恢复路径。

**整库验收。** 最后一条命令串行运行，分别保留前后 HEAD、分支和工作区状态、索引对象及所有已跟踪与未忽略的未跟踪文件 SHA-256 清单。任一变化需重新执行整套验收。回执随对应提交记录，专项不能替代整库检查。

**首次整库回执。** [`59f6f26`](https://github.com/xrfc/dota2-timing/commit/59f6f26985763ae991410df5b4610824dddf62fa) 通过 Ruff、6920 份格式检查、9116 项 pytest、22 项 unittest 及 412 项 Node 测试。10886 份文件清单摘要前后均为 `f5963c21e1e9f6515c129d06e6b622471de9b48ca9577346aff0a5435ea7f897`。Git 分支、HEAD、索引内容及工作区状态一致，已有未跟踪附件未提交。随后把[地图和原始账本复算](../tests/test_decision_stream.py)及[三张卡的穷举对照](../tests/test_decision_flow.py)写入专项。送审版再次串行全量运行，以草稿 PR 中对应 SHA 的回执为准。

新增回归后，另起第二个独立 Chrome 配置重跑 `test_decision_stream.py` 和 `test_decision_counterexamples.py`，56 项通过。3367 次原练习点击和 96 次构造变体点击分别复现。文档与架构 42 项通过。该轮只增补测试和说明，应用、公开参照和演练输入均与 `c430c7a` 对应版本相同。

## 复盘中心集成复验

2026 年 12 月 15 日，[#166](https://github.com/xrfc/dota2-timing/pull/166) 的修正提交为 `1a6d761`。下表与上一日 `d0ec8c5` 的首次交付回执分开。不同检查之间有重叠，不相加。

| 检查 | 实测结果与限度 |
|---|---|
| 关联回归 | 决策、视野、路线、原生事件、案例册、入口命令、文档与架构专项原有 756 项。补入六条行程边界测试后，762 项通过。服务测试须能监听本机回环端口 |
| [行程证据](carry-transition.md#操作记录先结束时还能确认接线吗) | `PYTHONPATH=src .venv/bin/python -m pytest -q -s tests/test_decision_journeys.py tests/test_decision_center.py` 通过 29 项。500 单位留在范围内，501 单位或另入营地会切断接线。先收款后离线仍可按发生时刻核实。Node 拒绝 296 组单点异常改写，含移植另一条轨迹的完整正面证据 |
| 实际浏览器 | 用下方五个测试文件和独立 Chrome 158 配置运行，120 项通过。连续版在 1440、1280 宽用键盘，在 768、390、320 宽用模拟触控。保留 107 张本机截图，未使用实体手机 |
| 公开环境 | 从该提交仅导出包、两份脚本和固定参照，用系统 Python 3.12 的 `-B -S` 模式启动。13 个单点和 900 个逐秒练习、5 场的重点及摘要共 2749 次 POST。逐层响应与摘要明细一致，536 份导出文件未变化 |
| 时钟反例 | Python 和 Node 对 4617 组一致。正常行程 2736 组有 540 组合并，双行程 1881 组没有误拼。两套固定轨迹的时钟变体不能当作独立比赛 |
| 公开和合成复算 | [下方七个命令](#连续决策的工程复验)的输出逐字节保持一致。没有改动评分参照、首次结果、第二轮结果或真实冻结成果 |

最终串行全量在文档同步后执行，绑定送审提交、前后文件清单和 Git 状态。结果及合并后的主线复验见 [#166 的检查与交付记录](https://github.com/xrfc/dota2-timing/pull/166)。本节仅检验程序和已登记的公开结果。

## 连续筛选的占位修正与独立回归设计

12 月 15 日，实施前登记。本次沿用下方原协议、固定参照与全部原案例。原 001、002 原样保留。补充说明重叠区间的占位算法，首次问题复现用同一对参照和 610 秒前压、612 秒支援，原一对一命中 2/2 却报重复位置 1/2、重复事件 1/1。

先按最大命中、最小总绝对时差分配，平局以稳定的起点秒和参照名处理。占位只给已命中的卡分配它实际获配的身份。未命中但可匹配的卡只能重复占用一个已分配参照，以最小时差和参照名选取，不能同时连接多项。相同玩家、实体代和直接来源事件独立构成重复依据，即使两卡已分别命中也检查。两种等价关系取连通组，每组 n 张多占 n−1 格。完全无身份的误报只占实显分母。时间相近、同一目标和窗口交叠本身不构成同源。独立统计争野的同目标候选对、跨断点对及误接数，分母不复用行程窗口。

在原三场之外构造不调排序的固定小场景，覆盖区间重叠、同秒不同问题、同源异题、无参照、换代、稳定排列、重复和空场。用固定工程预期断言身份、占位与展示边界，单列于自动测试，不并入原 18 项或计算真人效果。

## 连续决策工程评价协议（2026-12-14，首轮评分前固定）

[独立参照表](acceptance/decision-continuous-reference-001.json)由编写场景的开发者拟定，非盲评、非玩家判断。301、302、303 各 300 秒，18 个可讨论事件、10 段禁止肯定的检查和 3 处中断。允许一场没有事件。范围、时间容差和问题种类不能随结果改动。表只供离线评分读取，不能进入筛选、摘要或盲练。

- 四种方法共用修正归因后的全部触发和每场最多五个位置。均匀基线把五分钟分五段，依时间顺序取距各段中心最近的未用触发秒，平局先取早者。固定冷却按规则优先级取相距至少 12 秒的候选。旧版按同秒、同事件、8 秒内同目标合并。连续版按真实行为分段。除纯时间基线外，三者都在已有候选允许时把一个正面例留在前三。每秒最多一条主问题，不用附属提示冲抵主问题漏报。
- TP 必须同时落在参照的闭区间且主问题属于该事件的允许集合。前 3 / 5 条分别做最大一对一匹配，先最大化命中数，再最小化总绝对时差，稳定平局次序。精确率用实际展示数作分母，误报包含重复位置，漏报保留全部未命中事件。风险、正面和各主题召回的分母是相应参照事件数。主题覆盖按至少命中一次的主题数除以有参照的主题数。时差只对命中求平均，不能替代召回。
- 分开列原始提示数、触发秒数、方法合并后数量和独立参照数。占位按同一可匹配参照或同一直接源事件重复计，多出的位置除以实显数。另报重复事件数除以可辨认的已展示事件数。无身份且区间外的误报仍算误报，不能假定它们一定重复。30 秒窗裁到末秒，报所有同场展示对的交并比均值。相邻但不同的问题也会重叠。
- 证据完整沿用原 20 秒窗，对全时刻及展示时刻分别计算。另查每一项禁止肯定的窗口及每个有中断前后样本的跨界窗口，分别统计错误肯定和跨界拼接窗口数。检查原始证据及各方法所选子集。重叠窗口的安全检查不是独立比赛。分母为零记未知，按场列值，合计只加可加分子和分母，不能把平稳局记成满分。
- 这些是观测、选择与防误连的工程检查。时间窗和场景出自同一开发者，样本很小。不能据此选择真实模型、估计改走另一条路的收益或宣称玩家有所进步。

## 连续决策的工程复验

2026 年 12 月 14 日。上述协议与参照固定在 `27b3f8b`，首版评分与代码在 `73ac4c5`，后续用同一套参照修正。两轮均保留。[比较表、误报与漏报](carry-transition.md#四种筛选方法怎样比较)列出每个指标的分母和适用范围。两场各五条、一场无候选，只能说明受控场景下的选择行为。没有独立盲评。

```bash
PYTHONPATH=src .venv/bin/python -m pytest -q -s tests/test_decision_journeys.py tests/test_decision_stream.py tests/test_decision_metrics.py tests/test_decision_income.py tests/test_decision_pilot.py tests/test_attack_arrival_v2.py
PYTHONPATH=src .venv/bin/python scripts/review_casebook.py center-audit
PYTHONPATH=src .venv/bin/python scripts/review_casebook.py continuous-audit
PYTHONPATH=src .venv/bin/python scripts/review_casebook.py feasibility-empty
PYTHONPATH=src .venv/bin/python scripts/review_casebook.py feasibility-synthetic
PYTHONPATH=src .venv/bin/python scripts/verify_carry_public.py
PYTHONPATH=src .venv/bin/python scripts/verify_carry_public.py --metrics
PYTHONPATH=src .venv/bin/python scripts/verify_carry_public.py --resources
PYTHONPATH=src .venv/bin/python scripts/check.py --scope all
```

| 检查 | 结果与局限 |
|---|---|
| 决策秒、时间线与收入 | 已在逐秒投影逐条核对 900 个重叠窗口，Node 拒绝 2802 次异常改写。双行程、同营重入、相邻营地、后续兵群更换、两笔冲突、未知接收时刻和死亡延迟均有反例。前后端独立检验行程和统计，不能反证原始来源一定完整 |
| 实际交互 | 专用 Chrome 158 联合服务测试 120 项通过。连续版 1440×960、1280×900 使用键盘，768×1024、390×844、320×740 模拟触控。五档分别核对 41、13、13、41、13 个独立请求。换例、估时、按行程和事件定位、六步揭晓、重试、总结、回退、来源标记、缺证和无候选均覆盖。另测原中心和七例。核对桌面及窄屏截图，未验证实体手机 |
| 复算 | 原 [13 例](acceptance/decision-center-synthetic-001.json)、[连续练习](acceptance/decision-continuous-synthetic-002.json)与[合成覆盖](acceptance/decision-feasibility-synthetic-001.json)逐字节相符。空数据的场表为空且比率未知。三份公开命令输出分别与开发前相同。未用任何逐例真实档案做新验证 |
| 恢复与回归 | 连续入口依赖服务和静态资源同版本。部署不齐应重开整套服务，短练习仍可独立使用。没有迁移历史产物。单条 Gem 调用需提供原始消息，整包失败必须更换独立读取器。普通全量检查不启动 Chrome |
| 整库验收 | 串行执行最后一条命令。前后用 `git ls-files --cached --others --exclude-standard -z` 枚举输入，按路径和内容 SHA-256 比对，包括未跟踪源码、当前 HEAD 与工作区状态。记录在同一提交的 PR 与本地验收回执中。若有漂移或检查失败，修复后从头复验，不复用部分成功 |

**连续版交付回执。** [PR #166](https://github.com/xrfc/dota2-timing/pull/166) 的 [`d0ec8c5`](https://github.com/xrfc/dota2-timing/commit/d0ec8c54b65d69b2004cee9e0bec379473db1390) 本地串行全量通过。Ruff 检查通过，6913 个文件格式符合要求，pytest 8985 项、unittest 22 项、Node 412 项通过。10876 份输入的清单摘要前后一致，为 `4a75bccc34b667daf895c7dd875dc309672c56a51d896781c80723b8171f8fdf`。[推送检查](https://github.com/xrfc/dota2-timing/actions/runs/49318949332)和[PR 检查](https://github.com/xrfc/dota2-timing/actions/runs/49318959246)均通过。该回执只对应上述提交，专项与全量有重叠。

实际浏览器复验须在独立配置的本机 Chrome 开启仅回环的调试端口。设置 `DECISION_TEST_CDP_PORT` 和可选的本地 `DECISION_TEST_SCREENSHOTS` 后执行 `PYTHONPATH=src .venv/bin/python -m pytest -q -s tests/test_decision_center.py tests/test_decision_center_service.py tests/test_decision_browser.py tests/test_casebook_viewer.py tests/test_decision_service.py`。截图仅存本机忽略目录，不发布浏览器配置或玩家资料。最早一次联合验证因旧断言把 10:22 的确认当成接收而失败。已在原七例和连续版区分缺接收时钟与已确认，另测不得误写为接收，再整体重跑。
