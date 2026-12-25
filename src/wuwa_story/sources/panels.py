import hashlib

from .binary import Buffer
from ..text import render_text


def read_transition(board_id, db):
    """BoardId indexes the row, not the numeric suffix of the localized keys."""
    rows = [r for r in db.rows("db_TransitionPopup.db", "transitionpopup") if r["Id"] == board_id]
    if len(rows) != 1:
        raise ValueError("Missing or ambiguous transition popup")
    blob = rows[0]["BinData"]
    table = Buffer(blob).root()
    layout = table.number(1)
    keys = [table.text(2), table.text(3)]
    if (table.number(0) != board_id or layout not in (1, 2) or not keys[0]
            or (layout == 2 and keys[1])):
        raise ValueError("Unexpected transition popup layout")
    values = [db.texts.get(key) if key else "" for key in keys]
    if any(key and not text for key, text in zip(keys, values)):
        raise ValueError("Missing localized transition text")
    return {"board_id": board_id, "layout": layout, "text_ids": keys,
            "title": values[0], "body": values[1], "sha256": hashlib.sha256(blob).hexdigest(),
            "source_table": "db_TransitionPopup.db/transitionpopup"}


def student_card_fields(db):
    """Static prefab text only. Neither placeholder strings nor profile values are dialogue."""
    file = "db_ui_prefabTextItem.db"
    if not db.has(file):
        return []
    fields = []
    for row in db.rows(file, "prefabtextitem"):
        blob = row["BinData"]
        if b"UiView_AdmissionStudentCard/" not in blob:
            continue
        table = Buffer(blob).root()
        path, key = table.text(2), table.text(3)
        if path.startswith("UiView_AdmissionStudentCard/") and key.startswith("StudentCard_") and db.texts.get(key):
            fields.append({"item_id": row["ItemId"], "path": path, "text_id": key, "text": db.texts[key]})
    return fields


def inspect_information(board_id, db):
    if type(board_id) is not int:
        raise ValueError('InformationView BoardId must be integer')
    matches = [r for r in db.rows('db_infodisplay.db', 'infodisplay') if r['Id'] == board_id]
    if len(matches) != 1:
        raise ValueError('InformationView row is missing or ambiguous')
    row = matches[0]
    values = []
    for field, purpose in ((3, 'title'), (4, 'body')):
        key = Buffer(row['BinData']).root().text(field)
        if not key:
            raise ValueError('InformationView text key missing')
        raw = db.texts.get(key)
        values.append({'text_id': key, 'purpose': purpose, 'source_field': field,
                       'raw_text': raw, 'text': render_text(raw) if raw is not None else '[缺失文本：'+key+']',
                       'missing': raw is None})
    return {'board_id': board_id, 'item_id': row['ItemId'],
            'source_table': 'db_infodisplay.db/infodisplay',
            'sha256': hashlib.sha256(row['BinData']).hexdigest(),
            'texts': values, 'display_timing_verified': False,
            'missing_text_ids': [v['text_id'] for v in values if v['missing']]}


def inspect_confirm_box(board_id, db):
    matches = [r for r in db.rows("db_confirmbox.db", "confirmbox") if r["Id"] == board_id]
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous ConfirmBox")
    b = matches[0]["BinData"]
    table = Buffer(b).root()
    if table.length != 14 or table.number(0) != board_id or table.text(3):
        raise ValueError("Unknown ConfirmBox layout or dynamic content")
    buttons = table.strings(4)
    if len(buttons) != 1:
        raise ValueError("ConfirmBox must have one static button")
    keys = [table.text(1), table.text(2), buttons[0]]
    values = []
    for key, purpose in zip(keys, ('title', 'body', 'button_label')):
        raw = db.texts.get(key)
        if not raw or any(c in raw for c in '{}%'):
            raise ValueError('Missing or dynamic ConfirmBox text')
        values.append({'text_id': key, 'raw_text': raw, 'purpose': purpose})
    return {'board_id': board_id, 'texts': values,
            'source_table': 'db_confirmbox.db/confirmbox',
            'sha256': hashlib.sha256(b).hexdigest(), 'button_click_verified': False,
            'runtime_completion_verified': False}


def read_letter(letter_id, db):
    matches = [r for r in db.rows("db_WriteLetter.db", "writeletter") if r["Id"] == letter_id]
    if len(matches) != 1:
        raise ValueError("ambiguous letter ID")
    blob = matches[0]["BinData"]
    letter = Buffer(blob).root()
    name, fid, sid = letter.strings(2)
    ref = {"FlowListName": name, "FlowId": int(fid), "StateId": int(sid)}
    return ref, letter.text(3), hashlib.sha256(blob).hexdigest()
