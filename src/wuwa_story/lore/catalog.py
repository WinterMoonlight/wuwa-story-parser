"""Read 4.0 text references by field position, retaining raw localization and row IDs."""
from collections import defaultdict
from dataclasses import dataclass
from functools import cached_property
import re

from ..sources.binary import Buffer
from ..text import reading_markup
from .recovery import LoreRecovery

UNTITLED = "【名称待核】"


@dataclass
class Row:
    file: str
    table: str
    data: dict

    @property
    def id(self):
        return self.data["Id"] if "Id" in self.data else self.data["ItemId"]

    @cached_property
    def blob(self):
        obj = Buffer(self.data["BinData"], f"{self.file}/{self.table}/{self.id}").root()
        if obj.number(0) != self.id:
            raise ValueError(f"{obj.buf.name} 与配置主键不符")
        return obj

    def source(self):
        return {"file": self.file, "table": self.table, "id": self.id}


def substitute(template, arguments):
    """Use a single pass and preserve any unresolved numeric parameters."""
    def replace(match):
        index = int(match[1])
        if index < len(arguments) and arguments[index] not in (None, ""):
            return arguments[index]
        return match[0]
    return re.sub(r"\{([0-9]+)\}", replace, template)


PARAMETER_SLOTS = {
    "resonantchain": {"效果": 11},
    "skill": {"技能描述": 18, "技能简述": 19, "补充描述": 21},
}


def expand_fields(row, fields):
    """Preserve the localized templates alongside each field's own parameter vector."""
    for name, slot in PARAMETER_SLOTS.get(row.table, {}).items():
        field = fields[name]
        if not re.search(r"\{\d+\}", field["text"]):
            continue
        args = row.blob.strings(slot)
        field["arguments"] = args
        if (not args and name == "补充描述" and field["key"] == fields["技能描述"]["key"]
                and fields["技能描述"].get("arguments")):
            args = fields["技能描述"]["arguments"]
            field["resolved_arguments"] = args
            field["parameter_evidence"] = dict(method="shared_skill_template", slot=18, field="技能描述")
        field["rendered"] = substitute(field["text"], args)
    if row.table == "phantomskill":
        field = fields["技能说明"]
        if re.search(r"\{\d+\}", field["text"]):
            groups = [group.strings(0) for group in row.blob.tables(12)]
            field["variants"] = [
                dict(group=n, arguments=args, rendered=substitute(field["text"], args))
                for n, args in enumerate(groups, 1)
            ]


class Catalog:
    def __init__(self, db):
        self.db = db
        self.tables = {}
        self.groups = {}
        self.recovery = LoreRecovery(self)

    def rows(self, library, table):
        key = library, table
        if key not in self.tables:
            filename = f"db_{library}.db"
            result = {}
            for data in self.db.rows(filename, table):
                row = Row(filename, table, data)
                if row.id in result:
                    raise ValueError(f"{filename}/{table} 主键重复 {row.id}")
                result[row.id] = row
            self.tables[key] = dict(sorted(result.items()))
        return self.tables[key]

    def group(self, library, table, column, value):
        key = library, table, column
        if key not in self.groups:
            groups = defaultdict(list)
            for row in self.rows(library, table).values():
                groups[row.data[column]].append(row)
            self.groups[key] = groups
        return self.groups[key].get(value, ())

    def field(self, key):
        raw = self.db.texts.get(key) if key else None
        text = reading_markup(raw or "").strip()
        status = ("unconfigured" if not key else "missing" if raw is None
                  else "empty" if not text else "ok")
        return {"key": key, "raw": raw, "text": text, "status": status}

    def section(self, row, label, slots, **meta):
        fields = {title: self.field(row.blob.text(slot)) for slot, title in slots.items()}
        part = {"label": label, "source": row.source(), "fields": fields, **meta}
        self.recovery.annotate(row, part)
        expand_fields(row, fields)
        return part


PROFILE = {2: "生日", 3: "性别", 4: "国家或地区", 5: "所属", 6: "简介", 7: "共鸣能力",
           8: "共鸣能力鉴定报告", 9: "超频诊断报告",
           11: "中文配音", 12: "日文配音", 13: "韩文配音", 14: "英文配音"}
ITEM = {2: "名称", 4: "用途", 5: "背景", 6: "获得说明"}
WEAPON = {2: "名称", 22: "背景", 21: "物品描述", 31: "获得说明", 20: "类型", 18: "效果"}
DISPLAY = {3: "名称", 4: "正文"}
FETTER = {1: "名称", 8: "背景", 4: "效果", 6: "效果简述"}
MONSTER = {1: "名称", 9: "未发现描述", 10: "发现后描述"}


def role_sections(cat, row):
    rid = row.data["RoleId"]
    role = cat.rows("role", "roleinfo")[rid]
    yield cat.section(role, "角色", {4: "名称", 6: "角色简介"})
    yield cat.section(row, "共鸣者档案", PROFILE, role_id=rid)
    for table, label in (("favorstory", "共鸣者故事"), ("favorgoods", "珍贵之物"),
                         ("favorword", "语音"), ("roleskin", "服饰背景")):
        records = cat.group("role" if table == "roleskin" else "favor", table, "RoleId", rid)
        for child in sorted(records, key=lambda r: (r.data.get("Type", 0), r.data.get("Sort", 0), r.id)):
            if table == "roleskin":
                yield cat.section(child, label, {7: "标题", 8: "副标题", 11: "正文"})
            elif table == "favorword":
                kind = child.data["Type"]
                kind_label = {1: "个性语音", 2: "战斗语音"}.get(kind, f"语音 {kind}")
                yield cat.section(child, kind_label, {4: "标题", 5: "正文"},
                                  type=kind, sort=child.data["Sort"])
            else:
                yield cat.section(child, label, {3: "标题", 4: "正文"}, sort=child.data["Sort"])


def weapon_sections(cat, row, label="武器"):
    data = cat.section(row, label, WEAPON, is_show=row.data["IsShow"])
    yield data
    columns = [column.strings(0) for column in row.blob.tables(19)]
    resonance = row.blob.number(14)
    levels = cat.group("weapon", "weaponreson", "ResonId", resonance)
    if not levels:
        raise ValueError(f"武器 {row.id} 找不到谐振组 {resonance}")
    for level in sorted(levels, key=lambda r: r.data["Level"]):
        n = level.data["Level"]
        args = [values[n - 1] if 1 <= n <= len(values) else None for values in columns]
        template = data["fields"]["效果"]["text"]
        part = cat.section(level, f"谐振 {n} 阶", {3: "标题"}, level=n, arguments=args)
        if None in args:
            evidence = cat.recovery.stack_limit(level, template, columns, args)
            if evidence:
                args = args.copy()
                args[evidence["index"]] = evidence["value"]
                part.update(parameter_evidence=evidence, resolved_arguments=args)
        part["rendered"] = substitute(template, args)
        yield part


def item_sections(cat, row):
    yield cat.section(row, "物品", ITEM, item_type=row.data["ItemType"])
    for type_id in row.blob.integers(3):
        yield cat.section(cat.rows("item", "itemshowtype")[type_id], "物品分类", {1: "分类"})
    if cat.db.has("db_infodisplay.db"):
        for record in cat.group("infodisplay", "infodisplay", "ItemId", row.id):
            yield cat.section(record, "关联资料", {3: "标题", 4: "正文"})


def term_sections(cat, row):
    # termconfig.Term is an internal label. The localized title may differ.
    section = cat.section(row, "术语", {}, term=row.data["Term"])
    fields = section["fields"]
    fields["名称"] = cat.field(f"Term{row.id}_Title")
    fields["释义"] = cat.field(f"Term{row.id}_Desc")
    linked_args = cat.recovery.term(row, fields)
    args = row.blob.strings(3) if linked_args is None else linked_args
    if args or re.search(r"\{\d+\}", fields["释义"]["text"]):
        section.update(arguments=args, rendered=substitute(fields["释义"]["text"], args))
    yield section


def phantom_sections(cat, row):
    yield cat.section(row, "声骸图鉴", {1: "名称", 2: "种类", 3: "强度", 4: "地点",
                                    5: "标题一", 6: "描述一", 7: "标题二", 8: "描述二"})
    # Several rarities share the same name and skill. Preserve distinct variants.
    seen = set()
    items = cat.group("phantom", "phantomitem", "MonsterId", row.id)
    if not items and not row.blob.text(1):
        raise ValueError(f"声骸图鉴 {row.id} 缺少名称和关联记录")
    for item in items:
        skill_id = item.blob.number(7)
        identity = item.blob.text(3), skill_id
        if identity in seen:
            continue
        seen.add(identity)
        yield cat.section(item, "声骸", {3: "名称"}, skill_id=skill_id)
        for skill in cat.group("phantom", "phantomskill", "PhantomSkillId", skill_id):
            yield cat.section(skill, "声骸技能", {8: "技能说明", 9: "技能简述"})


# Each handbook index uses its own target table. In particular monsterhandbook.Id
# joins monsterinfo.Id, whereas phantomhandbook.Id joins phantomitem.MonsterId.
LINKS = {
    "chiphandbook": ("infodisplay", "infodisplay", DISPLAY),
    "nounhandbook": ("infodisplay", "infodisplay", DISPLAY),
    "itemhandbook": ("item", "iteminfo", ITEM),
    "monsterhandbook": ("monster_Info", "monsterinfo", MONSTER),
    "phantomfetterhandbook": ("phantom", "phantomfetter", FETTER),
}
TYPES = {"chiphandbook": "chiptype", "nounhandbook": "nountype",
         "itemhandbook": "itemhandbooktype", "photographhandbook": "plottype"}

# Category, ConfigDB filename stem, table, reading label, text slots or custom reader.
SPECS = (
    ("roles", "favor", "favorroleinfo", "角色档案", role_sections),
    ("weapons", "weapon", "weaponconf", "武器故事", weapon_sections),
    ("weapons", "weapon", "weaponskin", "武器投影", {3: "名称", 12: "类型", 13: "用途", 14: "背景"}),
    ("items", "item", "iteminfo", "物品", item_sections),
    ("handbook", "handbook", "animalhandbook", "动物图鉴", {2: "名称", 8: "种类", 9: "地点", 10: "描述"}),
    ("handbook", "handbook", "geographyhandbook", "地理图鉴", {3: "名称", 5: "地区", 6: "描述"}),
    ("handbook", "handbook", "photographhandbook", "留影图鉴", {2: "名称", 5: "描述"}),
    ("handbook", "handbook", "chiphandbook", "资料图鉴", {2: "附注"}),
    ("handbook", "handbook", "nounhandbook", "名词图鉴", {}),
    ("handbook", "handbook", "itemhandbook", "物品图鉴", {2: "类别"}),
    ("handbook", "handbook", "weaponhandbook", "武器图鉴", {}),
    ("handbook", "handbook", "monsterhandbook", "敌人图鉴", {3: "名称", 6: "描述"}),
    ("handbook", "monster_Info", "monsterinfo", "敌人补充资料", MONSTER),
    ("handbook", "handbook", "phantomhandbook", "声骸图鉴", phantom_sections),
    ("handbook", "handbook", "phantomfetterhandbook", "合鸣图鉴", {}),
    ("records", "infodisplay", "infodisplay", "资料正文", DISPLAY),
    ("terms", "Term", "termconfig", "术语", term_sections),
    ("cards", "personal_card", "backgroundcard", "羁旅印章",
     {10: "名称", 11: "描述", 13: "类型", 14: "背景", 15: "获取提示"}),
    ("chains", "resonate_chain", "resonantchain", "共鸣链", {5: "名称", 6: "效果", 7: "背景"}),
    ("skills", "skill", "skill", "技能", {5: "名称", 15: "技能描述", 16: "技能简述", 20: "补充描述"}),
)


def sections(cat, row, label, reader):
    if callable(reader):
        yield from reader(cat, row)
        return
    yield cat.section(row, label, reader)
    if row.table == "weaponhandbook":
        yield from weapon_sections(cat, cat.rows("weapon", "weaponconf")[row.id], "关联正文")
    if row.table in LINKS:
        library, target, slots = LINKS[row.table]
        yield cat.section(cat.rows(library, target)[row.id], "关联正文", slots)
    if row.table in TYPES:
        target = TYPES[row.table]
        linked = cat.rows("handbook", target)[row.data["Type"]]
        yield cat.section(linked, "归类", {1: "分类"})


def documents(db, categories, table=None, entry_id=None):
    cat = Catalog(db)
    for category, library, name, label, reader in SPECS:
        if category not in categories or (table and name != table):
            continue
        for row in cat.rows(library, name).values():
            if entry_id is not None and entry_id != row.id:
                continue
            if name == "monsterinfo" and row.id in cat.rows("handbook", "monsterhandbook"):
                continue  # Already linked from the corresponding handbook entry.
            try:
                parts = list(sections(cat, row, label, reader))
            except (ValueError, KeyError) as exc:
                raise ValueError(f"{name} 记录 {row.id} 解析失败，检查配置或关联 ID {exc}") from exc
            title = next((p["fields"]["名称"]["text"] for p in parts
                          if p["fields"].get("名称", {}).get("text")), UNTITLED)
            metadata = {k: v for k, v in row.data.items() if k != "Id" and isinstance(v, int)}
            yield {"category": category, "kind": label, "id": row.id, "title": title,
                   "source": row.source(), "metadata": metadata, "sections": parts}
