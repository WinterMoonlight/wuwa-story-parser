"""Resolve MultiText redirects by their declared shard, without overwriting unrelated IDs."""
MAIN = "zh-Hans/lang_multi_text.db"
SHARDS = {1: "zh-Hans/lang_multi_text_1sthalf.db", 2: "zh-Hans/lang_multi_text_2ndhalf.db"}


def load_texts(root, reader):
    shards = {}
    texts = {}
    files = [MAIN]
    for index, path in SHARDS.items():
        if (root / path).is_file():
            files.append(path)
            shards[index] = {r["Id"]: r["Content"] for r in reader(path, "MultiText")}
    counts = {}
    for row in reader(MAIN, "MultiText"):
        key = row["Id"]
        index = row.get("RedirectDbIndex") or 0
        if index:
            if key not in shards.get(index, {}):
                raise ValueError(f"MultiText {key}: missing redirect in shard {index}")
            texts[key] = shards[index][key]
            counts[index] = counts.get(index, 0) + 1
        else:
            texts[key] = row["Content"]
    for shard in shards.values():
        for key, content in shard.items():
            texts.setdefault(key, content)
    return texts, files, counts
