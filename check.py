#!/usr/bin/env python3
"""Offline smoke tests. Run from any working directory with Python 3.10+."""
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent


def run(path, *args, cwd=ROOT, fail=False):
    engine = "sh" if path.endswith(".sh") else sys.executable
    proc = subprocess.run([engine, ROOT / path, *args], cwd=cwd, capture_output=True,
                          text=True, stdin=subprocess.DEVNULL, timeout=10)
    if bool(proc.returncode) != fail:
        raise RuntimeError(f"{path} {args}: {proc.stdout} {proc.stderr}")
    return proc.stdout


for source in ROOT.glob("*/*"):
    if source.suffix in (".py", ".sh"):
        run(str(source), "--help")
        if source.suffix == ".sh":
            subprocess.run(["sh", "-n", source], check=True)

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    tool = "files/organize.py"
    book = root / "  Book [1080p]"
    book.mkdir()
    (book / "01.png").write_bytes(b"page")
    run(tool, "brackets", cwd=root)
    assert book.exists()
    run(tool, "brackets", "--apply", cwd=root)
    book = root / "Book"
    assert book.is_dir()
    (root / " Book").mkdir()
    run(tool, "trim", "--apply", cwd=root, fail=True)
    (root / " Book").rmdir()
    run("files/create-cbz.py", cwd=root)
    run("files/create-cbz.py", cwd=root)
    with ZipFile(root / "Book.cbz") as archive:
        assert archive.read("01.png") == b"page"
    assert (book / "01.png").exists()
    (root / "Film.mkv").touch()
    run(tool, "file", "--apply", cwd=root)
    (root / "Film.srt").touch()
    run(tool, "subtitles", "--apply", cwd=root)
    assert (root / "Film/Film.srt").exists()
    run("network/get-asn.py", "127.0.0.1", fail=True)
print("Offline checks passed.")
