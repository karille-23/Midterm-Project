from django.contrib import admin
from .models import LoginAttempt, UserTOTP

@admin.register(LoginAttempt)
class LoginAttemptAdmin(admin.ModelAdmin):
    list_display = ('user', 'failed_attempts', 'is_blocked', 'updated_at')

@admin.register(UserTOTP)
class UserTOTPAdmin(admin.ModelAdmin):
    list_display = ('user', 'enabled', 'created_at')

# Register your models here.
