"""Smoke test: connect to the MCP server over stdio, list tools, call a few."""
import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = Path(__file__).resolve().parent / "server.py"


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=[str(SERVER)])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = {t.name for t in tools.tools}
            print("TOOLS:", sorted(names))
            expected = {
                "deck_create", "deck_list", "card_add", "card_add_bulk",
                "due_get", "review_submit", "history_get", "stats_get",
                "profile_get", "profile_update", "export_data", "import_data",
            }
            assert expected <= names, f"missing tools: {expected - names}"

            for name, args in [
                ("deck_list", {}),
                ("due_get", {}),
                ("stats_get", {}),
                ("profile_get", {}),
            ]:
                res = await session.call_tool(name, args)
                print(f"CALL {name}:", res.content[0].text[:400])

            # structure checks on due_get (proves enforcement fields exist)
            res = await session.call_tool("due_get", {})
            data = json.loads(res.content[0].text)
            for key in ("now", "count", "due_total", "new_total",
                        "review_total", "new_budget_left", "truncated", "cards"):
                assert key in data, f"due_get missing {key}"
            print("due_get schema OK:", sorted(data.keys()))

            res = await session.call_tool("profile_get", {})
            prof = json.loads(res.content[0].text)
            assert isinstance(prof.get("daily_new_limit"), int), "daily_new_limit not int"
            print("profile types OK, daily_new_limit =", prof["daily_new_limit"])


if __name__ == "__main__":
    asyncio.run(main())
