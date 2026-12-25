# 输入目录与数据来源

剧情解析使用同一快照中的 ConfigDB 和 UniverseEditorConfig。[世界观文本](lore.md)只读取 ConfigDB。目录位置见[快速开始](../README.md#快速开始)。输入文件留在本地，原始表名及文件名区分大小写。程序不会自动判定两个目录是否属于同一版本。

## UniverseEditorConfig

| 目录 | 读取内容 |
| --- | --- |
| `Quests/` | 任务 ID、类型、标题、章节、前置条件和任务树 |
| `PlotHandBooks/` | 任务提示与回顾引用顺序 |
| `FlowLists/` | 流程、状态、对白组及其选项和动作 |
| `LevelPlays/` | 回顾提示引用的玩法任务树 |

四个目录均需保留。普通文件从根表读取，带 FLWH 头的文件先检查索引边界。流程名取自文件名，仅移除末尾的 `.bytes`。状态键还包括流程 ID 和状态 ID。未匹配、唯一匹配与重名歧义分别记录。

## ConfigDB

| 文件 | 用途 |
| --- | --- |
| `zh-Hans/lang_multi_text.db` | 中文正文和重定向 |
| `zh-Hans/lang_multi_text_1sthalf.db`、`zh-Hans/lang_multi_text_2ndhalf.db` | 按主表声明的分库索引解析文本，缺少目标时报告具体键 |
| `db_speaker.db`、`zh-Hans/lang_speaker.db` | 说话人、语言索引与名称键 |
| `db_quest_chapter.db` | 阅读稿的章节名与归档目录 |
| `db_QuestTree.db` | 批次连读的章节连接关系 |
| `db_PhoneMsg.db`、`db_cgVedio.db` | 飞讯引用、视频字幕 |
| `db_infodisplay.db`、`db_confirmbox.db`、`db_WriteLetter.db` | 信息板、确认框和静态信件 |
| `db_TransitionPopup.db`、`db_ui_prefabTextItem.db` | 转场和提示文本、学生证候选界面的静态字段 |
| `db_plot_audio.db` | 核对对白的语音事件引用，仅使用配置记录 |

SQLite 以只读模式打开。演出与交互相关的库缺失时，可能只能显示标记或缺少补充内容。建议保留完整的 ConfigDB。运行 `python run.py inventory` 检查基础数据，再通过[批量导出](batch-export.md)核对实际任务。批次的 `sources.json` 记录输入摘要。

旧快照的数据库研究可查阅[原始说明](https://github.com/WinterMoonlight/wuwa-story-parser/blob/0d8824b8f116785f77ea21cf2d3659927585ee2d/docs/database-guide.md)。
