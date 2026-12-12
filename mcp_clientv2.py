# -*- coding: utf-8 -*-
"""
Created on Fri Dec 11 17:47:27 2026

@author: pzarros
mcp_clientv2.py, uses mcp 2.x
"""

import sys
import asyncio
import anthropic
from mcp import Client, StdioServerParameters

ANTHROPIC_MODEL = "claude-sonnet-4-6"


def mcp_tool_to_anthropic(tool) -> dict:
    return {
        "name": tool.name,
        "description": tool.description or "",
        "input_schema": tool.input_schema,
    }


async def run_agent_with_mcp_server(user_message: str) -> str:
    server_params = StdioServerParameters(
        command=sys.executable,
        args=["mcp_serverv2.py"],
    )

    # In MCP 2.0, Client manages the stdio subprocess and lifecycle directly
    async with Client(server_params) as client:
        tools_response = await client.list_tools()
        anthropic_tools = [mcp_tool_to_anthropic(t) for t in tools_response.tools]

        llm = anthropic.Anthropic()
        messages = [{"role": "user", "content": user_message}]

        for _ in range(10):
            response = llm.messages.create(
                model=ANTHROPIC_MODEL,
                max_tokens=1024,
                system=""""You are a product and teacher assistant. for product, Help customers find products and check availability.
                        For teacher, help the teacher to find the grade of his students.""",
                tools=anthropic_tools,
                messages=messages,
            )

            if response.stop_reason == "end_turn":
                return next((b.text for b in response.content if hasattr(b, "text")), "")

            messages.append({"role": "assistant", "content": response.content})
            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    result = await client.call_tool(block.name, block.input)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result.content[0].text if result.content else "{}",
                    })
            messages.append({"role": "user", "content": tool_results})

    return "Agent loop exhausted."


if __name__ == "__main__":
    result = asyncio.run(
        run_agent_with_mcp_server(
           # "Is the blue kettle in stock? I want to know the price and how many are available."
           "what is the grade of student pz in physics?"
        )
    )
    print(result)
    