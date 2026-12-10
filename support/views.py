from django.shortcuts import get_object_or_404, render
import json
from django.http import JsonResponse
import time

from orders.models import Order
from support.agents import run_support_agent
from .models import Conversation, Message

# Create your views here.

def chat(request, order_id):
    if request.method == "POST":
        # Handle POST request
        data = json.loads(request.body)
        user_message = data.get("message")
        
        if not user_message:
            return JsonResponse({"error": "No message provided"}, status=400)

        order = get_object_or_404(Order, id=order_id, user=request.user)

        conversation, created  = Conversation.objects.get_or_create(user = request.user, order = order)

        Message.objects.create(
            conversation = conversation,
            role = 'user',
            content = user_message
        )

        #send user message to support agent and get response

        reply = run_support_agent(user_message, conversation.id, order_id, request.user.id)

        #Store the llm reply 

        Message.objects.create(
            conversation = conversation,
            role = 'assistant',
            content = reply
        )

        # Simulate processing delay
        # time.sleep(5)
        
        return JsonResponse({"reply": reply})
    else:
        # Handle GET request
        return render(request, "support/chat.html", {"order_id": order_id})
