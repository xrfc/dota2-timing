# 7.42a机制审阅结果的严格复验

本阶段接续首批41条只读审查，把人工可读的解释与建议变成可按固定来源重建的工程产物。登记对象为18条中文文字差异和23条英雄基础属性范围，使用原7.42增强准入、7.42a来源连续性结果及两份已固定的审阅证据，不新增比赛采集或研究数据用途。实现、来源语义、正式准入和合并状态分别记录。

## 输入、身份与结论粒度

登记文件为`knowledge/mechanics/reviews/patch742a-batch1-20261201/registration.json`，代码固定其路径与SHA256；其中每条审阅绑定review_id、旧事实摘要、完整审阅行摘要、来源类别、行序与预定结论。行序只是固定报告内的JSON位置，不用于推断树ID、实体或游戏机制。

| 审阅范围 | 记录的结论 | 保留的限制 |
|---|---|---|
| 18条／5技能文字变化 | `source_difference_label_review_complete`：解释局部中文变化，重核完整英文对象和KV定义 | 不认证完整中英语义等价；原`raw_record_changed`继续生效 |
| 全能骑士14条＋力丸8条 | `scope_narrowing_recommended`：按旧事实谓词给出范围缩窄建议 | 不执行标签删除；伤害、治疗量、攻击频率与天赋交互未认证 |
| 力丸先天背刺1条 | `scope_blocker_retained`：直接依赖自身敏捷倍率 | 基础敏捷30→26，保留属性范围阻断 |

干扰者和玛尔斯slow的历史U98裁定、如意棒法层数/天赋/破坏条件、擎天一击魔晶多样施法的范围替代表达与精确落点、玛尔斯神杖和竞技场内敌人死亡触发均随完整评审保留。原3292行仍为2069来源候选、427工程待审、700排除、71证据待补、25既有裁决；41条在本批有审阅记录，另386条不在本批。审阅覆盖不减少427条生效队列。

这是助手工程审阅的登记，不是用户逐条批准，也不声称双盲或两个独立AI批准。旧行的历史`user_approved_for_patch`原样保存在原行内，目标7.42a批准仍为false。输出不提供行动建议、评分、训练或正式机制准入。

## 分层、接口与重建

| 入口 | 职责 |
|---|---|
| `data.mechanics_review_evidence.verify_review_evidence` | 核验完整双语对象、KV定义与字段选择器、官方说明、旧行及能力标志，重算核验计数 |
| `data.mechanics_review.build_review` | 将已核验证据逐行绑定到登记和原continuity，保留完整原行/评审、有效阻断和封闭能力 |
| `data.mechanics_review_io.publish_review`／`read_review` | 固定登记，严格重建上游，绑定来源与生产者，原子发布并重建读取 |
| `scripts/build_mechanics_review.py` | 薄CLI，读取显式spec及其预先固定的摘要 |

spec只接受`schema/target_patch/registration`，分别为`mechanics-review-spec/1`、`7.42a`和登记文件的绝对路径/SHA256引用；不接收任意ignore列表、用户自造的空审阅范围或能力开关。登记内来源解析到仓库中的规范文件路径。证据读取使用公共`data.source_io`，不执行本地ignored审阅脚本。

先通过既有`read_continuity`重建原来源链，再读取登记的完整证据，按旧行、原阻断、完整对象、字段指针和KV结构核对。新输出为`review.json`、`report.html`与`receipt.json`；JSON保存完整旧行和评审，HTML是静态只读核验入口。原`continuity.json`和正式知识入口不回写。

读取用途只有`bounded_mechanics_review`。读取时从登记来源重建整个JSON和HTML，核对完整输入/生产者/输出清单；修改输出后重新签摘要不能绕过检查。来源漂移、缺失文件、符号链接、额外输出、改写登记或生产者不符均应拒绝。只发布新目录，旧产物不覆盖；源码变动后须发布新版本或登记显式迁移，不能把新实现当作旧产物的精确生产者。

## 复现入口

复用本地`.venv`；原始来源和审阅报告不随Git分发，首次克隆不能仅凭此文重建本地产物。固定spec位于`reports/patch742a-review-consumer-20261202/spec.json`，SHA256为`d303c80e27c9c337815080e662cb8500419198037439bc7a3a845087c61e193f`。

```bash
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/build_mechanics_review.py \
  --spec /home/node/.openclaw/workspace/work/dota2-timing/reports/patch742a-review-consumer-20261202/spec.json \
  --spec-sha256 d303c80e27c9c337815080e662cb8500419198037439bc7a3a845087c61e193f \
  --output /home/node/.openclaw/workspace/work/dota2-timing/reports/patch742a-review-consumer-20261202/r2
```

输出目录必须尚不存在；后续复现使用新的版本目录。严格读取：

```python
from dota_items.data.mechanics_review_io import read_review

review = read_review(
    {"path": "/absolute/report/receipt.json", "sha256": "<预先固定的回执摘要>"},
    repository_root="/home/node/.openclaw/workspace/work/dota2-timing",
    target_patch="7.42a",
    purpose="bounded_mechanics_review",
)
```

## 验收与阶段接续

本地当前产物为`reports/patch742a-review-consumer-20261202/r1/`，回执SHA256 `00bea0ffeb8a60093362d2ab4b43c8cc8734a88a7e83295c9c105eee630ef2b4`。98项专项与Ruff/格式通过；实际发布、严格读回及不导入新生产模块的独立逐行对账通过，1732个来源/生产者文件无漂移。完整核对41旧行、52完整双语对象、26KV块、381字段指针、32行说明引用、18个整文件KV叶和全部92条官方说明。可分发[验收摘要](archive/acceptance/mechanics-review-consumer-20261202.json)固定回执、脚本、来源与产物引用。

Windows Chrome无头模式断网打开本地HTML，137项真实鼠标/键盘检查通过，41条折叠项逐条展开并与JSON完整比较；390/1360宽度检查通过，5张截图中4张经助手视觉核对。外部请求和脚本/CSP错误均0。页面为静态证据核验，无英雄/时间筛选，不把不适用项说成已测试；不声称用户人工、触屏或读屏器验收。浏览器脚本为本地`browser.cjs`，独立对账脚本为`audit_output.py`，均在上述报告目录，重建来源仍需本机历史资产。

源码、登记与产物实现已完成；最终串行全量4507项pytest、22项unittest及Ruff/格式/Node检查通过，10115文件前后无漂移，197.727秒。#67事实报告与#68阶段文档尚未合并，本主题从已合并#66的main独立开发，不把其单主题检查冒称包含#67/#68的组合结果。r1不可覆盖，复现命令使用尚不存在的r2目录。

本阶段没有改变数据人口、标签、特征、划分、模型、调参或指标。学习点是“证据完整可重建”和“结论获得准入”分别验证：来源摘要可以固定所审内容，但不能替代游戏语义或用户研究决定。后续继续按证据缺口审阅剩余工程项，新增登记仍须逐条审查；数字/语义/运行时证据不足时保持未知。新的独立比赛、真实训练和能力开放沿既有授权流程处理，不重新询问已定历史裁定。

本阶段实现、实际产物、自动检查与真实浏览器核验均已完成，独立主题PR尚未合并。下一项从本批外386条工程项按官方说明直接影响与现有证据缺口选择小批，逐行形成可审阅的证据再新增登记；目前不为未知机制赋予确定结论。
