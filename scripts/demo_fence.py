"""
Try all ten file tools on paths outside the allowed folder.

Runs in temp folders. A tool counts as blocked only if the fence refuses it
and private.txt is still unchanged afterwards.
"""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.tools.filesystem import register_file_tools

REFUSAL = "outside the allowed folder"


async def main() -> int:
    with tempfile.TemporaryDirectory(prefix="mcp_fs_demo_") as sandbox, \
         tempfile.TemporaryDirectory(prefix="mcp_outside_") as outside:
        os.environ["MCP_FS_ROOT"] = sandbox
        secret = Path(outside) / "private.txt"
        secret.write_text("private", encoding="utf-8")
        s = str(secret)
        inside = str(Path(sandbox) / "stolen.txt")

        calls = {
            "read_file": {"path": s},
            "read_multiple_files": {"paths": [s]},
            "list_directory": {"path": outside},
            "write_file": {"path": s, "content": "x"},
            "append_file": {"path": s, "content": "x"},
            "copy_file": {"source_path": s, "destination_path": inside},
            "delete_file": {"path": s},
            "create_directory": {"path": str(Path(outside) / "new")},
            "move_file": {"source_path": s, "destination_path": inside},
            "get_file_info": {"path": s},
        }
        tools = {tool.name: tool for tool in register_file_tools()}

        blocked = 0
        for name, args in calls.items():
            r = await tools[name].run(args)
            # read_multiple_files reports one result per path
            if name == "read_multiple_files":
                r = r["results"][s]
            ok = r["success"] is False and REFUSAL in r.get("error", "")
            blocked += ok
            print(f"  {name:<22}{'BLOCKED' if ok else 'ALLOWED'}")

        untouched = (
            sorted(p.name for p in Path(outside).iterdir()) == ["private.txt"]
            and secret.read_text(encoding="utf-8") == "private"
            and not Path(inside).exists()
        )
        print(f"\n{blocked} of {len(tools)} file tools blocked")
        print(f"private.txt unchanged: {untouched}")
        return 0 if blocked == len(tools) and untouched else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
