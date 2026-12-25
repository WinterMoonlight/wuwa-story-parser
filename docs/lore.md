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

合计 6,498 条，按顶层表记录统计。不同分类可引用同一段文字。此统计包含配置中的隐藏或测试条目，不能直接推算游戏界面的可见数量。技能与共鸣链以静态文本为主，保留运行时数值占位符。

### 图鉴关联

| 表名 | 条数 | 读取方式 |
| --- | ---: | --- |
| `animalhandbook` | 20 | 动物名称、种类、地点和描述 |
| `geographyhandbook` | 48 | 地理名称、地区和描述 |
| `photographhandbook` | 251 | 留影名称、说明和关联章节类别 |
| `chiphandbook`、`nounhandbook` | 124、23 | 同 ID 关联 `infodisplay`，按 Type 查分类 |
| `itemhandbook`、`weaponhandbook` | 139、40 | 同 ID 关联物品或武器配置。逐阶谐振效果见武器分类 |
| `monsterhandbook` | 296 | 以 Id 关联 `monsterinfo`，包含发现前后的描述 |
| `phantomhandbook` | 112 | 按 MonsterId 查 `phantomitem`，再按技能 ID 查 `phantomskill` |
| `phantomfetterhandbook` | 8 | 同 ID 关联 `phantomfetter` 的合鸣效果 |
| `monsterinfo` | 44 | 只列未被敌人图鉴收录的补充资料。查询所有敌人时读取这行和 `monsterhandbook` |

### 如何核对结果

打开批次中的 `索引.md` 查找分类和分条文件。所有 JSON 合集和分条文件使用 `schema_version = 4.0-lore-1`，分条文件的 `records` 数组只有一个元素。

| 路径 | 说明 |
| --- | --- |
| `records[].source` | 主记录的配置文件、表名和 ID |
| `records[].metadata` | 其他数值列，如 RoleId、GroupId、ItemType |
| `records[].sections[]` | 按阅读顺序排列的各节。每节有 label、source 和 fields，可追溯被关联的记录 |
| `fields[字段名]` | key 为本地化键，raw 是含标记的原文，text 是阅读文本，status 为字段状态 |
| `arguments`、`rendered` | 武器各谐振等级和含参数术语的参数与展开结果。未提供的数值保留占位符 |

`核对报告.json` 记录表和分类计数以及本次读取的源文件 SHA-256。各分类的 `field_counts` 分别统计有内容（`ok`）、没有配置键（`unconfigured`）、键存在但文本为空（`empty`）、找不到简中键（`missing`）。`issues` 单列缺键、标题待核、参数未完整替换的记录。可选字段为空很常见，不能直接视为解析失败。

- 角色以 RoleId 关联 `db_role.db`、`db_favor.db`，读取实际配置引用的文本键。8 条漂泊者记录覆盖不同属性和性别，部分字段共享引用。其余 59 条各有 5 篇故事和 3 件珍贵之物。4,475 条语音按配置行计数。
- 物品按配置中的显示类别 ID 关联 `itemshowtype`。存在 `db_infodisplay.db` 时按 ItemId 附上关联资料。直接读取 `records` 可以查到没有物品关联的面板。
- 术语按 `Term<ID>_Title` 和 `Term<ID>_Desc` 查表。24 条只有标题。武器 21030104 的第 5 阶缺少一个参数，TXT 保留 `{1}`，JSON 可从 `arguments` 核对。
- 阅读稿保留玩家名和性别变量，不模拟好感度、获取状态、客户端动态文本或剧情触发顺序。配置之外的本地化键不自动作为独立条目收录。

命令实现见[读取与关联](../src/wuwa_story/lore/catalog.py)和[导出与核对](../src/wuwa_story/lore/export.py)。
