"""Persisted document contract shared by generation, refresh and manual review."""
import re
from typing import TypedDict


class ReadingDocument(TypedDict):
    schema_version: str
    quest_id: int
    title: str
    classification: dict
    source: dict
    route: dict
    events: list[dict]
    unordered_attachments: list[dict]
    validation: dict


SCHEMA = "4.0-reading-1"


def safe_name(value):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', str(value)).rstrip('. ')
    return name[:70] or '未命名'


def chapter_info(chapter_id, chapters):
    if chapter_id not in chapters:
        return {'id': chapter_id, 'chapter': '未关联章节', 'section': '',
                'act': '', 'folder': f'未关联章节_{chapter_id}'}
    data = chapters[chapter_id]
    return {**data, 'folder': safe_name(data['chapter']) + '/' +
            safe_name(f"{chapter_id:04d}_{data['section']}_{data['act']}")}


def validate_document(doc: ReadingDocument, expected_id=None):
    """Check event ownership and selected options before writing or reusing a reading."""
    if doc.get("schema_version") != SCHEMA or type(doc.get("quest_id")) is not int:
        raise ValueError("不支持的任务文档")
    if expected_id is not None and doc["quest_id"] != expected_id:
        raise ValueError(f"任务 ID 与覆盖报告不符 {expected_id}")
    events = doc["events"]
    cursor = 0
    for part in doc["source"]["segments"]:
        end = part["event_end"]
        if part["event_start"] != cursor or not cursor <= end <= len(events):
            raise ValueError(f"任务 {doc['quest_id']} 的事件区间不连续")
        cursor = end
    if any(e["kind"] != "task_tip" for e in events[cursor:]):
        raise ValueError(f"任务 {doc['quest_id']} 存在没有来源段的正文")
    decisions = [e for e in events if e["kind"] == "choice"]
    if decisions != doc["route"].get("choices", []):
        raise ValueError("选项记录与事件不一致")
    for choice in decisions:
        idx = choice["selected_index"]
        if type(idx) is not int or not 0 <= idx < len(choice["options"]):
            raise ValueError("选项索引超出范围")
