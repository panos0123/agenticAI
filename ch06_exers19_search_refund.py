# -*- coding: utf-8 -*-
"""
Chapter 6 — Tool Use and Function Calling — Example 2
The Agentic AI Bible (Revised & Expanded Edition 2026)

    Exersice 19, chapter 6: combine  ch06_02_ToolResult.py + ch06_03_search_orders_by_product.py
    author: panagiotis n. zarros
"""
# ch06_tool_set.py
# Tested against Claude Sonnet 4.6 (claude-sonnet-4-6-20250514),
# Anthropic SDK 0.49.0, as of April 2026.
# Requires: anthropic>=0.49, pydantic>=2.0

import json
import anthropic
from dataclasses import dataclass, asdict
from typing import Optional

@dataclass
class ToolResult:
    success: bool
    data: Optional[dict]
    error: Optional[str]
    error_category: Optional[str]  # transient | input | resource | fatal

    def to_json(self) -> str:
        return json.dumps(asdict(self))


ORDERS = {
    "ORD-1042": {"id": "ORD-1042", "product": "blue kettle", "status": "delivered",
                 "total": 49.99, "customer_id": "C-887"},
    "ORD-1043": {"id": "ORD-1043", "product": "coffee grinder", "status": "in_transit",
                 "total": 89.99, "customer_id": "C-887"},
    "ORD-1044": {"id": "ORD-1044", "product": "coffee grinder", "status": "delivered",
                 "total": 89.99, "customer_id": "C-888"},
}
REFUND_POLICY = {"delivered": True, "in_transit": False, "cancelled": False}


def get_order_by_id(order_id: str) -> str:
    order = ORDERS.get(order_id)
    if order is None:
        return ToolResult(
            success=False, data=None,
            error=f"No order found with ID '{order_id}'. Verify the order ID with the customer.",
            error_category="resource",
        ).to_json()
    return ToolResult(success=True, data=order, error=None, error_category=None).to_json()


def issue_refund(order_id: str, reason: str) -> str:
    order = ORDERS.get(order_id)
    if order is None:
        return ToolResult(
            success=False, data=None,
            error=f"No order found with ID '{order_id}'. Do not retry; report to customer.",
            error_category="resource",
        ).to_json()
    if not REFUND_POLICY.get(order["status"], False):
        return ToolResult(
            success=False, data=None,
            error=(
                f"Order '{order_id}' has status '{order['status']}' and is not eligible for refund. "
                "Inform the customer of the policy and offer to escalate if they disagree."
            ),
            error_category="resource",
        ).to_json()
    return ToolResult(
        success=True,
        data={"refund_amount": order["total"], "status": "initiated"},
        error=None, error_category=None,
    ).to_json()

def search_orders_by_product(product_keyword: str, customer_id: str) -> str:
    """Search orders by product keyword for a specific customer."""
    # In production this would be a database query; here we filter the in-memory dict
    matches = [
        order for order in ORDERS.values()
        if product_keyword.lower() in order["product"].lower()
        and order["customer_id"] == customer_id
    ]
    if not matches:
        return ToolResult(
            success=False, data=None,
            error=(
                f"No orders found matching '{product_keyword}' for this customer. "
                "Ask the customer to check their confirmation email for the exact order ID."
            ),
            error_category="resource",
        ).to_json()
    return ToolResult(
        success=True,
        data={"orders": matches, "count": len(matches)},
        error=None, error_category=None,
    ).to_json()





TOOLS = [
    {
        "name": "get_order_by_id",
        "description": (
            "Fetch a single order record by its exact order ID (format: ORD-NNNN). "
            "Use this when the customer has provided their order ID directly. "
            "If the customer does not know their order ID, do not call this tool; "
            "ask the customer to check their confirmation email first."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "The order ID exactly as shown on the customer's confirmation (e.g. ORD-1042)."
                }
            },
            "required": ["order_id"],
        },
    },
    {
        "name": "issue_refund",
        "description": (
            "Issue a refund for a delivered order. This tool is NOT idempotent: "
            "do not call it more than once for the same order, even on timeout. "
            "If this tool times out, call get_order_by_id to check whether the refund was "
            "recorded before retrying. Only call this tool after confirming the order is "
            "eligible using get_order_by_id. Requires: order_id and a brief reason."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string", "description": "The exact order ID (format: ORD-NNNN)."},
                "reason": {"type": "string", "description": "Short description of why the refund is being issued (max 100 chars)."}
            },
            "required": ["order_id", "reason"],
        },
    },
    {
        "name": "search_orders_by_product",
        "description": (
            "Search for orders by product keyword when the customer remembers what they bought "
            "but not their order ID. Use this tool before get_order_by_id when the customer "
            "describes their order by product rather than by ID. "
            "Do not call this tool if the customer has already provided an order ID. "
            "Requires: a keyword from the product name (e.g. 'kettle', 'grinder') and the customer_id."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "product_keyword": {
                    "type": "string",
                    "description": "A keyword from the product name as described by the customer."
                },
                "customer_id": {
                    "type": "string",
                    "description": "The customer's ID from the current session context."
                }
            },
            "required": ["product_keyword", "customer_id"],
        },
    }

]


def dispatch_tool(name: str, args: dict) -> str:
    if name == "get_order_by_id":
        return get_order_by_id(**args)
    if name == "search_orders_by_product":
        return search_orders_by_product(**args)
    if name == "issue_refund":
        return issue_refund(**args)
    return ToolResult(
        success=False, data=None,
        error=f"Unknown tool '{name}'. This is a framework bug; escalate immediately.",
        error_category="fatal",
    ).to_json()


# t= ( i for i in range(1,10) if i%3==0 ); next(t) will give 3,6,9
# next(  )  a list comprehension in () is a generator, and next gives the next element
def run_support_agent(messages: list) -> str:
    client = anthropic.Anthropic()
    system = (
        "You are a customer support agent. Help customers with order questions and refunds. "
        "If you are give and order-id, use the get_order_by_id, is you are given the product, "
        "use search_orders_by_product to get the details of the product."
        "Always confirm order details before issuing a refund. "
        "If a refund is not eligible, explain the policy clearly and offer to escalate."
    )
    # already the customer message in proper format,messages = [{"role": "user", "content": customer_message}]

    for step in range(5):
        response = client.messages.create(
            model="claude-sonnet-5-5",
            max_tokens=2048,
            system=system,
            tools=TOOLS,
            messages=messages,
        )
        
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "end_turn":
            return "".join(b.text for b in response.content if b.type == "text")
            #return next((b.text for b in response.content if hasattr(b, "text")), "")

        
        tool_results = []
        for block in response.content:
            if block.type == "tool_use":
                print ( "block.name="+ block.name + ", block.input= "+ str(block.input) )
                result = dispatch_tool(block.name, block.input)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result,
                })
        messages.append({"role": "user", "content": tool_results})

    return "Agent loop exceeded iteration budget. Escalating to human agent."

if __name__ == '__main__':
    """
    import os
    if not os.getenv('ANTHROPIC_API_KEY'):
        print('Set ANTHROPIC_API_KEY env var to run this example.')
        print('  export ANTHROPIC_API_KEY=your_key_here')
    else:
        #result = get_order_by_id('abc-123')
        #result = run_support_agent('ORD-1042')
        #result = run_support_agent('I bought a grinder, my customer id is C-887, and I would like a refund')
        result = run_support_agent('I bought a grinder, my customer id is C-888, the product is defective, and I would like a refund')
        print(result)
    """
    #Have a loop to call run_support_agent, passing now a list of messages, where 
    # "I bought a grinder, my customer id is C-888, the product is defective, and I would like a refund"
    # is the first message.
    messages = [{"role": "user", "content":
        "I bought a grinder, my customer id is C-888, the product is defective, "
        "and I would like a refund"}]

    while True:
        print("Agent:", run_support_agent(messages))
        answer = input("Yes, No  (or 'quit'): ")
        if answer.strip().lower() in ("quit", "exit"):
            break
        messages.append({"role": "user", "content": answer})
        
        