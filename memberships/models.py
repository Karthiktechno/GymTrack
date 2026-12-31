from django.db import models

class Membership(models.Model):
    member = models.ForeignKey('members.Member', on_delete=models.CASCADE, related_name='memberships')
    gym = models.ForeignKey('gyms.Gym', on_delete=models.CASCADE)
    training_category = models.CharField(max_length=20)
    plan_name = models.CharField(max_length=100)
    total_fee = models.DecimalField(max_digits=10, decimal_places=2)
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    payment_date = models.DateField(null=True, blank=True)
    start_date = models.DateField()
    end_date = models.DateField()
    next_due_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def balance(self):
        return max(self.total_fee - self.amount_paid, 0)
