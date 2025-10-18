from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.contrib import messages
from django.db.models import F, Sum, Q
from django.conf import settings
from .decorators import admin_required, tenant_required
from .forms import TenantForm, TenantEditForm, BillGenerateForm
from .models import ChatMessage, Tenant, Bill, Complaint, Notice, AdminUser, Payment, PaymentAudit, Notification
from django.core.mail import send_mail
from django.contrib.auth.hashers import make_password, check_password
import uuid
import calendar

# ==========================
# 🔧 HELPERS
# ==========================
def update_bill_status(bill):
    """Recalculate bill status from all successful payments"""
    paid_sum = bill.payments.filter(status="Success").aggregate(total=Sum("amount"))["total"] or 0

    if paid_sum >= bill.amount:
        bill.status = "Paid"
    elif paid_sum > 0:
        bill.status = "Partially Paid"
    else:
        bill.status = "Unpaid"
    bill.save()


# ==========================
# 💬 CHAT VIEWS
# ==========================
def chat_room(request, chat_type='public', recipient_id=None):
    # Check if user is authenticated
    if not request.session.get('admin_id') and not request.session.get('tenant_id'):
        messages.error(request, "Please log in to access the chat.")
        return redirect('home')
    
    # Determine available chat types based on user role
    if request.session.get('admin_id'):
        user_type = 'admin'
        chat_types = [('public', 'Public Chat'), ('private_admin_tenant', 'Private to Tenant')]
    else:
        user_type = 'tenant'
        chat_types = [('public', 'Public Chat'), ('private_tenant_admin', 'Private to Admin')]
    
    # Get recipient if specified
    recipient = None
    if recipient_id:
        try:
            recipient = Tenant.objects.get(flat_id=recipient_id)
        except Tenant.DoesNotExist:
            messages.error(request, "Recipient not found.")
            return redirect('chat_room')
    
    # Filter messages based on chat type and user
    messages_list = []
    if chat_type == 'public':
        messages_list = ChatMessage.objects.filter(chat_type='public') \
            .select_related('tenant').order_by("-created_at")[:50]
    elif chat_type == 'private_tenant_admin' and user_type == 'tenant':
        # Tenant viewing their private messages to admin
        tenant_id = request.session.get("tenant_id")
        if tenant_id:
            try:
                tenant = Tenant.objects.get(flat_id=tenant_id)
                messages_list = ChatMessage.objects.filter(
                    Q(chat_type='private_tenant_admin', tenant=tenant) |
                    Q(chat_type='private_admin_tenant', recipient=tenant)
                ).select_related('tenant').order_by("-created_at")[:50]
            except Tenant.DoesNotExist:
                messages.error(request, "Your account was not found. Please log in again.")
                request.session.flush()
                return redirect('tenant_login')
    elif chat_type == 'private_admin_tenant' and user_type == 'admin' and recipient:
        # Admin viewing private messages to a specific tenant
        messages_list = ChatMessage.objects.filter(
            Q(chat_type='private_admin_tenant', recipient=recipient) |
            Q(chat_type='private_tenant_admin', tenant=recipient)
        ).select_related('tenant').order_by("-created_at")[:50]
    
    tenants = Tenant.objects.all().order_by('flat_id')
    
    return render(request, "billing/chat.html", {
        "messages": messages_list,
        "tenants": tenants,
        "chat_type": chat_type,
        "chat_types": chat_types,
        "recipient": recipient,
        "user_type": user_type
    })

def send_message(request):
    if request.method == "POST":
        tenant_id = request.POST.get("tenant_id")
        message_text = request.POST.get("message")
        chat_type = request.POST.get("chat_type", "public")
        recipient_id = request.POST.get("recipient_id")
        
        try:
            # For admin sending messages, check if they're using the ADMIN placeholder
            if tenant_id == "ADMIN" and request.session.get('admin_id'):
                # Create or get the admin tenant
                admin_tenant, created = Tenant.objects.get_or_create(
                    flat_id="ADMIN",
                    defaults={
                        'name': 'Admin User',
                        'phone': '0000000000',
                        'email': 'admin@example.com',
                        'sqft': 0
                    }
                )
                tenant = admin_tenant
            else:
                tenant = Tenant.objects.get(flat_id=tenant_id)
            
            recipient = None
            
            if chat_type == 'private_admin_tenant' and recipient_id:
                recipient = Tenant.objects.get(flat_id=recipient_id)
            
            # Create the chat message
            ChatMessage.objects.create(
                tenant=tenant,
                message=message_text,
                chat_type=chat_type,
                recipient=recipient
            )
            
            messages.success(request, "Message sent successfully!")
            
            # Redirect based on chat type
            if chat_type == 'public':
                return redirect("chat_room")
            elif chat_type == 'private_tenant_admin':
                return redirect("chat_room_private")
            elif chat_type == 'private_admin_tenant' and recipient:
                return redirect("chat_room_admin_tenant", recipient_id=recipient.flat_id)
                
        except Tenant.DoesNotExist:
            messages.error(request, f"Invalid flat ID: {tenant_id}. Please check and try again.")
        
        return redirect("chat_room")

# Admin view of private messages from tenants
@admin_required
def admin_private_chats(request):
    # Get all unique tenants who have sent private messages or received messages
    tenant_ids = ChatMessage.objects.filter(
        Q(chat_type='private_tenant_admin') | Q(chat_type='private_admin_tenant')
    ).values_list('tenant', 'recipient').distinct()
    
    # Flatten the list of IDs
    all_tenant_ids = set()
    for tenant_id, recipient_id in tenant_ids:
        if tenant_id:
            all_tenant_ids.add(tenant_id)
        if recipient_id:
            all_tenant_ids.add(recipient_id)
    
    # Remove the ADMIN tenant from the list
    all_tenant_ids.discard("ADMIN")
    
    tenants = Tenant.objects.filter(flat_id__in=all_tenant_ids)
    
    return render(request, "billing/admin_private_chats.html", {
        "tenants": tenants
    })

# Specific tenant private chat for admin
@admin_required
def admin_tenant_chat(request, tenant_id):
    tenant = get_object_or_404(Tenant, flat_id=tenant_id)
    messages_list = ChatMessage.objects.filter(
        Q(chat_type='private_tenant_admin', tenant=tenant) |
        Q(chat_type='private_admin_tenant', recipient=tenant)
    ).select_related('tenant').order_by("-created_at")[:50]
    
    # Mark messages as read
    ChatMessage.objects.filter(
        Q(chat_type='private_tenant_admin', tenant=tenant) |
        Q(chat_type='private_admin_tenant', recipient=tenant),
        is_read=False
    ).update(is_read=True)
    
    return render(request, "billing/admin_tenant_chat.html", {
        "messages": messages_list,
        "tenant": tenant
    })

# ==========================
# 🏠 TENANT CRUD VIEWS
# ==========================
@admin_required
def tenant_list(request):
    tenants = Tenant.objects.all()
    return render(request, "billing/tenant_list.html", {"tenants": tenants})

@admin_required
def add_tenant(request):
    if request.method == "POST":
        form = TenantForm(request.POST)
        if form.is_valid():
            tenant = form.save(commit=False)
            tenant.password = make_password(form.cleaned_data["password"])
            tenant.save()
            messages.success(request, "Tenant added successfully.")
            return redirect("tenant_list")
    else:
        form = TenantForm()
    return render(request, "billing/add_tenant.html", {"form": form})

@admin_required
def edit_tenant(request, flat_id):
    tenant = get_object_or_404(Tenant, flat_id=flat_id)
    if request.method == "POST":
        form = TenantEditForm(request.POST, instance=tenant)
        if form.is_valid():
            form.save()
            messages.success(request, "Tenant updated successfully.")
            return redirect("tenant_list")
        else:
            messages.error(request, "⚠️ Please correct the errors below.")
    else:
        form = TenantEditForm(instance=tenant)

    return render(request, "billing/edit_tenant.html", {"form": form, "tenant": tenant})

@admin_required
def delete_tenant(request, flat_id):
    tenant = get_object_or_404(Tenant, flat_id=flat_id)

    # ❌ Prevent deletion if tenant has unpaid or pending bills
    unpaid_bills = Bill.objects.filter(tenant=tenant, status__in=["Unpaid", "Pending"])
    if unpaid_bills.exists():
        messages.error(request, f"⚠️ Cannot delete {tenant.name} — tenant has unpaid or pending bills!")
        return redirect("tenant_list")

    tenant.delete()
    messages.success(request, f"✅ Tenant {tenant.name} deleted successfully!")
    return redirect("tenant_list")

# ==========================
# 📄 BILL MANAGEMENT
# ==========================
@admin_required
def bill_list(request):
    bills = Bill.objects.all()
    return render(request, "billing/bill_list.html", {"bills": bills})

@admin_required
def generate_bill(request, flat_id):
    tenant = get_object_or_404(Tenant, flat_id=flat_id)
    # ✅ Generate month list dynamically for current year
    current_year = timezone.now().year
    months = [f"{calendar.month_abbr[m]}-{current_year}" for m in range(1, 13)]
    if request.method == "POST":
        month = request.POST.get("month")
        amount = request.POST.get("amount")
        # ✅ If no amount entered, calculate automatically
        if not amount:
            rate = 3.5  # Rs per sqft
            amount = tenant.sqft * rate
        # ✅ Prevent duplicate bills for same tenant & month
        existing = Bill.objects.filter(tenant=tenant, month=month).first()
        if existing:
            messages.error(request, f"⚠️ Bill for {month} already exists for {tenant.name}!")
            return redirect("bill_list")
        bill = Bill.objects.create(
            tenant=tenant,
            month=month,
            amount=amount,
            status="Unpaid"
        )
        # ✅ Send Email Notification (if tenant has email)
        if hasattr(tenant, 'email') and tenant.email:
            subject = f"Your Maintenance Bill for {month}"
            message = (
                f"Dear {tenant.name},\n\n"
                f"A new maintenance bill has been generated for your flat {tenant.flat_id}.\n"
                f"Month: {month}\n"
                f"Amount: ₹{amount}\n"
                f"Status: {bill.status}\n\n"
                f"Please login to the society portal to view and pay your bill.\n\n"
                f"Regards,\nMaintezo PRO Admin"
            )
            try:
                send_mail(
                    subject,
                    message,
                    settings.EMAIL_HOST_USER,  # from email
                    [tenant.email],            # to email
                    fail_silently=False,
                )
            except Exception as e:
                messages.error(request, f"⚠️ Failed to send email notification: {e}")

        # 🔔 Add notification for tenant
        Notification.objects.create(
            tenant=tenant,
            message=f"New bill generated for {month}: ₹{amount}"
        )

        messages.success(request, f"✅ Bill for {tenant.name} ({month}) generated successfully!")
        return redirect("bill_list")
    return render(request, "billing/bill_generate.html", {
        "tenant": tenant,
        "months": months
    })

@admin_required
def verify_payment(request, bill_id):
    bill = get_object_or_404(Bill, bill_id=bill_id)

    # ✅ If proof is uploaded, create a Payment entry
    if bill.payment_proof:
        payment_id = f"PROOF-{uuid.uuid4().hex[:6]}"
        Payment.objects.create(
            payment_id=payment_id,
            bill=bill,
            amount=bill.amount,
            mode="Online Proof",
            status="Success",
            recorded_by=AdminUser.objects.get(id=request.session.get("admin_id")) if request.session.get("admin_id") else None,
        )

    # ✅ Mark the bill as paid
    bill.status = "Paid"
    bill.save()

    messages.success(request, f"✅ Payment for {bill.tenant.name} verified successfully!")
    return redirect("bill_list")

@admin_required
def mark_bill_paid(request, bill_id):
    bill = get_object_or_404(Bill, bill_id=bill_id)
    bill.status = "Paid"
    bill.save()
    messages.success(request, f"✅ Bill {bill.month} marked as Paid!")
    return redirect("bill_list")

# ---- Record cash payment (admin)
@admin_required
def record_cash_payment(request, bill_id):
    bill = get_object_or_404(Bill, bill_id=bill_id)
    if request.method == "POST":
        try:
            amount = float(request.POST.get("amount"))
        except (ValueError, TypeError):
            messages.error(request, "Enter a valid amount.")
            return redirect("bill_list")

        receipt_number = request.POST.get("receipt_number", "").strip()
        receipt_file = request.FILES.get("receipt_file")

        payment_id = f"CASH-{timezone.now().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}"

        payment = Payment.objects.create(
            payment_id=payment_id,
            bill=bill,
            amount=amount,
            mode="Cash",
            status="Success",
            receipt_number=receipt_number or payment_id,
            recorded_by=AdminUser.objects.get(id=request.session.get("admin_id")) if request.session.get("admin_id") else None
        )

        if receipt_file:
            payment.receipt_file = receipt_file
            payment.save()

        update_bill_status(bill)

        PaymentAudit.objects.create(payment=payment, admin=payment.recorded_by, action="created", note=f"Cash recorded: ₹{amount}")

        messages.success(request, f"Cash payment recorded for {bill.tenant.name}: ₹{amount}")
        return redirect("view_payment_receipt", payment_id=payment.payment_id)

    return render(request, "billing/record_cash_payment.html", {"bill": bill})

# ---- View/print receipt
@admin_required
def view_payment_receipt(request, payment_id):
    payment = get_object_or_404(Payment, payment_id=payment_id)
    return render(request, "billing/payment_receipt.html", {"payment": payment})

# ---- Payment history for a bill
@admin_required
def payment_history_admin(request, bill_id):
    bill = get_object_or_404(Bill, bill_id=bill_id)
    payments = bill.payments.order_by("-date")
    return render(request, "billing/payment_history_admin.html", {"bill": bill, "payments": payments})

# Tenant side payment history
@tenant_required
def tenant_payments(request):
    tenant_id = request.session.get("tenant_id")
    tenant = get_object_or_404(Tenant, flat_id=tenant_id)
    payments = Payment.objects.filter(bill__tenant=tenant).order_by("-date")
    return render(request, "billing/tenant_payments.html", {"payments": payments})

# ==========================
# 🛠 COMPLAINTS
# ==========================
@admin_required
def complaint_list(request):
    complaints = Complaint.objects.all().order_by("-date_raised")
    return render(request, "billing/complaint_list.html", {"complaints": complaints})

@tenant_required
def tenant_complaint_list(request):
    tenant_id = request.session.get("tenant_id")
    if not tenant_id:
        return redirect("tenant_login")

    tenant = get_object_or_404(Tenant, flat_id=tenant_id)
    complaints = Complaint.objects.filter(tenant=tenant).order_by("-date_raised")

    return render(request, "billing/tenant_complaint_list.html", {"complaints": complaints})

@tenant_required
def raise_complaint(request):
    if request.session.get("admin_id"):
        return redirect("complaint_list")

    tenant_id = request.session.get("tenant_id")
    if not tenant_id:
        return redirect("tenant_login")

    tenant = get_object_or_404(Tenant, flat_id=tenant_id)

    if request.method == "POST":
        message = request.POST.get("message")
        if message:
            Complaint.objects.create(tenant=tenant, message=message)
            messages.success(request, "Complaint raised successfully!")
            return redirect("tenant_complaint_list")

    return render(request, "billing/raise_complaint.html")

@admin_required
def resolve_complaint(request, complaint_id):
    complaint = get_object_or_404(Complaint, complaint_id=complaint_id)
    complaint.status = "Resolved"
    complaint.save()
    messages.success(request, "Complaint marked as resolved.")
    return redirect("complaint_list")

# ==========================
# 📢 NOTICES
# ==========================
@admin_required
def notice_list(request):
    notices = Notice.objects.all().order_by("-date")
    return render(request, "billing/notice_list.html", {"notices": notices})

@admin_required
def add_notice(request):
    if request.method == "POST":
        title = request.POST.get("title")
        message = request.POST.get("message")

        # ✅ Create the notice
        notice = Notice.objects.create(title=title, message=message)

        # 🔔 Notify all tenants
        for tenant in Tenant.objects.all():
            Notification.objects.create(
                tenant=tenant,
                message=f"New notice: {title}"
            )

        messages.success(request, "✅ Notice added successfully!")
        return redirect("notice_list")

    return render(request, "billing/add_notice.html")

# ==========================
# 🔑 TENANT LOGIN
# ==========================
def tenant_login(request):
    if request.method == "POST":
        flat_id = request.POST.get("flat_id")
        password = request.POST.get("password")

        try:
            tenant = Tenant.objects.get(flat_id=flat_id)
            if check_password(password, tenant.password):
                request.session["tenant_id"] = tenant.flat_id
                # Force change password?
                if tenant.force_password_change:
                    messages.info(request, "Please set a new password before continuing.")
                    return redirect("tenant_change_password")
                return redirect("tenant_dashboard")
            else:
                messages.error(request, "Invalid password.")
        except Tenant.DoesNotExist:
            messages.error(request, "Invalid Flat ID.")
    return render(request, "billing/tenant_login.html")

# ==========================
# 📊 TENANT DASHBOARD
# ==========================
@tenant_required
def tenant_dashboard(request):
    tenant_id = request.session.get("tenant_id")
    tenant = get_object_or_404(Tenant, flat_id=tenant_id)
    if request.method == "POST":
        # Complaint submission
        if "message" in request.POST:
            message = request.POST.get("message")
            if message:
                Complaint.objects.create(tenant=tenant, message=message)
                messages.success(request, "Complaint raised successfully!")
                return redirect("tenant_dashboard")
        # Payment proof upload
        elif "bill_id" in request.POST:
            bill_id = request.POST.get("bill_id")
            proof = request.FILES.get("payment_proof")
            if bill_id and proof:
                bill = get_object_or_404(Bill, bill_id=bill_id, tenant=tenant)
                bill.payment_proof = proof
                bill.status = "Pending"
                bill.save()
                messages.success(request, "Payment proof uploaded. Awaiting verification.")
                return redirect("tenant_dashboard")
            else:
                messages.error(request, "⚠️ Please select a payment proof file to upload.")

    bills = Bill.objects.filter(tenant=tenant).order_by(F('month').asc())
    complaints = Complaint.objects.filter(tenant=tenant).order_by("-date_raised")
    notices = Notice.objects.all().order_by("-date")[:5]
    
    # FIXED: Changed "-timestamp" to "-created_at"
    messages_list = ChatMessage.objects.filter(chat_type='public').order_by("-created_at")[:10]
    
    # ✅ Balance Due
    balance_due = bills.filter(status__in=["Unpaid", "Pending"]).aggregate(total=Sum("amount"))["total"] or 0
    return render(request, "billing/tenant_dashboard.html", {
        "tenant": tenant,
        "bills": bills,
        "complaints": complaints,
        "notices": notices,
        "messages": messages_list,
        "balance_due": balance_due,
        # REMOVED: "notifications": get_tenant_notifications(request), - Context processor handles this
    })

# ==========================
# 🔑 ADMIN LOGIN / DASHBOARD
# ==========================
def admin_login(request):
    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")

        try:
            admin = AdminUser.objects.get(username=username)
            if admin.check_password(password):
                request.session["admin_id"] = admin.id
                return redirect("admin_dashboard")
            else:
                messages.error(request, "Invalid password.")
        except AdminUser.DoesNotExist:
            messages.error(request, "User not found.")

    return render(request, "billing/admin_login.html")

@admin_required
def admin_dashboard(request):
    bills = Bill.objects.all()
    complaints = Complaint.objects.all().order_by("-date_raised")
    notices = Notice.objects.all().order_by("-date")[:5]

    total_due = bills.filter(status__in=["Unpaid", "Pending"]).aggregate(total=Sum("amount"))["total"] or 0
    total_collected = bills.filter(status="Paid").aggregate(total=Sum("amount"))["total"] or 0
    pending_count = bills.filter(status="Pending").count()
    unpaid_count = bills.filter(status="Unpaid").count()
    paid_count = bills.filter(status="Paid").count()

    return render(request, "billing/admin_dashboard.html", {
        "bills": bills,
        "complaints": complaints,
        "notices": notices,
        "total_due": total_due,
        "total_collected": total_collected,
        "pending_count": pending_count,
        "unpaid_count": unpaid_count,
        "paid_count": paid_count,
    })

def admin_logout(request):
    request.session.flush()
    return redirect("admin_login")

# ==========================
# 🏠 HOME PAGE
# ==========================
def home(request):
    # Check if user is already logged in
    if request.session.get('admin_id'):
        return redirect('admin_dashboard')
    elif request.session.get('tenant_id'):
        return redirect('tenant_dashboard')
    
    return render(request, "billing/home.html")

def tenant_logout(request):
    request.session.flush()
    messages.success(request, "You have been logged out successfully.")
    return redirect("tenant_login")

# REMOVED the old get_tenant_notifications helper function

@tenant_required
def mark_notification_read(request, notification_id):
    tenant_id = request.session.get("tenant_id")
    try:
        # FIX: Use tenant__flat_id to ensure the notification belongs to the logged-in tenant
        note = Notification.objects.get(
            id=notification_id, 
            tenant__flat_id=tenant_id
        )
        note.is_read = True
        note.save()
        messages.info(request, f"Notification '{note.message}' marked as read.")
    except Notification.DoesNotExist:
        # Gracefully handle links that are expired or belong to another tenant
        messages.error(request, "The notification link is invalid or expired.")
        
    return redirect(request.META.get("HTTP_REFERER", "tenant_dashboard"))

@tenant_required
def tenant_change_password(request):
    tenant_id = request.session.get("tenant_id")
    tenant = get_object_or_404(Tenant, flat_id=tenant_id)

    if request.method == "POST":
        new_password = request.POST.get("new_password")
        confirm_password = request.POST.get("confirm_password")
        if new_password and new_password == confirm_password:
            tenant.password = make_password(new_password)
            tenant.force_password_change = False
            tenant.save()
            messages.success(request, "Password updated successfully!")
            return redirect("tenant_dashboard")
        else:
            messages.error(request, "Passwords do not match.")

    return render(request, "billing/tenant_change_password.html")