# 7.42a第三批机制审阅：直接参数与旧quote边界

本批固定8主体、20条旧事实，逐项阅读固定官方7.42a说明、完整API对象、完整KV定义及原quote/condition。18条记录参数变化，1条明确保留API成长项证据缺口，1条明确保留旧移动减速quote冲突。三种结论都是工程审阅记录，不删除阻断、不修订原事实、不等于机制或补丁准入。

全部20行均保留`official_note_scope_requires_review`、`raw_record_changed`、`script_block_changed`三个原阻断；`source_equivalent`不改为true。原7.42行的`user_approved_for_patch`均为false；`field:IsBreakable`和`user_spot_check`等历史basis不转成用户批准。正式准入、行动建议、评分、训练、7.42a批准和运行时认证均未开放。

本批与首批41条及第二批21条无交集；累计审阅覆盖可记82条、未覆盖345条，原427条生效工程队列不减少。单独本批外有407条工程项，不能把407与累计未覆盖345混用。阶段实现和验收入口为[机制审阅包](../mechanics-review-packet.md)；本文件只记录证据与语义边界，不冒称已经完成生产者实现或最终验收。

## 固定来源与对账范围

- 原行：`reports/patch742a-mechanics-20261201/r1/continuity.json`，SHA256 `b8b057049b37b8ca1528a121c41dc5874bbc0591fc322188e66360532639d49f`。下表`/rows/N`均为该文档零起始JSON位置，不用于推断游戏身份。
- 官方说明：`knowledge/mechanics/reviews/patch-update-2026-12-01/valve-patchnotes-7.42a-english.json`，SHA256 `e0a08c6ceca0fa3d7900d9644f1db0d76a970ae07feeb53b518c30cda13d3770`；本次无联网更新或新采集。
- 英雄原文：`knowledge/hero-capabilities/snapshots/2026-11-19/sources/`与`2026-12-01/sources/`中的`hero-<ID>-english.json`、`hero-<ID>-schinese.json`。对象根为`/result/data/heroes/0/abilities/<索引>`，同时核对name/id与容器身份。
- 装备原文：`knowledge/items/sources/itemdata-english-2026-11-19/items.json`与`itemdata-english-2026-12-01/items.json`中的`/skadi`；只有英文原响应，不称双语。
- 英雄KV：`knowledge/game-files/snapshots/2026-11-19/sources/scripts/npc/heroes/`与`2026-12-01/sources/scripts/npc/heroes/`中对应英雄文件；装备KV位于同一snapshots目录下`2026-11-19-items/sources/scripts/npc/items.txt`与`2026-12-01-items/sources/scripts/npc/items.txt`。英雄完整定义按`DOTAHeroes/<owner>/AbilityDefinitions/<subject>`定位，装备完整定义按`DOTAAbilities/item_skadi`定位，不靠附近同值token猜测字段。

固定范围包含7个英雄技能的28个双语对象及1件装备的2个英文对象，共30个完整API对象、16个完整KV定义；涉及40个不同原文件及9条官方说明。API变化为25个数值叶，KV变化为10个标量token。完整对象／定义的其他字段未变只表示字面连续，不是语义或运行时不受影响。各数组位置均同时核对special_values的name；保留等级、天赋、升级和动态字段。

## 逐主体与逐行结论

### 剑心犹在（`juggernaut_bladeform`，2条）

max_stacks由10改为12；完整双语对象仅special_values/0/values_float/0变化，完整KV仅AbilityValues/max_stacks变化。IsBreakable=1及两条破坏说明未变。

证据位置：英雄8，能力索引3；API /special_values/0/values_float/0；KV AbilityValues/max_stacks（10→12）。

来源覆盖：两期完整中英对象、完整KV和官方说明均支持层数上限10→12；每层移动速度1、基础敏捷加成2.5及叠层时间/天赋保留。来源只证明字段，不证明达到上限的实战状态。

官方说明指针：`/heroes/0/abilities/0/ability_notes/0/note`。

| 原行指针／review_id | 机制／原条件 | 审阅边界 |
|---|---|---|
| `/rows/864`／`400de0c681b1e02ea11d` | `break_sensitive`；基础，无需神杖／魔晶；basis=`field:IsBreakable` | 仅记录max_stacks变化与IsBreakable=1未变；破坏只阻止新层，不禁用既有层加成。旧field:IsBreakable依据保留，不重新赋予用户批准。 |
| `/rows/1637`／`7569f06dc11d7079d504` | `haste`；基础，无需神杖／魔晶；basis=`two_ai` | 每层移动速度加成的旧描述仍在，但上限10→12直接改变可达到的层数；受伤/叠层时间条件保留，不能声称总移速或覆盖不变。 |

未认证范围：

- 破坏只阻止获得新层，已有层加成仍有效；不能把break_sensitive泛化为所有效果立即失效。
- 未受伤时获得层数、受伤后的粘滞期和天赋叠层时间条件均保留；不认证实际移动速度、敏捷总量或叠层覆盖。

### 神之愤怒（`sven_wrath_of_god`，1条）

官方说明同时改变力量伤害的基础系数0.08→0.15和每级成长0.02→0.01。API完整对象只暴露bonus_damage_per_str的基础值；KV同时记录value及hero_levelup两个变化。

证据位置：英雄18，能力索引4；API /special_values/0/values_float/0（0.08→0.15）；KV AbilityValues/bonus_damage_per_str/value及hero_levelup（0.02→0.01）。

来源覆盖：基础值在两期中英API、KV和官方说明间相符。每级成长只有官方说明与KV的独立字段，API没有相应成长项或逐等级数组，因此不能标整项三源闭合。IsBreakable=1双期未变。

官方说明指针：`/heroes/4/abilities/0/ability_notes/0/note`。

| 原行指针／review_id | 机制／原条件 | 审阅边界 |
|---|---|---|
| `/rows/955`／`ea48148a8a42a9c7126d` | `break_sensitive`；基础，无需神杖／魔晶；basis=`field:IsBreakable` | 基础系数可三源对账，每级成长0.02→0.01仅有官方说明+KV，保留API成长缺口；IsBreakable=1未变不代表完整伤害公式或破坏结果已实测。 |

未认证范围：

- 保留API每级成长证据缺口；不推导实际等级L的伤害、等级起算位置、取整、力量来源或叠加规则。
- current_bonus_damage_tooltip=0是静态响应值，不是实战伤害为0的证据。旧quote中的大整数字符串不是IsBreakable数值，破坏字段应独立引用。

### 神之力量（`sven_gods_strength`，1条）

bonus_slow_resistance基础值40→30；完整双语对象仅special_values/1/values_float/0变化，完整KV同名value变化。

证据位置：英雄18，能力索引3；API /special_values/1/values_float/0；KV AbilityValues/bonus_slow_resistance/value（40→30）。

来源覆盖：两期中英API、完整KV与官方说明均支持基础减速抗性40→30；神之力量生效期间的条件及未变天赋+20仍保留。

官方说明指针：`/heroes/4/abilities/1/ability_notes/0/note`。

| 原行指针／review_id | 机制／原条件 | 审阅边界 |
|---|---|---|
| `/rows/2727`／`304df668c0602915d594` | `slow_resistance`；基础，无需神杖／魔晶；basis=`two_ai` | 仅神之力量持续期间具减速抗性的旧谓词保留；基础值40→30直接改变量值，天赋+20仍在，不推实战总抗性。 |

未认证范围：

- 基础值30不能推广到所有天赋/装备/其他减速抗性叠加状态。
- 减速抗性存在的旧谓词不等于抗性强度或实战移动速度不变；不新增状态抗性、控制时长或免疫结论。

### 鳗鱼皮（`naga_siren_eelskin`，2条）

evasion_per_naga基础值4→5，radius由900→1200；完整双语对象各两处变化，KV对应value从4.0→5.0及900→1200。

证据位置：英雄89，能力索引3；API /special_values/0/values_float/0及/1/values_float/0；KV AbilityValues/evasion_per_naga/value及radius/value。

来源覆盖：变化的基础闪避与范围均可对照两期中英API、完整KV及两条官方说明；未变hero_levelup=0.1由官方说明和KV保留，但API没有独立每级增长值，不能把完整等级公式称为三源闭合。

官方说明指针：`/heroes/26/abilities/0/ability_notes/0/note`；`/heroes/26/abilities/0/ability_notes/1/note`。

| 原行指针／review_id | 机制／原条件 | 审阅边界 |
|---|---|---|
| `/rows/893`／`64c11def15895d5fe6e9` | `break_sensitive`；基础，无需神杖／魔晶；basis=`field:IsBreakable` | IsBreakable=1保留为字段依据；同时记录基础闪避和范围变化，不以标志连续证明破坏对所有来源/幻象的作用。 |
| `/rows/1469`／`1e9247460912e9655999` | `evasion`；基础，无需神杖／魔晶；basis=`two_ai` | 旧quote的附近娜迦与radius条件直接涉及范围900→1200；基础闪避4→5可对账，等级/天赋/计数与实际闪避概率保持未认证。 |

未认证范围：

- 旧evasion quote直接依赖附近其他娜迦及radius，不能说范围变化不影响原条件。
- 每级增长0.1、天赋+3、范围加成条件仍在；不能输出无等级/天赋条件的固定5%实战闪避率。
- 幻象/克隆计数、叠加、伪随机、半径边界及破坏禁用范围未实测；IsBreakable=1只作为原字段保留。

### 庞（`primal_beast_colossal`，2条）

slow_resistance_per_threshold由1改为0.75；两期双语对象仅special_values/2/values_float/0变化，KV同名标量变化。

证据位置：英雄137，能力索引5；API /special_values/2/values_float/0；KV AbilityValues/slow_resistance_per_threshold（1→0.75）。

来源覆盖：两期中英API、完整KV和官方说明支持每100生命上限对应参数1→0.75；hp_per_threshold=100、base_slow_resist=10、aoe_per_threshold=0.5及IsBreakable=1未变。

官方说明指针：`/heroes/36/abilities/0/ability_notes/0/note`。

| 原行指针／review_id | 机制／原条件 | 审阅边界 |
|---|---|---|
| `/rows/916`／`b594dce77cc2e1603cdc` | `break_sensitive`；基础，无需神杖／魔晶；basis=`field:IsBreakable` | IsBreakable=1未变，记录每生命阈值抗性参数变化；不把字段连续升级成具体破坏禁用结果。 |
| `/rows/2722`／`e508371d842a282a8e44` | `slow_resistance`；基础，无需神杖／魔晶；basis=`two_ai` | 旧quote按生命上限计算额外抗性，1→0.75直接影响参数关系；不从静态0占位或阈值100推导即时总抗性、取整与叠加。 |

未认证范围：

- 不推导10+0.75×floor(HP/100)等运行公式；取整、叠加和上限尚无证据。
- current_slow_resistance/current_aoe的API值0与KV dynamic_value=true对应静态占位，不能当作实时值为0。
- 旧slow_resistance quote依赖生命上限，参数直接影响数值关系；破坏字段连续不证明具体禁用哪些效果。

### 时间膨胀（`faceless_void_time_dilation`，4条）

damage_per_stack由6/8/10/12改为9/10/11/12；完整双语对象各仅前三个数值叶变化，第四级12未变；KV同一value数组变化。

证据位置：英雄41，能力索引1；API /special_values/5/values_float/[0,1,2]；KV AbilityValues/damage_per_stack/value（6 8 10 12→9 10 11 12）。

来源覆盖：两期中英API、完整KV与官方说明支持每层DPS数组变化；层数规则、减速、减攻速、魔晶自身加速及时间结界暂停持续时间的文字保留。

官方说明指针：`/heroes/11/abilities/0/ability_notes/0/note`。

| 原行指针／review_id | 机制／原条件 | 审阅边界 |
|---|---|---|
| `/rows/119`／`audit:faceless_void_time_dilation:aoe_damage:base` | `aoe_damage`；基础，无需神杖／魔晶；basis=`user_spot_check` | 每层DPS前三等级改变，第四级未变；敌方层数动态变化且时间结界可暂停持续时间，不据此推整段总伤害。 |
| `/rows/685`／`audit:faceless_void_time_dilation:attack_slow:base` | `attack_slow`；基础，无需神杖／魔晶；basis=`two_ai` | 减攻速文字与字段保留，但须有对应时间膨胀层数；DPS对账不认证控制覆盖、技能冷却或物品冷却效果。 |
| `/rows/1627`／`ecf43041929141ab3503` | `haste`；魔晶升级，需魔晶；不需神杖；basis=`two_ai` | 仅魔晶升级的自身加速；requires_shard=true及施放瞬间层数快照后线性衰减条件保留，不推广为基础能力。 |
| `/rows/2575`／`d4e042c2a903cd1ec45d` | `slow`；基础，无需神杖／魔晶；basis=`two_ai` | 附近敌人受时间膨胀层数影响时的减速事实保留；层数可随技能冷却变化，不能声称实际减速总量或持续窗口不变。 |

未认证范围：

- 层数按施加时和技能冷却动态变化，物品冷却不计；不能用固定层数推整段总伤害或控制收益。
- haste行requires_shard=true；魔晶自身层数依据施放瞬间施加给敌人的总层数并随时间衰减，不推广成基础效果或与敌方后续层数实时同步。
- 等级四的基础DPS未变、天赋+6仍在；不能概括所有等级和天赋状态同幅增强，也不验证时间结界交互。

### 石化凝视（`medusa_stone_gaze`，4条）

duration由5/5.5/6改为4.5/5/5.5；完整双语对象各三个叶变化，KV duration/value变化。变化是技能活跃窗口，不是stone_duration石化时长。

证据位置：英雄94，能力索引5；API /special_values/1/values_float/[0,1,2]；KV AbilityValues/duration/value（5 5.5 6→4.5 5 5.5）。

来源覆盖：两期中英API、完整KV与官方说明支持duration变化；stone_duration=2/2.2/2.4、face_duration=2、slow=35、物理攻击增伤参数和duration天赋+3均未变。

官方说明指针：`/heroes/28/abilities/0/ability_notes/0/note`。

| 原行指针／review_id | 机制／原条件 | 审阅边界 |
|---|---|---|
| `/rows/691`／`audit:medusa_stone_gaze:attack_slow:base` | `attack_slow`；基础，无需神杖／魔晶；basis=`two_ai` | 须敌方单位面向美杜莎且技能处于活跃窗口；本次窗口缩短，不能将未变slow字段视作实际控制收益不变。 |
| `/rows/1934`／`86588fbad855882e8615` | `incoming_damage_amp`；基础，无需神杖／魔晶；basis=`two_ai` | 须累计注视到阈值并石化后，才涉及额外物理攻击伤害；不能扩为任意物理伤害，窗口变化可能改变触发机会。 |
| `/rows/2613`／`c3497672954ef31d7a38` | `slow`；基础，无需神杖／魔晶；basis=`two_ai` | 保留活跃窗口内敌人注视时的减速条件；duration变更不等于stone_duration改变，也不保证实际减速覆盖相同。 |
| `/rows/2880`／`1d7bad12136c50586554` | `stun`；基础，无需神杖／魔晶；basis=`two_ai` | 累计注视达到face_duration后石化眩晕；stone_duration字段未变不能证明缩短活跃窗口后同样能触发或控制相同。 |

未认证范围：

- 保留朝向、累计注视和石化前提；活跃窗口缩短可能影响是否累计到阈值，不能说旧控制事实不受影响。
- incoming_damage_amp仅限石化后承受物理攻击的旧条件，不扩展为全部物理伤害或任意单位持续易伤。
- notes保留不同进入时点仍获得完整debuff时长的表述；不能把新duration直接替换目标石化/减益时长，也不认证实际结算。

### 斯嘉蒂之眼（`skadi`，4条）

bonus_all_stats由35改为32；两期装备完整英文对象仅special_values/0/values_float/0变化，完整item_skadi KV同名叶变化。只有slow旧quote的移动减速-25/-50与固定两期来源-20/-40冲突。

证据位置：英文装备源items.json的/skadi，完整对象name=item_skadi、id=160；API /special_values/0/values_float/0；KV item_skadi/AbilityValues/bonus_all_stats（35→32）。

来源覆盖：装备来源为两期完整英文itemdata及完整KV，没有中文原响应，不冒称双语。官方说明与英文API/KV支持全属性35→32；移动减速两期均为-20/-40，攻击减速仍-25、恢复降低仍50、持续时间仍3。

官方说明指针：`/items/1/ability_notes/0/note`。

| 原行指针／review_id | 机制／原条件 | 审阅边界 |
|---|---|---|
| `/rows/649`／`audit:skadi:attack_modifier:item` | `attack_modifier`；物品被动，无需神杖／魔晶；basis=`two_ai` | 保留物品被动寒冷攻击分类；全属性下降与攻击附加效果文字连续分开记录，不推攻击输出或收益不变。 |
| `/rows/696`／`audit:skadi:attack_slow:item` | `attack_slow`；物品被动，无需神杖／魔晶；basis=`two_ai` | 攻击减速字段两期仍-25，不能与移动减速-20/-40混淆；说明百分号和字段单位保持原样，不新增单位结算认证。 |
| `/rows/1723`／`b3fb210d5160471afc78` | `heal_reduction`；物品被动，无需神杖／魔晶；basis=`user_spot_check` | 旧quote的攻击减速-25、恢复降低50与固定字段一致，保持user_spot_check历史basis但target批准仍false；不是移动减速旧quote冲突行。 |
| `/rows/2660`／`70c1ed32fadd612d1c9d` | `slow`；物品被动，无需神杖／魔晶；basis=`two_ai` | 保留唯一移动减速旧quote冲突：旧文字-25/-50，固定7.42与7.42a英文API/KV均-20/-40。不得覆写旧quote或说成此次补丁新增减速变化。 |

未认证范围：

- 保留70c1ed32fadd612d1c9d旧quote冲突，不重写旧事实，不把它称作7.42a新增移动减速改动。
- heal_reduction行b3fb210d5160471afc78的攻击减速-25及恢复降低50与字段一致；不得误报为第二条移动减速冲突。
- 带百分号的说明与API is_percentage=false保留原样，单位语义/结算未另行认证。全属性下降也不等于攻击伤害、攻击频率、生存或资源收益不变。

## 缺口与后续实现边界

神之愤怒的每级增长是本次实际变化而API缺少独立对应值，因此该行使用`source_coverage_gap_retained`。鳗鱼皮的实际变化基础值和半径可对账，但官方说明还包含未变的每级0.1；同样不能声称完整等级公式已由API验证。保留参数级别的来源覆盖差异，不用“8主体全部三源闭合”概括。

斯嘉蒂之眼只把`70c1ed32fadd612d1c9d`标为`historical_quote_conflict_retained`：冲突是移动减速旧数字，不是此次全属性补丁导致的新减速变化。`b3fb210d5160471afc78`的攻击减速与恢复降低数字仍匹配，不扩成第二条冲突。保留旧quote全文，由后续明确审查处理，当前不擅自覆写也不新增用户裁定。

机器可固定的助手评估位于`reports/patch742a-mechanics-batch3-20261202/assessments.json`。它记录20个review_id、原行摘要、条件和三种保守结论；来源真实性仍须重读原文件与完整定义验证。该JSON及本文件都不代替准入授权；不能把参数相同、IsBreakable标志相同或旧文字未变推广成完整机制兼容。

后续实现需单独固定评估文档和原始证据摘要，保存实际参数变化、API覆盖缺口及唯一历史quote冲突，不开放任意ignore字段列表或动态产物消费者。新采集、真实训练、研究口径和正式能力开放继续沿既定门禁处理。
