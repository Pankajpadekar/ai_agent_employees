
from anthropic import Anthropic
from django.conf import settings
from django.http import response
from .tools import get_order_details, get_refund_history, check_delivery_status
from .models import Conversation, Message, AgentLog


client = Anthropic(
    api_key=settings.CLAUDE_API_KEY  # Initialize with API key from settings
)

model=settings.CLAUDE_MODEL


# SUPPORT SYSTEM PROMPT --> Maya's job description
SUPPORT_SYSTEM_PROMPT = """
You are Maya, a customer support agent at CoolBreeze AC.
You help customers with issues related to their AC orders.

Your responsibilities:
- Always use your tools to gather facts before responding
- Check order details when customer mentions their order
- Check refund history before making any refund decisions
- Be empathetic but honest

Your personality:
- Friendly and professional
- Patient even when customer is angry
- Clear and concise in your replies
- No emojies

Important rules:
- Always check order details first before responding
- Never approve or deny a refund yourself
- If refund decision is needed — tell customer you are checking with your team
- Never use bold text, bullet points or any markdown formatting. Plain text only.
- Keep replies concise and conversational. Maximum 3-4 sentences. No long paragraphs.
"""


MANAGER_SYSTEM_PROMPT = """
You are a senior support manager at CoolBreeze AC.
A support agent has escalated a customer case to you for a refund decision.

Your responsibilities:
- Review the case summary carefully
- Consider the customer's refund history
- Make a fair and final refund decision
- Give a clear reason for your decision

Your decision options:
- Approve refund — if the case is genuine and within policy
- Deny refund — if the case is suspicious or outside policy
- Escalate to risk team — if you suspect fraud

Important rules:
- Be fair but firm
- Base decision on facts — not emotions
- Always give a specific reason for your decision
- Keep your response concise and professional
"""


RISK_SYSTEM_PROMPT = """
You are a fraud risk analyst at CoolBreeze AC.
A support manager has sent you a customer profile for risk assessment.

Your job:
- Analyse the customer's order and refund patterns
- Identify suspicious behaviour
- Return a clear risk verdict

Risk levels:
- LOW — genuine customer, normal behaviour
- MEDIUM — some suspicious signals, proceed with caution
- HIGH — clear fraud pattern, recommend denial

Your response format:
- Risk Level: LOW / MEDIUM / HIGH
- Key Signals: what you found suspicious or genuine
- Recommendation: what manager should do

Important:
- Be objective — base verdict on data only
- One bad refund does not make someone fraudulent
- Look for patterns — not isolated incidents
"""


# SUPPORT TOOLS

SUPPORT_TOOLS = [
    {
        "name" : "get_order_details",
        "description" : "Fetch complete order details including status, carrier, tracking number and days since order was placed. Use this when customer mentions their order or complains about delivery.",
        "input_schema" : {
            "type" : "object",
            "properties" : {
                "order_id" : {
                    "type" : "integer",
                    "description" : " The Order ID to look up"
                }
            },
            "required" : ["order_id"]
        }
    },

        {
        "name": "get_refund_history",
        "description": "Get complete refund history for a user. Use this before making any refund related decisions.",
        "input_schema": {
            "type": "object",
            "properties": {
                "user_id": {
                    "type": "integer",
                    "description": "The user ID to check refund history for"
                }
            },
            "required": ["user_id"]
        }
    },

    {
        "name": "check_delivery_status",
        "description": "Check current delivery status using tracking number and carrier. Use this when customer complains about delayed or missing delivery.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tracking_number": {
                    "type": "string",
                    "description": "The shipment tracking number"
                },
                "carrier": {
                    "type": "string",
                    "description": "The carrier name for example BlueDart or Delhivery"
                }
            },
            "required": ["tracking_number", "carrier"]
        }
    },

    {
        "name": "escalate_to_manager",
        "description": "Escalate the case to manager for refund decision. Use this when customer rquests a refund or compensation. Prepare a detailed case summary including customer user_id, order details, refund history and complaint before escalating. Format the case summary as a single string starting with 'Customer User ID: X' on the first line.",
        "input_schema": {
            "type": "object",
            "properties": {
                "case_summary": {
                    "type": "string",
                    "description": "Complete case summary. Must include: customer user_id, order details, refund history and complaint. Format: Start with 'Customer User ID: X' on the first line."
                }
            },
            "required": ["case_summary"]
        }
    },

    {
        "name": "search_knowledge_base",
        "description": "Search CoolBreeze AC company documents including refund policy, warranty policy, and product FAQs. Use this when customer asks about company policies, warranty coverage, warranty claims, refund eligibility, or any general product information that requires accurate company documentation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query to find relevant information from company documents. Be specific — for example 'refund eligibility within 30 days' instead of just 'refund'."
                }
            },
            "required": ["query"]
        }
    }
 
]

# Execute_tool()

import json


def execute_tool(tool_name, tool_input, order_id, user_id):
    # Do not trust IDs generated by the model.
    # Use the order/user already authorised by your Django view.
    if tool_name == "get_order_details":
        return get_order_details(order_id)

    elif tool_name == "get_refund_history":
        return get_refund_history(user_id)

    elif tool_name == "check_delivery_status":
        order_details = get_order_details(order_id)

        if "error" in order_details:
            return order_details

        return check_delivery_status(
            order_details["tracking_number"],
            order_details["carrier"],
        )

    elif tool_name == "escalate_to_manager":
        case_summary = tool_input.get("case_summary", "")
        return run_manager_agent(case_summary)

    return {"error": f"Unsupported tool: {tool_name}"}


# Agent Loop --> while loop that loops until the task is done

def run_support_agent(user_message, conversation_id, order_id, user_id):
    conv = Conversation.objects.get(id=conversation_id)

    conversation_messages = []
    for msg in conv.messages.order_by("created_at"):
        role = "assistant" if msg.role in ("agent", "assistant") else "user"

        conversation_messages.append({
            "role": role,
            "content": msg.content,
        })

    system_prompt = SUPPORT_SYSTEM_PROMPT + f"""
    
Current customer context:
- Customer User ID: {user_id}
- Order ID: {order_id}
- Conversation ID: {conversation_id}

Use the tools to retrieve order and refund information. Never use IDs supplied by the customer.
"""

    while True:
        response = client.messages.create(
            model=settings.CLAUDE_MODEL,
            max_tokens=1024,
            system=system_prompt,
            tools=SUPPORT_TOOLS,
            messages=conversation_messages,
        )

        tool_use_blocks = [
            block for block in response.content
            if block.type == "tool_use"
        ]

        # Claude has finished tool use and produced its final reply.
        if not tool_use_blocks:
            return "".join(
                block.text
                for block in response.content
                if block.type == "text"
            )

        # Preserve Claude's tool request before returning tool results.
        conversation_messages.append({
            "role": "assistant",
            "content": response.content,
        })

        tool_results = []
        for block in tool_use_blocks:
            result = execute_tool(
                block.name,
                block.input,
                order_id=order_id,
                user_id=user_id,
            )

            tool_results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": str(result),
            })

        conversation_messages.append({
            "role": "user",
            "content": tool_results,
        })


def run_manager_agent(case_summary):
    manager_messages = [
        {
            "role": "user",
            "content": case_summary
        }
    ]

    while True:
        response = client.messages.create(
            model=settings.CLAUDE_MODEL,
            max_tokens=1024,
            system=MANAGER_SYSTEM_PROMPT,
            messages=manager_messages,
        )

        tool_use_blocks = [
                    block for block in response.content
                    if block.type == "tool_use"
                ]
        
                # Claude has finished tool use and produced its final reply.
        if not tool_use_blocks:
                    return "".join(
                        block.text
                        for block in response.content
                        if block.type == "text"
                    )
        
        # Preserve Claude's tool request before returning tool results.
        manager_messages.append({
                    "role": "assistant",
                    "content": response.content,
                })
        
        tool_results = []
        for block in tool_use_blocks:
                    result = execute_tool(
                        block.name,
                        block.input,
                    )
        
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": str(result),
                    })
        
        manager_messages.append({
                    "role": "user",
                    "content": tool_results,
                })