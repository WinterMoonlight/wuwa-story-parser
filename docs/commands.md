# 命令参考

在源码根目录运行 `python run.py`。安装后可用 `wuwa-story`，设置 `PYTHONPATH=src` 后可用 `python -m wuwa_story`。

## 导出世界观文本

```shell
python run.py export-lore
python run.py export-lore --category roles --id 1402
python run.py export-lore --category weapons --category items --split --output outputs/装备与物品
python run.py export-lore --table nounhandbook --id 133001001
```

只需 ConfigDB。可重复指定 `--category`，还可按顶层表名和配置 ID 筛选。每次都新建批次，默认按分类生成 TXT 与 JSON。详见[表名、分条选项与数据口径](lore.md)。

## 生成阅读稿

```shell
python run.py inventory
python run.py export-recap --quest-id 120000001 --output outputs/sample
python run.py export-reading-batch
python run.py export-candidates --quest-id 120000001
```

| 命令 | 作用与默认输出 |
| --- | --- |
| `inventory` | 只打印当前配置统计，包括状态索引复核数量 |
| `export-recap` | 必须指定任务 ID，默认写入 `outputs/回顾主干验证/` |
| `export-reading-batch` | 对全部 Type1 和 Type15 生成任务文档与汇总报告，默认在 `outputs/主线批量/` 下新建批次 |
| `export-candidates` | 对照回顾和文本，默认在 `outputs/回顾候选/` 下新建批次。省略 ID 时选取上述两类任务和所有回顾任务的并集 |

后三个命令接受 `--output`。单任务直接写入指定目录，两个批次命令用它作为批次父目录。每个命令都可以追加 `--help` 查看参数。输入格式固定，无需指定版本。

## 覆盖对白选项

从单任务 JSON 的 `route.choices` 中复制 `choice_key`，用 `--choices choices.json` 提供从零开始的选项索引。此参数限单任务使用。单任务与批量阅读都可以用 `--context context.json` 指定变量和物品。参见[示例](reading40.md#使用方式)。

## 刷新阅读稿

```shell
python run.py refresh-reading --batch outputs/sample
python run.py refresh-reading --batch "outputs/主线批量/<批次>/覆盖阅读版"
```

将占位符换成实际批次名。单任务目录可直接从 JSON 重建 TXT。批次会重新生成各任务 TXT、补充片段、章节索引与连读稿，要求本地 ConfigDB 的章节树与原批次一致。刷新不会重新选择路线或修改原 JSON。

## 生成阅读审查版

```shell
python run.py export-review --batch outputs/my-batch/覆盖阅读版 --review review.json --output outputs/review
```

将路径换成实际批次和审查文件。审查记录绑定源 JSON、TXT 的 SHA-256，源文件变化后需重新核验。见[阅读验收](reading-acceptance.md)。

## 路径配置

| 环境变量 | 默认值 |
|---|---|
| `WUWA_PROJECT_ROOT` | 源码运行时定位到项目根目录 |
| `WUWA_CONFIG_DB` | `ConfigDB` |
| `WUWA_UNIVERSE_DIR` | `UniverseEditorConfig` |
| `WUWA_OUTPUT_DIR` | `outputs` |

环境变量中的相对路径以项目根目录为基准。显式命令行路径以当前工作目录为基准。

```powershell
$env:WUWA_CONFIG_DB = 'D:\GameData\ConfigDB'
$env:WUWA_UNIVERSE_DIR = 'D:\GameData\UniverseEditorConfig'
$env:PYTHONPATH = 'src'
python run.py export-reading-batch
```

Linux 和 macOS 可用 `export WUWA_CONFIG_DB=/path/to/ConfigDB` 和 `export WUWA_UNIVERSE_DIR=/path/to/UniverseEditorConfig`。
