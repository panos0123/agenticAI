"""MCP server for the product catalog, written for the MCP Python SDK v2.

Requires: pip install "mcp>=2,<3"
Run:      launched by an MCP client as a subprocess (stdio); do not print() to stdout.

Differences from the v1 version:
  - Handlers are passed to Server(...) as on_* keyword arguments (no decorators).
  - Every handler has the shape: async (ctx, params) -> result object.
  - Tool schemas use snake_case: input_schema (not inputSchema).
  - Handlers return ListToolsResult / CallToolResult objects, not bare lists.
  - An exception inside a handler becomes a protocol error; return
    CallToolResult(..., is_error=True) when the model should read the error.
"""
import asyncio
import json

from mcp.server import Server, ServerRequestContext
from mcp.server.stdio import stdio_server
from mcp.types import (
    CallToolRequestParams,
    CallToolResult,
    ListToolsResult,
    PaginatedRequestParams,
    TextContent,
    Tool,
)

CATALOG = {
    "kettle-blue": {"name": "Blue Kettle", "price": 49.99, "category": "kitchen"},
    "grinder-pro": {"name": "Coffee Grinder Pro", "price": 89.99, "category": "kitchen"},
    "lamp-desk": {"name": "Adjustable Desk Lamp", "price": 34.99, "category": "office"},
}
INVENTORY = {"kettle-blue": 12, "grinder-pro": 3, "lamp-desk": 0}

STUDENTGRADES = {
    "pz": {"physics": 90, "math": 85},
    "ab": {"chemistry": 78, "physics": 92, "history": 88},
}

TOOLS = [
    Tool(
        name="get_product",
        description=(
            "Look up product details by product ID. Use when the customer asks about "
            "a specific product's name, price, or category. Returns product info or an "
            "error if the product ID does not exist in the catalog."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "product_id": {
                    "type": "string",
                    "description": "Product ID (e.g. 'kettle-blue').",
                }
            },
            "required": ["product_id"],
        },
    ),
    Tool(
        name="check_inventory",
        description=(
            "Check current stock level for a product. Returns the number of units in stock. "
            "A result of 0 means the product is out of stock. "
            "Only call this after confirming the product exists using get_product."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "product_id": {
                    "type": "string",
                    "description": "Product ID (same format as get_product).",
                }
            },
            "required": ["product_id"],
        },
    ),
    Tool(
        name="get_grade",
        description="Get the grade of a student for a course, given the student id and the course.",
        input_schema={
            "type": "object",
            "properties": {
                "student_id": {"type": "string", "description": "Student ID."},
                "course": {"type": "string", "description": "Course whose grade we are looking for."},
            },
            "required": ["student_id", "course"],
        },
    ),
]


def as_result(data: dict, is_error: bool = False) -> CallToolResult:
    """Wrap a dict as a text result, the way the v1 server returned JSON strings."""
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(data))],
        is_error=is_error,
    )


async def list_tools(ctx: ServerRequestContext, params: PaginatedRequestParams | None) -> ListToolsResult:
    return ListToolsResult(tools=TOOLS)


async def call_tool(ctx: ServerRequestContext, params: CallToolRequestParams) -> CallToolResult:
    name = params.name
    arguments = params.arguments or {}

    if name == "get_product":
        product_id = arguments.get("product_id", "")
        product = CATALOG.get(product_id)
        if product is None:
            return as_result({"success": False,
                              "error": f"Product '{product_id}' not found. Valid IDs: {list(CATALOG.keys())}"})
        return as_result({"success": True, "data": product})

    if name == "check_inventory":
        product_id = arguments.get("product_id", "")
        if product_id not in CATALOG:
            return as_result({"success": False,
                              "error": f"Product '{product_id}' not found. Verify the product ID first."})
        stock = INVENTORY.get(product_id, 0)
        return as_result({"success": True, "data": {"product_id": product_id, "units_in_stock": stock}})

    if name == "get_grade":
        student_id = arguments.get("student_id", "")
        course = arguments.get("course", "")
        if student_id not in STUDENTGRADES:
            return as_result({"success": False,
                              "error": f"Student '{student_id}' not found. Verify the student_id first."})
        grade = STUDENTGRADES[student_id].get(course, "NA")   # fixed: use the variables, not string literals
        return as_result({"success": True,
                          "data": {"student_id": student_id, "course": course, "grade": grade}})

    return as_result({"success": False, "error": f"Unknown tool: {name}"}, is_error=True)


server = Server(
    "product-catalog",
    on_list_tools=list_tools,
    on_call_tool=call_tool,
)


async def main() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())

