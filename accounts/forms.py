from django import forms
from django.contrib.auth.forms import AuthenticationForm

from .models import User

class GymRegistrationForm(forms.Form):
    gym_name = forms.CharField(max_length=150)
    owner_name = forms.CharField(max_length=150)
    email = forms.EmailField(required=False)
    mobile = forms.CharField(max_length=20, required=False)
    address = forms.CharField(widget=forms.Textarea)
    city = forms.CharField(max_length=100)
    state = forms.CharField(max_length=100)
    verification_method = forms.ChoiceField(choices=(('email', 'Email'), ('sms', 'SMS')))
    password = forms.CharField(widget=forms.PasswordInput)
    confirm_password = forms.CharField(widget=forms.PasswordInput)

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('password') != cleaned.get('confirm_password'):
            raise forms.ValidationError('Passwords do not match.')
        method = cleaned.get('verification_method')
        if method == 'email' and not cleaned.get('email'):
            raise forms.ValidationError('Email is required for email OTP.')
        if method == 'sms' and not cleaned.get('mobile'):
            raise forms.ValidationError('Mobile number is required for SMS OTP.')
        return cleaned

class OTPForm(forms.Form):
    code = forms.CharField(max_length=6, min_length=6)

class LoginForm(AuthenticationForm):
    username = forms.CharField(label='Email or Username')
