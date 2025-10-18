# billing/models.py
from django.db import models
from django.core.validators import RegexValidator, MinValueValidator, EmailValidator
from django.utils import timezone
from django.contrib.auth.hashers import make_password, check_password

# Validators
name_validator = RegexValidator(r'^[A-Za-z ]+$', 'Name must contain only letters and spaces.')
mobile_validator = RegexValidator(r'^[6-9]\d{9}$', 'Enter a valid 10-digit Indian mobile number starting with 6-9.')
flatid_validator = RegexValidator(r'^[0-9]+$', 'Flat ID may contain letters, numbers and hyphens only.')
month_validator = RegexValidator(r'^[A-Za-z]{3}-\d{4}$', 'Month must be in format Mon-YYYY (e.g., Sep-2025).')
amount_validator = RegexValidator(r'^\d+(\.\d{1,2})?$', 'Amount must be a positive number, optionally with up to 2 decimals.')
paymentid_validator = RegexValidator(r'^[A-Za-z0-9\-\_]+$', 'Payment ID may contain letters, numbers, hyphens and underscores only.')
email_validator = EmailValidator('Enter a valid email address.')

# 🏠 Tenant
# billing/models.py
class Tenant(models.Model):
    # ✅ Keep internal primary key for foreign keys
    id = models.AutoField(primary_key=True)

    # ✅ Flat ID is unique but not PK (for login/display)
    flat_id = models.CharField(
        max_length=10,
        unique=True,
        validators=[flatid_validator]
    )

    name = models.CharField(max_length=100, validators=[name_validator])
    phone = models.CharField(max_length=15, validators=[mobile_validator])
    email = models.EmailField(
        max_length=100, 
        blank=True, 
        null=True, 
        validators=[EmailValidator("Enter a valid email address.")]
    )
    sqft = models.PositiveIntegerField(validators=[MinValueValidator(1)])

    # Auth fields
    password = models.CharField(max_length=255)
    force_password_change = models.BooleanField(default=True)

    def _str_(self):
        return f"{self.flat_id} - {self.name}"

# 📄 Bill
class Bill(models.Model):
    bill_id = models.AutoField(primary_key=True)
    tenant = models.ForeignKey("Tenant", on_delete=models.CASCADE)
    month = models.CharField(max_length=20, validators=[month_validator])
    amount = models.FloatField(validators=[MinValueValidator(0.0)])
    status = models.CharField(
        max_length=20,
        choices=[("Unpaid", "Unpaid"), ("Pending", "Pending Verification"), ("Paid", "Paid"), ("Partially Paid", "Partially Paid")],
        default="Unpaid"
    )
    payment_proof = models.ImageField(upload_to="payment_proofs/", blank=True, null=True)

    def __str__(self):
        return f"{self.tenant.name} - {self.month}"

# 💳 Payment
class Payment(models.Model):
    payment_id = models.CharField(max_length=80, primary_key=True, validators=[paymentid_validator])
    bill = models.ForeignKey(Bill, on_delete=models.CASCADE, related_name="payments")
    amount = models.FloatField(validators=[MinValueValidator(0.0)])
    date = models.DateTimeField(auto_now_add=True)
    mode = models.CharField(max_length=20, default="Online")
    status = models.CharField(max_length=20, default="Success")
    receipt_number = models.CharField(max_length=80, blank=True, null=True)
    receipt_file = models.FileField(upload_to="cash_receipts/", blank=True, null=True)
    recorded_by = models.ForeignKey("AdminUser", on_delete=models.SET_NULL, null=True, blank=True)

    def __str__(self):
        return f"{self.payment_id} - {self.amount}"

class PaymentAudit(models.Model):
    payment = models.ForeignKey(Payment, on_delete=models.CASCADE)
    admin = models.ForeignKey("AdminUser", on_delete=models.SET_NULL, null=True, blank=True)
    action = models.CharField(max_length=50)
    note = models.TextField(blank=True, null=True)
    timestamp = models.DateTimeField(auto_now_add=True)

# 📩 Complaint
class Complaint(models.Model):
    complaint_id = models.AutoField(primary_key=True)
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE)
    message = models.TextField()
    status = models.CharField(max_length=10, default="Open")
    date_raised = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Complaint {self.complaint_id} - {self.tenant.flat_id}"

# 📢 Notice
class Notice(models.Model):
    notice_id = models.AutoField(primary_key=True)
    title = models.CharField(max_length=100)
    message = models.TextField()
    date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title

# 💬 Chat
class ChatMessage(models.Model):
    CHAT_TYPES = [
        ('public', 'Public Chat'),
        ('private_tenant_admin', 'Private Tenant to Admin'),
        ('private_admin_tenant', 'Private Admin to Tenant'),
    ]
    
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, null=False)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    chat_type = models.CharField(max_length=20, choices=CHAT_TYPES, default='public')
    recipient = models.ForeignKey(Tenant, on_delete=models.SET_NULL, null=True, blank=True, related_name='received_messages')
    is_read = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.tenant.flat_id}: {self.message[:30]}"
# 👨‍💼 Admin
class AdminUser(models.Model):
    username = models.CharField(max_length=50, unique=True)
    password = models.CharField(max_length=255)

    def set_password(self, raw_password):
        self.password = make_password(raw_password)

    def check_password(self, raw_password):
        return check_password(raw_password, self.password)

    def __str__(self):
        return self.username

# 🔔 Notification
class Notification(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="notifications")
    message = models.CharField(max_length=255)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.tenant.flat_id} - {self.message[:30]}"