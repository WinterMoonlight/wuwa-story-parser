# 4.0 阅读稿

`export-reading-batch` 和 `export-recap` 支持 4.0。指定 `--source universe` 读取同版本的 ConfigDB 与 UniverseEditorConfig。只有 4.0 数据时可省略该参数。严格路线、旧版审查和刷新工具仍按原格式工作。

## 使用方式

```shell
python run.py export-reading-batch --output outputs/主线批量
python run.py export-recap --quest-id 147000002 --output outputs/default
python run.py export-recap --quest-id 147000002 --choices choices.json --output outputs/other
```

先在单任务 JSON 的 `route.choices` 找到 choice_key。choices.json 将该键映射到原选项数组中从零开始的索引。示例选中右侧分支。

```json
{"剧情_2_5_隐海试验场_声骸培养场_1_2:11": 1}
```

默认优先选择首个可确认可用且本轮尚未尝试的选项。显式指定的索引必须有效且条件成立。循环返回同一菜单时尝试剩余选项，无新进展则标记缺口。所有选项都依赖未知条件时，单独列出各情景的后续事件，主线不采用假定的结果。

可选的 `--context context.json` 提供输入情景。下例为假设值，变量前缀 1 和 3 分别表示当前对象与全局。每个状态独立使用输入，批量指定时同名变量会应用于多个任务，建议用单任务命令测试。

```json
{"variables": {"1:喝绿的": false, "1:喝红的": false}, "items": {"80000041": 1}}
```

## 路线与证据

- `sources/task_tree.py` 从任务表槽 42 递归展开任务树。每个节点保留父节点 ID、路径、偏移和子节点。除进入动作、完成条件和结束动作外，也检查任务接取和实体交互选项中的 PlayFlow 调用。并行和条件分支记录各自路径。未确认语义的装饰节点以编号保存。
- `sources/controls.py` 读取 ShowTalk、选项、条件、JumpTalk、结束控制与变量。跳转目标是同一组内的节点 ID，允许 0 和非连续编号。槽位和枚举来自当前快照的结构核对。
- `route40.py` 对可识别的相等比较、物品数量下限和组合条件作三值判断。运行时依赖未知时保留证据。相邻顺序节点中，只有已知局部变量写入能唯一判定后继选择器时才按该结果排除其他分支。并行触发、异步动作、外部变量写入及全部游戏玩法未模拟。
- `reading40.py` 先按回顾条目排序。跨任务回顾使用提示归属和唯一前置流程划分，缺少独立回顾时使用任务树草稿。可定位的顺序调用及飞讯作为补充，无法定位的材料和未选分支留在 `unordered_attachments`，批量导出时也写入 `补充片段.txt`。
- 普通对白缺少 TidTalk 时，仅在有说话人 ID 且槽 9 命中非空正文时采用该键，事件标注 `text_source=field9`。飞讯系统提示单独计数。已识别的信息板、确认框与静态信件在对应动作处展开。
- 四轨字幕要求各轨次序一致。单轨字幕要求起点非负且互不重复、时长为正，结果标注 `single_track_order`。混合布局或顺序有歧义时保留待核标记。排序依据只用于推断相对先后。

## JSON 与报告

`schema_version` 为 `4.0-reading-1`。`events` 是所选路线。每段 `source.segments` 中的 event_start 和 event_end 是左闭右开的事件范围，state.actions 保存动作、偏移与未选分支。groups 记录实际访问的对白 ID。未决菜单的独立情景保存在 conditional_alternatives。原始文件摘要见批次 sources.json。validation.gaps 汇总所选路线的已知问题，uninterpreted_action_tags 列出未解释的流程动作编码。

本地 4.0.0 数据验证包含 90 条 Type1 和 55 条 Type15。主线连读只取 46 幕的 85 条任务，另列追月节 4 条和乘霄山总回顾。Type15 包含完成提示、测试及辅助任务，部分没有可定位的对白。计数按导出事件统计，跨任务可能重复。实机先后、条件副作用和对白完整度仍需核对。

## 如何复核缺口

批次的 `缺口归因.md` 按任务列出证据，`缺口归因.json` 保留每次出现的记录。用 quest_id 和 state_key 在单任务 JSON 里定位原始动作。统计只覆盖所选路线，重复引用按出现次数计算。

- 流程状态先查对象表，再用 FLWH 文件头索引复核。全量已读状态的位置一致，且目标索引明确为空或超出该流程声明范围时，才把未命中的状态归入本地资源未收录。结论仅适用于当前导出的文件。
- 简中键不存在、键存在但正文为空、ShowTalk 数组为空分别记录。空配置本身不能证明有对白遗失。
- 署名、面板和运行时条件单独列出。状态名只作线索。遇到未决菜单，可查看 `conditional_alternatives` 或用 `--context` 指定情景复核。
