from django.db import models
from django.core.exceptions import ValidationError

class Attendance(models.Model):
    member = models.ForeignKey('members.Member', on_delete=models.CASCADE, related_name='attendance_records')
    gym = models.ForeignKey('gyms.Gym', on_delete=models.CASCADE)
    date = models.DateField()
    status = models.CharField(max_length=8, choices=(('PRESENT', 'Present'), ('ABSENT', 'Absent')))
    marked_by = models.ForeignKey('accounts.User', on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['member', 'date'], name='unique_member_attendance_date')]
