"""Verify each saved launcher using the real stdio handshake and read-only calls."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import tomllib
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from install_mcp import ENTRY, NAME, targets


async def check(label, file, cwd):
    codex = file.suffix==".toml"
    config=(tomllib.loads if codex else json.loads)(file.read_text(encoding='utf-8-sig'))
    entry=config['mcp_servers' if codex else 'mcpServers'][NAME]
    assert entry['command']==ENTRY['command'] and entry['args']==ENTRY['args']
    params=StdioServerParameters(command=entry["command"],args=entry["args"],cwd=cwd)
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        hello=await client.initialize()
        assert hello.serverInfo.name == NAME
        tools = await client.list_tools()
        assert len(tools.tools)==7
        upload = next(tool for tool in tools.tools if tool.name == "upload_voice")
        seconds = upload.inputSchema["properties"]["duration_seconds"]
        assert (seconds["minimum"], seconds["maximum"], seconds["default"]) == (3, 30, 30)
        listing = await client.call_tool("list_voices",{})
        assert not listing.isError and isinstance(listing.structuredContent["voices"],list)
        active = await client.call_tool("list_voices",{"active_only":True})
        expected = [voice for voice in listing.structuredContent["voices"] if voice["active"]]
        assert not active.isError and active.structuredContent["voices"] == expected
        assert len(expected) == int(bool(listing.structuredContent["voices"]))
        print(label, "OK - 7 tools, 3-30 s uploads, active voice matches studio",flush=True)


async def main():
    with tempfile.TemporaryDirectory() as temp:
        for label, file in targets():
            await check(label,file,temp)


if __name__=="__main__":
    asyncio.run(main())
