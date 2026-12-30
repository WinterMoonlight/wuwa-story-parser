# 鸣潮剧情、语音与世界观解析器 · Wuwa Story Parser

[![Source checks](https://github.com/WinterMoonlight/wuwa-story-parser/actions/workflows/ci.yml/badge.svg)](https://github.com/WinterMoonlight/wuwa-story-parser/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB)

从本地《鸣潮》4.0 配置导出简体中文剧情和世界观资料。准备好同版本的 WEM 音频后，还可以按角色提取配音，或选一段剧情，在离线网页中逐句试听。

**[v0.3.0](https://github.com/WinterMoonlight/wuwa-story-parser/releases/tag/v0.3.0) 新增[角色语音和有声剧情](#导出语音)。** `export-character` 按说话人收集对白，`export-voice` 按剧情路线排列对白。原有文本命令和 JSON 格式保持兼容。下载便携 ZIP 后解压，进入含 `run.py` 的目录即可运行。

**[v0.2.1](https://github.com/WinterMoonlight/wuwa-story-parser/releases/tag/v0.2.1) 更新了世界观文本解析。** `export-lore` 现在会展开共鸣链、角色技能和声骸技能的静态参数，并在阅读稿中标明补充文本的依据。已有剧情命令和 `4.0-reading-1` 格式保持兼容。

使用程序读取世界观 JSON 时，请适配 [`4.0-lore-2` 字段](docs/lore.md#如何核对结果)。新增的 `recovered` 表示原键缺失、另有补充依据。原文保存在 `raw`，依据见 `evidence`，展开后的参数文本见 `rendered` 或 `variants`。

[快速开始](#快速开始) · [导出世界观文本](#导出世界观文本) · [剧情阅读稿](#阅读导出结果) · [项目架构](#项目架构) · [文档目录](docs/README.md)

> [!IMPORTANT]
> 仓库仅提供解析器、文档、测试和虚构示例。请自行准备同一游戏版本的本地数据。解析器只读访问游戏配置，导出的剧情和原始资源均保留在本地。

| 想读什么 | 需要准备 | 运行命令 | 从哪里开始读 |
| --- | --- | --- | --- |
| [角色档案与世界观](#导出世界观文本) | `ConfigDB/` | `python run.py export-lore` | 批次中的 `索引.md` |
| [主线剧情](#阅读导出结果) | `ConfigDB/` 和 `UniverseEditorConfig/` | `python run.py export-reading-batch` | 覆盖阅读版中的 `主线连读索引.md` |
| [指定角色的语音](docs/commands.md#按角色导出剧情语音) | 完整 Aki 输入和解码器，见下文 | `python scripts/character_prompt.py` | 按提示选择音频、台词或试听页 |
| [一段有声剧情](docs/commands.md#导出离线有声剧情) | 完整 Aki 输入和解码器，见下文 | `python run.py export-voice --help` 查看参数 | 批次中的 `index.html` |

还没准备好数据？可以先对照虚构任务《寻找灯塔》的 [TXT 阅读稿](examples/minimal-story.txt) 和 [JSON 任务文档](examples/minimal-story.json)，看看选项与对白如何对应。

## 快速开始

需要 **Python 3.10 或更高版本**。文本解析只用 Python 标准库。将 WEM 转为 WAV 时还需要本机的 `vgmstream-cli`。

```shell
git clone https://github.com/WinterMoonlight/wuwa-story-parser.git
cd wuwa-story-parser
python run.py --version
python run.py --help
```

### 准备 4.0 数据

只导出[世界观文本](#导出世界观文本)时，将 FModel 导出的 `Client/Content/Aki/ConfigDB/` 放在项目根目录即可。解析剧情还需准备同一快照中的 `Client/Content/Aki/Config/UniverseEditorConfig/`。保留原目录结构、简中语言分库和文件原名，包括没有 `.bytes` 后缀的流程文件。

```text
wuwa-story-parser/
├── run.py
├── ConfigDB/                 # 文本、说话人、章节、字幕等
│   ├── zh-Hans/
│   ├── Misc/
│   └── …
└── UniverseEditorConfig/
    ├── Quests/               # 任务定义与执行树
    ├── PlotHandBooks/        # 剧情回顾与流程引用
    ├── FlowLists/            # 剧情状态、动作、对白与选项
    └── LevelPlays/           # 玩法触发的流程
```

已有导出目录时，可以直接设置 [`WUWA_CONFIG_DB` 和 `WUWA_UNIVERSE_DIR`](docs/commands.md#路径配置)，无需复制文件。

## 导出语音

保留 FModel 的目录结构。在 `Client/Content/Aki/` 下准备 `ConfigDB/`、`Config/UniverseEditorConfig/` 中的上述四个目录，以及 `WwiseAudio_Generated/WwiseExternalSource/` 中保留原名的 `.wem` 文件。无需把游戏资源复制到仓库。请使用同一版本的配置和音频。

在 PowerShell 中把前两行替换为本机路径。下面两条命令分别导出今汐的语音合集和一个任务的第 2 段。

```powershell
$env:WUWA_AKI = 'D:\GameData\Client\Content\Aki'
$env:WUWA_DECODER = 'D:\Tools\vgmstream-cli.exe'
python run.py export-character --character 今汐 --text --html
python run.py export-voice --aki "$env:WUWA_AKI" --decoder "$env:WUWA_DECODER" --quest-id 120000001 --segment 2
```

- **按角色收集**。打开 `outputs/角色语音/` 下的新批次。WAV 以「角色 - 台词」命名，`--text` 增加 TXT 和 CSV，`--html` 增加可搜索的试听页。也可在设置好路径后运行 `python scripts/character_prompt.py`，按提示选择输出。
- **按剧情试听**。打开 `outputs/有声剧情/` 下的新批次。用 `--list-segments` 查看段号和首句，省略 `--segment` 可导出整条阅读路线。已有任务 JSON 也可通过 `--story` 配音。

双击 `index.html` 即可离线试听。分享或移动自己的本地工程时请保留同级 `audio/` 目录。角色合集覆盖可关联的剧情对白，战斗、待机和角色档案配音不在当前范围内。详见[输出组合和版本选择](docs/commands.md#按角色导出剧情语音)及[语音匹配与排查](docs/voice.md)。

## 导出世界观文本

首次使用可以先导出单个角色。以秧秧为例，打开终端打印目录中的 `角色档案.txt` 阅读故事，或在 `角色档案.json` 中按 `records[].sections[]` 查看文本键和来源。

```shell
python run.py export-lore --category roles --id 1402
```

每次运行都会在 `outputs/世界观/` 新建批次。默认按分类生成合集，批量角色档案还会按角色拆分。加上 `--split` 可为其他分类也生成分条文件。

| 导出范围 | 命令 |
| --- | --- |
| 全部九类 | `python run.py export-lore` |
| 武器与物品，逐件拆分 | `python run.py export-lore --category weapons --category items --split` |
| 只看动物图鉴 | `python run.py export-lore --table animalhandbook` |

### 4.0.0 快照覆盖范围

| 分类 | 条目数 | 主要内容 |
| --- | ---: | --- |
| `roles` | 67 | 简介、鉴定与诊断报告、故事、珍贵之物、语音文字和服饰背景 |
| `weapons` | 138 | 128 件武器的背景与各阶谐振效果、10 件武器投影 |
| `items` | 2,548 | 物品用途、背景、获得说明和关联资料 |
| `handbook` | 1,105 | 十类图鉴共 1,061 条，另有 44 条敌人补充资料 |
| `records` | 832 | 可阅读文件、调查记录和资料面板 |
| `terms` | 700 | 术语标题、释义和参数 |
| `cards` | 88 | 羁旅印章与获取提示 |
| `chains` | 378 | 共鸣链节点和效果 |
| `skills` | 642 | 技能描述、简述和补充说明 |

本地快照共 **6,498 条顶层记录**，不同分类可引用相同文本。静态配置可能包含未解锁的内容。共鸣链、技能、声骸和武器图鉴已展开静态参数。称号进度仍保留玩家变量。

打开 `索引.md` 查看核对结果。4.0.0 快照的 181 处缺键引用中，8 处找到了异写键，24 处附上关联活动道具效果，34 处由同类配置推定，仍有 115 处缺文。TXT 用〔〕标注补充来源，JSON 保留原键、原值和依据。详见[世界观字段与核对方法](docs/lore.md)。

## 导出剧情阅读稿

### 检查剧情输入并试读一个任务

先用 `inventory` 检查任务、回顾和剧情状态的数量，再导出第五章序幕。成功后，打开 `outputs/sample/` 中同名的 TXT 和 JSON，前者用于阅读，后者用于追查每段内容的来源。

```shell
python run.py inventory
python run.py export-recap --quest-id 120000001 --output outputs/sample
```

### 批量导出主线与补充任务

```shell
python run.py export-reading-batch
```

批量命令处理 Type1 和 Type15 两类记录。每次运行都会在 `outputs/主线批量/` 下新建批次。打开终端打印的 `<批次>/覆盖阅读版/` 目录即可阅读。

### 阅读导出结果

| 想做什么 | 打开哪个文件 |
| --- | --- |
| 顺着主线连续阅读 | **`主线连读.txt`** |
| 跳到某一章、某一幕或单个任务 | `主线连读索引.md` |
| 查看任务对白、所选路线和原始动作 | `Type1/` 主线或 `Type15/` 补充任务下的 TXT 和 JSON |
| 找未选分支和暂时无法排序的片段 | `补充片段.txt` |
| 核对任务覆盖率、查找缺失文本或未决条件 | `覆盖报告.md`、`缺口归因.md` 及同名 JSON |

**换一条路线。** 在单任务 JSON 的 `route.choices` 中找到 `choice_key`，用 `--choices` 指定选项。依赖变量或物品的条件可以通过 `--context` 提供。见[可复现的分支示例](docs/reading40.md#使用方式)。

**排查缺口。** 用 `python run.py export-candidates --quest-id 120000001` 对照回顾配置中的原始候选。候选按配置顺序列出，未执行条件和跳转。具体核对方法见[缺口归因](docs/reading40.md#如何复核缺口)。

**复用已有导出。** [刷新阅读稿](docs/commands.md#刷新阅读稿)可以从 JSON 重建 TXT，保留原先的选择。需要人工核对的任务可以另存为[审查版](docs/commands.md#生成阅读审查版)。

## 核对补文与署名

打开批次中的 `缺口归因.md`，先看仍待核的条目，再看末尾的「补证记录」。程序读取时可查同名 JSON 的 `records` 和 `recovery_notes`。单任务 JSON 保留每条补证的来源，详见[字段与核对规则](docs/reading40.md#补证记录)。

| 阅读稿标记 | 依据与限制 |
| --- | --- |
| 〔引语〕 | 回查早期对白及同组自我介绍，按引语来源署名。JSON 保留当前场景的原始说话人 ID。 |
| 【转场】 | 按面板 ID 查转场表，显示地点、时间等配置文本。 |
| 〔同语音引用补文〕 | 简中键缺失时，核对相同语音配置和同任务中该角色的原句。补文写入 `resolved_text`，`raw_text` 仍为 `null`，未实际核听。 |
| 【入学办理 · 剧情提要节选】 | 引用同一对白组的提要说明学生证交接。实际界面绑定和返回行为仍待核。 |

> [!NOTE]
> 在 4.0.0 本地快照的默认路线中，90 条 Type1 记录均有对白，其中 85 条进入 46 幕连读。核对 11 句引语、1 处转场和 1 句缺文后，待核记录从 32 处降至 19 处。重复引用按出现次数统计，详见[验证结果与限制](docs/status.md)。

## 项目架构

```mermaid
flowchart LR
    DB["ConfigDB"] --> Text["简中文本与角色名"]
    DB --> Lore["角色、装备、图鉴等配置"]
    Text --> Lore
    Lore --> Catalog["世界观 TXT / JSON 与核对报告"]
    Files["UniverseEditorConfig"] --> Tree["任务树与剧情状态"]
    Tree --> Route["回顾排序、条件与跳转"]
    Text --> Route
    Route --> Doc["统一任务文档"]
    Doc --> Read["任务 TXT / JSON"]
    Read --> Index["主线连读与章节索引"]
    Doc --> Audit["补充片段与缺口归因"]
    Doc --> Voice["按剧情段落匹配"]
    Tree --> Character["按说话人收集"]
    DB --> Mapping["语音标识与本地 WEM"]
    Mapping --> Voice
    Mapping --> Character
    Voice --> Player["WAV、对照表与离线试听页"]
    Character --> Player
```

程序只读取 4.0 的数据结构。早期章节也从当前快照重建。每个任务通过同一个 [StoryEngine](src/wuwa_story/engine/story.py) 生成[任务文档](src/wuwa_story/model.py)。世界观导出共用本地化读取器，按配置引用关联各表，无需运行任务树。

| 目录 | 职责 |
| --- | --- |
| [sources/](src/wuwa_story/sources/) | 读取两个输入目录，解码任务、动作、文本、角色和字幕 |
| [lore/](src/wuwa_story/lore/) | 关联世界观资料、展开谐振参数、生成分类合集、分条文件与核对报告 |
| [engine/](src/wuwa_story/engine/) | 排列流程、执行选项和跳转、记录未决分支 |
| [output/](src/wuwa_story/output/) | 写出任务文件、连读索引、补充片段、缺口与审查报告 |

[运行架构](docs/architecture.md) · [命令参考](docs/commands.md) · [JSON 字段](docs/corpus-format.md)

## 从旧版升级

- 要让已有阅读稿包含新的署名、转场和补文，请重新运行 `python run.py export-reading-batch`。`refresh-reading` 只使用已有 JSON，不会重新解析游戏配置。
- 当前分支只支持 4.0 数据结构。请从脚本中移除 `--source`，并按命令准备[输入目录](docs/database-guide.md)。
- 导出单任务时显式传入 `export-recap --quest-id <ID>`。批量导出使用 `export-reading-batch`。两者都生成阅读草稿，沿用 `4.0-reading-1` 文档格式。
- 旧版严格解析命令 `export-task` 和 `export-mainline` 已移除。需要复现 3.8 数据的解析结果时，可使用[重构前的版本](https://github.com/WinterMoonlight/wuwa-story-parser/tree/0d8824b8f116785f77ea21cf2d3659927585ee2d)。

## 开发检查

下面的命令会运行全部测试，缺少对应游戏快照时自动跳过本地数据测试。先在仓库根目录设置模块搜索路径，PowerShell 使用 `$env:PYTHONPATH = 'src'`，Linux 和 macOS 使用 `export PYTHONPATH=src`。

```shell
python scripts/check_project.py
python -m unittest discover -s tests -v
```

修改解析规则后，可用 `python scripts/compare_exports.py <旧批次> <新批次>` 对比两次导出的文件路径和内容。详见[开发与验证](docs/handoff.md)。
