"""
Filesystem tools demo v2: show what changes, and show one real block.

Runs in a temp folder. The folder is also the allowed root (MCP_FS_ROOT),
so a read outside it must fail. Only short names are printed, never full paths.
"""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.tools.filesystem import (
    AppendFileTool, CreateDirectoryTool, ListDirectoryTool,
    ReadFileTool, WriteFileTool,
)


async def tree(root: Path, label: str) -> None:
    r = await ListDirectoryTool().run({"path": str(root), "recursive": True, "max_depth": 3})
    print(f"\n{label}")
    for item in r["items"]:
        size = "" if item["type"] == "directory" else f"  {item['size']} bytes"
        print(f"  {item['path']}{size}")


async def main() -> int:
    with tempfile.TemporaryDirectory(prefix="mcp_fs_demo_") as sandbox, \
         tempfile.TemporaryDirectory(prefix="mcp_outside_") as outside:
        os.environ["MCP_FS_ROOT"] = sandbox
        root = Path(sandbox)
        note = str(root / "notes" / "todo.txt")
        checks = []

        await tree(root, "BEFORE")
        await CreateDirectoryTool().run({"path": str(root / "notes")})

        # Test 1: run write_file twice. Does the file grow?
        print("\nTEST 1: write_file twice")
        sizes = []
        for n in (1, 2):
            r = await WriteFileTool().run({"path": note, "content": "buy milk\n"})
            sizes.append(r["size_bytes"])
            print(f"  run {n}: {r['size_bytes']} bytes")
        checks.append(sizes[0] == sizes[1])  # overwrite: same size both times

        # Test 2: run append_file twice. Does the file grow?
        print("\nTEST 2: append_file twice")
        grown = [sizes[1]]
        for n in (1, 2):
            r = await AppendFileTool().run({"path": note, "content": "call mom\n"})
            grown.append(r["size_bytes"])
            print(f"  run {n}: {r['size_bytes']} bytes")
        checks.append(grown[0] < grown[1] < grown[2])  # append: bigger every time

        # Test 3: read a file outside the allowed folder
        print("\nTEST 3: read a file outside the allowed folder")
        secret = Path(outside) / "other_folder.txt"
        secret.write_text("private", encoding="utf-8")
        r = await ReadFileTool().run({"path": str(secret)})
        print(f"  success: {r['success']}")
        print(f"  error:   {r['error'].split(':')[0]}")
        checks.append(r["success"] is False)

        await tree(root, "AFTER")

        passed = sum(checks)
        print(f"\n{passed}/{len(checks)} checks passed")
        return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
