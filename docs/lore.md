# 世界观文本导出

只需本地 4.0 的 `ConfigDB/`。保留 `zh-Hans/` 下的 MultiText 主库和分库。设置方法见[路径配置](commands.md#路径配置)。此命令不读取任务树、剧情流程或语音文件。

## 选择范围

```shell
python run.py export-lore
python run.py export-lore --category roles --id 1402
python run.py export-lore --category weapons --id 21010074
python run.py export-lore --category items --id 42300010
python run.py export-lore --table nounhandbook --id 133001001
python run.py export-lore --category terms --category cards --split --output outputs/lore
```

- `--category` 可重复指定。省略时查询全部九类。每个分类写出同名 TXT 与 JSON 合集。
- `--table` 是下表中的顶层配置表名，例如 `weaponconf`。筛选单表时只加载对应的配置与关联表。
- `--id` 按顶层配置主键匹配。不同表可能共用数字 ID。需要唯一结果时加上表名。查某个角色的故事时使用角色档案 ID，故事和语音在该档案内部。
- `--split` 额外为每个条目写一对文件，路径为 `分条/分类名/表名/ID_标题`。批量导出多个角色时默认拆分角色。条目很多，建议先用分类或表名缩小范围。
- `--output` 设置批次父目录，默认 `outputs/世界观/`。每次运行新建时间戳目录。未匹配时返回错误，不生成空批次。

## 4.0.0 本地快照

| 分类 | 顶层配置表 | 条数 | 收录内容 |
| --- | --- | ---: | --- |
| `roles` | `favorroleinfo` | 67 | 简介、生日、所属、配音、鉴定与诊断报告、故事、珍贵之物、语音文字和服饰 |
| `weapons` | `weaponconf`、`weaponskin` | 138 | 128 件武器的背景、说明与谐振效果，10 件武器投影 |
| `items` | `iteminfo` | 2,548 | 分类、用途、背景、获取说明与关联资料 |
| `handbook` | 见下表 | 1,105 | 1,061 条图鉴目录记录和 44 条敌人补充资料 |
| `records` | `infodisplay` | 832 | 包括可阅读文件、资料面板、名词和调查记录 |
| `terms` | `termconfig` | 700 | 术语标题、释义和参数 |
| `cards` | `backgroundcard` | 88 | 羁旅印章、获取提示与背景 |
| `chains` | `resonantchain` | 378 | 共鸣链节点名称、组号、顺序、效果 |
| `skills` | `skill` | 642 | 技能名称、描述、简述和补充说明 |

合计 6,498 条，按顶层表记录统计。不同分类可引用同一段文字。此统计包含配置中的隐藏或测试条目，不能直接推算游戏界面的可见数量。

### 图鉴关联

| 表名 | 条数 | 读取方式 |
| --- | ---: | --- |
| `animalhandbook` | 20 | 动物名称、种类、地点和描述 |
| `geographyhandbook` | 48 | 地理名称、地区和描述 |
| `photographhandbook` | 251 | 留影名称、说明和关联章节类别 |
| `chiphandbook`、`nounhandbook` | 124、23 | 同 ID 关联 `infodisplay`，按 Type 查分类 |
| `itemhandbook`、`weaponhandbook` | 139、40 | 同 ID 关联物品或武器配置。武器图鉴与武器分类使用相同的逐阶解析逻辑 |
| `monsterhandbook` | 296 | 以 Id 关联 `monsterinfo`，包含发现前后的描述 |
| `phantomhandbook` | 112 | 按 MonsterId 查 `phantomitem`，再按技能 ID 查 `phantomskill` |
| `phantomfetterhandbook` | 8 | 同 ID 关联 `phantomfetter` 的合鸣效果 |
| `monsterinfo` | 44 | 只列未被敌人图鉴收录的补充资料。查询所有敌人时读取这行和 `monsterhandbook` |

### 如何核对结果

打开批次中的 `索引.md` 查找核对结果、分类和分条文件。所有 JSON 合集和分条文件使用 `schema_version = 4.0-lore-2`，分条文件的 `records` 数组只有一个元素。读取旧版 JSON 的程序需要识别新增的 `recovered` 状态和参数字段。

| 路径 | 说明 |
| --- | --- |
| `records[].source` | 主记录的配置文件、表名和 ID |
| `records[].metadata` | 其他数值列，如 RoleId、GroupId、ItemType |
| `records[].sections[]` | 按阅读顺序排列的各节。每节有 label、source 和 fields，可追溯被关联的记录 |
| `fields[字段名]` | key 为本地化键，raw 是含标记的原文，text 是阅读文本，status 为字段状态 |
| `fields[字段名].evidence` | 补充文本的依据。method 区分补充方式，key 和 raw 来自实际采用的配置。原字段的 key 不变，raw 仍为 null |
| `arguments`、`rendered` | 参数和展开结果。武器谐振、术语放在节内，共鸣链和角色技能放在各自的字段内。未能展开的数值保留占位符 |
| `resolved_arguments`、`parameter_evidence` | 补充参数后的取值与依据。原 arguments 保留缺失位置或空数组 |
| `fields.技能说明.variants[]` | 声骸技能按配置顺序列出各组参数和展开结果，group 从 1 开始 |

`核对报告.json` 的 `summary` 汇总本批次，`sources` 列出实际读取的源文件及 SHA-256。各分类的 `field_counts` 统计有内容（`ok`）、没有配置键（`unconfigured`）、键存在但文本为空（`empty`）、找不到简中键（`missing`）、原键缺失但附有补充文本（`recovered`）。可选字段为空很常见。只需要直接引用的原文时，筛选 `status == "ok"` 并读取 `raw`。

### 缺键与无标题条目

4.0.0 快照中，原始配置的 **147 个缺失简中键涉及 181 处引用**。同一个键在多个物品或图鉴中出现时按引用次数计数。下表的 66 处补充均可在各分类的 `recoveries` 查到。推定和关联文本只作为阅读参考。

| 依据 | 引用 | 处理规则 |
| --- | ---: | --- |
| 异写键 | 8 | 同 ID 核对物品键的点号和下划线。资料标题同时核对正文键，再查 `Tittle` 拼法 |
| 活动商店关联 | 24 | 术语 853717 至 853740 的 `Term<ID>_Desc` 缺失。按 `dangobrawlshopevt` 的唯一映射查 `dangobrawlitem`，核对标题、链接和道具名，再展开道具效果 |
| 同名物品推定 | 21 | 只比较同名称键、同类型和相同显示分类的声骸箱。要求另两个描述键相同且有值，或至少三条配置一致。获得说明只用前一种规则 |
| 同类武器推定 | 8 | 同组至少三条有效的类型文案一致 |
| 同类技能推定 | 5 | 校验技能分组、描述与另一已有字段，至少三条有效配置一致后推定名称或简述 |

剩余 **86 个键、115 处引用** 在当前简中 MultiText 中查不到，也未找到可靠替代。按 `categories` 下的 `issues` 可查具体表、记录和原键。

| 来源 | 缺失引用 | 说明 |
| --- | ---: | --- |
| 物品 | 108 | 获得说明 82、用途 10、名称 9、背景 7。用途与获得说明可能不同，不能统一套用 |
| 资料面板 | 4 | 31000011、201001005 各缺标题和正文，均未指定关联物品 |
| 敌人补充资料 | 1 | 340000111 缺名称。多种敌人共用描述，无法据此确定名字 |
| 技能 | 2 | 1000608 的描述和补充描述共用一个缺失键，现有简述带测试标记 |

无标题条目从 41 条降至 34 条。其中 12 条与上述缺键重叠，17 条标题原文为空，1 条未配置名称，4 条为纯图片面板。图片面板标记 `image_only`，有物品关联时附上 `linked_item`，不把物品名当作面板原始标题。

### 参数与关联表

- 角色以 RoleId 关联 `db_role.db`、`db_favor.db`，读取实际配置引用的文本键。8 条漂泊者记录覆盖不同属性和性别，部分字段共享引用。其余 59 条各有 5 篇故事和 3 件珍贵之物。4,475 条语音按配置行计数。
- 物品按配置中的显示类别 ID 关联 `itemshowtype`。存在 `db_infodisplay.db` 时按 ItemId 附上关联资料。直接读取 `records` 可以查到没有物品关联的面板。
- 武器 21030104「阳焰」第五阶缺少叠加层数。谐振触发配置 110031005 关联的两个增益 110031010 和 110031015 均为 4 层，与前四阶相同，故补为 4。任一条件不符时保留占位符。
- 370 个共鸣链节点、335 条技能描述、168 条技能简述和 335 条补充描述含数字参数。六条补充描述缺少独立参数，但引用同一技能的完整描述键，使用该描述的参数。112 条声骸技能各有五组配置，按原顺序列出。
- 当前快照没有待核的静态数字参数。物品 80131008 的称号进度模板单列在 `progress_templates`。解锁条件为第 10 关，玩家最高挑战进度未知，仍保留 `{0}`。
- `db_DangoBrawl.db`、`db_buff.db`、`db_PersonalTitle.db` 分别用于关联道具、补充叠加层数和识别称号进度。缺少对应库时保留缺键或待核参数。
- 阅读稿保留玩家名和性别变量，不模拟好感度、获取状态、客户端动态文本或剧情触发顺序。配置之外的本地化键不自动作为独立条目收录。

命令实现见[读取与关联](../src/wuwa_story/lore/catalog.py)、[补充依据](../src/wuwa_story/lore/recovery.py)和[导出与核对](../src/wuwa_story/lore/export.py)。
