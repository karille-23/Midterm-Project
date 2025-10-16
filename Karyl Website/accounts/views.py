from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.shortcuts import redirect, render
from django.views import View
from .forms import LoginForm, RegisterForm
from .models import LoginAttempt
from django.conf import settings
from django.http import HttpResponseBadRequest, HttpResponseRedirect
import urllib.parse
import requests
from django.contrib.auth.models import User
import pyotp
from django.core import signing
from django.urls import reverse


class LoginView(View):
    def get(self, request):
        form = LoginForm(request)
        return render(request, 'accounts/login.html', {'form': form})

    def post(self, request):
        # If we receive an OTP here, forward to dedicated page handler
        if request.session.get('preauth_user_id') and request.POST.get('otp'):
            return otp_challenge(request)

        form = LoginForm(request, data=request.POST)
        # Pre-check: if user exists and is blocked, short-circuit
        username_try = request.POST.get('username')
        if username_try:
            try:
                u_pre = User.objects.filter(username=username_try).first()
                if u_pre:
                    attempt_pre, _ = LoginAttempt.objects.get_or_create(user=u_pre)
                    if attempt_pre.is_blocked:
                        messages.error(request, 'Your account is blocked due to too many failed attempts. Please reset your password or contact support.')
                        return render(request, 'accounts/login.html', {'form': form})
            except Exception:
                pass
        if form.is_valid():
            user = form.get_user()
            # Check for block
            attempt, _ = LoginAttempt.objects.get_or_create(user=user)
            if attempt.is_blocked:
                messages.error(request, 'Your account is blocked due to too many failed attempts.')
                return render(request, 'accounts/login.html', {'form': form})
            # Always require OTP: ensure or create TOTP secret and show QR + OTP input
            from .models import UserTOTP
            totp_obj, _ = UserTOTP.objects.get_or_create(user=user)
            if not totp_obj.secret:
                totp_obj.secret = pyotp.random_base32()
                totp_obj.save(update_fields=['secret'])
            request.session['preauth_user_id'] = user.id
            request.session['preauth_remember'] = bool(form.cleaned_data.get('remember_me'))
            # Also pass a signed token to survive dev server reloads
            token = signing.dumps({'uid': user.id, 'remember': bool(form.cleaned_data.get('remember_me'))}, salt='otp_challenge')
            return redirect(f"{reverse('otp_challenge')}?t={token}")
        # Invalid credentials path - try to increment for user if exists
        username = request.POST.get('username')
        try:
            from django.contrib.auth.models import User
            u = User.objects.filter(username=username).first()
            if u:
                attempt, _ = LoginAttempt.objects.get_or_create(user=u)
                attempt.failed_attempts += 1
                if attempt.failed_attempts >= 3:
                    attempt.is_blocked = True
                attempt.save()
        except Exception:
            pass
        messages.error(request, 'Invalid credentials. Please try again.')
        return render(request, 'accounts/login.html', {'form': form})


def facebook_login(request):
    if not settings.FACEBOOK_APP_ID:
        return HttpResponseBadRequest('Facebook is not configured')
    redirect_uri = settings.FACEBOOK_REDIRECT_URI
    params = {
        'client_id': settings.FACEBOOK_APP_ID,
        'redirect_uri': redirect_uri,
        'scope': 'email,public_profile',
        'response_type': 'code',
    }
    url = 'https://www.facebook.com/v19.0/dialog/oauth?' + urllib.parse.urlencode(params)
    return HttpResponseRedirect(url)


def facebook_callback(request):
    code = request.GET.get('code')
    if not code:
        messages.error(request, 'Facebook authentication failed: missing code')
        return redirect('login')
    token_url = 'https://graph.facebook.com/v19.0/oauth/access_token'
    data = {
        'client_id': settings.FACEBOOK_APP_ID,
        'client_secret': settings.FACEBOOK_APP_SECRET,
        'redirect_uri': settings.FACEBOOK_REDIRECT_URI,
        'code': code,
    }
    try:
        token_resp = requests.get(token_url, params=data, timeout=10)
        token_resp.raise_for_status()
        access_token = token_resp.json().get('access_token')
        if not access_token:
            messages.error(request, 'Facebook authentication failed: no access token')
            return redirect('login')
        profile_resp = requests.get(
            'https://graph.facebook.com/v19.0/me',
            params={'fields': 'id,name,email,picture', 'access_token': access_token},
            timeout=10,
        )
        profile_resp.raise_for_status()
        profile = profile_resp.json()
        request.session['fb_profile'] = profile

        # Create or fetch a local user and log them in so protected views work
        fb_id = str(profile.get('id', ''))
        email = profile.get('email') or f"fb_{fb_id}@example.com"
        username_base = (email.split('@')[0] if email else f"fb_{fb_id}")[:150]
        username = username_base
        # Ensure unique username
        counter = 1
        while User.objects.filter(username=username).exists():
            username = f"{username_base}_{counter}"
            counter += 1
        user, created = User.objects.get_or_create(email=email, defaults={'username': username})
        if created:
            user.set_unusable_password()
            user.save(update_fields=['password'])
        login(request, user)

        messages.success(request, 'Facebook login successful')
        return redirect('cipher_home')
    except requests.RequestException:
        messages.error(request, 'Facebook authentication failed: network error')
        return redirect('login')


def logout_view(request):
    try:
        if 'fb_profile' in request.session:
            del request.session['fb_profile']
    except Exception:
        pass
    logout(request)
    return redirect('login')


class RegisterView(View):
    def get(self, request):
        form = RegisterForm()
        return render(request, 'accounts/register.html', {'form': form})

    def post(self, request):
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            username = form.cleaned_data.get('username')
            raw_password = form.cleaned_data.get('password1')
            authenticated_user = authenticate(username=username, password=raw_password)
            if authenticated_user is not None:
                login(request, authenticated_user)
            return redirect('totp_setup')
        return render(request, 'accounts/register.html', {'form': form})

# Create your views here.


def totp_setup(request):
    if not request.user.is_authenticated:
        return redirect('login')
    # Ensure TOTP record
    from .models import UserTOTP
    totp_obj, _ = UserTOTP.objects.get_or_create(user=request.user)
    if not totp_obj.secret:
        totp_obj.secret = pyotp.random_base32()
        totp_obj.save(update_fields=['secret'])
    # Build URI and QR code URL (for Google Authenticator)
    issuer = 'KarylSite'
    uri = pyotp.totp.TOTP(totp_obj.secret).provisioning_uri(name=request.user.email or request.user.username, issuer_name=issuer)
    # Use simple online QR (no extra deps). In production, render locally.
    qr_url = f"https://api.qrserver.com/v1/create-qr-code/?size=180x180&data={uri}"
    return render(request, 'accounts/totp_setup.html', {'secret': totp_obj.secret, 'qr_url': qr_url})


def verify_otp(request):
    if request.method != 'POST':
        return redirect('login')
    code = request.POST.get('otp', '')
    from .models import UserTOTP
    try:
        totp_obj = UserTOTP.objects.get(user=request.user)
    except UserTOTP.DoesNotExist:
        messages.error(request, '2FA is not set up for this account.')
        return redirect('login')
    totp = pyotp.TOTP(totp_obj.secret)
    if totp.verify(code, valid_window=1):
        totp_obj.enabled = True
        totp_obj.save(update_fields=['enabled'])
        messages.success(request, 'Two-factor authentication enabled.')
        return redirect('cipher_home')
    messages.error(request, 'Invalid OTP code.')
    return redirect('totp_setup')


def otp_challenge(request):
    # Accept either session-based context or a signed token to survive server reloads
    pre_id = request.session.get('preauth_user_id')
    token = request.GET.get('t') or request.POST.get('t')
    pre_remember = request.session.get('preauth_remember')
    if not pre_id and token:
        try:
            data = signing.loads(token, max_age=300, salt='otp_challenge')  # 5 minutes
            pre_id = data.get('uid')
            pre_remember = bool(data.get('remember'))
            # restore session context for the rest of the flow
            request.session['preauth_user_id'] = pre_id
            request.session['preauth_remember'] = pre_remember
        except signing.BadSignature:
            pass
    if not pre_id:
        return redirect('login')
    # Always ensure a TOTP secret exists and show its QR while logging in
    qr_url = None
    try:
        user_for_qr = User.objects.get(id=pre_id)
        from .models import UserTOTP
        totp_rec, _ = UserTOTP.objects.get_or_create(user=user_for_qr)
        if not totp_rec.secret:
            totp_rec.secret = pyotp.random_base32()
            totp_rec.save(update_fields=['secret'])
        issuer = 'KarylSite'
        uri_login = pyotp.totp.TOTP(totp_rec.secret).provisioning_uri(name=user_for_qr.email or user_for_qr.username, issuer_name=issuer)
        qr_url = f"https://api.qrserver.com/v1/create-qr-code/?size=160x160&data={uri_login}"
    except Exception:
        qr_url = None
    if request.method == 'GET':
        return render(request, 'accounts/otp_challenge.html', {'qr_url': qr_url, 'token': token})
    code = request.POST.get('otp', '')
    try:
        user = User.objects.get(id=pre_id)
        from .models import UserTOTP
            # Do not require enabled=True to verify during login; just ensure a secret exists
        totp_obj, _ = UserTOTP.objects.get_or_create(user=user)
        if not totp_obj.secret:
            totp_obj.secret = pyotp.random_base32()
            totp_obj.save(update_fields=['secret'])
    except Exception:
        messages.error(request, 'Invalid OTP session, please login again.')
        request.session.pop('preauth_user_id', None)
        request.session.pop('preauth_remember', None)
        return redirect('login')
    totp2 = pyotp.TOTP(totp_obj.secret)
    if totp2.verify(code, valid_window=1):
        login(request, user)
        remember = bool(pre_remember if pre_remember is not None else request.session.get('preauth_remember'))
        if not remember:
            request.session.set_expiry(0)
        request.session.pop('preauth_user_id', None)
        request.session.pop('preauth_remember', None)
        messages.success(request, 'Logged in with 2FA.')
        return redirect('cipher_home')
    messages.error(request, 'Invalid OTP code.')
    return render(request, 'accounts/otp_challenge.html', {'qr_url': qr_url, 'token': token})
