from django.shortcuts import render
import json
from django.http import JsonResponse
import time

# Create your views here.

def chat(request, order_id):
    if request.method == "POST":
        # Handle POST request
        data = json.loads(request.body)
        user_message = data.get("message")
        
        if not user_message:
            return JsonResponse({"error": "No message provided"}, status=400)

        # Simulate processing delay
        time.sleep(5)
        
        return JsonResponse({"message": user_message})
    else:
        # Handle GET request
        return render(request, "support/chat.html", {"order_id": order_id})
