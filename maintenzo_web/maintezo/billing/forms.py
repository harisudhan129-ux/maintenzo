# billing/forms.py
from django import forms
from django.core.validators import RegexValidator, MinValueValidator, EmailValidator
from .models import Tenant, Bill
from django.contrib.auth.hashers import make_password, check_password

# Validators
name_validator = RegexValidator(r'^[A-Za-z ]+$', 'Name must contain only letters and spaces.')
mobile_validator = RegexValidator(r'^[6-9]\d{9}$', 'Enter a valid 10-digit mobile number.')
flatid_validator = RegexValidator(r'^[A-Za-z0-9\-]+$', 'Flat ID may contain letters, numbers and hyphens only.')
month_validator = RegexValidator(r'^[A-Za-z]{3}-\d{4}$', 'Format Mon-YYYY, e.g., Sep-2025')
amount_validator = RegexValidator(r'^\d+(\.\d{1,2})?$', 'Enter a valid amount.')
email_validator = EmailValidator('Enter a valid email address.')

class TenantForm(forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput, required=True)

    class Meta:
        model = Tenant
        fields = ['flat_id', 'name', 'phone', 'email', 'sqft', "password"]
        widgets = {
            "flat_id": forms.TextInput(attrs={
                "pattern": r"^[A-Za-z0-9\-]+$", 
                "title": "Letters, numbers and hyphens only",
                "class": "form-control"
            }),
            "name": forms.TextInput(attrs={
                "pattern": r"^[A-Za-z ]+$", 
                "title": "Letters and spaces only",
                "class": "form-control"
            }),
            "phone": forms.TextInput(attrs={
                "pattern": r"^[6-9]\d{9}$", 
                "title": "10-digit Mobile number",
                "class": "form-control"
            }),
            "email": forms.EmailInput(attrs={
                "title": "Enter a valid email address",
                "class": "form-control"
            }),
            "sqft": forms.NumberInput(attrs={
                "min": "1",
                "class": "form-control"
            })
        }

    def clean_flat_id(self):
        flat_id = self.cleaned_data.get("flat_id", "").strip()
        if not flat_id:
            raise forms.ValidationError("Flat ID is required.")
        if Tenant.objects.filter(flat_id=flat_id).exists():
            raise forms.ValidationError("Flat ID must be unique.")
        return flat_id

    def clean_name(self):
        name = self.cleaned_data.get("name", "").strip()
        if not name.replace(" ", "").isalpha():
            raise forms.ValidationError("Name must contain only letters and spaces.")
        return name

    def clean_phone(self):
        phone = self.cleaned_data.get("phone", "").strip()
        mobile_validator(phone)
        return phone

    def save(self, commit=True):
        tenant = super().save(commit=False)
        raw_password = self.cleaned_data["password"]
        tenant.password = make_password(raw_password)  # hash password
        if commit:
            tenant.save()
        return tenant

class TenantEditForm(forms.ModelForm):
    class Meta:
        model = Tenant
        fields = ['name', 'phone', 'email', 'sqft']  # flat_id removed
        widgets = {
            "name": forms.TextInput(attrs={
                "pattern": r"^[A-Za-z ]+$", 
                "title": "Letters and spaces only",
                "class": "form-control"
            }),
            "phone": forms.TextInput(attrs={
                "pattern": r"^[6-9]\d{9}$", 
                "title": "10-digit Mobile number",
                "class": "form-control"
            }),
            "email": forms.EmailInput(attrs={
                "title": "Enter a valid email address",
                "class": "form-control"
            }),
            "sqft": forms.NumberInput(attrs={
                "min": "1",
                "class": "form-control"
            })
        }

    def clean_name(self):
        name = self.cleaned_data.get("name", "").strip()
        if not name.replace(" ", "").isalpha():
            raise forms.ValidationError("Name must contain only letters and spaces.")
        return name

    def clean_phone(self):
        phone = self.cleaned_data.get("phone", "").strip()
        mobile_validator(phone)
        return phone

class BillGenerateForm(forms.Form):
    month = forms.CharField(
        max_length=20, 
        validators=[month_validator],
        widget=forms.TextInput(attrs={
            "pattern": r"^[A-Za-z]{3}-\d{4}$",
            "title": "Format: Mon-YYYY (e.g., Sep-2025)",
            "class": "form-control"
        })
    )
    amount = forms.CharField(
        required=False, 
        validators=[amount_validator],
        widget=forms.TextInput(attrs={
            "pattern": r"^\d+(\.\d{1,2})?$", 
            "title": "e.g. 123 or 123.45",
            "class": "form-control"
        })
    )