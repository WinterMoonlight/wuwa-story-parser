"""Coverage metrics count occurrences on the selected route."""
from collections import Counter

from .audit import audit
from .files import save


def summarize(tasks):
    return {str(kind): {"tasks": len(group),
                        "with_text": sum(bool(t["counts"].get("dialogue")) for t in group),
                        "dialogue": sum(t["counts"].get("dialogue", 0) for t in group),
                        "choices": sum(t["counts"].get("choice", 0) for t in group),
                        "subtitles": sum(t["counts"].get("subtitle", 0) for t in group)}
            for kind in (1, 15) if (group := [t for t in tasks if t["type_id"] == kind])}


def write_reports(root, report, blockers, source, notes):
    summary = report["summary"]
    save(root / "覆盖报告.json", report)
    audit_report, audit_text = audit(source, blockers, report["tasks"], notes)
    save(root / "缺口归因.json", audit_report)
    (root / "缺口归因.md").write_text(audit_text, encoding="utf-8")
    save(root / "剩余阻塞.json", blockers)
    save(root / "主线阅读报告.json", {"tasks": [t for t in report["tasks"] if t["type_id"] == 1],
                                    "summary": summary.get("1", {})})
    lines = ["# 4.0 阅读稿", "", "按回顾和任务树生成。条件、并行、演出与外部触发可能存在缺口。",
             "", "| 类型 | 任务 | 有对白 | 对白事件 | 选项事件 |", "|---|---:|---:|---:|---:|"]
    for kind, stats in summary.items():
        lines.append(f"| Type{kind} | {stats['tasks']} | {stats['with_text']} | {stats['dialogue']} | {stats['choices']} |")
    labels = {"board_unverified": "交互面板待核", "enrollment_ui_unverified": "入学界面关联与返回待核",
              "empty_talk_array": "对白数组为空", "empty_text": "正文配置空字符串",
              "missing": "流程未匹配", "ambiguous": "状态不唯一", "unknown_speaker": "未解析说话人",
              "no_route": "未定位正文路线", "caption_order": "字幕顺序待核", "missing_text": "正文引用缺失",
              "no_readable_events": "未提取到对白的流程", "unresolved_menu": "选项条件待核"}
    lines.extend(["", "## 待核记录", ""] + [f"- {labels.get(k, k)} · {v}"
                 for k, v in Counter(g["kind"] for g in blockers).items()])
    (root / "剩余阻塞.md").write_text("# 待核事件\n\n" + "\n".join(
        f"- {g['quest_id']} · {labels.get(g['kind'], g['kind'])} · {g.get('state_key', '')}"
        for g in blockers), encoding="utf-8")
    (root / "覆盖报告.md").write_text("\n".join(lines), encoding="utf-8")
    links = ["# 主线阅读报告", "", "[进入主线连读索引](主线连读索引.md) · [补充片段](补充片段.txt)", "",
             "按任务列出所选路线的记录数。不含未选分支、待核位置和额外条件情景。", "",
             "| 任务 | 对白 | 选项 | 字幕 | 待核 | 附加流程 |", "|---|---:|---:|---:|---:|---:|"]
    for task in report["tasks"]:
        if task["type_id"] != 1:
            continue
        c = task["counts"]
        links.append(f"| [{task['quest_id']} {task['title']}](<{task['files'][1]}>) | "
                     f"{c.get('dialogue', 0)} | {c.get('choice', 0)} | {c.get('subtitle', 0)} | "
                     f"{task['gaps']} | {task['attachments']} |")
    (root / "主线阅读报告.md").write_text("\n".join(links), encoding="utf-8")
