from django.db import models
from django.conf import settings

class Member(models.Model):
    class Gender(models.TextChoices):
        MALE = 'MALE', 'Male'
        FEMALE = 'FEMALE', 'Female'
        OTHER = 'OTHER', 'Other'

    gym = models.ForeignKey('gyms.Gym', on_delete=models.CASCADE, related_name='members')
    member_id = models.CharField(max_length=30, unique=True, editable=False)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='member_profile')
    full_name = models.CharField(max_length=150)
    gender = models.CharField(max_length=10, choices=Gender.choices)
    age = models.PositiveSmallIntegerField(null=True, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    weight = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    height = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    email = models.EmailField(blank=True)
    mobile = models.CharField(max_length=20, blank=True)
    address = models.TextField(blank=True)
    training_category = models.CharField(max_length=20, choices=(('NORMAL', 'Normal Training'), ('PERSONAL', 'Personal Training')), default='NORMAL')
    workout_timing = models.CharField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.member_id:
            count = Member.objects.filter(gym=self.gym).count() + 1
            self.member_id = f'{self.gym.gym_id}-M{count:03d}'
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.member_id} - {self.full_name}'

class WeightRecord(models.Model):
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name='weight_records')
    gym = models.ForeignKey('gyms.Gym', on_delete=models.CASCADE)
    weight = models.DecimalField(max_digits=5, decimal_places=2)
    date = models.DateField()
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
