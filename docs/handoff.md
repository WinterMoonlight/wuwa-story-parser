# 开发与验证

需要 Python 3.10 或更高版本。源码运行时在仓库根目录设置模块搜索路径，PowerShell 使用 `$env:PYTHONPATH = 'src'`，Linux 和 macOS 使用 `export PYTHONPATH=src`。

```shell
python scripts/check_project.py
python -m unittest discover -s tests -v
```

无游戏数据时运行合成用例，依赖本地快照的测试会显示跳过。完整回归需要同时提供 4.0.0 数据库和四个配置子目录。详见[数据说明](database-guide.md)。测试会核对真实任务、选项、字幕、信息面板、批量结果和刷新一致性。

## 对照导出

在改动前后分别执行 `python run.py export-reading-batch` 和 `python run.py export-candidates`。对比同一类型的两次批次目录。先检查 `sources.json` 中的来源，再检查任务、未选片段与报告。使用 `python scripts/compare_exports.py <旧批次> <新批次>` 按相对路径和文件内容逐一核对。有预期变动时，核对具体任务的 `events`、`route.choices`、`source.segments` 和 `validation.gaps`。

历史专题报告针对当时的数据与执行器，旧脚本、测试和严格解析命令可从[迁移前版本](https://github.com/WinterMoonlight/wuwa-story-parser/tree/0d8824b8f116785f77ea21cf2d3659927585ee2d)查阅。当前实现以[运行架构](architecture.md)为准。
