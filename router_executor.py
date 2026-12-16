

""" 
router_executor.py
@author: Panagiotis Zarros

     This code exhibits the design of router-executor, where according to the customer message, 
    the LLM routes your task to specific LLM query, i.e. if about orders, to ORDER TOOLS, 
    if about return products to RETURN TOOLS, if about grades to GRADES TOOLS.
    A mismatch between GRADE and grades in the ROUTER_SYSTEM caused for the LLM not to route correctly.
    
"""


import json
import anthropic
from enum import Enum

client = anthropic.Anthropic()



ORDERS = {
    "ORD-1042": {"id": "ORD-1042", "product": "blue kettle", "status": "delivered",
                 "total": 49.99, "customer_id": "C-887",  "purchase_date": "11-12-2026" },
    "ORD-1043": {"id": "ORD-1043", "product": "coffee grinder", "status": "in_transit",
                 "total": 89.99, "customer_id": "C-887", "purchase_date": "12-04-2026" },
    "ORD-1044": {"id": "ORD-1044", "product": "coffee grinder", "status": "delivered",
                 "total": 89.99, "customer_id": "C-888", "purchase_date": "12-12-2026" },
}


STUDENTGRADES = { 
    "pz": {"physics": 90, "math": 85},
    "ab": {"chemistry": 78, "physics": 92, "history": 88},
}


"""
It's a list of base classes, the classes this one inherits from. 
RequestClass inherits from both str and Enum.
RequestClass.RETURN == "return"        # True (thanks to str)
RequestClass.RETURN.value              # "return"
RequestClass.RETURN.name               # "RETURN"
"""
class RequestClass(str, Enum):
    ORDER_STATUS = "order_status"
    RETURN = "return"
    PRODUCT = "product"
    ESCALATION = "escalation"
    GRADE = "grade"
    OFF_TOPIC = "off_topic"

ROUTER_SYSTEM = """You are a request classifier for a customer support system, and also a grade assistant.
Classify the customer message and grade request  into exactly one of these categories:
- order_status: questions about order status, shipping, delivery
- return: requests to return or refund a product
- product: questions about product features, availability, or specifications
- escalation: explicit requests to speak with a human agent
- grade: requests to return the grade of a student at a given course
- off_topic: anything not related to orders, products, grades, or support

Output ONLY a JSON object with a single field: {"class": "<category>"}"""

def route_request(customer_message: str) -> RequestClass:  # router call
    response = client.messages.create(
        model="claude-haiku-5-5",  # cheap model for routing
        max_tokens=256,
        thinking={"type": "disabled"},
        system=ROUTER_SYSTEM,
        messages=[{"role": "user", "content": customer_message}],
    )
    try:
        txt = next((b.text for b in response.content if hasattr(b, "text")), "No output produced.")
        print(txt)
        #result = json.loads(response.content[0].text)
        result = json.loads(txt)
        return RequestClass(result["class"])  # output is {"class": "<category>"}
    except (json.JSONDecodeError, ValueError, KeyError):
        return RequestClass.OFF_TOPIC  # safe default

ORDER_TOOLS = [
    {
        "name": "get_order_status",
        "description": "Get the current status and tracking info for an order by order ID.",
        "input_schema": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},
            "required": ["order_id"],
        },
    },
    {
        "name": "get_product",
        "description": "Get the product name for an order by order ID.",
        "input_schema": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},
            "required": ["order_id"],
        },
    },
]

RETURN_TOOLS = [
    {
        "name": "check_return_eligibility",
        "description": ("Check if an order is eligible for return based on purchase date and status is delivered."
                       "Returns True if eligible. Orders are eligible if delivered within the last 14 days." 
                       ),
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string", "description": "Order id"},
            },
            "required": ["order_id"],
        },
    },
    {
        "name": "initiate_return",
        "description": (
            "Initiate a return for an eligible order. Not idempotent: do not call more than once. "
            "Only call after confirming eligibility with check_return_eligibility."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string"},
                "reason": {"type": "string"},
            },
            "required": ["order_id", "reason"],
        },
    },
]


GRADE_TOOLS= [
    {
        "name": "get_grade",
        "description": (
            "Get the grade for the student identified by student id and the course name."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": {"type": "string"},
                "course": {"type": "string"},
            },
            "required": ["student_id", "course"],
        },
    },
    ]

def get_order_status(orderid):
    print ("orderid = "+ str(orderid) )
    return ORDERS.get(orderid)["status"]

def get_product(orderid):
    print ("orderid = "+ str(orderid) )
    return ORDERS.get(orderid)["product"]

def get_grade(studentid, course):
    print("student id="+studentid + " , course="+course )
    grade = STUDENTGRADES[studentid].get(course,"NA")
    return grade


def check_return_eligibility(orderid):
    from datetime import date, datetime
    fmt = "%m-%d-%Y"
    today = date.today().strftime("%m-%d-%Y") 
    status        = ORDERS.get(orderid)["status"]
    purchase_date = ORDERS.get(orderid)["purchase_date"]
    days_between = datetime.strptime(today, fmt)  -  datetime.strptime(purchase_date, fmt)
    if status=="delivered" and days_between.days < 14 :
        return True
    else:
        return False
    
    
    

def execute_request(request_class: RequestClass, customer_message: str) -> str:
    """Dispatch to the appropriate executor based on the router's classification."""
    if request_class == RequestClass.ORDER_STATUS:
        tools = ORDER_TOOLS
        system = "You are a customer support agent specializing in order status and shipping questions, and what product each order contained. Be concise and specific."
    elif request_class == RequestClass.RETURN:
        tools = RETURN_TOOLS
        system = "You are a customer support agent specializing in returns. Always verify eligibility before initiating a return."
    elif request_class == RequestClass.GRADE:
        tools = GRADE_TOOLS
        system = "You are a grade assistant, providing grades for courses based on student id"
    elif request_class == RequestClass.ESCALATION:
        return "I understand you'd like to speak with a human agent. I'm connecting you now. Reference ID: ESC-" + str(hash(customer_message))[-6:]
    else:
        return "I can help with order status, returns, and product questions. Could you clarify what you need?"

    print("system="+system)
    
    messages = [{"role": "user", "content": customer_message}]
    for _ in range(8):
        response = client.messages.create(
            model="claude-sonnet-5-5",
            max_tokens=1024,
            system=system,
            tools=tools,
            messages=messages,
        )
        if response.stop_reason == "end_turn":
            return next((b.text for b in response.content if hasattr(b, "text")), "")
        messages.append({"role": "assistant", "content": response.content})
        tool_results = []
        for block in response.content:
            if block.type == "tool_use":
                # In production: dispatch to real implementations
                print ( "block.name="+ block.name + ", block.input= "+ str(block.input) )
                
                if block.name == "get_order_status":
                    orderid = block.input["order_id"]
                    status = get_order_status( str(orderid) )
                    result = json.dumps({"success": True, "data": {"status": status}})
                    tool_results.append({"type": "tool_result", "tool_use_id": block.id, "content": result})
                elif block.name == "get_product":
                    orderid = block.input["order_id"]
                    product = get_product( str(orderid) )
                    result = json.dumps({"success": True, "data": {"product": product}})
                    tool_results.append({"type": "tool_result", "tool_use_id": block.id, "content": result})
                elif block.name == "check_return_eligibility":
                    orderid = block.input["order_id"]
                    eligible = check_return_eligibility( str(orderid) )
                    result = json.dumps({"success": True, "data": {"eligible": eligible, "orderid": orderid }})
                    tool_results.append({"type": "tool_result", "tool_use_id": block.id, "content": result})
                elif block.name == "get_grade":
                    studentid, course = block.input["student_id"], block.input["course"]
                    grade = get_grade( str(studentid), course )
                    result = json.dumps({"success": True, "data": {"grade": grade, "studentid": studentid, "course": course }})
                    tool_results.append({"type": "tool_result", "tool_use_id": block.id, "content": result})
        messages.append({"role": "user", "content": tool_results})
    return "Request exceeded processing budget."

def handle_customer_message(customer_message: str) -> str:
    request_class = route_request(customer_message)
    print( request_class )
    return execute_request(request_class, customer_message)

if __name__ == '__main__':
    import os
    if not os.getenv('ANTHROPIC_API_KEY'):
        print('Set ANTHROPIC_API_KEY env var to run this example.')
        print('  export ANTHROPIC_API_KEY=your_key_here')
    else:
        #cust_message = "give me the status of order id ORD-1042"
        #cust_message = "give me the product of order id ORD-1042"
        #cust_message = "give me the grade of pz for the physics course"
        cust_message = "Iam customer C-888, I want to return the item ORD-1044 that I bought few days back"
        
        result = handle_customer_message(cust_message )
        print(result)
        """
        result = route_request(cust_message)
        out = execute_request(result, cust_message)
        """
        
        
