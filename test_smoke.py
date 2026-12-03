"""Smoke test: connect to the MCP server over stdio, list tools, call a few."""
import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=[r"E:\mem\server.py"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("TOOLS:", [t.name for t in tools.tools])

            for name, args in [
                ("deck_list", {}),
                ("due_get", {}),
                ("stats_get", {}),
                ("profile_get", {}),
            ]:
                res = await session.call_tool(name, args)
                print(f"CALL {name}:", res.content[0].text[:300])


asyncio.run(main())
