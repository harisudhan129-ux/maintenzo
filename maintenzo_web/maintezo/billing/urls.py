from django.urls import path
from . import views
from .decorators import admin_required, tenant_required

urlpatterns = [
    # Home
    path("", views.home, name="home"),
    
   
   

# Update the chat URLs to include authentication
   path("chat/", views.chat_room, name="chat_room"),
    path("chat/private/", views.chat_room, {"chat_type": "private_tenant_admin"}, name="chat_room_private"),
    path("chat/admin/", views.admin_private_chats, name="admin_private_chats"),
    path("chat/admin/<str:tenant_id>/", views.admin_tenant_chat, name="admin_tenant_chat"),
    path("chat/admin-to-tenant/<str:recipient_id>/", views.chat_room, 
         {"chat_type": "private_admin_tenant"}, name="chat_room_admin_tenant"),
    path("send/", views.send_message, name="send_message"),
    # Tenant Management
    path("tenants/", views.tenant_list, name="tenant_list"),
    path("tenants/add/", views.add_tenant, name="add_tenant"),
    path("tenants/edit/<str:flat_id>/", views.edit_tenant, name="edit_tenant"),
    path("tenants/delete/<str:flat_id>/", views.delete_tenant, name="delete_tenant"),

    # Bill Management
    path("bills/", views.bill_list, name="bill_list"),
    path("bills/generate/<str:flat_id>/", views.generate_bill, name="generate_bill"),
    path("bills/verify/<int:bill_id>/", views.verify_payment, name="verify_payment"),
    path("bills/mark-paid/<int:bill_id>/", views.mark_bill_paid, name="mark_bill_paid"),

    # Complaints
    path("complaints/", views.complaint_list, name="complaint_list"),
    path("tenant/complaints/", views.tenant_complaint_list, name="tenant_complaint_list"),
    path("tenant/complaints/raise/", views.raise_complaint, name="raise_complaint"),
    path("complaints/resolve/<int:complaint_id>/", views.resolve_complaint, name="resolve_complaint"),
    
    # Notices
    path("notices/", views.notice_list, name="notice_list"),
    path("notices/add/", views.add_notice, name="add_notice"),

    # Tenant Dashboard
    path("tenant/login/", views.tenant_login, name="tenant_login"),
    path("tenant/dashboard/", views.tenant_dashboard, name="tenant_dashboard"),
    path("tenant/logout/", views.tenant_logout, name="tenant_logout"),  
    
    # Admin
    path("admin-login/", views.admin_login, name="admin_login"),
    path("admin-dashboard/", views.admin_dashboard, name="admin_dashboard"),
    path("admin-logout/", views.admin_logout, name="admin_logout"),
    
    # Payment URLs
    path("bills/<int:bill_id>/record-cash/", views.record_cash_payment, name="record_cash_payment"),
    path("payments/<str:payment_id>/receipt/", views.view_payment_receipt, name="view_payment_receipt"),
    path("bills/<int:bill_id>/payments/", views.payment_history_admin, name="payment_history_admin"),
    path("tenant/payments/", views.tenant_payments, name="tenant_payments"),
    
    path("notifications/read/<int:notification_id>/", views.mark_notification_read, name="mark_notification_read"),
    path('tenant/change-password/', views.tenant_change_password, name='tenant_change_password'),
]