"""Conservative reading annotations. Never overwrite a missing field's original key or raw value."""
from collections import defaultdict
from functools import cached_property
import re
from struct import Struct

from ..sources.binary import Buffer
from ..text import reading_markup


def supplement(field, method, key, raw, **evidence):
    if field["status"] != "missing" or not raw:
        return
    text = reading_markup(raw).strip()
    if text:
        field.update(status="recovered", text=text,
                     evidence=dict(method=method, key=key, raw=raw, **evidence))


def consensus(field, peers, slot, texts, minimum, method):
    """Compare only independent configured values, never other recovered fields."""
    matches = {}
    for row in peers:
        key = row.blob.text(slot)
        value = texts.get(key)
        if not value or value.lower().startswith(("dnt/", "test/", "存在异常，如有疑问请联系官方客服")):
            continue
        matches[row.id] = (key, value)
    if len(matches) >= minimum and len({value for _, value in matches.values()}) == 1:
        key, raw = next(iter(matches.values()))
        supplement(field, method, key, raw, peer_ids=list(matches),
                   peer_keys=sorted({k for k, _ in matches.values()}))


class LoreRecovery:
    def __init__(self, catalog):
        self.cat = catalog
        self.db = catalog.db
        self.texts = self.db.texts

    def annotate(self, row, part):
        fields = part["fields"]
        if row.table == "infodisplay":
            if (row.blob.number(2) == 1 and not row.blob.text(3) and not row.blob.text(4)
                    and row.blob.text(5)):
                part["image_only"] = True
                item_id = row.data["ItemId"]
                if item_id and self.db.has("db_item.db"):
                    item = self.cat.rows("item", "iteminfo").get(item_id)
                    if item:
                        key = item.blob.text(2)
                        if self.texts.get(key):
                            part["linked_item"] = dict(id=item_id, key=key, name=reading_markup(self.texts[key]))
            title = fields.get("名称", fields.get("标题"))
            if title and title["status"] == "missing":
                match = re.fullmatch(r"InfoDisplay_(\d+)_Title", title["key"])
                if match and row.blob.text(4) == f"InfoDisplay_{match[1]}_Text":
                    key = f"InfoDisplay_{match[1]}_Tittle"
                    supplement(title, "key_variant", key, self.texts.get(key))
        elif row.table == "iteminfo":
            self.item(row, fields)
        elif row.table == "weaponconf" and fields["类型"]["status"] == "missing":
            peers = (r for r in self.cat.rows("weapon", "weaponconf").values()
                     if r.blob.number(4) == row.blob.number(4) and r.id != row.id)
            consensus(fields["类型"], peers, 20, self.texts, 3, "weapon_type")
        elif row.table == "skill":
            self.skill(row, fields)

    @cached_property
    def item_groups(self):
        groups = defaultdict(list)
        for row in self.cat.rows("item", "iteminfo").values():
            groups[row.blob.text(2)].append(row)
        return groups

    def item(self, row, fields):
        for label, suffix, typo in (("名称", "Name", "Name"),
                                    ("获得说明", "ObtainedShowDescription", "._ObtainedShowDescription")):
            field = fields[label]
            if field["status"] == "missing" and field["key"] == f"ItemInfo_{row.id}{typo}":
                key = f"ItemInfo_{row.id}_{suffix}"
                supplement(field, "key_variant", key, self.texts.get(key))

        # A title's progress text and its fixed unlock condition are separate fields.
        source = fields["获得说明"]
        if (row.data["ItemType"] == 22 and "{0}" in source["text"]
                and self.db.has("db_PersonalTitle.db")):
            titles = [t for t in self.cat.rows("PersonalTitle", "playertitle").values()
                      if t.blob.text(4) == fields["名称"]["key"] and t.blob.text(20) == source["key"]
                      and t.blob.text(25) == fields["用途"]["key"]]
            if len(titles) == 1:
                source["progress_template"] = titles[0].source()

        # Only compare echo boxes sharing the exact localization ID and both display classes.
        if (row.data["ItemType"] != 11 or row.blob.integers(3) != [41, 16]
                or fields["名称"]["status"] != "ok"):
            return
        for label, slot in (("用途", 4), ("背景", 5), ("获得说明", 6)):
            if fields[label]["status"] != "missing":
                continue
            peers = [r for r in self.item_groups[row.blob.text(2)]
                     if r.id != row.id and r.data["ItemType"] == row.data["ItemType"]
                     and r.blob.integers(3) == row.blob.integers(3)]
            # A single sibling suffices only if both other description keys also match.
            other = [s for s in (4, 5, 6) if s != slot]
            exact = [r for r in peers if all(row.blob.text(s) == r.blob.text(s)
                     and self.texts.get(r.blob.text(s)) for s in other)]
            if exact:
                consensus(fields[label], exact, slot, self.texts, 1, "item_variant")
            elif label != "获得说明":
                consensus(fields[label], peers, slot, self.texts, 3, "item_variant")

    def skill(self, row, fields):
        description = fields["技能描述"]
        if row.blob.number(2) != 7 or description["status"] != "ok":
            return
        if fields["名称"]["status"] == "missing" and fields["技能简述"]["raw"] == description["raw"]:
            label, target, anchor = "名称", 5, 16
        elif fields["技能简述"]["status"] == "missing" and fields["名称"]["status"] == "ok":
            label, target, anchor = "技能简述", 16, 5
        else:
            return
        peers = (r for r in self.cat.rows("skill", "skill").values()
                 if r.id != row.id and r.blob.number(2) == row.blob.number(2)
                 and self.texts.get(r.blob.text(15)) == description["raw"]
                 and self.texts.get(r.blob.text(anchor)) == self.texts[row.blob.text(anchor)])
        consensus(fields[label], peers, target, self.texts, 3, "skill_variant")

    @cached_property
    def shop_links(self):
        links = defaultdict(list)
        for event in self.cat.rows("DangoBrawl", "dangobrawlshopevt").values():
            for ref in event.blob.tables(11):
                links[ref.number(0)].append((event, ref.number(1)))
        return links

    def term(self, row, fields):
        """Shop tooltips point to event items, not the similarly named regular weapons."""
        if fields["释义"]["status"] != "missing" or not self.db.has("db_DangoBrawl.db"):
            return None
        links = self.shop_links.get(row.id, [])
        if len(links) != 1:
            return None
        event, item_id = links[0]
        item = self.cat.rows("DangoBrawl", "dangobrawlitem").get(item_id)
        if not item:
            return None
        event_key = event.blob.text(7)
        name_key = item.blob.text(29)
        title = fields["名称"]["raw"]
        if (not title or title != f'「{self.texts.get(name_key, "")}」'
                or f"<te href={row.id}>{title}</te>" not in self.texts.get(event_key, "")):
            return None
        keys = item.blob.strings(30)
        parameters = [p.strings(0) for p in item.blob.tables(31)]
        if len(keys) != 1 or len(parameters) > 1:
            return None
        supplement(fields["释义"], "shop_item_effect", keys[0], self.texts.get(keys[0]),
                   event=event.source(), event_key=event_key, item=item.source(), name_key=name_key)
        if fields["释义"]["status"] != "recovered":
            return None
        return parameters[0] if parameters else []

    @cached_property
    def buffs(self):
        return {b["Id"]: b["BinData"] for b in self.db.rows("db_buff.db", "buff")}

    def buff(self, identifier):
        data = self.buffs.get(identifier)
        if data:
            obj = Buffer(data).root()
            if obj.number(0, Struct("<d")) == identifier:
                return obj
        return None

    def stack_limit(self, level, template, columns, args):
        """Require a constant earlier limit and agreement of both linked attribute buffs."""
        match = re.search(r"可叠加\{(\d+)\}层", template)
        if not match:
            return None
        index = int(match[1])
        if (index >= len(args) or args[index] is not None or len(columns[index]) < 2
                or len(set(columns[index])) != 1 or not self.db.has("db_buff.db")):
            return None
        triggers = level.blob.doubles(4)
        if len(triggers) != 1 or not triggers[0].is_integer():
            return None
        trigger_id = int(triggers[0])
        trigger = self.buff(trigger_id)
        if not trigger or trigger.number(44) != 2:
            return None
        params = trigger.strings(45)
        if len(params) != 3 or not re.fullmatch(r"\d+#\d+", params[2]):
            return None
        ids = [int(x) for x in params[2].split("#")]
        buffs = [self.buff(i) for i in ids]
        if len(set(ids)) != 2 or any(not b or b.number(2) != 2 for b in buffs):
            return None
        limits = [b.number(19) for b in buffs]
        if limits[0] <= 0 or limits[0] != limits[1] or str(limits[0]) != columns[index][0]:
            return None
        return dict(method="buff_stack_limit", index=index, value=str(limits[0]),
                    source="db_buff.db/buff", trigger=trigger_id, buffs=ids, slot=19)
