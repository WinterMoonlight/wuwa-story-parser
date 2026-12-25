"""Compare two complete export directories, including metadata and relative paths."""
import argparse
from hashlib import sha256
from pathlib import Path


def manifest(root):
    if not root.is_dir():
        raise ValueError(f"找不到目录 {root}")
    files = {}
    for path in root.rglob("*"):
        if path.is_file():
            digest = sha256()
            with path.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(block)
            files[path.relative_to(root).as_posix()] = digest.digest()
    if not files:
        raise ValueError(f"空目录 {root}")
    return files


def compare(before, after):
    old, new = manifest(before), manifest(after)
    changes = 0
    for path in sorted(old.keys() | new.keys()):
        if old.get(path) != new.get(path):
            label = "新增" if path not in old else "缺失" if path not in new else "变化"
            print(f"{label}  {path}")
            changes += 1
    print(f"原目录 {len(old)} 个文件，新目录 {len(new)} 个文件，差异 {changes} 个")
    return changes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    try:
        raise SystemExit(int(bool(compare(args.before, args.after))))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
