"""Stdio transport entry point: `python -m app.mcp.stdio_server`.

No HTTP/JWT auth here — stdio is launched as a trusted local subprocess by
the client itself (this is how Claude Code / Claude Desktop normally
connect), so there is no network boundary to guard.
"""
import anyio
from mcp.server.stdio import stdio_server
from app.mcp.server import build_mcp_server
from app.main import registry
from app.rag.store import rag_store


async def _main() -> None:
    server = build_mcp_server(registry)
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def main() -> None:
    rag_store.warm_up()
    anyio.run(_main)


if __name__ == "__main__":
    main()
