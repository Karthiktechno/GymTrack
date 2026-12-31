from django.db import models

class Payment(models.Model):
    member = models.ForeignKey('members.Member', on_delete=models.CASCADE, related_name='payments')
    membership = models.ForeignKey('memberships.Membership', on_delete=models.PROTECT, related_name='payments')
    gym = models.ForeignKey('gyms.Gym', on_delete=models.CASCADE)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    date = models.DateField()
    method = models.CharField(max_length=20, choices=(('CASH', 'Cash'), ('UPI', 'UPI'), ('BANK', 'Bank Transfer'), ('OTHER', 'Other')))
    remaining_balance = models.DecimalField(max_digits=10, decimal_places=2)
    recorded_by = models.ForeignKey('accounts.User', on_delete=models.PROTECT)
