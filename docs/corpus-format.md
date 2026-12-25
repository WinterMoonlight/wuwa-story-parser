# 任务文档与阅读稿

单任务和批量导出使用同一份 `4.0-reading-1` JSON 文档。可用[虚构示例](../examples/minimal-story.json)对照 [TXT](../examples/minimal-story.txt)。示例只展示阅读必需的字段。

| 字段 | 说明 |
| --- | --- |
| `quest_id`、`title`、`classification` | 任务标识、标题、任务类型和章幕 |
| `events` | 按所选路线排列的事件。对白使用 `display_name`、`raw_text`，选项正文由 `options[selected_index].text` 取得 |
| `route` | 排序依据 `basis`、输入情景 `context`、实际经过的菜单 `choices` |
| `source` | 任务定义、任务节点、玩法树、调用顺序和来源段 |
| `unordered_attachments` | 未选分支或未能定位的片段，有自己的事件数组 |
| `validation` | 草稿状态、已知缺口、未解释的动作编码和实机核验标记 |

## 从一行阅读稿找到配置

定位 `events[i]`，在 `source.segments` 找到满足 `event_start <= i < event_end` 的段。用 `state_key`、`state.file`、动作偏移与 `groups[].visited` 回查原始节点。缺少剧情时显示的 `task_tip` 可能来自任务描述或节点提示，不属于对白段。

带 `speaker_attribution` 的对白按引语来源显示名称，`speaker_id` 仍指向当前场景的原始配置。遇到 `text_source=voice_alias` 时，阅读用的补文在 `resolved_text` 中，原始正文仍为 null。转场事件 `transition_popup` 含标题与正文，入学事件 `enrollment_summary` 为剧情提要节选。详见[补证记录](reading40.md#补证记录)。

TXT 使用漂泊者和女性分支的展示规则，去除样式标签，保留注释与交互标记。JSON 保留原始对白模板。条件情景记录在段内的 `conditional_alternatives`，追加到正文统计会重复计算。回顾候选采用另一种结构，由 `status=candidates_only` 标识。
