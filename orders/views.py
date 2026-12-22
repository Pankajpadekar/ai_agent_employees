from django.shortcuts import get_object_or_404, render
from .models import Order, RefundRequest
from django.contrib.auth.decorators import login_required
from support.models import AgentLog, Conversation

# Create your views here.


@login_required
def order_list(request):
    # Filter orders based on the logged-in user
    orders = Order.objects.filter(user=request.user)
    context = {'orders': orders}
    return render(request, 'orders_list.html', context)


def order_detail(request, order_id):
    # Ensure the order belongs to the logged-in user
    order = get_object_or_404(Order, id=order_id, user=request.user)

    # get refund history for the order
    refunds = RefundRequest.objects.filter(order=order, user=request.user)

    try:
        conversation = Conversation.objects.get(order=order, user=request.user)
        previous_messages = conversation.messages.order_by('created_at')

    except Conversation.DoesNotExist:
        conversation = None
        previous_messages = []

    context = {'order': order, 'refunds': refunds,
               'conversation': conversation, 'previous_messages': previous_messages}
    return render(request, 'order_detail.html', context)
