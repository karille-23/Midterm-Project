from django.urls import path
from django.contrib.auth import views as auth_views
from .views import LoginView, RegisterView, totp_setup, verify_otp, otp_challenge
from . import views

urlpatterns = [
    path('login/', LoginView.as_view(), name='login'),
    path('register/', RegisterView.as_view(), name='register'),
    path('logout/', views.logout_view, name='logout'),
    path('facebook-login/', views.facebook_login, name='facebook_login'),
    path('facebook-callback/', views.facebook_callback, name='facebook_callback'),
    path('totp-setup/', totp_setup, name='totp_setup'),
    path('verify-otp/', verify_otp, name='verify_otp'),
    path('otp-challenge/', otp_challenge, name='otp_challenge'),
]


