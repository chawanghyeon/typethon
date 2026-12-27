import json
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

LOOKUP_TEXT = """Look a table up.

Use this before you write a query."""

mcp = FastMCP("shop")

STOCK = {"apple": 3, "pear": 0}


@mcp.tool()
def count_items(name: str, extra: int = 0) -> int:
    """Count the items of one kind.

    Args:
        name: The kind of item.
    """
    return STOCK.get(name, 0) + extra


@mcp.tool()
def describe(names: list[str], with_empty: bool = True) -> dict[str, Any]:
    """Describe several kinds."""
    found: dict[str, Any] = {n: STOCK[n] for n in names if n in STOCK and (with_empty or STOCK[n] > 0)}
    return found


@mcp.tool(name="shop_note", description="Leave a note for the shop.")
def note(text: str, author: str | None = None) -> str:
    """This text is not shown."""
    return f"{author or 'someone'}: {text}"


@mcp.resource("schema://tables/{table}")
def schema(table: str) -> str:
    """The columns of one table."""
    return f"{table}: id, name"


@mcp.prompt()
def explain(table: str, words: str = "50") -> str:
    """Ask for an explanation."""
    return f"Explain {table} in {words} words."


@mcp.tool(name="lookup", description=LOOKUP_TEXT, annotations=ToolAnnotations(title="Look up", readOnlyHint=True))
def look_up(table: str) -> str:
    if not table:
        raise ValueError("no table")
    return schema(table)


def main() -> None:
    print(count_items("apple", extra=2), describe(["apple", "pear"], with_empty=False), note("hello"))
    print(look_up("users"), explain("orders"))
    for i in range(4):
        shape: dict[str, Any] = mcp._tool_manager.list_tools()[i].parameters
        text: str = mcp._tool_manager.list_tools()[i].description
        print(json.dumps(shape), text)


if __name__ == "__main__":
    main()
