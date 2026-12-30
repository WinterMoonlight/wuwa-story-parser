# 命令参考

在源码根目录运行 `python run.py`。安装后可用 `wuwa-story`，设置 `PYTHONPATH=src` 后可用 `python -m wuwa_story`。

## 按角色导出剧情语音

准备同一版本的 ConfigDB、Config/UniverseEditorConfig 四个目录和 WwiseAudio_Generated/WwiseExternalSource 下的 WEM。PowerShell 示例中的路径请换成本机位置。

```powershell
$env:WUWA_AKI = 'D:\GameData\Client\Content\Aki'
$env:WUWA_DECODER = 'D:\Tools\vgmstream-cli.exe'
python scripts/character_prompt.py
```

可以按提示输入名字或数字 ID，也可以直接使用命令。环境变量可分别用 `--aki`、`--decoder` 覆盖。

| 使用方式 | 命令 |
|---|---|
| 只导出 WAV | `python run.py export-character --character 今汐` |
| WAV、台词 TXT 和对照 CSV | `python run.py export-character --character 今汐 --text` |
| WAV 和离线试听页 | `python run.py export-character --character 今汐 --html` |
| 全部输出 | `python run.py export-character --character 今汐 --text --html` |
| 仅导出台词和对照表，不需解码器 | `python run.py export-character --character 今汐 --text-only` |
| 只要指定身份、女漂视角及通用音频 | `python run.py export-character --speaker-id 186 --gender female --text` |

每次在 `outputs/角色语音` 下创建独立目录，可用 `--output` 更换父目录。移动试听页时请一起复制 audio 目录。按名字精确匹配同名 ID、全角括号“通讯中”和消息前缀，漂泊者额外匹配玩家名占位符。不会通过包含关系推断合说或其他化名。默认 `--gender all` 保留 F、M 两份文件，即使解码后声音相同。也可选 male 或 female。

WAV 默认以 `角色 - 台词.wav` 命名。按需追加 `[女漂]`、`[男漂]`、`[GL]`，同名录音从 `(2)` 开始编号。文件名中的禁用符号转为全角，过长的台词以省略号截短，台词文件和试听页保留完整内容。即使只导出音频，文件名也包含台词。

扫描全部可解析的 ShowTalk 配置，包含未走到的分支，仅收录能关联剧情语音配置的记录。按说话人、语音标识和版本合并重复引用，顺序不代表实际剧情时间线。GL 音源保留标识。未匹配、多字幕、共享和转换失败项另写入待核实.txt。只导出台词时仍需 WEM 目录以识别版本。战斗和待机等其他来源不在本命令范围内。

## 导出离线有声剧情

在 PowerShell 里将下列两个路径改为本机的 Aki 目录和 vgmstream-cli 程序路径。先列出回顾段落，再导出所选段落。段号从 1 开始，列表里的数字依次为段号、事件数，后面是首句。

```powershell
$aki = 'D:\GameData\Client\Content\Aki'
$decoder = 'D:\Tools\vgmstream-cli.exe'
python run.py export-voice --aki $aki --quest-id 120000001 --list-segments
python run.py export-voice --aki $aki --quest-id 120000001 --segment 2 --gender female --decoder $decoder
python run.py export-voice --aki $aki --story '你的任务.json' --gender male --decoder $decoder
```

- 任务模式读取 Aki 下的 ConfigDB 和 Config/UniverseEditorConfig，可沿用原有的 `--choices`、`--context`。已有 JSON 模式读取同版本原始 export-recap 任务 JSON 和 ConfigDB，沿用原路线。请自行确认输入快照一致。
- 省略 `--segment` 导出回顾主线及其中列出的条件备选段，不含无序附件。默认女漂泊者视角。切换视角请另导一份。文件名匹配使用数据库的语音标识和 WwiseAudio_Generated/WwiseExternalSource 下的 WEM，保留 gl 音源和前缀信息。缺少所选版本时不会代用另一版本。
- 每次在 `outputs/有声剧情` 或 `--output` 指定的父目录下新建一份。双击 index.html 搜索和逐句播放。移动时复制整个文件夹，保留 audio 子目录。CSV 列出对白和其他事件，story.json 保存原始事件、分段、匹配依据和失败原因。重复引用同一源文件只生成一份 WAV。
- `--story` 当前接受原任务 JSON，不读取新生成的 story.json、纯 TXT 或表格。已匹配表示找到文件并成功解码，未验证听感、语种或字幕内容。选项展示已选结果，页面不执行游戏条件。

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

上表中的相对路径以项目根目录为基准。显式命令行路径以当前工作目录为基准。

角色导出另支持 `WUWA_AKI` 和 `WUWA_DECODER`，相对路径以当前工作目录为基准。有声剧情命令需要显式传 `--aki`。两种命令在未指定解码器时均可从 PATH 查找 `vgmstream-cli`。详见[语音使用指南](voice.md)。

```powershell
$env:WUWA_CONFIG_DB = 'D:\GameData\ConfigDB'
$env:WUWA_UNIVERSE_DIR = 'D:\GameData\UniverseEditorConfig'
$env:PYTHONPATH = 'src'
python run.py export-reading-batch
```

Linux 和 macOS 可用 `export WUWA_CONFIG_DB=/path/to/ConfigDB` 和 `export WUWA_UNIVERSE_DIR=/path/to/UniverseEditorConfig`。
