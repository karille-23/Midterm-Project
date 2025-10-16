from django.db import models
from django.contrib.auth.models import User


class LoginAttempt(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='login_attempt')
    failed_attempts = models.PositiveIntegerField(default=0)
    is_blocked = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Attempts({self.user.username}): {self.failed_attempts} blocked={self.is_blocked}"


class UserTOTP(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='totp')
    secret = models.CharField(max_length=32, blank=True, default="")
    enabled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"TOTP({self.user.username}) enabled={self.enabled}"

# Create your models here.
