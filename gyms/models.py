from django.db import models

class Gym(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'
        SUSPENDED = 'SUSPENDED', 'Suspended'

    gym_id = models.CharField(max_length=20, unique=True, editable=False)
    name = models.CharField(max_length=150)
    owner_name = models.CharField(max_length=150)
    email = models.EmailField(blank=True)
    mobile = models.CharField(max_length=20, blank=True)
    address = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.gym_id:
            last = Gym.objects.order_by('-id').first()
            number = (last.id + 1) if last else 1
            self.gym_id = f'GYM{number:03d}'
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.gym_id} - {self.name}'
