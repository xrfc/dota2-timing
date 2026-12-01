# 7.42a补齐审阅第5批：79条来源有变化的工程事实

本批对固定剩余队列中的24主体、79行完成逐主体原文与逐行条件审阅。人工结论分为source_change_documented（记录来源变化）、scope_context_retained（保留作用域上下文）和evidence_gap_retained（保留证据缺口），均不删除原阻断、不修改旧quote/裁定、不开放正式准入。

本次计数：50条记录来源变化、12条保留上下文、17条保留证据缺口。68行各有scope/raw/script三个阻断，11行只有scope/raw两个阻断，共226个原阻断；不能给KV未变的行补造script_block_changed。79行旧补丁批准均为false，全部目标批准与能力门禁仍false。

前四批累计109条覆盖不在本批重审；第5批79条是剩余318条中的一个互斥分工。只看本批后累计覆盖188、另有239条由并行第6/7批处理；全体427条生效工程队列不因工程审阅减少。本页不提前宣称另两批已完成。

## 证据和方法

- 固定选择：`reports/patch742a-mechanics-completion-20261202/batch5-rows.json`；原continuity为`reports/patch742a-mechanics-20261201/r1/continuity.json`，SHA256 `b8b057049b37b8ca1528a121c41dc5874bbc0591fc322188e66360532639d49f`。
- 官方说明：`knowledge/mechanics/reviews/patch-update-2026-12-01/valve-patchnotes-7.42a-english.json`，SHA256 `e0a08c6ceca0fa3d7900d9644f1db0d76a970ae07feeb53b518c30cda13d3770`。所有命中note逐项列于下文，不仅查看技能自身note。
- API来自`knowledge/hero-capabilities/snapshots/{2026-11-19,2026-12-01}/sources/hero-<ID>-{english,schinese}.json`；KV来自`knowledge/game-files/snapshots/{2026-11-19,2026-12-01}/sources/scripts/npc/heroes/`对应文件。按来源指针和hero/name/id、完整定义owner匹配，未按数组位置独立猜身份。
- 独立重读96个完整双语能力对象、48个完整KV定义，共103原始来源文件（含官方说明）；完整差异为138数值叶、6文本叶、30个KV标量变化。共有41个不同scope note，允许同note作用于多个主体，不重复计为新补丁改动。
- 已比较全部对象/定义，既保留变动也保留天赋、等级、升级和旧命石字段；原英雄容器的属性差异另留在评估JSON。原始damage_min/max不能直接冒充官方一级总伤害或每级总伤害口径。
- 本次没有新采集或运行实测；后续验证动作是待落实事项，不构成本次已获采集/训练授权。根阶段的通用机器复验负责固定来源闭包；本页记录人工语义边界。

## 需要优先保留的证据问题

- Withering Mist旧固定血量阈值条件、Kez两条“非英雄减少吸血”引文、Riki Smoke旧致盲数组与固定当前来源不一致；全部保留旧文，不自行纠正机制裁定。
- Withering Mist未变每级+1与Visage改变后的每级-0.5只在KV/官方说明直接展示，API未暴露独立成长项；不能统称完整等级公式三源闭合。
- Reactive Armor新增未命中也叠层是触发语义改变，完整KV不变不证明执行连续；四行继续保留缺少独立运行执行证据。
- Aphotic Shield普通冷却已变而充能恢复未变；PA正负伤害表示的未变天赋为+20/+15；Huskar最大生命烧灼仍伴旧命石说明与肉山例外，均不在本轮擅自统一。

## 逐主体及逐行审阅

### 无光之盾（`abaddon_aphotic_shield`，4行）

来源身份：英雄[102]；技能ID 5586；完整API根指针`/result/data/heroes/0/abilities/1`。

普通冷却12/10/8/6→13/11/9/7，中英cooldowns与AbilityCooldown均变，KV同值变化；AbilityChargeRestoreTime仍12/10/8/6，充能天赋不能套用普通新冷却。

全部作用域与理由：本技能冷却说明直接命中；另10级诅咒DPS天赋+25→+20以英雄102容器命中，实际字段位于frostmourne，不是护盾伤害或容量的同名改动。

- `/heroes/33/abilities/1/ability_notes/0/note`（direct_subject）：Cooldown increased from 12/10/8/6s to 13/11/9/7s
- `/heroes/33/talent_notes/0/note`（hero_container_context）：Level 10 Talent Curse of Avernus DPS decreased from +25 to +20

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/0`／`12a06e3d6478cf1fa673` | `aoe_damage`；context=shard_upgrade；神杖=False；魔晶=True；basis=user_spot_check | `source_change_documented`：魔晶行仅吸收伤害时向附近敌人转伤，保留requires_shard；普通冷却增加与充能恢复旧数组不同，不能用基础爆炸证明魔晶持续转伤。 |
| `/rows/1`／`8dad476900d8610048cd` | `aoe_damage`；context=base；神杖=False；魔晶=False；basis=user_spot_check | `source_change_documented`：基础爆炸须护盾到期/耗尽且敌人不在战争迷雾内；新冷却影响再次施放，不能从吸收量字段不变断言范围伤害覆盖不变。 |
| `/rows/502`／`ecb86845a281bf965219` | `applies_strong_dispel`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：对友方施放时强驱散条件保留；只登记冷却延长和同英雄天赋scope，不把强驱散存在推成持续驱散或相同可用频率。 |
| `/rows/1201`／`5991fbaf7387e26a1eb7` | `damage_block`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：保留友方全伤害护盾及最大吸收量爆炸引文；普通CD/充能恢复/容量天赋分别保留，未认证盾值叠加、刷新或整段防护收益。 |

仍未认证：

- 基础全伤害护盾/施放强驱散与魔晶吸收伤害75%转伤分开；魔晶行仍requires_shard=true。
- 天赋容量+80、充能恢复旧数组及残留命石“不爆炸”文字保留；不按旧命石推正向基础规则。

下一验证动作（未执行）：

- 后续按普通技能与+2充能天赋分别核对冷却/充能恢复，记录护盾失效与再次施放时点。
- 魔晶即时吸收转伤、基础到期/耗尽爆炸和战争迷雾排除分别观察，不用一次爆炸证明两种机制。

### 迷雾缠绕（`abaddon_death_coil`，2行）

来源身份：英雄[102]；技能ID 5585；完整API根指针`/result/data/heroes/0/abilities/0`。

英文完整对象与完整KV不变；中文notes_loc/1由英文换为中文，内容是生命消耗先扣无光之盾和其他护盾，再扣生命。不是治疗量/生命费用新数值。

全部作用域与理由：唯一7.42a scope是同英雄10级诅咒DPS天赋，不直接修改迷雾缠绕字段；保留英雄容器交互范围，不将无自身数字改动等同于无影响。

- `/heroes/33/talent_notes/0/note`（hero_container_context）：Level 10 Talent Curse of Avernus DPS decreased from +25 to +20

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/1727`／`e01f7cdb62122e1046a5` | `healing`；context=base；神杖=False；魔晶=False；basis=two_ai | `scope_context_retained`：治疗友方的基础旧事实保留；中文补译明确费用先扣护盾再扣血，旧“自身生命代价”不解释为每次必须实际掉血，英雄天赋scope不删除。 |
| `/rows/3119`／`52a5b55a7ce6f1fd8e95` | `unit_target_spell`；context=base；神杖=False；魔晶=False；basis=two_ai | `scope_context_retained`：保留敌/友单位目标分类及费用条件；本次仅费用顺序中译和诅咒天赋容器scope，不能推广神杖范围攻击或认证所有目标状态合法。 |

仍未认证：

- 旧条件“支付自身生命”是费用描述，当前原文说明可先损耗护盾且不能自杀；旧引文不重写。
- 神杖范围与附带攻击只在升级上下文，不能由两个基础旧行扩大范围。

下一验证动作（未执行）：

- 后续核对有/无护盾时自身生命费用实际落点，以及治疗友方/伤害敌方两种目标路径；不能由中文翻译推扣血执行顺序已实测。

### 魔霭诅咒（`abaddon_frostmourne`，3行）

来源身份：英雄[102]；技能ID 5587；完整API根指针`/result/data/heroes/0/abilities/2`。

10级天赋curse_dps加成由+25→+20；API special_values/5/bonuses/0与KV special_bonus_unique_abaddon_5对应，基础DPS12/20/28/36及减速10/15/20/25未变。

全部作用域与理由：官方天赋note虽登记为英雄102容器，本技能完整定义含对应天赋字段，是直接天赋变化；不是所有等级、所有学习状态统一减少5。

- `/heroes/33/talent_notes/0/note`（hero_container_context）：Level 10 Talent Curse of Avernus DPS decreased from +25 to +20

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/554`／`audit:abaddon_frostmourne:attack_modifier:base` | `attack_modifier`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：攻击施加诅咒的旧分类保留；减少的是10级天赋DPS加成，不是基础每次攻击或所有等级伤害统一降低5。 |
| `/rows/797`／`30e55fe750e981045a87` | `break_sensitive`；context=base；神杖=False；魔晶=False；basis=user:U44 | `source_change_documented`：沿U44保留可被破坏及当前IsBreakable依据；天赋DPS改变不证明破坏对已施加诅咒、攻速和持续伤害的具体禁用范围。 |
| `/rows/2513`／`59b84b5db11958e4fd3b` | `slow`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：减速须攻击施加诅咒；基础减速字段不变、天赋DPS降低和攻速共享条件分开，不把旧谓词连续当控制收益未变。 |

仍未认证：

- 自身与其他攻击者攻速加成不同；建筑DPS惩罚与伤害频率不由天赋差值推导。
- U44 basis不变为新补丁批准，旧quote数值2不是破坏范围说明。

下一验证动作（未执行）：

- 后续按有/无该天赋记录攻击施加诅咒、DPS跳数与建筑惩罚；破坏只保留U44原裁定，具体哪些持续效果被禁用需独立证据。

### 凋零迷雾（`abaddon_withering_mist`，2行）

来源身份：英雄[102]；技能ID 1481；完整API根指针`/result/data/heroes/0/abilities/3`。

max_heal_reduction_pct基础40→35；中文“生命值月底”修正为“生命值越低”。KV未变hero_levelup=+1.0只由官方说明与KV展示，API没有对应独立成长项。

全部作用域与理由：最大减疗说明直接命中，诅咒DPS天赋另以英雄容器命中。两期现有API均描述随血量连续变化、满血最低10%且物品伤害不施加；旧两行条件/引文仍用固定血量阈值，属于既存旧证据不一致。

- `/heroes/33/abilities/0/ability_notes/0/note`（direct_subject）：Max Health Restoration Reduction decreased from 40% + 1% per level to 35% + 1% per level
- `/heroes/33/talent_notes/0/note`（hero_container_context）：Level 10 Talent Curse of Avernus DPS decreased from +25 to +20

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/798`／`c2dd818ab9c8a64c54f8` | `break_sensitive`；context=base；神杖=False；魔晶=False；basis=field:IsBreakable | `evidence_gap_retained`：保留原IsBreakable依据；旧condition_notes仍写低于血量阈值才减疗，而两期当前描述是连续随血量变化且排除物品，另保留API未显示每级+1的缺口。 |
| `/rows/1713`／`023b1cfedc31aaaf3dcb` | `heal_reduction`；context=base；神杖=False；魔晶=False；basis=two_ai | `evidence_gap_retained`：旧固定血量阈值quote/condition与当前满血最低、随低血量增强的描述不一致；基础最大40→35可对账，但不重写旧条件或推整等级减疗公式。 |

仍未认证：

- 最大值35不是所有敌人固定35%；API成长缺口与旧阈值条件冲突都保留。
- IsBreakable只保留旧字段；不认证减疗等级起算、插值、叠加及物品排除执行。

下一验证动作（未执行）：

- 后续先审旧阈值型quote/condition与当前连续减疗描述的关系，逐血量/等级/天赋记录效果；需补API成长或运行证据，不能现在重写裁定。

### 雷霆一击（`brewmaster_thunder_clap`，3行）

来源身份：英雄[78]；技能ID 5400；完整API根指针`/result/data/heroes/0/abilities/0`。

移动减速和攻击减速分别15/30/45/60→20/30/40/50；两套API字段与KV各自变化，等级二30不变。

全部作用域与理由：两个官方note分别指移动减速百分比与攻击速度减少值；不能因数字相同合并为同一单位或所有等级强化。

- `/heroes/21/abilities/0/ability_notes/0/note`（direct_subject）：Movement Slow rescaled from 15/30/45/60% to 20/30/40/50%
- `/heroes/21/abilities/0/ability_notes/1/note`（direct_subject）：Attack Slow rescaled from 15/30/45/60 to 20/30/40/50

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/40`／`3f422ada1bc96e1c303e` | `aoe_damage`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：附近敌人范围伤害条件保留；本次重配两种减速，基础伤害未变也不能推总命中数量或范围战斗收益不变。 |
| `/rows/681`／`audit:brewmaster_thunder_clap:attack_slow:base` | `attack_slow`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：攻击速度减少量按20/30/40/50记录，等级二不变；与同数值移动减速百分比分开，不能混用单位或统称全等级加强。 |
| `/rows/2538`／`2b1f34f67fd21488cb62` | `slow`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：雷霆一击命中附近敌人后移动减速百分比重配；半径、持续时间和攻速减慢分开，不认证不同抗性下实际移速。 |

仍未认证：

- 伤害80/160/240/320未变不证明总伤害/控制覆盖未变；半径400和持续时间各级字段保留。

下一验证动作（未执行）：

- 后续按四等级分别核对移动减速、攻击减速及半径内命中；基础伤害/天赋伤害和两种减速独立记录。

### 钢毛后背（`bristleback_bristleback`，4行）

来源身份：英雄[99]；技能ID 5550；完整API根指针`/result/data/heroes/0/abilities/2`。

25级天赋降低触发阈值的量30→35；API正数bonuses.value配operation=2，KV为-30→-35，不是基础阈值提高。

全部作用域与理由：英雄基础智力14→15为容器范围；阈值天赋note也为容器，但对应本定义quill_release_threshold。必须区分资源变化与背后受伤触发条件。

- `/heroes/32/hero_notes/0/note`（hero_container_context）：Base Intelligence increased from 14 to 15
- `/heroes/32/talent_notes/0/note`（hero_container_context）：Level 25 Talent Bristleback Damage Threshold Reduction increased from 30 to 35

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/41`／`audit:bristleback_bristleback:aoe_damage:base` | `aoe_damage`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：背后承伤达到阈值后释放当前等级刺针的条件保留；仅学25级天赋时阈值减少量变大，不能推广为每次受伤均触发或神杖主动同逻辑。 |
| `/rows/819`／`446ba495465952b2067e` | `break_sensitive`；context=base；神杖=False；魔晶=False；basis=user:U44 | `source_change_documented`：保留U44对基础被动可破坏的旧依据；阈值天赋变化和智力容器scope不授权判断破坏对累计伤害/已发出刺针的作用。 |
| `/rows/1206`／`audit:bristleback_bristleback:damage_block:base` | `damage_block`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：减伤依侧面/背后角度；本次改阈值天赋而非基础减伤比例，仍不可删除英雄属性scope或推整体生存收益不变。 |
| `/rows/1265`／`360033b6955703de31a1` | `damage_return`；context=base；神杖=False；魔晶=False；basis=user:U40 | `source_change_documented`：沿U40保留被动刺针属反弹伤害的分类及旧条件；天赋阈值影响触发频率，不能改写为按受击伤害比例返还或推广神杖主动刺针。 |

仍未认证：

- 原反弹伤害说明仅被动释放的Quill Spray，不将神杖主动扇形刺针一概作同类。
- 原U40/U44不自动新增批准；旧命石鼻液替换说明不作为基础正向证据。

下一验证动作（未执行）：

- 后续分别记录背/侧角度、实际伤害累计、天赋阈值与触发刺针；被动刺针反弹伤害分类沿U40保留，另验吸血/反弹链。

### 奔袭冲撞（`centaur_stampede`，4行）

来源身份：英雄[96]；技能ID 5517；完整API根指针`/result/data/heroes/0/abilities/4`。

20级天赋冲锋冷却减少量25→30；API正数operation=2对应KV -25→-30，基础冷却100/95/90未变。

全部作用域与理由：两个容器note分别是10级回血天赋+4→+4.5和20级冲锋减冷却；前者不是冲锋治疗效果，后者才对应本技能字段。

- `/heroes/30/talent_notes/0/note`（hero_container_context）：Level 10 Talent Health Regen increased from +4 to +4.5
- `/heroes/30/talent_notes/1/note`（hero_container_context）：Level 20 Talent Stampede Cooldown Reduction increased from 25s to 30s

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/48`／`26df5198974ad12a68b9` | `aoe_damage`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：范围伤害须冲锋期间友军踩中敌人且每敌人一次；20级冷却天赋加强不改变这一去重条件，不能推整场伤害量。 |
| `/rows/1615`／`bc2a129aef06935c1d99` | `haste`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：友方冲锋达到极限移速的旧谓词保留；基础冷却与学天赋后的减少量分开，10级回血天赋不是冲锋治疗。 |
| `/rows/2224`／`audit:centaur_stampede:phased:base` | `phased`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：旧phased只支持冲锋穿单位；不因来源天赋变化而新增穿地形，实际阻挡/路径交互仍未验。 |
| `/rows/2544`／`25b09b7a39d726f71ab5` | `slow`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：减速须踩踏且同敌人一次；冷却减少量25→30只适用相应天赋，不把更易再次施放当作已验证控制覆盖。 |

仍未认证：

- 伤害按半人马力量且每敌人只踩一次；phased旧行只穿单位，不新增terrain_walk。

下一验证动作（未执行）：

- 后续按天赋学习状态记录再次施放窗口、踩踏目标去重和每个敌人一次的条件；将移速穿单位与地形通行分开。

### 虚无投影（`dazzle_nothl_projection`，3行）

来源身份：英雄[50]；技能ID 1550；完整API根指针`/result/data/heroes/0/abilities/5`。

仅魔晶额外施法/牵引范围250/500→200/450；API既有values_shard也有对应tooltip常量，KV四处一致，基础450施法/1600牵引范围未变。

全部作用域与理由：直接note限定魔晶；另英雄智力25→23、一级总伤害47-53→46-52及暗影波10级施法天赋由英雄容器覆盖。本批三行均为基础灵魂形态，不把魔晶加值写进基础条件。

- `/heroes/14/abilities/0/ability_notes/0/note`（direct_subject）：Aghanim's Shard bonus cast range and leash range decreased from 250/500 to 200/450
- `/heroes/14/hero_notes/0/note`（hero_container_context）：Base Intelligence reduced from 25 to 23
- `/heroes/14/hero_notes/1/note`（hero_container_context）：Damage at level 1 decreased from 47-53 to 46-52
- `/heroes/14/talent_notes/0/note`（hero_container_context）：Level 10 Talent Shadow Wave Cast Range decreased from +125 to +100

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/1757`／`e141a2d57a89b0e6b4bf` | `healing`；context=base；神杖=False；魔晶=False；basis=user:U57 | `scope_context_retained`：沿U57保留灵魂形态强化薄葬结束治疗；本次范围改动是魔晶额外距离，基础行不新增魔晶要求，英雄属性/暗影波天赋scope仍保留。 |
| `/rows/1877`／`50ea53ff6b4217ca569e` | `hex`；context=base；神杖=False；魔晶=False；basis=user:U42 | `scope_context_retained`：沿U42保留投影期间剧毒之触产生妖术的条件；魔晶施法/牵引距离降低不能替换妖术时长或把它变为基础常驻效果。 |
| `/rows/2007`／`44f94dfd962227795472` | `invulnerable_untargetable`；context=base；神杖=False；魔晶=False；basis=two_ai | `scope_context_retained`：无敌是投影灵魂而非留在原地的本体；范围魔晶变化不证明本体安全、灵魂牵引边界或不可选中交互，原基础条件保留。 |

仍未认证：

- 无敌的是灵魂，不是留在原地的本体；不能攻击建筑的原说明保留。
- 英雄属性与其他技能天赋变化仍是上下文风险，不删除容器scope。

下一验证动作（未执行）：

- 后续分别无/有魔晶记录灵魂出发/牵引边界、薄葬结束治疗、剧毒之触妖术与本体位置；一级总伤害需独立数值口径，不从API原始damage_min/max19/25推总量。

### 暗影波（`dazzle_shadow_wave`，4行）

来源身份：英雄[50]；技能ID 5235；完整API根指针`/result/data/heroes/0/abilities/2`。

10级天赋施法距离加成+125→+100，API AbilityCastRange.bonuses及KV同名天赋字段对应；基础距离800、弹跳475和伤害范围185不同。

全部作用域与理由：官方智力及一级总伤害说明以英雄容器命中；暗影波施法天赋也为容器但完整定义可直接定位。不得将初始施法距离减少误作弹跳或伤害半径减少。

- `/heroes/14/hero_notes/0/note`（hero_container_context）：Base Intelligence reduced from 25 to 23
- `/heroes/14/hero_notes/1/note`（hero_container_context）：Damage at level 1 decreased from 47-53 to 46-52
- `/heroes/14/talent_notes/0/note`（hero_container_context）：Level 10 Talent Shadow Wave Cast Range decreased from +125 to +100

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/71`／`1d5c11a61b45934cb642` | `aoe_damage`；context=base；神杖=False；魔晶=False；basis=user_spot_check | `source_change_documented`：基础范围伤害在受治疗友军附近产生；10级天赋改初始施法距离，不改弹跳/伤害半径，多个邻近友军可造成多次伤害的条件保留。 |
| `/rows/72`／`b44683a66be3b0b0e923` | `aoe_damage`；context=scepter_upgrade；神杖=True；魔晶=False；basis=user_spot_check | `source_change_documented`：神杖允许敌方弹跳的aoe路径保留requires_scepter；天赋距离降低不说明所有敌人都可命中，也不消除友军近邻伤害路径。 |
| `/rows/1758`／`771f615b7fc5c8481b50` | `healing`；context=scepter_upgrade；神杖=True；魔晶=False；basis=user_spot_check | `source_change_documented`：需神杖且弹跳至敌人时才治疗附近友军；天赋范围与神杖倍率/额外攻击分开，不推广为基础敌方目标治疗。 |
| `/rows/1759`／`d27deb5cc39247959220` | `healing`；context=base；神杖=False；魔晶=False；basis=user_spot_check | `source_change_documented`：基础弹跳友军及戴泽自身治疗条件保留；初始施法天赋减小不等于治疗数值下降，智力/总伤害scope不被忽略。 |

仍未认证：

- 两条神杖行保留requires_scepter=true；基础友军路径不自动获得敌方弹跳/额外攻击。
- 总伤害受邻近多个友军可重复命中，不能由单次数值推总收益。

下一验证动作（未执行）：

- 后续按神杖及天赋两维记录初始目标、友军治疗/近邻伤害、敌军弹跳与多次伤害；区分戴泽自疗和神杖敌方弹跳治疗。

### 恶魔召唤（`enigma_demonic_conversion`，1行）

来源身份：英雄[33]；技能ID 5147；完整API根指针`/result/data/heroes/0/abilities/1`。

20级小谜团伤害天赋+30→+25；API eidolon_bonus_damage的基础values_float为空，变化在bonuses，不是基础伤害15/27/39/51变成25。

全部作用域与理由：官方天赋说明以英雄33容器覆盖，本技能KV直接含相应special_bonus_unique_enigma_3，适用学习该天赋的召唤物。

- `/heroes/8/talent_notes/0/note`（hero_container_context）：Level 20 Talent Eidolon Damage decreased from +30 to +25

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/2951`／`5e691771eec250500009` | `summons`；context=base；神杖=False；魔晶=False；basis=user:U43 | `source_change_documented`：沿U43保留生命代价召唤三只小谜团；减少的是20级天赋伤害，基础bonus空数组不等于已认证零伤害，分裂/回血/数量另核。 |

仍未认证：

- 沿U43召唤物事实保留；分裂恢复生命与伤害天赋是不同机制，不能由数值减少推分裂成功率。

下一验证动作（未执行）：

- 后续核对生命费用、三只初始召唤、成功攻击分裂与天赋伤害；空基础数组不能按零值已认证处理。

### 自然之怒（`furion_wrath_of_nature`，3行）

来源身份：英雄[53]；技能ID 5248；完整API根指针`/result/data/heroes/0/abilities/5`。

10级自然之怒基础伤害天赋+25→+30；基础100/140/180及每次后续命中加伤10%字段未变。

全部作用域与理由：官方天赋note以英雄53容器覆盖，但本定义damage.bonuses和KV对应；神杖缠绕并非此次直接数值改动。

- `/heroes/15/talent_notes/0/note`（hero_container_context）：Level 10 Talent Wrath of Nature Base Damage increased from +25 to +30

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/123`／`70d0a605f171efe3febe` | `aoe_damage`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：自然之怒须多个视野内有效目标才能连续跳跃；10级天赋基础伤害+25→+30不证明跳跃顺序、目标数或总伤害相同。 |
| `/rows/2346`／`d171d9dd08c3899a4d58` | `root`；context=scepter_upgrade；神杖=True；魔晶=False；basis=two_ai | `source_change_documented`：神杖缠绕所有命中目标且时长随弹跳次序增长的条件保留；本次伤害天赋不取消神杖要求，也不认证统一缠绕时长。 |
| `/rows/3166`／`8b0a56168cc9f9cffb21` | `unit_target_spell`；context=base；神杖=False；魔晶=False；basis=user:U102 | `source_change_documented`：沿U102保留单位/地点可选和视野内有效目标限制；天赋伤害变动不认证小地图自动选中或范围内目标合法性。 |

仍未认证：

- 不会命中视野外目标；神杖缠绕时长随弹跳次序增长，不能以基础天赋差值推实际总伤害或统一控制时长。

下一验证动作（未执行）：

- 后续按视野内有效目标、弹跳次序、天赋及神杖状态核对伤害/缠绕；小地图施放与单位/地点目标沿U102保留。

### 沸血之矛（`huskar_burning_spear`，2行）

来源身份：英雄[59]；技能ID 5272；完整API根指针`/result/data/heroes/0/abilities/1`。

burn_damage_max_pct 0.5→0.6在双语API与KV中对应官方最大生命烧灼说明；完整定义未出现新的作用条件证据。

全部作用域与理由：官方为精确技能note，无额外容器scope；但原API仍将最大生命烧灼/费用变化写在Incendiary旧命石说明，notes保留肉山例外。U184不允许以残留命石作基础正向机制证明。

- `/heroes/17/abilities/0/ability_notes/0/note`（direct_subject）：Max Health Burn increased from 0.5% to 0.6%

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/597`／`cc788fca5e2c9914a5eb` | `attack_modifier`；context=base；神杖=False；魔晶=False；basis=two_ai | `evidence_gap_retained`：保留普通攻击附加持续伤害及生命代价；0.5→0.6最大生命烧灼有字段和官方说明，但旧命石/肉山例外留下适用条件缺口，不能推所有基础攻击无条件烧灼。 |
| `/rows/3173`／`ceaa6206e064fedca3eb` | `unit_target_spell`；context=base；神杖=False；魔晶=False；basis=two_ai | `evidence_gap_retained`：主动对敌方单位施放的旧分类保留；不凭残留Incendiary命石解释最大生命烧灼条件，亦不把神杖额外投矛加到基础行。 |

仍未认证：

- 本次只记录字段0.6，不能声称全部基础攻击无条件具有该烧灼；神杖额外投矛亦不从两个基础旧行推出。

下一验证动作（未执行）：

- 后续明确不依赖旧命石文本的最大生命烧灼适用条件，并分别验证普通攻击/主动施放、肉山例外、生命消耗及多次叠加。

### 牺牲（`huskar_life_break`，8行）

来源身份：英雄[59]；技能ID 5274；完整API根指针`/result/data/heroes/0/abilities/4`。

冷却16/14/12→15/13/11，同时跳跃期间魔抗60→80；API冷却镜像与immunity_resist、KV两处一致。

全部作用域与理由：两个精确note分别限定冷却及while leaping魔抗；不把80%延伸至落地后或当成所有效果穿减益免疫证明。

- `/heroes/17/abilities/1/ability_notes/0/note`（direct_subject）：Cooldown decreased from 16/14/12s to 15/13/11s
- `/heroes/17/abilities/1/ability_notes/1/note`（direct_subject）：Magic Resistance while leaping increased from 60% to 80%

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/463`／`f4184f6f3bf0a6880288` | `applies_basic_dispel`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：施放时基础弱驱散引文保留；新冷却与跳跃期间80魔抗分开，不能把弱驱散延伸为全程免疫或再次驱散。 |
| `/rows/686`／`audit:huskar_life_break:attack_slow:base` | `attack_slow`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：命中后攻击减速原谓词保留；本次改跳跃魔抗与CD，不能把“Slow works on Spell Immune units”无条件扩展到所有攻击减速组件。 |
| `/rows/2269`／`audit:huskar_life_break:pierces_debuff_immunity:base` | `pierces_debuff_immunity`；context=base；神杖=False；魔晶=False；basis=user:U126 | `source_change_documented`：沿U126保留减速穿减益免疫的原裁定；80魔抗是哈斯卡自身跳跃阶段，不是伤害或所有效果穿免疫的新证据。 |
| `/rows/2398`／`cf7251563aa536f36e37` | `self_mobility`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：跃向目标及受到控制/目标极快位移会中止的条件保留；旧0.015秒片段不重写，完整原文可核，但未验证跳跃时窗和实际中断。 |
| `/rows/2583`／`26c821d7f9ac80d6467f` | `slow`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：命中后移动减速与其穿减益免疫原条件保留；不由自身魔抗80或冷却缩短推目标减速时长、伤害和控制收益不变。 |
| `/rows/2991`／`audit:huskar_life_break:forced_action:scepter` | `taunt`；context=scepter_upgrade；神杖=True；魔晶=False；basis=user_spot_check | `source_change_documented`：强迫敌人攻击哈斯卡限神杖升级；原requires_scepter=true保留，基础魔抗/CD变化不认证嘲讽对象选择或免疫交互。 |
| `/rows/3022`／`audit:huskar_life_break:terrain_walk:base` | `terrain_walk`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：原terrain_walk仅跃向目标的移动过程；不推广为自由持续穿地形，跳跃中止和寻路还需时序证据。 |
| `/rows/3174`／`56352c5d182ee83a8493` | `unit_target_spell`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：保留选择敌方单位的基础目标行为；两个参数变化不扩大目标类型，也不采用旧命石范围治疗/减速作为额外基础能力。 |

仍未认证：

- U126只保留减速穿减益免疫原裁定，不推广伤害、攻击减速或所有组件。
- self_mobility旧引文0.015被拆成数段但完整原文可读；不覆写旧引文；旧命石范围治疗/减速不作基础证据。

下一验证动作（未执行）：

- 后续按跳跃开始/中止/命中时间记录魔抗、驱散和减速；神杖强制攻击另验，1400单位/0.015秒目标位移中止条件保留。

### 猛禽之舞（`kez_raptor_dance`，5行）

来源身份：英雄[145]；技能ID 1501；完整API根指针`/result/data/heroes/0/abilities/4`。

完整英文对象与KV未变；中文note由英文换为中文，幻象吸血20%，非英雄单位不吸血。并无本技能基础数值变化。

全部作用域与理由：仅基础智力20→18、成长1.7→1.9以英雄145容器命中；其资源变化仍保留。旧healing/lifesteal引文和condition_notes却说非英雄/幻象均为减少吸血，与固定两期英文不一致。

- `/heroes/37/hero_notes/0/note`（hero_container_context）：Base Intelligence decreased from 20 to 18
- `/heroes/37/hero_notes/1/note`（hero_container_context）：Intelligence gain increased from 1.7 to 1.9

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/161`／`a553d93fa8416ec4c65c` | `aoe_damage`；context=base；神杖=False；魔晶=False；basis=two_ai | `scope_context_retained`：斩击须成功完成施法且敌人在周围范围内；本次仅吸血限制中译和英雄智力scope，不把无数值变化当施法成功率/伤害未受影响。 |
| `/rows/466`／`34d49f98bbe4145b8bfa` | `applies_basic_dispel`；context=base；神杖=False；魔晶=False；basis=two_ai | `scope_context_retained`：进入猛禽之舞状态时弱驱散的原条件保留；不可控制1秒与无敌0.2秒不同，中文吸血说明变化不证明整段驱散/免疫连续。 |
| `/rows/1791`／`f3094bee1ae808d5f1cf` | `healing`；context=base；神杖=False；魔晶=False；basis=two_ai | `evidence_gap_retained`：旧healing quote/条件说非英雄或幻象回复减少，固定两期英文已说非英雄不吸血、幻象20%；保留既存冲突，不改healing分类或把中译当新机制改动。 |
| `/rows/2015`／`7ff5b4e12460315eb2cb` | `invulnerable_untargetable`；context=base；神杖=False；魔晶=False；basis=two_ai | `scope_context_retained`：原无敌只在invuln_period=0.2秒，不能扩成1秒不可控制状态或整个斩击；英雄属性scope仍保留，未做时序实测。 |
| `/rows/2055`／`0d46ed5bd8d5d6d4b681` | `lifesteal`；context=base；神杖=False；魔晶=False；basis=two_ai | `evidence_gap_retained`：旧lifesteal quote将creep与illusion并列减量，当前固定英文明确creeps不吸血；保留两类目标差异与旧条件冲突，先补回复证据再讨论裁定。 |

仍未认证：

- 进入不可控制状态1秒与无敌0.2秒不同；成功完成施法才斩击，弱驱散不等于整段无敌。
- 旧healing分类不在本轮改成lifesteal或排除；只保留现有冲突。

下一验证动作（未执行）：

- 后续先审两条旧回复/吸血证据，再按英雄、幻象、非英雄单位分开记录成功施法后的伤害与回复；不可由中译说成7.42a新增禁吸血。

### 利爪飞掷（`kez_talon_toss`，3行）

来源身份：英雄[145]；技能ID 1503；完整API根指针`/result/data/heroes/0/abilities/6`。

固定伤害damage60/120/180/240→80/140/200/260，四等级均加20；双语API和KV同变。

全部作用域与理由：精确技能伤害note与基础智力/成长两个容器note共同保留；真击说明针对该固定伤害攻击，不是凯全部攻击。

- `/heroes/37/abilities/0/ability_notes/0/note`（direct_subject）：Damage increased from 60/120/180/240 to 80/140/200/260
- `/heroes/37/hero_notes/0/note`（hero_container_context）：Base Intelligence decreased from 20 to 18
- `/heroes/37/hero_notes/1/note`（hero_container_context）：Intelligence gain increased from 1.7 to 1.9

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/2256`／`44d0b9b85078983e9287` | `pierce_evasion`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：True Strike仅该技能施加的固定伤害攻击；伤害各级+20不授权凯所有攻击必中，智力/成长scope不删除。 |
| `/rows/2487`／`c059bf76c6485c442ae8` | `silence`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：利爪飞掷对目标固定伤害攻击并沉默的条件保留；伤害增加和沉默时长是不同维度，不推实战沉默覆盖或伤害类型新结论。 |
| `/rows/3183`／`53a9bc0036fa00575b0b` | `unit_target_spell`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：保留敌方单位目标与基础使用条件；固定攻击伤害提高不改变目标合法性证据，也不由通用名称推额外单位类型。 |

仍未认证：

- 固定伤害攻击不是普通基础攻击伤害公式；silence时长与投射物速度未变只属字面连续。

下一验证动作（未执行）：

- 后续核对该固定伤害攻击的真击与沉默落点、目标资格、资源变化及等级；不因伤害增加声称控制覆盖提高。

### 腾焰斗篷（`lina_flame_cloak`，3行）

来源身份：英雄[25]；技能ID 944；完整API根指针`/result/data/heroes/0/abilities/3`。

持续时间7→8、魔抗35→40；spell_amp30未变。API ability_is_granted_by_scepter=true与KV IsGrantedByScepter=1均明确神杖授予。

全部作用域与理由：两个技能note直接覆盖持续/魔抗；基础力量20→21及敏捷成长2.4→2.6以英雄25容器命中。三条旧行均需要神杖，即使spell_amp的context写base也不能删除要求。

- `/heroes/5/abilities/0/ability_notes/0/note`（direct_subject）：Magic Resistance increased from 35% to 40%
- `/heroes/5/abilities/0/ability_notes/1/note`（direct_subject）：Duration increased from 7s to 8s
- `/heroes/5/hero_notes/0/note`（hero_container_context）：Base Strength increased from 20 to 21
- `/heroes/5/hero_notes/1/note`（hero_container_context）：Agility gain increased from 2.4 to 2.6

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/2233`／`audit:lina_flame_cloak:phased:scepter` | `phased`；context=scepter_upgrade；神杖=True；魔晶=False；basis=two_ai | `source_change_documented`：需要神杖且技能开启时顺畅移动的原条件保留；持续7→8并不证明全部碰撞/阻挡都可穿过，魔抗变化单独记录。 |
| `/rows/2744`／`cf0bbd8cb0c25ec1a766` | `spell_amp`；context=base；神杖=True；魔晶=False；basis=user:U65 | `source_change_documented`：U65旧引文保留“当时材料未核神杖”的备注，当前API/KV直接支持神杖授予；spell_amp30未变但持续变长，不新增批准或断言总技能伤害不变。 |
| `/rows/3026`／`audit:lina_flame_cloak:terrain_walk:scepter` | `terrain_walk`；context=scepter_upgrade；神杖=True；魔晶=False；basis=two_ai | `source_change_documented`：神杖开启期间地形通行原分类保留；技能持续变长可能改变可通行窗口，不能由无障碍移动文字认证所有地图边界。 |

仍未认证：

- 更长持续时间可改变覆盖；30法术放大未变不能说技能伤害收益相同。

下一验证动作（未执行）：

- 后续按神杖开启时窗观察穿单位/地形、技能放大及魔抗；旧U65材料未核神杖的备注原样保留，同时引用现有直接字段，不新增裁定。

### 分则能成（`meepo_divided_we_stand`，1行）

来源身份：英雄[82]；技能ID 5433；完整API根指针`/result/data/heroes/0/abilities/5`。

经验惩罚统计窗口5→10秒，API xp_penalty_time和KV一致；中文魔晶说明新增翻译，非召唤本体定义变化。

全部作用域与理由：精确技能经验窗口note及基础移速310→305、敏捷成长2.1→2.0的容器note共同保留；旧summons引文“共享经验”不能替代当前按近期获得经验的米波数量计算惩罚的说明。

- `/heroes/25/abilities/0/ability_notes/0/note`（direct_subject）：Experience penalty time increased from 5s to 10s
- `/heroes/25/hero_notes/0/note`（hero_container_context）：Base Movement Speed decreased from 310 to 305
- `/heroes/25/hero_notes/1/note`（hero_container_context）：Agility gain decreased from 2.1 to 2.0

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/2968`／`8f238d372d0db5e81a33` | `summons`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：保留召唤另一米波的基础事实；旧“共享经验”引文不能替代当前10秒窗口内按获得经验个体数惩罚的规则，魔晶译文与旧命石不用于扩展基础召唤。 |

仍未认证：

- 经验窗口不是等级升级间隔，不能根据10秒推经验分配公式或叠加；残留命石升级/属性分配说明不作基础证据。
- 魔晶英文的disarming/disabling受事角色不以中文句法猜运行结果，保留升级角色证据边界。

下一验证动作（未执行）：

- 后续记录不同米波在窗口内获得经验的时序与分摊；召唤、共享物品、共享死亡分别核对，魔晶抓取/抛投及伤害共享另列升级验证。

### 窒碍短匕（`phantom_assassin_stifling_dagger`，3行）

来源身份：英雄[44]；技能ID 5190；完整API根指针`/result/data/heroes/0/abilities/0`。

attack_factor负向数组-70/-55/-40/-25→-75/-60/-45/-30，tooltip正向30/45/60/75→25/40/55/70；两组API/KV均直接保留。

全部作用域与理由：精确note描述正向攻击伤害比例降低；未变天赋bonus在负向字段为+20、tooltip为+15，两期同样不一致，不能用100+factor公式认证带天赋表示等价。

- `/heroes/13/abilities/0/ability_notes/0/note`（direct_subject）：Attack Damage decreased from 30/45/60/75% to 25/40/55/70%

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/1519`／`906e413b39050ff6384a` | `grant_vision`；context=base；神杖=False；魔晶=False；basis=two_ai | `evidence_gap_retained`：短匕行进与命中时附近视野的条件保留；两个伤害表示虽变更一致，但未变天赋+20/+15不一致仍是来源缺口，不推完整伤害公式或视距。 |
| `/rows/2633`／`060b0ebfce87092d6fbf` | `slow`；context=base；神杖=False；魔晶=False；basis=two_ai | `evidence_gap_retained`：减速限非减益免疫敌人；伤害双表示和天赋不一致需保留，不能由正向tooltip推所有技能组件或免疫目标均受同样减速。 |
| `/rows/3225`／`e6b6b1a9658bc34c0ef8` | `unit_target_spell`；context=base；神杖=False；魔晶=False；basis=two_ai | `evidence_gap_retained`：保留敌方单位目标的基础行为；负向attack_factor与正向tooltip不能在带天赋状态无条件互换，不择一声称运行伤害已验证。 |

仍未认证：

- 视野/减速/单位目标旧事实并不是完整伤害公式；天赋证据缺口不能用“数字已对账”掩盖。

下一验证动作（未执行）：

- 后续按等级、有/无天赋和攻击附加效果核伤害，独立观察短匕飞行/命中视野及非减益免疫目标的减速；先保留双表示差异，不择一当运行真值。

### 刀光谍影（`riki_backstab`，3行）

来源身份：英雄[32]；技能ID 5144；完整API根指针`/result/data/heroes/0/abilities/4`。

击杀额外经验130/260/390→100/200/300、助攻100→50；fade_delay4/3/2未变。此subject是隐身/经验大招，不等同riki_innate_backstab。

全部作用域与理由：两个技能经验note直接命中，基础敏捷30→26及一级伤害52-56→48-52以英雄32容器命中；不重复首批已审的另一个Riki主体。

- `/heroes/7/abilities/1/ability_notes/0/note`（direct_subject）：Bonus XP Hero Kill decreased from 130/260/390 to 100/200/300
- `/heroes/7/abilities/1/ability_notes/1/note`（direct_subject）：Bonus XP Assist decreased from 100 to 50
- `/heroes/7/hero_notes/0/note`（hero_container_context）：Base Agility decreased from 30 to 26
- `/heroes/7/hero_notes/1/note`（hero_container_context）：Damage at level 1 decreased from 52-56 to 48-52

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/926`／`f72f21ebc7ca561127ed` | `break_sensitive`；context=base；神杖=False；魔晶=False；basis=field:IsBreakable | `source_change_documented`：沿原IsBreakable字段保留可破坏事实；经验奖励改变不证明破坏对奖励、已隐身状态或重新隐身的具体作用，且此主体不是先天背刺。 |
| `/rows/1445`／`35ece1306e9c0f7fd322` | `economy`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：economy只对应英雄击杀/助攻额外经验，分别100/200/300与50；不扩成金币奖励，也不把基础敏捷变化当此技能伤害公式。 |
| `/rows/1981`／`f9e97d0e987b7c1f3f62` | `invisibility`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：遁入阴影后隐身、攻击显形与fade_delay字段保留；经验削减和英雄属性变化不认证实际隐身覆盖或侦测结果。 |

仍未认证：

- economy只支持额外经验，不新增额外金币；敏捷变化不使本大招变为背刺敏捷伤害公式。

下一验证动作（未执行）：

- 后续按英雄击杀/助攻来源核经验奖励，另验破坏对新隐身/奖励的具体作用和攻击显形；旧IsBreakable字段不授权扩展禁用范围。

### 烟幕（`riki_smoke_screen`，4行）

来源身份：英雄[32]；技能ID 5142；完整API根指针`/result/data/heroes/0/abilities/0`。

冷却15/14/13/12→16/15/14/13；API两处镜像及KV一致。两期miss_rate均55/60/65/70，而旧blind quote写40/50/60/70。

全部作用域与理由：技能冷却note直接命中，敏捷/一级伤害以英雄容器命中；致盲旧数值冲突是既存引文问题，不是本次冷却补丁新增。

- `/heroes/7/abilities/0/ability_notes/0/note`（direct_subject）：Cooldown increased from 15/14/13/12s to 16/15/14/13s
- `/heroes/7/hero_notes/0/note`（hero_container_context）：Base Agility decreased from 30 to 26
- `/heroes/7/hero_notes/1/note`（hero_container_context）：Damage at level 1 decreased from 52-56 to 48-52

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/536`／`a53442cc42301fcba649` | `armor_reduction`；context=shard_upgrade；神杖=False；魔晶=True；basis=two_ai | `source_change_documented`：魔晶减甲仅敌人在烟幕中时，requires_shard保留；基础冷却延长不使无魔晶也有减甲，单位友方选中限制另留原文。 |
| `/rows/791`／`0dd492cfa75e6b123b4f` | `blind`；context=base；神杖=False；魔晶=False；basis=two_ai | `evidence_gap_retained`：旧blind quote数值40/50/60/70与固定两期miss_rate55/60/65/70不符；这是历史引文冲突，原文和标签保留，不说成本次冷却改动导致的新致盲变化。 |
| `/rows/1579`／`audit:riki_smoke_screen:ground_zone:base` | `ground_zone`；context=base；神杖=False；魔晶=False；basis=user:U83 | `source_change_documented`：沿U83保留烟幕地面区域类别，旧quote为空不补造；CD延长不证明驻留、离区残留或新区域伤害行为。 |
| `/rows/2497`／`eceba00df5609ea59f76` | `silence`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：沉默须敌人处于烟幕中，且原note不阻止主动装备；CD增加不认证沉默实际覆盖，也不把魔晶减甲/不可友方选中推广为基础。 |

仍未认证：

- 魔晶减甲行仍需魔晶；沉默不阻止主动装备使用，ground_zone沿U83保留且不扩展为额外伤害区。

下一验证动作（未执行）：

- 后续先审blind旧quote，再按等级和魔晶记录烟幕内致盲、沉默、减甲及离开范围后的状态；不以冷却对账认证覆盖率。

### 掘地穿刺（`sandking_burrowstrike`，4行）

来源身份：英雄[16]；技能ID 5102；完整API根指针`/result/data/heroes/0/abilities/0`。

仅神杖spine_damage_pct由75→70，API values_scepter与KV special_bonus_scepter对应；基础AbilityDamage80/150/220/290未变。

全部作用域与理由：精确note限定神杖产生的Stinger伤害；本批四行均为基础路径伤害/位移/眩晕/地形通行，应记录升级参数范围而不把它改成基础伤害降低。

- `/heroes/3/abilities/0/ability_notes/0/note`（direct_subject）：Aghanim's Scepter Stinger damage decreased from 75% to 70%

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/307`／`057a3f88306fae3d7596` | `aoe_damage`；context=base；神杖=False；魔晶=False；basis=two_ai | `scope_context_retained`：基础穿刺路径伤害条件保留；降低的是神杖延迟Stinger攻击伤害75%→70%，不是基础80/150/220/290伤害或整个路径伤害统一降低。 |
| `/rows/2438`／`audit:sandking_burrowstrike:self_mobility:base` | `self_mobility`；context=base；神杖=False；魔晶=False；basis=two_ai | `scope_context_retained`：保留钻地向前移动的基础事实；神杖刺针伤害变化不改旧基础升级要求，实际位移距离/碰撞与alt-cast仍未认证。 |
| `/rows/2907`／`cf8bb550912e8074637c` | `stun`；context=base；神杖=False；魔晶=False；basis=two_ai | `scope_context_retained`：基础穿出地面命中上方敌人才眩晕；神杖伤害百分比变化不能当作基础眩晕参数变化或稳定控制覆盖证明。 |
| `/rows/3045`／`audit:sandking_burrowstrike:terrain_walk:base` | `terrain_walk`；context=base；神杖=False；魔晶=False；basis=user:U96 | `scope_context_retained`：沿U96保留掘地穿刺过程地形通行；不由神杖Stinger参数推广任意穿地形，也不将其改为需要神杖的旧行。 |

仍未认证：

- 不触发法术格挡/反射的原说明、alt-cast与U96地形通行条件保留；本轮无运行认证。

下一验证动作（未执行）：

- 后续基础穿刺路径与神杖延迟0.8秒刺针攻击分开观察；需要对Stinger引用定义及实际攻击结算另补，不能把70%套整个穿刺。

### 活性护甲（`shredder_reactive_armor`，4行）

来源身份：英雄[98]；技能ID 5526；完整API根指针`/result/data/heroes/0/abilities/2`。

双语notes_loc新增相同英文：闪避/致盲/高坡导致的攻击未命中仍增加活性护甲层数；KV完整定义不变。官方明确now，是触发条件实质变化。

全部作用域与理由：该hero_note同时登记精确subject与英雄98容器；不能把KV不变或中文仍为英文当作纯翻译/无影响。原行关联新增层数、回血及神杖护盾上下文都应保留。

- `/heroes/31/hero_notes/0/note`（subject_and_hero_context）：Attacks that miss Timbersaw (due to evasion, blindness, or uphill disadvantage) now provide Reactive Armor stacks

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/325`／`275e3ecde7d1c2f374f2` | `aoe_damage`；context=scepter_upgrade；神杖=True；魔晶=False；basis=two_ai | `evidence_gap_retained`：神杖主动后延迟爆炸的条件保留；新增miss叠层规则有官方/API文字而无KV执行证据，不能据神杖爆炸数值未变断言收益连续。 |
| `/rows/935`／`8ec49feb3a2cb5975858` | `break_sensitive`；context=base；神杖=False；魔晶=False；basis=field:IsBreakable | `evidence_gap_retained`：保留破坏阻止新层、已有层有效的原说明；新增闪避/致盲/高坡miss也叠层，与破坏交互需事件证据，KV不变不能关闭语义门禁。 |
| `/rows/1241`／`8b64c6b15da1e5814a65` | `damage_block`；context=scepter_upgrade；神杖=True；魔晶=False；basis=two_ai | `evidence_gap_retained`：神杖主动给满层和护盾、按附近敌方英雄增盾的旧条件保留；miss叠层实质变化不能被纯KV连续掩盖，护盾增长/爆炸结算仍需验证。 |
| `/rows/1847`／`0c79f5452c90546153db` | `healing`；context=base；神杖=False；魔晶=False；basis=two_ai | `evidence_gap_retained`：基础回复来自叠层且破坏仅阻止新层；官方新增未命中攻击也给层数，会改变回复触发范围，不把旧“受到攻击”泛读成已经覆盖并验证。 |

仍未认证：

- 破坏阻止新层、已有层仍有效的原说明保留，但新增miss触发与破坏的时序未验证。
- 新增规则有官方与API文字，缺少可独立核查执行路径/事件；全部四行保留evidence_gap，不开放准入。

下一验证动作（未执行）：

- 后续构造命中、闪避、致盲、高坡未命中及破坏状态分别记录层数事件；再区分被动层数收益与神杖主动给满层/护盾/爆炸，需运行证据而非只看KV。

### 白骨护卫（`skeleton_king_bone_guard`，3行）

来源身份：英雄[42]；技能ID 5087；完整API根指针`/result/data/heroes/0/abilities/1`。

耗魔70/80/90/100→70/85/100/115，首级70不变；API mana_costs与special_values镜像、KV顶层AbilityManaCost一致。

全部作用域与理由：精确骨灵卫士耗魔note加敏捷成长1.7→1.5容器note；充能积累、主动花费与骷髅死亡复活是不同阶段。

- `/heroes/12/abilities/0/ability_notes/0/note`（direct_subject）：Mana Cost increased from 70/80/90/100 to 70/85/100/115
- `/heroes/12/hero_notes/0/note`（hero_container_context）：Agility gain decreased from 1.7 to 1.5

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/937`／`a8e0158da70d65a2dcd5` | `break_sensitive`；context=base；神杖=False；魔晶=False；basis=field:IsBreakable | `source_change_documented`：原破坏阻止获得新充能说明保留；主动耗魔上升不证明已有充能、骷髅或复活被破坏禁用，具体阶段不混淆。 |
| `/rows/2308`／`3f766387df29867f96c6` | `respawn`；context=base；神杖=False；魔晶=False；basis=user:U65 | `source_change_documented`：沿U65保留召唤的骷髅被击杀后只复活一次；不扩为英雄复活，耗魔改变主动可用性而非这条复活条件已实测连续。 |
| `/rows/2975`／`e9e16237ad7a7955cf4d` | `summons`；context=base；神杖=False；魔晶=False；basis=two_ai | `source_change_documented`：消耗击杀充能召唤可复活骷髅且U33纳入不可控召唤物的旧范围保留；首级耗魔未变、其余增加，不认证数量/持续价值连续。 |

仍未认证：

- 耗魔增加可能限制主动召唤，旧复活一次和生命持续40秒不等于实际召唤数量/价值连续。

下一验证动作（未执行）：

- 后续分开记录击杀充能、破坏下新充能、主动消耗及骷髅被杀后一次复活；U33/U65召唤物/复活范围保留，不套到英雄复活。

### 静如古墓（`visage_silent_as_the_grave`，3行）

来源身份：英雄[92]；技能ID 683；完整API根指针`/result/data/heroes/0/abilities/3`。

基础冷却45.75→45.5，KV另每级变化-0.75→-0.5；API只有基础值及冷却镜像，没有独立hero_levelup对应，整等级公式不能称三源闭合。

全部作用域与理由：官方note把完整冷却描述为增加，不能只看基础值下降说冷却更短；智力成长2.9→2.6与总伤害成长3.1→3.0为容器上下文，后者不从原始API damage_min/max21/31推算。

- `/heroes/27/abilities/0/ability_notes/0/note`（direct_subject）：Cooldown increased from 45.75s - 0.75s per level to 45.5s - 0.5s per level
- `/heroes/27/hero_notes/0/note`（hero_container_context）：Intelligence gain decreased from 2.9 to 2.6
- `/heroes/27/hero_notes/1/note`（hero_container_context）：Damage gain per level decreased from 3.1 to 3.0

| 原continuity位置／review_id | 机制、原条件和依据 | 人工结论与保留边界 |
|---|---|---|
| `/rows/1705`／`8ecbb274dcd736a8f8e3` | `haste`；context=base；神杖=False；魔晶=False；basis=two_ai | `evidence_gap_retained`：基础飞行移速在攻击/施法后结束；API仅基础CD45.5，缺每级-0.5对应，不能称冷却更快或推整等级移速覆盖。 |
| `/rows/1999`／`147833f273685fdc74c6` | `invisibility`；context=scepter_upgrade；神杖=True；魔晶=False；basis=two_ai | `evidence_gap_retained`：隐身只在神杖下给予维萨吉和佣兽且随飞行结束；API冷却成长缺口保留，不能将基础飞行的无神杖条件移给隐身。 |
| `/rows/3062`／`01446e96e90f96d8d089` | `terrain_walk`；context=base；神杖=False；魔晶=False；basis=two_ai | `evidence_gap_retained`：基础开启后到攻击/施法/结束前的飞行通行条件保留；KV成长变化有官方证据但API未独立展示，不认证实际等级冷却或地图通行窗口。 |

仍未认证：

- 两条基础飞行/移速行与一条神杖隐身行分开；攻击或施法失去飞行/移速，隐身随飞行结束。
- 保留API成长和总伤害口径缺口，不开放任何地形通行/隐身实时能力。

下一验证动作（未执行）：

- 后续按实际英雄等级记录冷却、起算位置和取整；分别无/有神杖观察移速/飞行结束与隐身解除，不能仅基础45.5作为全等级结果。

## 交付边界

机器可固定的人工原稿为`reports/patch742a-mechanics-completion-20261202/batch5-assessments.json`。每行保存review_id、subject、mechanism、baseline行SHA、continuity指针、原blockers/condition/basis，以及原quotes、condition_notes、applied_user_decision、历史批准状态及完整original_continuity_row；每主体附完整来源差异、全部note和后续动作。

三类outcome用于组织证据，既不是新用户裁决，也不意味着50条来源变化记录可以直接准入。所有原条件及关闭能力保留；后续旧quote更正、机制规则或数据用途改变仍需明确证据和既有决策流程。
