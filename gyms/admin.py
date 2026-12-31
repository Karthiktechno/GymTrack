from django.contrib import admin
from .models import Gym

@admin.register(Gym)
class GymAdmin(admin.ModelAdmin):
    list_display = ('gym_id', 'name', 'owner_name', 'status', 'created_at')
    list_filter = ('status',)
