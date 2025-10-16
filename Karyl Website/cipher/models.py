from django.db import models
from django.contrib.auth.models import User


class AutomationAlert(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='automation_alerts')
    level = models.CharField(max_length=20, default='info')
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.level}: {self.message[:40]}"


class SentEmailLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    to_email = models.EmailField()
    subject = models.CharField(max_length=200, blank=True)
    scheduled_for = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"Email to {self.to_email} at {self.sent_at or self.scheduled_for}"

from django.db import models

# Create your models here.
