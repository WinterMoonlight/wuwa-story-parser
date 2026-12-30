"""One Excel-readable CSV layout for both voice exports."""
import csv


def _cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def write_table(rows, root):
    with (root / "dialogue.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow("序号 角色 台词 文件 秒 版本 状态 备注 段号 分支 WhoId 文本ID 语音ID 原文件 流程位置".split())
        for row in rows:
            event = row.get("event", {})
            notes = [*row.get("flags", [])]
            if row.get("error"):
                notes.append(row["error"])
            if row["status"] not in ("已匹配", "非对白"):
                notes.extend(row.get("candidates", []))
            version = row.get("version")
            if not version and row.get("variant"):
                version = {"common": "通用", "female": "女漂", "male": "男漂"}[row["variant"]]
                if row.get("prefix") == "gl":
                    version += " · GL"
            fields = [row["number"], row["speaker"], row["text"], row.get("audio"),
                      row.get("duration"), version, row["status"], "、".join(notes),
                      row.get("segment"), row.get("branch"), row.get("sid", event.get("speaker_id")),
                      "|".join(row.get("keys", [])) or event.get("text_id"), row.get("voice_id"),
                      row.get("source_file"), "|".join(row.get("locations", []))]
            writer.writerow(map(_cell, fields))
