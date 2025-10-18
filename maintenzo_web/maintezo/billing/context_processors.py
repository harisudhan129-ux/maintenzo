from .models import Notification

def tenant_notifications(request):
    """
    Adds tenant notifications and unread count to the template context
    if a tenant is logged in, filtering strictly by flat_id.
    """
    context = {}
    # Get the flat_id from the session
    tenant_id = request.session.get("tenant_id") 
    
    if tenant_id:
        try:
            # FIX: Use tenant__flat_id for correct filtering based on the session ID
            notifications_query = Notification.objects.filter(
                tenant__flat_id=tenant_id
            )
            
            # Get the top 5 most recent notifications
            notifications = notifications_query.order_by("-created_at")[:5]
            
            # Get the count of unread notifications
            unread_count = notifications_query.filter(is_read=False).count()
            
            context['notifications'] = notifications
            context['notifications_unread_count'] = unread_count
            
        except Exception:
            # Handle database errors gracefully without crashing the site
            context['notifications'] = []
            context['notifications_unread_count'] = 0
            
    return context