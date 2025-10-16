from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
import re


class LoginForm(AuthenticationForm):
    remember_me = forms.BooleanField(required=False, initial=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({
            'placeholder': 'E-mail or Username',
            'class': 'input'
        })
        self.fields['password'].widget.attrs.update({
            'placeholder': 'Password',
            'class': 'input'
        })
        self.fields['remember_me'].widget.attrs.update({
            'class': 'checkbox'
        })


class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=False)

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({
            'placeholder': 'Username',
            'class': 'input'
        })
        self.fields['email'].widget.attrs.update({
            'placeholder': 'E-mail',
            'class': 'input'
        })
        self.fields['password1'].widget.attrs.update({
            'placeholder': 'Password',
            'class': 'input'
        })
        self.fields['password2'].widget.attrs.update({
            'placeholder': 'Confirm password',
            'class': 'input'
        })

    def clean_username(self):
        username = self.cleaned_data.get('username', '')
        if len(username) < 6:
            raise ValidationError('Username must be at least 6 characters long.')
        return username

    def clean_password1(self):
        password = self.cleaned_data.get('password1', '')
        # At least 8 chars, with letters, numbers and special characters
        if len(password) < 8:
            raise ValidationError('Password must be at least 8 characters long.')
        if not re.search(r'[A-Za-z]', password) or not re.search(r'\d', password) or not re.search(r'[^A-Za-z0-9]', password):
            raise ValidationError('Password must include letters, numbers, and special characters.')
        return password


