import argparse
import runpy
import sqlite3
import json
from pathlib import Path


def main(argv=None):
    # Redirected Windows consoles may default to cp1252, which cannot print
    # the Chinese command descriptions. StringIO test streams need no change.
    import sys
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure') and not stream.isatty():
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description='鸣潮剧情数据库只读解析工具')
    parser.add_argument('command', choices=['export-candidates', 'inspect', 'inventory', 'index', 'export-task', 'export-mainline', 'export-reading-batch', 'export-recap', 'export-review', 'scan-mainline', 'refresh-reading'])
    parser.add_argument('--source', choices=['legacy', 'universe'], help='指定读取格式')
    parser.add_argument('--quest-id', type=int)
    parser.add_argument('--allow-incomplete', action='store_true', help='仅 export-task：输出明确标注缺口的待核验草稿')
    parser.add_argument('--context', type=Path, help='4.0 阅读稿的变量和物品条件 JSON')
    parser.add_argument('--choices', type=Path, help='export-recap 的选择索引 JSON')
    parser.add_argument('--output', type=Path, help='阅读稿、候选或审查输出目录')
    parser.add_argument('--batch', type=Path, help='export-review 对应的覆盖阅读版目录')
    parser.add_argument('--review', type=Path, help='export-review 的带源哈希审查记录')
    args = parser.parse_args(argv)
    if (args.source or args.context) and args.command not in {'export-candidates', 'export-recap', 'export-reading-batch'}:
        parser.error('--source / --context require a reading command')
    if args.command != 'export-candidates' and args.quest_id is None:
        args.quest_id = 211750002
    if args.allow_incomplete and args.command != 'export-task':
        parser.error('--allow-incomplete is only valid for export-task')
    if args.choices and args.command != 'export-recap':
        parser.error('--choices is only valid for export-recap')
    if args.output and args.command not in {'export-recap', 'export-review', 'export-candidates', 'export-reading-batch'}:
        parser.error('--output is only valid for export-reading-batch, export-recap, export-review or export-candidates')
    if (args.batch or args.review) and args.command != 'export-review':
        parser.error('--batch and --review are only valid for export-review')
    from .paths import DATABASE_DIR, OUTPUT_DIR, UNIVERSE_DIR
    if args.command in {'export-reading-batch', 'export-recap'}:
        legacy = (DATABASE_DIR / 'db_QuestData.db').is_file()
        if not args.source and legacy and UNIVERSE_DIR.is_dir():
            parser.error('检测到两个版本的资源，请用 --source legacy 或 --source universe 选择同版本数据')
        universe = args.source == 'universe' if args.source else not legacy
        if universe:
            from .sources.universe import UniverseSource
            try:
                from .reading40 import export_reading
                choices = json.loads(args.choices.read_text(encoding='utf-8-sig')) if args.choices else {}
                context = json.loads(args.context.read_text(encoding='utf-8-sig')) if args.context else {}
                if not isinstance(choices, dict) or not isinstance(context, dict):
                    parser.error('choices 和 context 必须为 JSON 对象')
                for field in ('variables', 'items'):
                    if not isinstance(context.get(field, {}), dict):
                        parser.error(f'context.{field} 必须为 JSON 对象')
                if any(type(n) is not int or n < 0 for n in context.get('items', {}).values()):
                    parser.error('物品数量必须为非负整数')
                batch = args.command == 'export-reading-batch'
                output = args.output or OUTPUT_DIR / ('主线批量' if batch else '回顾主干验证')
                export_reading(UniverseSource(UNIVERSE_DIR), output, None if batch else args.quest_id, choices, context)
            except (OSError, ValueError, sqlite3.Error) as exc:
                parser.error(str(exc))
            return
        if args.output and args.command == 'export-reading-batch':
            parser.error('旧版批次使用 WUWA_OUTPUT_DIR 指定目录')
    if args.context:
        parser.error('--context 仅适用 4.0 阅读稿')
    if args.command == 'export-candidates':
        from .sources.universe import UniverseSource
        from .sources.legacy import Snapshot
        from .candidates import export_candidates
        try:
            required = ['zh-Hans/lang_multi_text.db', 'db_speaker.db', 'zh-Hans/lang_speaker.db']
            legacy = args.source == 'legacy' if args.source else (DATABASE_DIR / 'db_QuestData.db').is_file()
            if legacy:
                required.extend(['db_QuestData.db', 'db_flowState.db', 'db_PlotHandBook.db'])
            missing = [name for name in required if not (DATABASE_DIR / name).is_file()]
            if missing:
                parser.error('ConfigDB 缺少 ' + ', '.join(missing))
            if legacy and not args.source and UNIVERSE_DIR.is_dir():
                parser.error('同时发现旧版任务库和新版资源，请核对同版本数据并用 --source legacy 或 --source universe 选择')
            source = Snapshot() if legacy else UniverseSource(UNIVERSE_DIR)
            export_candidates(source, args.output or OUTPUT_DIR / '回顾候选', args.quest_id)
        except (OSError, ValueError, sqlite3.Error) as exc:
            parser.error(str(exc))
        return
    if args.command in {'export-mainline', 'export-task', 'export-recap', 'export-reading-batch',
                        'scan-mainline', 'inspect'} and not (DATABASE_DIR / 'db_QuestData.db').is_file():
        parser.error('缺少旧版 db_QuestData.db。4.0 请使用 export-reading-batch 导出阅读稿，尚不支持严格路线。')
    if args.command == 'export-review':
        if not all((args.batch, args.review, args.output)):
            parser.error('export-review requires --batch, --review and --output')
        from .reading_review import export_review
        export_review(args.batch, args.review, args.output)
    elif args.command == 'export-recap':
        from .recap_backbone import export_task_backbone
        from .export_task import write_result
        choices = json.loads(args.choices.read_text(encoding='utf-8-sig')) if args.choices else None
        write_result(export_task_backbone(args.quest_id, choices), args.output or OUTPUT_DIR/'回顾主干验证')
    elif args.command == 'export-reading-batch':
        from .reading_batch import export_reading_batch
        export_reading_batch()
    elif args.command == 'refresh-reading':
        from .refresh_reading import refresh_reading
        refresh_reading()
    elif args.command == 'export-task':
        from .export_task import Exporter, write_result
        write_result(Exporter(allow_incomplete=args.allow_incomplete).export(args.quest_id))
    elif args.command == 'export-mainline':
        from .batch import export_mainline
        export_mainline()
    elif args.command == 'scan-mainline':
        from .scan import scan_mainline
        scan_mainline()
    else:
        runpy.run_module('wuwa_story.' + args.command, run_name='__main__')


if __name__ == '__main__':
    main()
