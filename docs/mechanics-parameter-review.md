# 7.42a第二批：冷却与耗魔参数证据

## 目标与授权

按既定7.42a排期和用户“继续开发”的指令，从427条工程队列中选取6个技能、21条旧事实，核对官方说明、完整中英API对象和完整KV定义中的数值变化。选择依据是每个主体仅命中一条直接技能说明，来源差异集中于冷却或耗魔，可形成小范围、可重建的证据。

本批是参数来源核验，不是运行时机制认证，不修改事实标签或研究选择。没有新增采集、训练、评分、划分或人口变更；26个冻结来源和原337场已评分状态保持不变。

## 范围与交付

| 技能 | 旧事实行数 | 核对范围 |
|---|---:|---|
| 高射火炮 `gyrocopter_flak_cannon` | 2 | 冷却 |
| 枷锁 `shadow_shaman_shackles` | 5 | 冷却 |
| 龙炎饼干 `snapfire_firesnap_cookie` | 6 | 冷却 |
| 死神镰刀 `necrolyte_reapers_scythe` | 4 | 冷却 |
| 霹雳铁手 `snapfire_lil_shredder` | 2 | 耗魔 |
| 治疗守卫 `juggernaut_healing_ward` | 2 | 耗魔 |

完整旧行和有效阻断保存在每条结果中；每个主体保存4个完整API对象、2个完整KV定义、字段选择器、变化位置和官方说明。具体数值与每条语义边界见[独立审查](reviews/patch742a-parameter-review-20261202.md)。目标补丁7.42a批准、正式准入、行动复盘、训练及评分始终为false。

输入为固定7.42a来源连续性r1：原3292行仍为2069来源复用候选、427工程复核、700排除、71补证、25既有裁决。本批21行与[首批41条严格接口#69](https://github.com/xrfc/dota2-timing/pull/69)无重叠，累计来源审阅覆盖62条、尚有365条未覆盖；这不是427条生效队列减少到365。单独本批产物仅记录21条及本批外406条，不冒称包含#69实现或验收。

## 接口与保留规则

共享模块 `data.mechanics_parameter_review` 固定6主体、21个review_id、数列及说明指针。先核对原行与来源摘要，再比较完整对象：API差异只能是指定顶层数列和对应special_values镜像；KV差异只能是完整定义中唯一指定标量。其他文字、升级、行为、重复键结构或数量发生变化均拒绝以本批策略处理。

`data.mechanics_parameter_review_io` 负责规范路径、固定continuity的spec、上游重建、输入及生产者完整闭包、无覆盖原子发布和确定性读回。`scripts/build_mechanics_parameter_review.py` 是薄CLI。生产者变化后应生成新版本，旧产物不覆盖，不忽略哈希失配。

构建开始前固定新生产者摘要，结束及发布前复验，以拒绝构建过程中的源码漂移。发布只有 `review.json` 和 `receipt.json`，用途限定 `parameter_source_review`；不提供新浏览器界面。读取时重新构造完整结果和回执，修改产物再重签哈希、增删输入/输出或更换来源不能绕过校验。代码从已合并#66的main独立开发，不包含未合并#67–#69。

## 复现入口

复用本机`.venv`，既有原始来源与continuity报告需已存在；不是仅靠干净克隆即可复现。本机spec位于 `reports/patch742a-parameter-review-20261202/spec.json`，SHA256为 `2ce297ba5ef103d23cc5750bb205e67ccda942d8c29e9d359198ff03cadcfef9`。spec只接受 `schema=mechanics-parameter-review-spec/1`、`target_patch=7.42a` 及固定 `continuity={output,receipt}` 引用，不接受任意ignore、范围或能力开关。

```bash
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/build_mechanics_parameter_review.py \
  --spec /home/node/.openclaw/workspace/work/dota2-timing/reports/patch742a-parameter-review-20261202/spec.json \
  --spec-sha256 2ce297ba5ef103d23cc5750bb205e67ccda942d8c29e9d359198ff03cadcfef9 \
  --output /home/node/.openclaw/workspace/work/dota2-timing/reports/patch742a-parameter-review-20261202/r2
```

```python
from dota_items.data.mechanics_parameter_review_io import read_parameter_review

review = read_parameter_review(
    {"path": "/仓库内/产物/receipt.json", "sha256": "<预先固定的回执摘要>"},
    repository_root="/home/node/.openclaw/workspace/work/dota2-timing",
    target_patch="7.42a",
    purpose="parameter_source_review",
)
```

## 验收与证据

r1已实际发布于 `reports/patch742a-parameter-review-20261202/r1/`，回执SHA256为 `ddecddb69f2c3df4f5a2b0ae7f5a4f4204219c18e1d96fa8ea14fbe59fca1b94`；严格读回12.137秒通过，1724个来源/生产者文件复验通过。113项专项（58来源核验＋55发布/读回）及Ruff/格式通过。独立脚本不导入新生产模块，逐一重核21旧行、24API对象、12KV定义、60数值叶和6条说明，并用首批固定登记确认零重叠。可分发[验收摘要](archive/acceptance/mechanics-parameter-review-20261202.json)记录产物和检查引用；最终串行全量4522项pytest、22项unittest及Ruff/格式/Node全部通过，10113文件前后无漂移，197.139秒；独立审查再次核对21身份/完整旧行和6项三源数值声明通过。上述为本主题独立分支结果，不代表#67–#69组合验收。没有UI变更，浏览器验收不适用；不将CLI检查称作用户体验或运行时游戏验证。

## 局限、决定与学习点

数值变化会影响技能可用频率、蓝量约束和行动收益。旧文字未变化不能证明这些结果不变；本批只认证固定来源的变化位置与数列相符。API本身没有精确版本字段；官方说明、6999镜像和原来源登记提供不同层次的证据，仍不把API响应当成引擎实测。

保留枷锁历史U51/U52裁定、饼干self_mobility历史条件和高射火炮范围中心的中英文歧义；此次没有新的用户机制裁定。学习点是将“来源数值已核对”“历史谓词仍可描述”“实际行动效果已证明”分开，尤其不能从冷却/耗魔改变直接推出分类或收益不变。

实现、实际产物、专项与全量验收均已完成；功能分支PR待合并。r1保留，复现示例使用尚不存在的r2目录。

## 下一阶段

继续从累计未覆盖的365条中按直接说明、完整来源和依赖复杂度分批；优先核对基础属性/堆叠等直接参数及旧quote与来源的冲突。每批先形成证据和明确未证范围，再考虑后续登记与准入。含全局反射、复制及未知身份的交互继续保留门禁；新增采集或研究选择仍按已有流程处理。
