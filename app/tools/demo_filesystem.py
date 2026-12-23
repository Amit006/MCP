"""
Example demonstration of File System MCP Tools

Runs every filesystem tool inside a temporary folder that is removed afterwards,
so no real files are touched.
"""
import asyncio
import sys
import tempfile
from pathlib import Path

# Add the repository root to the import path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.tools.filesystem import (
    AppendFileTool,
    CopyFileTool,
    CreateDirectoryTool,
    DeleteFileTool,
    GetFileInfoTool,
    ListDirectoryTool,
    MoveFileTool,
    ReadFileTool,
    ReadMultipleFilesTool,
    WriteFileTool,
)


async def call(title, tool, args):
    """Run one tool, print the outcome and return the result."""
    print(f"\n{'=' * 60}\n{title} ({tool.name})\n{'=' * 60}")
    result = await tool.run(args)
    # Some failures come back as success=True with an "error" field
    if result.get("success") and "error" not in result:
        print("[OK]")
    else:
        print(f"[FAIL] {result.get('error')}")
    return result


async def main() -> int:
    with tempfile.TemporaryDirectory(prefix="mcp_fs_demo_") as sandbox:
        root = Path(sandbox)
        new_dir = str(root / "new_dir")
        hello = str(root / "hello.txt")
        copy = str(root / "copy.txt")
        renamed = str(root / "renamed.txt")
        results = []

        async def step(title, tool, args):
            result = await call(title, tool, args)
            results.append(result.get("success") and "error" not in result)
            return result

        await step("Create Directory", CreateDirectoryTool(), {"path": new_dir})

        r = await step("Write File", WriteFileTool(), {"path": hello, "content": "Hello from MCP!\n"})
        print(f"  Size: {r.get('size_bytes')} bytes")

        r = await step("Append File", AppendFileTool(), {"path": hello, "content": "Appended line\n"})
        print(f"  Size: {r.get('size_bytes')} bytes")

        r = await step("Read File", ReadFileTool(), {"path": hello})
        print(f"  Content: {r.get('content')!r}")

        await step("Copy File", CopyFileTool(), {"source_path": hello, "destination_path": copy})

        await step("Move File", MoveFileTool(), {"source_path": copy, "destination_path": renamed})

        r = await step("Read Multiple Files", ReadMultipleFilesTool(), {"paths": [hello, renamed]})
        print(f"  Summary: {r.get('summary')}")

        r = await step("List Directory", ListDirectoryTool(), {"path": sandbox})
        for item in r.get("items", []):
            print(f"  - {item['path']} ({item['type']})")

        r = await step("Get File Info", GetFileInfoTool(), {"path": hello})
        print(f"  Type: {r.get('type')}, size: {r.get('size_bytes')} bytes")

        await step("Delete File", DeleteFileTool(), {"path": renamed})

        passed = sum(map(bool, results))
        print(f"\n{'=' * 60}\n{passed}/{len(results)} demonstrations passed\n{'=' * 60}")
        return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
