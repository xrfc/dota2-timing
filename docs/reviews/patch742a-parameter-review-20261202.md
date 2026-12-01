# 7.42a第二批机制审阅：冷却与耗魔的21条旧事实

本批固定6个主体、21条旧事实：冷却变化17条，耗魔变化4条。已完成官方7.42a说明、完整双语API对象与完整KV定义的三源数值对账，以及旧quote、condition和历史裁定的逐行阅读。这是来源与参数审阅，不是机制准入：21条原有的`raw_record_changed`、`script_block_changed`和`official_note_scope_requires_review`均保留，`source_equivalent`不改成true，也不认证时间窗、施法可用性、治疗量、控制覆盖或行动收益不变。

本批与首批41条无交集。原427条工程队列仍然有效；审阅记录增加不等于删除阻断。所有21条的原7.42 `user_approved_for_patch`均为false，历史`basis=user:*`仍按原行保存，不能转成7.42a用户批准。本批不补采录像、不训练、不评分，不修改正式知识入口。

## 固定来源与核验粒度

- 原行入口：`reports/patch742a-mechanics-20261201/r1/continuity.json`，SHA256 `b8b057049b37b8ca1528a121c41dc5874bbc0591fc322188e66360532639d49f`。下表行号均为该JSON的零起始`/rows/N`指针，不是游戏身份编号。
- 官方说明：`knowledge/mechanics/reviews/patch-update-2026-12-01/valve-patchnotes-7.42a-english.json`，SHA256 `e0a08c6ceca0fa3d7900d9644f1db0d76a970ae07feeb53b518c30cda13d3770`。只使用已固定本地来源，本次没有联网更新。
- API旧、新来源分别在`knowledge/hero-capabilities/snapshots/2026-11-19/sources/`与`knowledge/hero-capabilities/snapshots/2026-12-01/sources/`，每个主体均重读`hero-<ID>-english.json`和`hero-<ID>-schinese.json`中的完整对象。
- KV旧、新来源分别在`knowledge/game-files/snapshots/2026-11-19/sources/scripts/npc/heroes/`与`knowledge/game-files/snapshots/2026-12-01/sources/scripts/npc/heroes/`。定义选择器为`DOTAHeroes/<owner>/AbilityDefinitions/<subject>`，完整保留重复键、原token顺序和升级字段；不只截取出现变化的单个数值。

本次独立读取核验了24个完整API对象、12个完整KV定义，涉及30个不同原文件；文件SHA与原continuity的来源引用一致，完整对象／定义摘要也一致。双语对象共有60个变化的数值叶，完整KV定义共6个变化的值token；这些均是下表冷却或耗魔字段。`desc_loc`、`notes_loc`、`scepter_loc`、`shard_loc`及其余对象内容在所固定两期来源间未变。这里的“未变”是字面比对结果，不能排除旧文字歧义或证明运行时语义。

API指针以`/result/data/heroes/0/abilities/<索引>`为根；下表`special_values`索引已经同时核对对应对象的`name`，不能只信数组位置。KV字段路径均相对于完整能力定义。

| 主体／英雄ID／能力索引 | 说明中的参数变化 | API相对指针 | KV字段路径 | 官方说明指针 |
|---|---|---|---|---|
| `gyrocopter_flak_cannon`／72／2 | 冷却25→24秒 | `/cooldowns/0`、`/special_values/6/values_float/0`，`name=AbilityCooldown` | `AbilityValues/AbilityCooldown/value` | `/heroes/19/abilities/0/ability_notes/0/note` |
| `shadow_shaman_shackles`／27／2 | 冷却14/13/12/11→15/14/13/12秒 | `/cooldowns`、`/special_values/14/values_float`，`name=AbilityCooldown` | `AbilityCooldown` | `/heroes/6/abilities/0/ability_notes/0/note` |
| `snapfire_firesnap_cookie`／128／1 | 冷却18/17/16/15→17/16/15/14秒 | `/cooldowns`、`/special_values/17/values_float`，`name=AbilityCooldown` | `AbilityValues/AbilityCooldown/value` | `/heroes/35/abilities/0/ability_notes/0/note` |
| `necrolyte_reapers_scythe`／36／5 | 冷却100→95秒 | `/cooldowns/0`、`/special_values/7/values_float/0`，`name=AbilityCooldown` | `AbilityCooldown` | `/heroes/9/abilities/0/ability_notes/0/note` |
| `snapfire_lil_shredder`／128／2 | 耗魔70/80/90/100→60/65/70/75 | `/mana_costs`、`/special_values/12/values_float`，`name=AbilityManaCost` | `AbilityManaCost` | `/heroes/35/abilities/1/ability_notes/0/note` |
| `juggernaut_healing_ward`／8／1 | 耗魔120→110 | `/mana_costs/0`、`/special_values/8/values_float/0`，`name=AbilityManaCost` | `AbilityManaCost` | `/heroes/0/abilities/1/ability_notes/0/note` |

上述主体的KV文件依次为`npc_dota_hero_gyrocopter.txt`、`npc_dota_hero_shadow_shaman.txt`、`npc_dota_hero_snapfire.txt`、`npc_dota_hero_necrolyte.txt`和`npc_dota_hero_juggernaut.txt`；电炎绝手两个主体共用英雄文件，但各自完整定义单独核验。6个主体各只命中对应一条直接技能说明；21条工程依赖均无待审依赖。未发现额外全局／英雄容器说明交叉命中，不据此认证引擎不存在其他交互。

## 逐主体与逐行边界

### 高射火炮：2条

支持字段为完整对象的`desc_loc`、`notes_loc/0`与`special_values`中的`radius`、`max_attacks`、`attack_effectiveness`、`AbilityDuration`；它们在两期来源间相同。旧事实只涉及攻击期间的范围伤害与历史分类，冷却变化不能直接推出这些类别被新增或删除。

| 原行指针 | review_id | 机制 | 必须保留的边界 |
|---|---|---|---|
| `/rows/128` | `3366bea3e838d5e55a61` | `aoe_damage` | 仅技能生效且攻击次数未耗尽期间；不推每次普通攻击永久具有范围伤害。 |
| `/rows/1135` | `audit:gyrocopter_flak_cannon:cleave:base` | `cleave` | 保留旧`two_ai`分类，不把额外攻击认证成引擎原生分裂或认证其伤害分配。 |

英文`desc_loc`称攻击覆盖自身附近，中文称目标附近；该中心差异旧、新都存在，本批不选择其中一个作为空间规则。原说明还保留额外攻击触发攻击特效的限制及吸血／暴击例外，不能泛化为所有攻击效果全额触发。`AbilityCooldown`的天赋项仍在；25→24只是登记基础值的变化，不能直接代替实战剩余冷却、攻击次数或任意天赋状态下的可用性。旧`cleave`标签不因本次数字审阅得到新的语义批准。

### 枷锁：5条

`desc_loc`的持续施法描述、完整`channel_times`、`AbilityChannelTime`及`heal_percentage`未变。基础敌方目标与神杖后可选友方／群蛇守卫的分支必须分开；当前`scepter_loc`明确友方单位不会因枷锁受控制。

| 原行指针 | review_id | 机制 | 必须保留的边界 |
|---|---|---|---|
| `/rows/319` | `8484ca69f1f6348c09a7` | `aoe_damage` | `requires_scepter=true`；须维持到辐射苍穹震击触发且附近有目标，不能推广成基础枷锁直接范围伤害。 |
| `/rows/1046` | `3a8055b9f2959a6fb099` | `channeled` | 需要持续引导，不能保证一次施放总能完成来源列出的引导时间。 |
| `/rows/1846` | `567240a99675ad2992cf` | `healing` | 保留历史U51；吸取生命期间的回复与`heal_percentage=100`不能推出每次施法固定回复量。 |
| `/rows/2908` | `31ec8223ed3d5758b599` | `stun` | 保留历史U52“枷锁记眩晕”的分类，不重新批准，也不把友方升级目标纳入控制结论。 |
| `/rows/3241` | `76ef20c74dfd01f1ed27` | `unit_target_spell` | 保留基础敌方单位目标和持续施法条件；不能用旧quote中的数值字符串自行新增枚举含义。 |

神杖震击间隔、范围、引用苍穹震击伤害的字段均保留。完整定义未变的这些字段不能证明持续施法中断、免疫、治疗收益或跨技能伤害交互。本次冷却增加也不能概括为控制覆盖率不变。历史依据见[U51](../decisions/2026-11-03-round4-rulings.md)与[U52](../decisions/2026-11-03-round4-final.md)。

### 龙炎饼干：6条

`desc_loc`、`shard_loc`以及跳跃、落地半径、伤害和眩晕字段未变。魔晶治疗字段`target_heal`的基础值为0、魔晶值为175；此处只是保存来源条件，不作为新增治疗数值准入。

| 原行指针 | review_id | 机制 | 必须保留的边界 |
|---|---|---|---|
| `/rows/341` | `1b47d6771ce1c732be02` | `aoe_damage` | 跳跃单位落地时，敌人在落地区域内；不是施放即保证命中。 |
| `/rows/1399` | `audit:snapfire_firesnap_cookie:displace_other:base` | `displace_other` | 喂给符合条件的单位后跳跃；不推广到任意敌我单位或任意位移方向。 |
| `/rows/1852` | `10e8c5a87c2632a2d62b` | `healing` | `requires_shard=true`；治疗饼干目标，不推广成基础治疗或落地区域群体治疗。 |
| `/rows/2442` | `b8f0179e6a46c57cc389` | `self_mobility` | 保留U57及旧条件中“小莫迪与施法者自身关系未由材料明确”的说明；不改写成新的身份或位移实测。 |
| `/rows/2912` | `a950e159a34cab1c1dd0` | `stun` | 作用于落地区域内敌人；不保证任意施放的实际控制结果。 |
| `/rows/3050` | `audit:snapfire_firesnap_cookie:terrain_walk:base` | `terrain_walk` | 保留旧跳跃依据与分类；不据此认证任意悬崖、树木或障碍均可穿越。 |

特别保留`AbilityCharges`的天赋分支与`AbilityChargeRestoreTime=21/19/17/15`；它们本次未改，不能把普通`AbilityCooldown`的新值直接当作充能恢复时间。魔晶引用蜥蜴绝吻的伤害也不是本次独立验证的运行时依赖。历史自身位移裁定见[U57](../decisions/2026-11-04-round5-rulings.md)，本批不重新询问或扩大该裁定。

### 死神镰刀：4条

`desc_loc`仍同时说明目标敌方英雄、损失生命伤害、效果期间击杀归属与击杀后的永久生命／魔法恢复；`notes_loc/0`保留伤害在眩晕结束后结算。原`hp_per_kill`、`mana_per_kill`、`stun_duration`及伤害字段未变，不等于实际每次施法的收益相同。

| 原行指针 | review_id | 机制 | 必须保留的边界 |
|---|---|---|---|
| `/rows/1821` | `audit:necrolyte_reapers_scythe:healing:base` | `healing` | 通过该效果取得击杀后的永久生命恢复；不能概括为每次施法立即回复生命。 |
| `/rows/2179` | `482eed8f9adbd4ac3335` | `mana_gain` | 同样以击杀触发为前提；永久魔法恢复不等于施法当刻固定回蓝。 |
| `/rows/2886` | `013c855eae20c86185b9` | `stun` | 目标敌方英雄、先眩晕后结算伤害的顺序保留；控制时长与实际生效未作运行验证。 |
| `/rows/3212` | `8b539b479d1f1f8a0893` | `unit_target_spell` | 选择符合条件的敌方英雄；不从旧数值quote自行新增目标类型枚举。 |

100→95秒改变的是来源登记冷却。击杀归属是否在具体事件中触发、永久恢复叠加和实际施放机会均未核实，不能用本次数字对账认证。

### 霹雳铁手：2条

`desc_loc`和`notes_loc`保留强化攻击期间减甲、固定伤害加自身攻击力比例、额外攻击距离和攻击特效触发条件。`buffed_attacks`、`damage_pct`、`base_attack_time`、`armor_reduction_per_attack`、`armor_duration`以及天赋分支均未变。

| 原行指针 | review_id | 机制 | 必须保留的边界 |
|---|---|---|---|
| `/rows/538` | `d2e7a2505b322b072f33` | `armor_reduction` | 生效期间的强化攻击命中后减甲；不推总减甲量、叠加覆盖或实际输出相同。 |
| `/rows/653` | `071b44d49a7d1b22263b` | `attack_modifier` | 保留U65历史依据及开启后强化攻击条件，不推广成永久普通攻击效果。 |

本次耗魔下降不改变这些字段的原文，但会涉及资源可用性；不能声称可施放次数或收益不变。说明只称其他攻击特效有机会触发，不能泛化为所有攻击特效每次必定触发。攻击次数／伤害比例的天赋分支不通过这一批数值审阅获得运行时认证。历史规则见[U65](../decisions/2026-11-04-round7-rulings.md)。

### 治疗守卫：2条

`desc_loc`、`notes_loc`保留守卫存在时治疗附近友军、按友军最大生命值计算、可控制和多个守卫效果不叠加。`healing_ward_heal_amount`、范围、持续时间及魔晶字段在两期来源间未变。

| 原行指针 | review_id | 机制 | 必须保留的边界 |
|---|---|---|---|
| `/rows/736` | `audit:juggernaut_healing_ward:aura:base` | `aura` | 守卫存在且友军在范围内；不扩大为全图或永久效果。 |
| `/rows/1789` | `c20f8d937ae4e0dae860` | `healing` | 基础守卫的治疗事实；保留可控、不叠加和存在条件，不认证治疗总量或新增魔晶机制。 |

120→110只是来源耗魔变化。守卫的存活时间、移动、实际覆盖人数与治疗量仍需具体状态与运行时证据；魔晶提高数值也不在本批新增机制。按[U65](../decisions/2026-11-04-round7-rulings.md)保留既有升级分类规则。

## 本阶段结论与后续出口

21条均有完整旧行、对应的唯一官方技能说明、两期完整双语对象和完整KV定义可追溯；变化可精确限定到冷却／耗魔参数。原三类阻断全部继续生效，未把“旧分类的支持文字未变”提升为“机制完全等价”。本批没有新增用户裁定问题；U51、U52、U57、U65等既有依据原样保留。

后续工程消费者应固定21个review_id、旧行全文摘要、来源文件／对象／定义摘要、官方说明指针与完整差异清单，按实际结构核验数组中的字段身份和KV键路径；分别表达参数已对账、旧事实与条件保留、语义／运行时尚未认证。不得用任意忽略字段清单删掉来源差异，也不得因这些数值变化看似简单而开放正式机制、行动建议、训练或跨补丁模型能力。

这份文档记录人工可读的证据审阅，不代替生产者验收或发布回执。该主题的实现、专项／全量检查与产物状态由阶段入口单独记录；旧产物与首批审阅入口不覆盖。
