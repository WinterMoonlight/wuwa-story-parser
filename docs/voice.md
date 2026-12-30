# 语音使用指南

[返回首页](../README.md) · [命令与参数](commands.md) · [数据来源](database-guide.md)

想听某个角色说过的话，选 `export-character`。想保留场景、说话顺序和已选选项，选 `export-voice`。同一句话可能在多个场景出现，因此两种方式的记录数可能不同。

## 从 v0.3.0 迁移

- 原来的文本命令继续使用。音频命令默认输出 WAV 和 `dialogue.csv`，旧脚本请去掉 `--html`。按角色只导出 WAV 时改用 `--audio-only`。
- 剧情输出目录从 `outputs/有声剧情/` 改为 `outputs/剧情语音/`。新批次不再生成网页或 `story.json`，之前的批次仍可使用。需要复用剧情路线时请保留 `export-recap` 的 JSON。
- 两种导出共用 CSV 表头。读取脚本请按列名取值，使用「文件」列定位相对路径，查看「状态」和「备注」核对异常。剧情模式中的「序号」对应事件顺序，角色模式中的「序号」只表示合集内的位置。

## 1. 准备文件

从同一游戏版本的本地导出中找到下面的目录。语音命令使用的路径指向 **Aki**，不要指到 ConfigDB 或单独的音频文件夹。

```text
Aki/
├── ConfigDB/
│   ├── db_plot_audio.db
│   ├── db_speaker.db
│   ├── zh-Hans/
│   └── … 其余数据库按原样保留
├── Config/UniverseEditorConfig/
│   ├── Quests/
│   ├── PlotHandBooks/
│   ├── FlowLists/
│   └── LevelPlays/
└── WwiseAudio_Generated/WwiseExternalSource/
    └── *.wem
```

保留 WEM 原名和 `FlowLists` 中没有扩展名的文件。程序从 `db_plot_audio.db` 读取语音标识，无需另行导出 `KuroExternalSource`。WAV 转换需要能独立运行的 `vgmstream-cli` 及其依赖。仓库不包含解码器、游戏数据库或音频。

在源码根目录打开 PowerShell，把前两行改为自己的路径。后面的检查应分别显示数据库存在、WEM 数量大于零、解码器存在。

```powershell
$env:WUWA_AKI = 'D:\GameData\Client\Content\Aki'
$env:WUWA_DECODER = 'D:\Tools\vgmstream-cli.exe'
Test-Path "$env:WUWA_AKI\ConfigDB\db_plot_audio.db"
(Get-ChildItem "$env:WUWA_AKI\WwiseAudio_Generated\WwiseExternalSource" -File -Filter *.wem).Count
Test-Path $env:WUWA_DECODER
```

## 2. 按角色收集

```powershell
python scripts/character_prompt.py
```

按提示输入角色名或说话人数字 ID。默认导出全部视角的 WAV 和 CSV。加 `--text` 另存 TXT，加 `--audio-only` 仅生成 WAV。

```powershell
python run.py export-character --character 今汐 --text
python run.py export-character --speaker-id 186 --gender female --text-only
```

按名字会包含同名、通讯和消息身份。用 `--speaker-id` 可限定单个 WhoId，数字来自剧情记录或 CSV 的 WhoId 列，和世界观资料里的角色编号用途不同。角色导出扫描可解析流程，包含可能未触发的分支。没有关联语音配置的纯文本不进入合集。

打开 `outputs/角色语音/` 下的新目录。按文件名可以直接找到台词，用 `dialogue.csv` 中的原文件、文本 ID、语音 ID 和流程位置反查来源。长台词只在文件名中截短。出现多个字幕或共用音源时，查看 CSV 中的状态和备注。

## 3. 按剧情顺序导出

```powershell
python run.py export-voice --aki "$env:WUWA_AKI" --quest-id 120000001 --list-segments
python run.py export-voice --aki "$env:WUWA_AKI" --quest-id 120000001 --segment 2 --gender male --decoder "$env:WUWA_DECODER"
```

第一条只列段落，第二条导出第 2 段。段号从 1 开始。若已有同一版本 `export-recap` 导出的任务 JSON，可在第二条命令中把 `--quest-id 120000001` 换成 `--story "任务.json"`。这时沿用已经选定的路线，无需重新读取四个剧情目录。请自行核对配置与任务版本。

也可运行 `python scripts/story_audio_prompt.py`，输入任务 ID 或已有任务 JSON 路径，选择视角后按首句确定段号。回车导出全部段落。

在 `outputs/剧情语音/` 中打开新批次的 `dialogue.csv`。主路线对应 `audio/00001.wav` 等，备选分支位于 `alternatives/`。按文件名排序即可按阅读路线播放。相同录音再次出现时保留独立编号。无配音和选项保留表格行，文件列留空。条件分支是否实际触发仍需核实。

## 4. 核对结果

| 现象 | 含义与处理 |
|---|---|
| 同一角色出现女漂和男漂两条 | 后缀表示漂泊者视角，其他角色也可能随视角改变称呼。两版声音可能相同。按需选 `--gender female` 或 `--gender male` |
| GL 标记 | 原文件带 `gl_` 前缀，不能单凭前缀确定语言或是否为人声 |
| 无语音配置 | 当前文本键没有可用语音标识。剧情对照表保留这句文字 |
| 缺少文件或所选性别版本 | 核对原始 WEM 名称、版本和导出范围。程序不会自动借用相反性别的音频 |
| 多候选或动态参数待核实 | 配置不足以唯一选定文件。请核对候选名和实际情节 |
| 解码失败 | 核对解码器、依赖、输出目录权限和剩余磁盘空间。其余记录仍会继续处理 |

“已匹配”指按配置找到文件。要求生成 WAV 时还会检查解码结果。未进行语音识别或逐句听校。只导出台词时仍需原始 WEM 目录来判断可用版本。
