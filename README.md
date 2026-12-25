# 鸣潮剧情解析 · Wuwa Story Parser

[![Source checks](https://github.com/WinterMoonlight/wuwa-story-parser/actions/workflows/ci.yml/badge.svg)](https://github.com/WinterMoonlight/wuwa-story-parser/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB)

从本地《鸣潮》游戏配置生成**按章幕排列的中文剧情阅读稿**。可以从序幕一路读下去，也可以挑出一个任务，换个选项，看看后续对白如何变化。

[快速开始](#快速开始) · [阅读导出结果](#阅读导出结果) · [项目架构](#项目架构) · [文档目录](docs/README.md) · [虚构阅读稿示例](examples/minimal-story.txt)

> [!IMPORTANT]
> 仓库仅提供解析器、文档、测试和虚构示例。请自行准备同一游戏版本的本地数据。解析器只读访问游戏配置，导出的剧情和原始资源均保留在本地。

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

### 2. 试读一个任务

用第五章序幕检查输入。成功后，打开 `outputs/sample/` 中同名的 TXT 和 JSON，前者用于阅读，后者用于追查每段内容的来源。

```shell
python run.py export-recap --source universe --quest-id 120000001 --output outputs/sample
```

### 3. 导出全部阅读稿

```shell
python run.py export-reading-batch --source universe
```

终端会打印本次导出的目录。默认路径为 `outputs/主线批量/<批次>/覆盖阅读版/`，每次批量导出都会创建新目录。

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

> [!NOTE]
> 在 4.0.0 本地快照中，90 条 Type1 记录均有对白，其中 85 条进入 46 幕连读。其余为追月节任务与乘霄山总回顾。阅读稿采用配置支持的一条路线，实机时序和部分交互仍待核验。详见[验证结果与限制](docs/status.md)。

## 项目架构

```mermaid
flowchart LR
    DB["ConfigDB"] --> Text["简中文本与角色名"]
    Files["UniverseEditorConfig"] --> Tree["任务树与剧情状态"]
    Tree --> Route["回顾排序、条件与跳转"]
    Text --> Route
    Route --> Read["任务 TXT / JSON"]
    Read --> Index["主线连读与章节索引"]
    Route --> Audit["补充片段与缺口归因"]
```

4.0 由 [sources](src/wuwa_story/sources/) 读取配置，[reading40.py](src/wuwa_story/reading40.py) 组织任务和回顾，[route40.py](src/wuwa_story/route40.py) 处理选项与跳转，[gap_audit.py](src/wuwa_story/gap_audit.py) 汇总待核证据。各模块的输入、输出和旧版调用关系见[运行架构](docs/architecture.md)。

### 版本兼容

| 本地数据 | 输入 | 可用命令 |
| --- | --- | --- |
| [4.0](docs/reading40.md) | `ConfigDB` + `UniverseEditorConfig` | `export-recap`、`export-reading-batch`、`export-candidates` |
| [3.8](docs/commands.md) | 含旧版任务库的 `ConfigDB` | 上述命令，另支持严格解析、审查和刷新 |

只存在一种格式时可省略 `--source`。同时检测到两种格式时，用 `--source universe` 或 `--source legacy` 选择读取器，并确认数据来自同一版本。两版 JSON 结构不同，程序读取前请对照 [4.0 字段](docs/reading40.md#json-与报告)和 [3.8 字段](docs/corpus-format.md)。

## 开发检查

以下检查无需游戏数据。先在仓库根目录设置模块搜索路径，PowerShell 使用 `$env:PYTHONPATH = 'src'`，Linux 和 macOS 使用 `export PYTHONPATH=src`。

```shell
python scripts/check_project.py
python -m unittest discover -s tests/unit -v
```
