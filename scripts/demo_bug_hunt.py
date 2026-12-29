"""
Bug hunt: the same 4 tests on my OLD file tools and my FIXED file tools.

OLD  = demo/filesystem_before_fix.py (saved copy of the first version)
NEW  = app/tools/filesystem.py
Runs in a temp folder. Prints short names only, never full paths.
"""
import asyncio
import importlib.util
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app.tools.filesystem as new  # noqa: E402

OLD_FILE = ROOT / "demo" / "filesystem_before_fix.py"
if not OLD_FILE.exists():
    sys.exit("Old copy not found: demo/filesystem_before_fix.py")
spec = importlib.util.spec_from_file_location("filesystem_old", OLD_FILE)
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)


async def bug1_append(m, root):
    """write_file with mode='a' should add to the file, not replace it."""
    f = str(root / "a.txt")
    await m.WriteFileTool().run({"path": f, "content": "one\n"})
    r = await m.WriteFileTool().run({"path": f, "content": "two\n", "mode": "a"})
    return f"{r['size_bytes']} bytes"


async def bug2_list(m, root):
    """list_directory(recursive=True) should list everything."""
    (root / "sub").mkdir(exist_ok=True)
    r = await m.ListDirectoryTool().run({"path": str(root), "recursive": True, "max_depth": 2})
    return f"{len(r['items'])} items" if r.get("success") else "crashed"


async def bug3_created(m, root):
    """create_directory should say created=True for a new folder."""
    r = await m.CreateDirectoryTool().run({"path": str(root / "fresh")})
    return f"created = {r.get('created')}"


async def bug4_info(m, root):
    """get_file_info on a folder should work."""
    (root / "note.txt").write_text("hi", encoding="utf-8")
    r = await m.GetFileInfoTool().run({"path": str(root)})
    return "crashed" if "error" in r else f"{r['entry_count']} entries"


TESTS = [
    ("BUG 1  append with write_file", bug1_append),
    ("BUG 2  list folder, recursive", bug2_list),
    ("BUG 3  create folder flag", bug3_created),
    ("BUG 4  info on a folder", bug4_info),
]


async def main() -> None:
    print(f"{'TEST':<32}{'OLD':<18}NEW")
    print("-" * 64)
    for title, fn in TESTS:
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            o = await fn(old, Path(a))
            n = await fn(new, Path(b))
        print(f"{title:<32}{o:<18}{n}")


if __name__ == "__main__":
    asyncio.run(main())
