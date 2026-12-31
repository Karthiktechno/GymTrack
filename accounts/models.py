from django.contrib.auth.models import AbstractUser
from django.db import models

class User(AbstractUser):
    class Role(models.TextChoices):
        PLATFORM_OWNER = 'OWNER', 'Platform Owner'
        COACH = 'COACH', 'Gym Owner / Coach'
        MEMBER = 'MEMBER', 'Gym Member'

    role = models.CharField(max_length=10, choices=Role.choices, default=Role.MEMBER)
    phone = models.CharField(max_length=20, blank=True)
    gym = models.ForeignKey('gyms.Gym', null=True, blank=True, on_delete=models.CASCADE, related_name='users')

class OTP(models.Model):
    METHOD_EMAIL = 'email'
    METHOD_SMS = 'sms'
    METHODS = ((METHOD_EMAIL, 'Email'), (METHOD_SMS, 'SMS'))

    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    code = models.CharField(max_length=6)
    purpose = models.CharField(max_length=30)
    method = models.CharField(max_length=5, choices=METHODS)
    gym = models.ForeignKey('gyms.Gym', null=True, blank=True, on_delete=models.CASCADE)
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used = models.BooleanField(default=False)
