#!/usr/bin/env python3
"""Create one verified CBZ archive per visible subdirectory."""
import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def walk_error(error):
    raise error


def convert(root, delete):
    for folder in sorted(root.iterdir()):
        if folder.is_symlink() or not folder.is_dir() or folder.name.startswith("."):
            continue
        dest = root / (folder.name + ".cbz")
        if dest.exists() or dest.is_symlink():
            print(f"Skipping existing {dest}")
            continue
        entries = []
        for base, dirs, names in os.walk(folder, onerror=walk_error):
            entries.extend(Path(base) / name for name in dirs + names)
        entries.sort()
        if any(p.is_symlink() or not (p.is_file() or p.is_dir()) for p in entries):
            raise ValueError(f"Links or special files in {folder}. Skipping for safety.")
        if not any(p.is_file() for p in entries):
            continue
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            archive = Path(tmp) / "book.cbz"
            with ZipFile(archive, "w", ZIP_DEFLATED) as book:
                for p in entries:
                    book.write(p, p.relative_to(folder))
            with ZipFile(archive) as book:
                if book.testzip() is not None:
                    raise ValueError(f"Failed verification: {dest}")
            dest.hardlink_to(archive)
        print(f"Created {dest}")
        if delete and input(f"Type DELETE to remove {folder}: ") == "DELETE":
            shutil.rmtree(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=Path.cwd())
    parser.add_argument("--delete-originals", action="store_true")
    args = parser.parse_args()
    try:
        convert(args.directory, args.delete_originals)
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
