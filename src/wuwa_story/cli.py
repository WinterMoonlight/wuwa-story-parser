"""Command line interface for story and world text exports."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys

from . import __version__
from .lore import CATEGORIES
from .paths import DATABASE_DIR, OUTPUT_DIR, UNIVERSE_DIR


def parser_for_cli():
    parser = argparse.ArgumentParser(description="鸣潮剧情与世界观文本解析器 · 4.0 配置格式", allow_abbrev=False)
    parser.add_argument("--version", action="version", version=f"wuwa-story-parser {__version__}",
                        help="显示解析器版本")
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name, help_text):
        return commands.add_parser(name, help=help_text, description=help_text, allow_abbrev=False)

    for name, title, destination in [
        ("export-recap", "导出单个任务的 JSON 与 TXT", "回顾主干验证"),
        ("export-reading-batch", "导出全部主线与补充任务，生成连读稿和缺口报告", "主线批量"),
        ("export-candidates", "按回顾配置顺序核对候选文本与引用", "回顾候选"),
    ]:
        cmd = command(name, title)
        cmd.add_argument("--output", type=Path, default=OUTPUT_DIR / destination, help="输出目录")
        if name != "export-reading-batch":
            cmd.add_argument("--quest-id", type=int, required=name == "export-recap", help="任务 ID")
        if name != "export-candidates":
            cmd.add_argument("--context", type=Path, help="变量与物品数量 JSON")
        if name == "export-recap":
            cmd.add_argument("--choices", type=Path, help="选项覆盖 JSON，索引从 0 开始")

    lore = command("export-lore", "仅用 ConfigDB 导出世界观文本和角色档案（TXT 与 JSON）")
    lore.add_argument("--category", choices=CATEGORIES, action="append",
                      help="可重复指定，默认全部。" + "、".join(f"{k}={v}" for k, v in CATEGORIES.items()))
    lore.add_argument("--id", type=int, help="按配置主键筛选，可与 --table 配合")
    lore.add_argument("--table", help="只导出指定配置表，如 animalhandbook")
    lore.add_argument("--split", action="store_true", help="额外按条目导出，批量角色档案默认分条")
    lore.add_argument("--output", type=Path, default=OUTPUT_DIR / "世界观", help="批次父目录")
    command("inventory", "检查输入并统计任务、回顾、剧情状态与文本")
    refresh = command("refresh-reading", "从已有 JSON 刷新任务 TXT 和批次连读稿")
    refresh.add_argument("--batch", type=Path, required=True, help="覆盖阅读版或单任务输出目录")
    review = command("export-review", "核对源文件摘要并导出人工审查版")
    for flag in ("batch", "review", "output"):
        review.add_argument("--" + flag, type=Path, required=True)
    return parser


def read_object(path):
    if path is None:
        return {}
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} 应为 JSON 对象")
    return data


def options(args):
    choices = read_object(getattr(args, "choices", None))
    context = read_object(getattr(args, "context", None))
    if any(type(n) is not int or n < 0 for n in choices.values()):
        raise ValueError("选项索引必须为非负整数")
    if set(context) - {"variables", "items"}:
        raise ValueError("context 仅支持 variables 和 items")
    for field in ("variables", "items"):
        if not isinstance(context.get(field, {}), dict):
            raise ValueError(f"context.{field} 必须为 JSON 对象")
    if any(type(n) is not int or n < 0 for n in context.get("items", {}).values()):
        raise ValueError("物品数量必须为非负整数")
    return choices, context


def run(args):
    from .sources.config import ConfigDB
    from .sources.universe import UniverseSource

    if args.command == "export-lore":
        from .lore.export import export_lore
        from .sources.config import LocalizedDB
        root, counts = export_lore(LocalizedDB(DATABASE_DIR), args.output, args.category,
                                   args.table, args.id, args.split)
        print(root)
        print(json.dumps(counts, ensure_ascii=False))
        return
    if args.command == "export-review":
        from .output.review import export_review
        export_review(args.batch, args.review, args.output)
        print(args.output)
        return
    if args.command == "refresh-reading":
        from .output.refresh import refresh_reading
        db = ConfigDB(DATABASE_DIR) if (args.batch / "覆盖报告.json").is_file() else None
        print(refresh_reading(args.batch, db))
        return

    choices, context = options(args)
    db = ConfigDB(DATABASE_DIR)
    source = UniverseSource(UNIVERSE_DIR)
    if args.command == "inventory":
        stats, _ = source.inventory()
        stats.update(quests=len(source.quests), handbooks=len(source.books),
                     texts=len(db.texts), speakers=len(db.speakers.records))
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        return
    if args.command == "export-candidates":
        from .candidates import export_candidates
        root = export_candidates(source, db, args.output, args.quest_id)
        summary = read_object(root / "report.json")["summary"]
    else:
        from .engine.story import StoryEngine
        from .output.batch import export_reading
        root = export_reading(StoryEngine(source, db), args.output, getattr(args, "quest_id", None),
                              choices, context)
        summary = read_object(root / "覆盖报告.json")["summary"] if args.command == "export-reading-batch" else None
    print(root)
    if summary:
        print(json.dumps(summary, ensure_ascii=False))


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    parser = parser_for_cli()
    try:
        run(parser.parse_args(argv))
    except (OSError, ValueError, sqlite3.Error, KeyError) as exc:
        parser.error(str(exc))
