# 鸣潮剧情解析 · Wuwa Story Parser

[![Source checks](https://github.com/WinterMoonlight/wuwa-story-parser/actions/workflows/ci.yml/badge.svg)](https://github.com/WinterMoonlight/wuwa-story-parser/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB)

从本地《鸣潮》4.0 配置生成**按章幕排列的中文剧情阅读稿**。从序幕到第五章，所有任务都由同一套引擎解析。可以连续读主线，也可以单独导出一个任务，换个选项，比较后续对白。

[快速开始](#快速开始) · [阅读导出结果](#阅读导出结果) · [核对补文与署名](#核对补文与署名) · [项目架构](#项目架构) · [从旧版升级](#从旧版升级) · [文档目录](docs/README.md)

> [!IMPORTANT]
> 仓库仅提供解析器、文档、测试和虚构示例。请自行准备同一游戏版本的本地数据。解析器只读访问游戏配置，导出的剧情和原始资源均保留在本地。

还没准备好数据？可以先对照虚构任务《寻找灯塔》的 [TXT 阅读稿](examples/minimal-story.txt) 和 [JSON 任务文档](examples/minimal-story.json)，看看选项与对白如何对应。

## 快速开始

需要 **Python 3.10 或更高版本**。直接运行源码只用 Python 标准库。

```shell
git clone https://github.com/WinterMoonlight/wuwa-story-parser.git
cd wuwa-story-parser
python run.py --help
```

### 1. 准备 4.0 数据

将 FModel 导出的 `Client/Content/Aki/ConfigDB/` 和 `Client/Content/Aki/Config/UniverseEditorConfig/` 放在项目根目录。保留原目录结构、简中语言分库和文件原名，包括没有 `.bytes` 后缀的流程文件。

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

### 2. 检查输入并试读一个任务

先用 `inventory` 检查任务、回顾和剧情状态的数量，再导出第五章序幕。成功后，打开 `outputs/sample/` 中同名的 TXT 和 JSON，前者用于阅读，后者用于追查每段内容的来源。

```shell
python run.py inventory
python run.py export-recap --quest-id 120000001 --output outputs/sample
```

### 3. 批量导出主线与补充任务

```shell
python run.py export-reading-batch
```

批量命令处理 Type1 和 Type15 两类记录。每次运行都会在 `outputs/主线批量/` 下新建批次。打开终端打印的 `<批次>/覆盖阅读版/` 目录即可阅读。

## 阅读导出结果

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
    Files["UniverseEditorConfig"] --> Tree["任务树与剧情状态"]
    Tree --> Route["回顾排序、条件与跳转"]
    Text --> Route
    Route --> Doc["统一任务文档"]
    Doc --> Read["任务 TXT / JSON"]
    Read --> Index["主线连读与章节索引"]
    Doc --> Audit["补充片段与缺口归因"]
```

程序只读取 4.0 的数据结构。早期章节也从当前快照重建。每个任务通过同一个 [StoryEngine](src/wuwa_story/engine/story.py) 生成 [任务文档](src/wuwa_story/model.py)，TXT、JSON 和批量报告从这份文档取数。

| 目录 | 职责 |
| --- | --- |
| [sources/](src/wuwa_story/sources/) | 读取两个输入目录，解码任务、动作、文本、角色和字幕 |
| [engine/](src/wuwa_story/engine/) | 排列流程、执行选项和跳转、记录未决分支 |
| [output/](src/wuwa_story/output/) | 写出任务文件、连读索引、补充片段、缺口与审查报告 |

[运行架构](docs/architecture.md) · [命令参考](docs/commands.md) · [JSON 字段](docs/corpus-format.md)

## 从旧版升级

- 要让已有阅读稿包含新的署名、转场和补文，请重新运行 `python run.py export-reading-batch`。`refresh-reading` 只使用已有 JSON，不会重新解析游戏配置。
- 当前分支只支持 4.0 数据结构。请从脚本中移除 `--source`，同时准备好两个[输入目录](docs/database-guide.md)。
- 导出单任务时显式传入 `export-recap --quest-id <ID>`。批量导出使用 `export-reading-batch`。两者都生成阅读草稿，沿用 `4.0-reading-1` 文档格式。
- 旧版严格解析命令 `export-task` 和 `export-mainline` 已移除。需要复现 3.8 数据的解析结果时，可使用[重构前的版本](https://github.com/WinterMoonlight/wuwa-story-parser/tree/0d8824b8f116785f77ea21cf2d3659927585ee2d)。

## 开发检查

下面的命令会运行全部测试，缺少对应游戏快照时自动跳过本地数据测试。先在仓库根目录设置模块搜索路径，PowerShell 使用 `$env:PYTHONPATH = 'src'`，Linux 和 macOS 使用 `export PYTHONPATH=src`。

```shell
python scripts/check_project.py
python -m unittest discover -s tests -v
```

修改解析规则后，可用 `python scripts/compare_exports.py <旧批次> <新批次>` 对比两次导出的文件路径和内容。详见[开发与验证](docs/handoff.md)。
