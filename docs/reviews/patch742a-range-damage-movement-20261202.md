# 7.42a第四批机制审阅：施法范围、基础伤害与移速

本批固定7主体、27条原工程事实；参数变化均有固定两期中英API、完整KV及官方说明可核对。25条记录参数变化，2条另明确保留战斗专注旧引文中的抗性术语冲突；这两条也记录参数变化，分类仅突出其历史措辞边界，不构成新裁决。阶段实现入口为[第四批机制审阅包](../mechanics-review-packet-batch4.md)。

全部27行的`official_note_scope_requires_review`、`raw_record_changed`、`script_block_changed`共81个原阻断均保留，`source_equivalent`不升为true。原7.42批准仅`7.42:c079`为true，沿U183保留；其余26行为false。全部目标7.42a批准、正式准入、行动建议、评分、训练和运行时认证仍关闭。

本批与前三批82行无交集：累计工程审阅覆盖109行，尚未覆盖318行；原427条生效工程队列不减少。单独本批外400行不等于累计未覆盖318行。既有第三批固定包保持原字节，本文件只记录本批证据与语义边界。

## 固定来源与完整差异

- 原行：`reports/patch742a-mechanics-20261201/r1/continuity.json`，SHA256 `b8b057049b37b8ca1528a121c41dc5874bbc0591fc322188e66360532639d49f`。下表`/rows/N`为该文档零起始位置，不用于推断游戏身份。
- 官方说明：`knowledge/mechanics/reviews/patch-update-2026-12-01/valve-patchnotes-7.42a-english.json`，SHA256 `e0a08c6ceca0fa3d7900d9644f1db0d76a970ae07feeb53b518c30cda13d3770`；本次无联网更新或新采集。
- API：`knowledge/hero-capabilities/snapshots/{2026-11-19,2026-12-01}/sources/hero-<ID>-{english,schinese}.json`；完整对象根为`/result/data/heroes/0/abilities/<索引>`，同时核对hero/ability数值ID、name及容器归属。
- KV：`knowledge/game-files/snapshots/{2026-11-19,2026-12-01}/sources/scripts/npc/heroes/npc_dota_hero_<owner>.txt`；按`DOTAHeroes/<owner>/AbilityDefinitions/<subject>`定位完整定义，不能以相同值或附近token替代字段selector。

范围包含28个完整API对象、14个完整KV定义、24个不同API/KV原文件及1个官方说明文件，共25个来源文件、7条精确技能说明。API共45处完整差异：44个数值差异（28个替换、8个添加、8个删除）及1个中文文本差异；KV共7个标量token变化。其他字段字面未变不证明语义、实战可用性或收益不变。

- 缚魂：`[700,800,900]→[800]`在中英`cast_ranges`及对应special_values共4个替换、8个删除；不能用zip漏掉尾项，也不能将源数组长度改写为技能等级数量。
- 孵化蜘蛛：`[100]→[100,125,150]`在中英`mana_costs`及对应special_values共8个添加；不把重复填充后的旧数组冒充原始证据。
- 战斗专注：中文`desc_loc`仅给“状态抗性”添加`<font color='#b99012'>…</font>`；应固定整段old/new文本及该处变化，不采用通用HTML剥离或任意ignore规则。

所有7条官方scope均为精确subject，hero_ids、mechanisms与capability_blocks为空；没有额外全局或英雄容器命中，工程依赖也均为空。这仅界定本次检查范围，不代表全局交互已经认证。

## 逐主体与逐行记录

### 绝笔（`grimstroke_dark_artistry`，2条）

基础damage数组100/160/220/280改为110/160/210/260；完整中英对象各仅第一、第三、第四个数值叶变化，第二级160未变；完整KV同一value数组变化。

来源身份：英雄121、技能8000、能力索引0；API `/special_values/2/values_float`；KV `AbilityValues/damage/value`。

两期完整中英API、完整KV和官方说明支持基础伤害重配。API /special_values/2（name=damage）与KV AbilityValues/damage/value精确对应；其他对象字段字面未变不证明沿途命中、天赋和实际伤害连续。

官方说明指针：`/heroes/34/abilities/0/ability_notes/0/note`。

| 原行指针／review_id | 机制／原条件与依据 | 本次人工审阅边界 |
|---|---|---|
| `/rows/124`／`5559e4adca027a5b936a` | `aoe_damage`；context=base；需神杖=否；需魔晶=否；basis=two_ai；旧批准=false | 记录基础伤害重配及旧多敌人命中引文；每碰到敌人累积额外伤害与本次基础数组分开，等级二不变，不推总伤害或全部等级均加强。 |
| `/rows/2577`／`7b070a48bba8ec1b1a8a` | `slow`；context=base；需神杖=否；需魔晶=否；basis=two_ai；旧批准=false | 保留墨迹命中敌人才减速的基础条件及原减速字段；伤害参数变化不认证命中覆盖、曲线路径、天赋或实际控制收益不变。 |

未认证范围：

- 基础伤害变化与每命中英雄/小兵的额外伤害分开；不把旧quote“每碰到一个敌人伤害增加”换算成已验证的整段总伤害。
- 曲线墨迹与多样施法直线模式的命中、投射物及视野范围未验证；保留原字段，不由参数对账推广。
- 来源中的旧命石说明不作为基础正向机制证据；天赋+70%的字段保留，不认证所有天赋状态或泛称各级均加强。

### 缚魂（`grimstroke_soul_chain`，3条）

施法距离从700/800/900重配为800；cast_ranges与special_values/7（AbilityCastRange）都由三元素缩为单元素，双语完整对象均保留替换和删除差异；KV顶层AbilityCastRange同样由数组文字改为单值。

来源身份：英雄121、技能6491、能力索引4；API `/cast_ranges；/special_values/7/values_float`；KV `AbilityCastRange`。

两期中英API的两个对应位置、完整KV与官方说明均支持施法距离重配。必须保留原数组长度，不能通过zip漏掉删除项，不能把固定单值源表示误称为新能力等级数量。

官方说明指针：`/heroes/34/abilities/1/ability_notes/0/note`。

| 原行指针／review_id | 机制／原条件与依据 | 本次人工审阅边界 |
|---|---|---|
| `/rows/1512`／`11f8deeb7ed20df6128f` | `grant_vision`；context=base；需神杖=否；需魔晶=否；basis=two_ai；旧批准=false | 视野仅在两名单位实际受到缚魂连接束缚时涉及；施法距离改为800不等于连接半径或视距，不认证目标选择和视野覆盖。 |
| `/rows/2042`／`6a0747abebee385b69d5` | `leash`；context=base；需神杖=否；需魔晶=否；basis=user_spot_check；旧批准=false | 保留目标与另一敌方英雄实际连接期间的leash、无法闪烁等旧引文；800为施法距离，不替换连接/断链距离，不把user_spot_check升为目标补丁批准。 |
| `/rows/3169`／`9d96698bc4e903ca63d6` | `unit_target_spell`；context=base；需神杖=否；需魔晶=否；basis=two_ai；旧批准=false | 保留以敌方英雄为初始目标的unit_target_spell条件；API两份施法范围数组的删除项完整记录，不据此认证复制/反射、重新连接或全局交互。 |

未认证范围：

- 800是施法距离，不能代替chain_latch_radius=600、chain_break_distance=700或leash_limit_multiplier=1.3。
- 视野与leash须两名目标实际连接，初始目标/重新连接、闪烁限制及视野覆盖未实测；施法距离变化可能改变可选目标。
- 原说明的单位目标技能复制与天赋反射伤害文字保留；本批不验证复制/反射交互，不因没有额外scope命中而认证全局语义安全。

### 暗绘（`grimstroke_dark_portrait`，3条）

幻象images_movespeed_bonus由30改为25；完整双语对象仅special_values/6数值变化，完整KV AbilityValues/images_movespeed_bonus/value同变。

来源身份：英雄121、技能7852、能力索引3；API `/special_values/6/values_float`；KV `AbilityValues/images_movespeed_bonus/value`。

两期中英API、完整KV及官方说明支持幻象额外移速30%→25%；API ability_is_granted_by_scepter=true、KV IsGrantedByScepter=1与三条旧行requires_scepter=true均保留。

官方说明指针：`/heroes/34/abilities/2/ability_notes/0/note`。

| 原行指针／review_id | 机制／原条件与依据 | 本次人工审阅边界 |
|---|---|---|
| `/rows/1300`／`c3d3ed7133c57caf557f` | `debuff_immunity`；context=base；需神杖=是；需魔晶=否；basis=two_ai；旧批准=false | 神杖授予的墨色幻象具减益免疫，requires_scepter=true原样保留；本次降低的是幻象额外移速，不赋予英雄本人减益免疫或认证抗性结算。 |
| `/rows/1905`／`537fa7ccf80ca313ed93` | `illusions`；context=base；需神杖=是；需魔晶=否；basis=two_ai；旧批准=false | 保留持有神杖、对敌方英雄施放后制造墨色幻象的条件；幻象移速30→25可对账，复制/物品效能/实际伤害和追击收益未验证。 |
| `/rows/3167`／`710dbecd684b40663ea5` | `unit_target_spell`；context=base；需神杖=是；需魔晶=否；basis=two_ai；旧批准=false | 原context=base与requires_scepter=true同时保留，基础标签不取消神杖授予条件；以敌方英雄为目标的字段连续不证明实际可施放性和所有交互连续。 |

未认证范围：

- 减益免疫与移速加成属于制造的墨色幻象，不能转给天涯墨客本人；神杖授予条件不因原context=base而消失。
- 原目标为敌方英雄；幻象复制、物品效能、输出/承伤和魔法抗性原参数各自保留，不推实际继承或总伤害。
- 移速降低可能改变追击与攻击覆盖；旧文字未变不等于幻象收益、控制效果或存活不受影响。

### 孵化蜘蛛（`broodmother_spawn_spiderlings`，3条）

耗魔源表示[100]改为[100,125,150]；mana_costs与special_values/13（AbilityManaCost）各新增两个元素，双语共8个added数值叶；完整KV顶层AbilityManaCost由100改为100 125 150。

来源身份：英雄61、技能5279、能力索引5；API `/mana_costs；/special_values/13/values_float`；KV `AbilityManaCost`。

两期中英API、完整KV和官方说明支持耗魔100→100/125/150；第一项100未变、等级二三新增显示不能用重复填充后的数组冒充原文。其他完整对象/定义未变。

官方说明指针：`/heroes/18/abilities/0/ability_notes/0/note`。

| 原行指针／review_id | 机制／原条件与依据 | 本次人工审阅边界 |
|---|---|---|
| `/rows/2542`／`aff92ef822270c470a09` | `slow`；context=base；需神杖=否；需魔晶=否；basis=two_ai；旧批准=false | 基础命中即造成slow_duration=4的减速，不要求目标死亡；耗魔数组扩展与减速条件分开，不将孵化死亡前提套到减速。 |
| `/rows/2944`／`audit:broodmother_spawn_spiderlings:summons:base` | `summons`；context=base；需神杖=否；需魔晶=否；basis=two_ai；旧批准=false | 保留感染期间死亡才孵化小蜘蛛的前提，buff_duration=20与减速4秒分开；耗魔增加不认证孵化数量、繁殖、成功率或施放次数。 |
| `/rows/3137`／`b1a4b491256547016908` | `unit_target_spell`；context=base；需神杖=否；需魔晶=否；basis=two_ai；旧批准=false | 保留基础单位目标行为及旧字段依据；mana_costs与AbilityManaCost的[100]→[100,125,150]均保留原长度，不把同类技能默认数组补齐为原证据。 |

未认证范围：

- 命中造成伤害与减速，不要求目标死亡；孵化则需目标在感染期间被击杀，两个条件必须区分。
- 原buff_duration=20与slow_duration=4不同；小蜘蛛持续40、数量4/5/6、后续繁殖和天赋均不能由耗魔对账认证。
- 更高等级耗魔变化可能影响可用性与施放次数，不认证资源循环、孵化成功率或实际召唤数量。

### 狂战士之怒（`troll_warlord_berserkers_rage`，6条）

bonus_move_speed由15/25/35/45改为15/20/25/30；完整中英对象special_values/0各后三项变化，首级15不变；完整KV AbilityValues/bonus_move_speed/value同变。

来源身份：英雄95、技能5508、能力索引4；API `/special_values/0/values_float`；KV `AbilityValues/bonus_move_speed/value`。

两期中英API、完整KV及官方说明支持近战形态额外移速重配，天赋+20和IsBreakable=1字面保留。历史U44可被破坏裁定保留，但旧user:U44 basis不变为7.42a批准。

官方说明指针：`/heroes/29/abilities/0/ability_notes/0/note`。

| 原行指针／review_id | 机制／原条件与依据 | 本次人工审阅边界 |
|---|---|---|
| `/rows/662`／`audit:troll_warlord_berserkers_rage:attack_modifier:base` | `attack_modifier`；context=base；需神杖=否；需魔晶=否；basis=user_spot_check；旧批准=false | 保留攻击附加效果依近战/远程形态而异的旧事实；近战诱捕与远程残废分开，移速重配不认证触发率、附加伤害或攻击收益。 |
| `/rows/700`／`audit:troll_warlord_berserkers_rage:attack_slow:base` | `attack_slow`；context=base；需神杖=否；需魔晶=否；basis=two_ai；旧批准=false | 攻击减速属于远程形态攻击触发残废，不推广至近战诱捕；本次近战移速变化不证明远程残废控制覆盖不变。 |
| `/rows/966`／`c9b54a71e7ad30afe50c` | `break_sensitive`；context=base；需神杖=否；需魔晶=否；basis=user:U44；旧批准=false | 保留U44“能被破坏”的历史裁定和IsBreakable=1字段；原break_conditions_en为空，不能推断破坏具体禁用哪些形态效果，旧basis不新增7.42a批准。 |
| `/rows/1700`／`4ff724ada5d9ad33a99b` | `haste`；context=base；需神杖=否；需魔晶=否；basis=two_ai；旧批准=false | 额外移速限近战形态，基础15/25/35/45改为15/20/25/30且天赋+20保留；首级未变，不推最终移速、叠加或追击覆盖。 |
| `/rows/2363`／`audit:troll_warlord_berserkers_rage:root:base` | `root`；context=base；需神杖=否；需魔晶=否；basis=two_ai；旧批准=false | 保留近战攻击概率诱捕的条件，不与远程残废互换；移速数值对账不验证诱捕触发、持续时间、位移限制或免疫交互。 |
| `/rows/2686`／`4a47a8d0b3c72d8d160a` | `slow`；context=base；需神杖=否；需魔晶=否；basis=two_ai；旧批准=false | 移动减速属于远程形态攻击概率触发残废；本次近战自身移速变化与敌方减速分开，不声称旧减速收益或命中机会连续。 |

未认证范围：

- 额外移速及概率诱捕属于近战形态；残废附加伤害、移动减速和攻击减速属于远程形态，不把不同形态条件合并。
- U44仅记录“能被破坏”，未逐组实测；旧break_conditions_en为空，不能推断破坏具体禁用诱捕、残废或移速的范围。
- 近战诱捕、远程残废触发概率和持续时间、伪随机、免疫与实际输出未实测；首级未变和天赋+20不代表所有等级最终移速相同。

### 战斗专注（`troll_warlord_battle_trance`，7条）

movement_speed由35改为30；完整中英对象special_values/4数值变化，完整KV AbilityValues/movement_speed/value同变。另仅中文desc_loc把“状态抗性”加上固定font标签，英文和其余原文未变。

来源身份：英雄95、技能5512、能力索引5；API `/special_values/4/values_float；中文/desc_loc`；KV `AbilityValues/movement_speed/value`。

参数变化由两期中英API、完整KV与官方说明对应；唯一中文文本变化须固定完整old/new字符串，不用通用HTML剥离或任意ignore。status_resistance=15/20/25在两期来源均保留；7.42:c079沿用U183的旧补丁批准true，目标补丁批准仍false。

官方说明指针：`/heroes/29/abilities/1/ability_notes/0/note`。

| 原行指针／review_id | 机制／原条件与依据 | 本次人工审阅边界 |
|---|---|---|
| `/rows/487`／`9030410c6da5414d485d` | `applies_basic_dispel`；context=base；需神杖=否；需魔晶=否；basis=two_ai；旧批准=false | 施放时基础弱驱散条件保留，strong_dispel天赋另列；movement_speed降低与中文字体包装不认证驱散具体覆盖或全部天赋状态。 |
| `/rows/1288`／`audit:troll_warlord_battle_trance:death_prevention:base` | `death_prevention`；context=base；需神杖=否；需魔晶=否；basis=user:U83；旧批准=false | 保留U83“专注期间不会因伤害阵亡”历史依据及原斧王淘汰之刃例外；不泛化不可死亡、不恢复execute排除行，7.42a批准仍false。 |
| `/rows/1534`／`062386e9d9312364613b` | `grant_vision`；context=base；需神杖=否；需魔晶=否；basis=two_ai；旧批准=false | 保留战斗专注期间有攻击目标才获得该目标视野的条件；移速下降可能影响追击与目标变化，不据旧文字不变认证视野覆盖。 |
| `/rows/1699`／`67c4f04a8aafa1268b03` | `haste`；context=base；需神杖=否；需魔晶=否；basis=two_ai；旧批准=false | 记录自身移速35→30，同时保留旧haste quote中的“减速抗性”与固定双期API“状态抗性”不一致；沿U183旧裁定，不把历史措辞冲突当此次补丁新增或恢复slow_resistance。 |
| `/rows/2081`／`c369a97a09d616e0584d` | `lifesteal`；context=base；需神杖=否；需魔晶=否；basis=user_spot_check；旧批准=false | 保留专注持续期间攻击才吸血及user_spot_check历史依据；旧quote仍写slow resistance/减速抗性，固定双期API为status resistance，保留冲突而不重写旧引文或新增批准。 |
| `/rows/2823`／`7.42:c079` | `status_resistance`；context=base；需神杖=否；需魔晶=否；basis=user:U183；旧批准=true | 保留U183状态抗性15/20/25的原裁定、applied_user_decision及旧7.42批准true；中文新增font包装不改原数值，但目标7.42a批准仍false，移速变化不证明整体机制兼容。 |
| `/rows/2993`／`audit:troll_warlord_battle_trance:forced_action:base` | `taunt`；context=base；需神杖=否；需魔晶=否；basis=user:U88；旧批准=false | 保留U88关于自身强制攻击最近敌方且优先英雄的旧taunt分类与命令限制；可用物品/技能的说明不扩大为自由移动，也不推广为敌方受嘲讽。 |

未认证范围：

- 旧haste与lifesteal quotes仍写slow resistance/减速抗性，而固定两期API均为status resistance/状态抗性；保留两条历史措辞冲突及U183旧裁定，不说成7.42a新增，也不复活已排除slow_resistance行。
- 基础施放弱驱散与strong_dispel天赋分开；攻击中不可减速不等于所有状态持续免减速；目标视野必须有攻击目标。
- 强制攻击最近目标并优先英雄，可用物品/技能但不可执行其他指令的原条件保留；不推广为敌方受到嘲讽。
- 原不因伤害阵亡说明保留斧王淘汰之刃例外；不把death_prevention泛化成不可死亡，亦不恢复旧execute排除行。
- 来源残留命石说明不作额外基础机制证据；移速、吸血、攻速与状态抗性分别保留，不认证整体持续收益或追击覆盖。

### 崩裂禁锢（`shadow_demon_disruption`，3条）

illusion_flat_damage由20/35/50/65改为15/30/45/60；完整双语对象special_values/4四项变化，完整KV AbilityValues/illusion_flat_damage/value同变。

来源身份：英雄79、技能5421、能力索引0；API `/special_values/4/values_float`；KV `AbilityValues/illusion_flat_damage/value`。

两期中英API、完整KV及官方说明支持幻象额外基础伤害各级降低5。放逐、返回时生成两个幻象以及目标类型文字/字段未变；只记录来源，不认证实际战斗结果。

官方说明指针：`/heroes/22/abilities/0/ability_notes/0/note`。

| 原行指针／review_id | 机制／原条件与依据 | 本次人工审阅边界 |
|---|---|---|
| `/rows/1198`／`3613421bda72b259b8c4` | `cyclone_banish`；context=base；需神杖=否；需魔晶=否；basis=two_ai；旧批准=false | 保留目标被放逐期间的cyclone_banish条件；本次降低的是返回后幻象额外基础伤害，不能当作放逐伤害或证明放逐可用性/控制收益不变。 |
| `/rows/1917`／`cd1b6d6c3d0388af8a27` | `illusions`；context=base；需神杖=否；需魔晶=否；basis=two_ai；旧批准=false | 原目标返回时才生成受控制的两个幻象；保留这一阶段条件，额外基础伤害与输出/承伤倍率分开，不推实际继承、总伤害或叠加公式。 |
| `/rows/3238`／`df98599364e4ec1316f4` | `unit_target_spell`；context=base；需神杖=否；需魔晶=否；basis=two_ai；旧批准=false | 保留基础单位目标技能可对友方或敌方英雄施放的旧条件、target_team=3及完整目标/免疫限制；不扩成任意友军或所有免疫状态均可施法，伤害对账不认证目标合法性。 |

未认证范围：

- 幻象在被放逐目标返回时产生；放逐期间与返回后的幻象阶段分开，不把额外伤害施加给原目标或当作放逐伤害。
- illusion_flat_damage与outgoing_damage负向表示、outgoing_tooltip正向比例及incoming加成各是不同参数，不能据此推最终幻象伤害、继承、叠加或结算公式。
- 旧unit_target_spell条件允许友方或敌方英雄；双期KV同时保留TYPE_HERO、NOT_CREEP_HERO、NOT_MAGIC_IMMUNE_ALLIES及ENEMIES_NO限制，不扩成任意友军或所有免疫状态均可施法。
- 目标返回、幻象寿命、放逐可用性、天赋充能/冷却与实战选择未验证；基础伤害差异不证明旧机制收益不变。

## 历史引文、裁定和来源边界

战斗专注的`67c4f04a8aafa1268b03`（haste）及`c369a97a09d616e0584d`（lifesteal）旧引文仍包含“减速抗性”或slow resistance；固定7.42及7.42a完整API描述均为“状态抗性”或status resistance，当前中文变化只有字体包装。这两行使用`historical_quote_conflict_retained`保留历史措辞差异；不重写旧quote，不重新裁定U183，也不把它描述为7.42a刚发生的抗性替换。

`7.42:c079`保留U183的status_resistance事实、15/20/25数值、applied_user_decision=user:U183及旧补丁批准true；新增目标批准仍false。旧slow_resistance及execute排除行没有纳入本批，不能按描述词面复活。U83/U88/U44等历史basis在其他行保留为原值，不能据basis前缀自行把对应旧批准false改成true。

狂战士之怒的U44仅认可可被破坏，旧break_conditions_en为空；快照文字没有逐效果禁用说明，IsBreakable=1也不证明近战移速、诱捕与远程残废具体如何受破坏影响。不可补写“只禁用诱捕/残废、移速保留”或相反结论。

本批变化参数均有登记三源对应，因此未将任何行分类为source_coverage_gap_retained；这不表示完整机制、等级/天赋结算、命石、幻象继承、视野、复制/反射和实际战斗收益不存在证据缺口。原文残留命石字段只保留作来源，不按U184之外的新口径推正向基础机制。

## 交付与后续边界

人工评估原稿为`reports/patch742a-mechanics-batch4-20261202/assessments.json`，保存7主体、27review_id、原行SHA、原条件、原引文、condition_notes、历史依据与批准状态；所有目标审批和能力字段为false。固定包应逐项重读完整原始来源，人工assessment只表达有界工程判断，不冒充机器证成的运行时结论。

与前三批累计109条是审阅覆盖统计，不是清空109条阻断，也不是109个新增用户裁决。Huskar最大生命烧灼与PA双伤害表示不纳入本批：前者涉及残留命石说明，后者未变天赋字段为+20／+15，需要另批保留相应表达边界；本批不借此修改既有裁定。

本次未新增采集、训练、研究用途或评分输出；正式准入及后续实测继续按既定能力门禁处理。
