# 程序运行架构

[命令参考](commands.md) · [4.0 阅读稿与证据字段](reading40.md) · [任务文档](corpus-format.md) · [源码目录](../src/wuwa_story/)

## 命令走向

`python run.py`、`python -m wuwa_story` 和安装后的 `wuwa-story` 都调用 [cli.main](../src/wuwa_story/cli.py)。命令行先检查参数，再按需加载读取器和导出模块。查看帮助无需游戏数据。

```mermaid
flowchart TD
    CLI["cli.main"] --> DB["ConfigDB"]
    CLI --> Local["LocalizedDB"]
    Local --> Lore["lore.catalog · 配置关联与文本检索"]
    Lore --> Export["lore.export · 分类合集、分条与报告"]
    CLI --> U["UniverseSource"]
    U --> C["回顾候选"]
    DB --> C
    DB --> Engine["StoryEngine.build"]
    U --> Engine
    Engine --> S["schedule · 回顾与任务树"]
    S --> Segment["segment · 演出与对白组"]
    Segment --> Route["route · 条件与跳转"]
    Route --> Doc["ReadingDocument"]
    Doc --> Write["任务 JSON 和 TXT"]
    Write --> Index["章节排序与连读"]
    Doc --> Report["覆盖统计与缺口归因"]
    Write --> Review["刷新与人工审查"]
    U --> Char["按 WhoId 收集剧情对白"]
    DB --> WEM["语音表与 WEM 文件索引"]
    Char --> WEM
    Doc --> WEM
    WEM --> Audio["WAV 和 CSV 对照表"]
```

读取器与执行引擎分别持有当前运行的数据。模块导入不打开数据库，也不创建目录。候选导出直接检查回顾引用。单任务与批量阅读调用同一个 [StoryEngine.build](../src/wuwa_story/engine/story.py)，共用只读索引，每次任务执行都独立创建节点和局部变量。目录设置见[路径配置](commands.md#路径配置)。

## 语音与文本的关联

文本模块通过 [dialogue.py](../src/wuwa_story/engine/dialogue.py) 提供流程对白、说话人选择、阅读段落和文本展开。文本命令不加载音频包，不依赖 WEM 或解码器。

音频模块位于 [audio/](../src/wuwa_story/audio/)。角色模式收集各分支的对白引用，按说话人、语音标识和版本归组。剧情模式使用 StoryEngine 或现有任务 JSON，按事件序号输出音频，复用解码结果并为每次出现保留文件。两者共用 [WEM 匹配](../src/wuwa_story/audio/library.py)和 [CSV 输出](../src/wuwa_story/audio/table.py)。参见[语音使用指南](voice.md)。

## 一次 4.0 导出怎么运行

### 1. 建立索引

[UniverseSource](../src/wuwa_story/sources/universe.py) 遍历四个目录，记录文件摘要，按 ID 索引任务、回顾和玩法。玩法树在用到时读取并复核文件摘要。[binary.py](../src/wuwa_story/sources/binary.py) 检查表、字符串、相对指针和向量的边界。

每个剧情状态由 `(FlowListName, FlowId, StateId)` 定位。对象表给出状态位置，FLWH 文件头另有一套偏移索引，可以独立核对。遇到多个同键对象时，`lookup` 返回全部位置并标记歧义。

[ConfigDB](../src/wuwa_story/sources/config.py) 以只读方式打开 SQLite。[localization.py](../src/wuwa_story/sources/localization.py) 按 `RedirectDbIndex` 查简中分库。[speakers.py](../src/wuwa_story/sources/speakers.py) 解析说话人。文本键不存在、配置正文为空和名称待核分别保留。

### 2. 确定任务中的流程顺序

[task_tree.py](../src/wuwa_story/sources/task_tree.py) 递归展开任务树，收集接取、进入、完成条件、交互和结束动作里的流程调用。节点保留父子关系、路径和原文件偏移。

[schedule.py](../src/wuwa_story/engine/schedule.py) 的 `schedules` 优先使用任务自己的回顾。多个任务共享回顾时，`chapter_windows` 结合连续的任务提示和流程归属划分范围。没有可用回顾时，采用任务树草稿。玩法调用、飞讯和额外流程只有在证据足以定位时才插入正文。

### 3. 解析对白与分支

[controls.py](../src/wuwa_story/sources/controls.py) 解码动作、对白、选项和跳转。[route.py](../src/wuwa_story/engine/route.py) 的 `project` 在当前对白组内按节点 ID 执行跳转，记录访问顺序、选项和结束原因。选项条件分为成立、不成立、未知。所有可行选项都依赖未知值时，分别保留后续情景。

[segment.py](../src/wuwa_story/engine/segment.py) 处理字幕、面板、信件和过场标记。局部变量写入只有在能唯一确定紧邻的后继条件分支时，才用于排除其他路径。并行玩法和外部状态仍可能影响实机结果。

### 4. 写出结果并追查缺口

`export_reading` 将每个任务写成一对 TXT 和 JSON。批量模式另调用 [chapters.py](../src/wuwa_story/output/chapters.py) 排列章幕，按同一顺序生成索引与连读稿。[audit.py](../src/wuwa_story/output/audit.py) 按所选路线中的出现次数汇总待核记录。

| 要回答的问题 | 从哪里查 |
| --- | --- |
| 某句对白来自哪个动作 | 在 `events` 找到事件下标，再查 `source.segments` 的左闭右开范围 `[event_start, event_end)`，核对状态文件和动作偏移 |
| 为什么走这条分支 | 对照 `route.choices`、`route.context`、`source.task_nodes` 与各段 `groups` 的访问记录 |
| 为什么回顾中的某段没有出现在正文 | 检查 `unordered_attachments`、`conditional_alternatives` 和 `validation.gaps` |
| 缺状态还是读取失败 | 在 `缺口归因.json` 查任务 ID 与状态键，核对对象表和索引证据。批次输入摘要见 `sources.json` |

## 候选导出

[candidates.py](../src/wuwa_story/candidates.py) 通过 UniverseSource 的 `quests`、`books`、`lookup` 和 `inventory` 核对回顾引用。4.0 候选列出 ShowTalk 的原始正文键，另存槽 9。阅读稿有条件地使用备用键。候选导出不执行选项、条件和跳转。

`report.json` 中的 `selected` 是任务数，`matched`、`missing`、`ambiguous` 按回顾引用次数统计，`candidates` 按非空正文键出现次数统计。无回顾的任务也可能通过任务树触发对白。


## 输出契约

[model.py](../src/wuwa_story/model.py) 定义 `ReadingDocument` 和校验规则。写出、审查和刷新时检查任务标识、各段事件范围与选择记录。原始动作与运行假设仍分别保留在 `source` 与 `route`。阅读稿不会因格式校验通过而被标注为实机验证。

[refresh.py](../src/wuwa_story/output/refresh.py) 复用已有 JSON，刷新批次前检查章节树哈希。[review.py](../src/wuwa_story/output/review.py) 在生成新文件前核对每一条人工审查记录对应的 JSON 与 TXT 摘要。
