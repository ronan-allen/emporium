#!/usr/bin/env python3
"""Plan and apply a single non-recursive batch of filing operations."""
import argparse
import re
import sys
from pathlib import Path


def target(path, mode):
    if path.is_symlink() or path.name.startswith("."):
        return None
    if mode in ("trim", "brackets") and path.is_dir():
        name = path.name.lstrip()
        if mode == "brackets":
            name = re.sub(r"\[[^\]]*\]|\([^)]*\)|\{[^}]*\}", "", name).strip()
        if name != path.name:
            if name in ("", ".", ".."):
                raise ValueError(f"Empty or unsafe name after cleanup: {path}")
            return path.with_name(name)
    if mode in ("file", "subtitles") and path.is_file() and path.suffix:
        if "__file__" in globals() and path.resolve() == Path(__file__).resolve():
            return None
        folder = path.with_name(path.stem)
        if mode == "subtitles" and (path.suffix.lower() != ".srt" or not folder.is_dir()):
            return None
        if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
            raise ValueError(f"Unsafe destination: {folder}")
        return folder / path.name
    return None


def organize(root, mode, apply):
    moves = {}
    for path in sorted(root.iterdir()):
        dest = target(path, mode)
        if dest is None:
            continue
        if dest in moves or dest.exists() or dest.is_symlink():
            raise ValueError(f"Destination conflict: {dest}")
        moves[dest] = path
    for dest, path in moves.items():
        print(f"{path.name!r} -> {str(dest.relative_to(root))!r}")
        if apply:
            dest.parent.mkdir(exist_ok=True)
            if dest.parent.is_symlink() or dest.exists() or dest.is_symlink():
                raise ValueError(f"Destination changed: {dest}")
            path.rename(dest)
    print(f"{len(moves)} moves" + (" applied" if apply else " planned. Use --apply to proceed."))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["trim", "brackets", "file", "subtitles"])
    parser.add_argument("directory", nargs="?", type=Path, default=Path.cwd())
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        organize(args.directory, args.mode, args.apply)
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
