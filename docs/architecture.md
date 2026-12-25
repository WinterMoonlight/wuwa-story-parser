# 程序运行架构

[命令参考](commands.md) · [4.0 阅读稿与证据字段](reading40.md) · [3.8 语料格式](corpus-format.md) · [源码目录](../src/wuwa_story/)

## 命令走向

`python run.py`、`python -m wuwa_story` 和安装后的 `wuwa-story` 都调用 [cli.main](../src/wuwa_story/cli.py)。命令行先检查参数，再按需加载读取器和导出模块。查看帮助无需游戏数据。

```mermaid
flowchart TD
    CLI["cli.main"] --> U["4.0 · UniverseSource"]
    CLI --> L["3.8 · Snapshot"]
    U --> C["candidates.collect"]
    L --> C
    C --> Raw["回顾候选与引用报告"]
    U --> R["reading40.build"]
    R --> P["route40.project"]
    P --> E["reading40.export_reading"]
    L --> Old["Exporter / recap_backbone"]
    Old --> W["write_result"]
    E --> Pair["每任务 TXT + JSON"]
    W --> Pair
    E --> Gap["gap_audit.audit"]
    Pair --> Index["批量导出时生成连读索引"]
```

阅读和候选命令通过 `--source` 选择读取器。自动判断时，`ConfigDB/db_QuestData.db` 是旧版标志，同时存在 `UniverseEditorConfig/` 时要求明确选择。两种格式都需要 ConfigDB 中的本地化数据。路径由 [paths.py](../src/wuwa_story/paths.py) 统一解析，选择读取器不会替换数据路径。

## 一次 4.0 导出怎么运行

### 1. 建立索引

[UniverseSource](../src/wuwa_story/sources/universe.py) 遍历四个目录，记录文件摘要，按 ID 索引任务、回顾和玩法。玩法树在用到时读取并复核文件摘要。[binary.py](../src/wuwa_story/sources/binary.py) 检查表、字符串、相对指针和向量的边界。

每个剧情状态由 `(FlowListName, FlowId, StateId)` 定位。对象表给出状态位置，FLWH 文件头另有一套偏移索引，可以独立核对。遇到多个同键对象时，`lookup` 返回全部位置并标记歧义。

[database.py](../src/wuwa_story/database.py) 以只读方式打开 SQLite。[localization.py](../src/wuwa_story/sources/localization.py) 按 `RedirectDbIndex` 查简中分库。[speakers.py](../src/wuwa_story/speakers.py) 解析说话人。文本键不存在、配置正文为空和名称待核分别保留。

### 2. 确定任务中的流程顺序

[task_tree.py](../src/wuwa_story/sources/task_tree.py) 递归展开任务树，收集接取、进入、完成条件、交互和结束动作里的流程调用。节点保留父子关系、路径和原文件偏移。

[reading40.py](../src/wuwa_story/reading40.py) 的 `schedules` 优先使用任务自己的回顾。多个任务共享回顾时，`chapter_windows` 结合连续的任务提示和流程归属划分范围。没有可用回顾时，采用任务树草稿。玩法调用、飞讯和额外流程只有在证据足以定位时才插入正文。

### 3. 解析对白与分支

[controls.py](../src/wuwa_story/sources/controls.py) 解码动作、对白、选项和跳转。[route40.py](../src/wuwa_story/route40.py) 的 `project` 在当前对白组内按节点 ID 执行跳转，记录访问顺序、选项和结束原因。选项条件分为成立、不成立、未知。所有可行选项都依赖未知值时，分别保留后续情景。

`reading40.segment` 处理字幕、面板、信件和过场标记。局部变量写入只有在能唯一确定紧邻的后继条件分支时，才用于排除其他路径。并行玩法和外部状态仍可能影响实机结果。

### 4. 写出结果并追查缺口

`export_reading` 将每个任务写成一对 TXT 和 JSON。批量模式另调用 [chapter_reading_index.py](../src/wuwa_story/chapter_reading_index.py) 排列章幕，再按索引生成连读稿。[gap_audit.py](../src/wuwa_story/gap_audit.py) 按所选路线中的出现次数汇总待核记录。

| 要回答的问题 | 从哪里查 |
| --- | --- |
| 某句对白来自哪个动作 | 在 `events` 找到事件下标，再查 `source.segments` 的左闭右开范围 `[event_start, event_end)`，核对状态文件和动作偏移 |
| 为什么走这条分支 | 对照 `route.choices`、`route.context`、`source.task_nodes` 与各段 `groups` 的访问记录 |
| 为什么回顾中的某段没有出现在正文 | 检查 `unordered_attachments`、`conditional_alternatives` 和 `validation.gaps` |
| 缺状态还是读取失败 | 在 `缺口归因.json` 查任务 ID 与状态键，核对对象表和索引证据。批次输入摘要见 `sources.json` |

## 共用的候选导出

[candidates.py](../src/wuwa_story/candidates.py) 通过两种读取器共有的 `quests`、`books`、`lookup` 和 `inventory` 核对回顾引用。4.0 候选列出 ShowTalk 的原始正文键，另存槽 9。阅读稿有条件地使用备用键。候选导出不执行选项、条件和跳转。

`report.json` 中的 `selected` 是任务数，`matched`、`missing`、`ambiguous` 按回顾引用次数统计，`candidates` 按非空正文键出现次数统计。无回顾的任务也可能通过任务树触发对白。

## 3.8 的执行与阅读路径

1. [Snapshot](../src/wuwa_story/sources/legacy.py) 在批次内缓存 SQLite 行及任务、节点、回顾和状态索引。严格和覆盖阶段共享这些索引，`batch.Snapshot` 仍可导入。
2. 严格命令由 [Exporter](../src/wuwa_story/export_task.py) 检查任务结构、流程和选项。覆盖导出由 [reading_batch.py](../src/wuwa_story/reading_batch.py) 组织，必要时用 [recap_backbone.py](../src/wuwa_story/recap_backbone.py) 逐段恢复回顾主干。
3. `dependencies.py` 和 `task_flows.py` 记录节点调用与完成关系。[reading_cases/](../src/wuwa_story/reading_cases/) 保存依赖特定任务配置的补充规则。
4. `write_result` 保存 JSON，[mainline_reading.py](../src/wuwa_story/mainline_reading.py) 选取 TXT 展示内容并保留指向原事件的路径。批量导出再建立连读索引。具体规则见[任务节点与对白选择](selection.md)。
