from django import forms
from django.contrib.auth.decorators import login_required
from django.views.decorators.csrf import ensure_csrf_cookie
from django.shortcuts import render
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
import requests
from django.core.mail import send_mail
from django.conf import settings
from django.http import JsonResponse
from django.utils import timezone
import threading, time, json
from datetime import datetime
from .models import AutomationAlert, SentEmailLog


def atbash(text: str) -> str:
    result = []
    for ch in text:
        if 'A' <= ch <= 'Z':
            result.append(chr(ord('Z') - (ord(ch) - ord('A'))))
        elif 'a' <= ch <= 'z':
            result.append(chr(ord('z') - (ord(ch) - ord('a'))))
        else:
            result.append(ch)
    return ''.join(result)


def caesar(text: str, shift: int) -> str:
    shift = shift % 26
    result = []
    for ch in text:
        if 'A' <= ch <= 'Z':
            base = ord('A')
            result.append(chr(base + ((ord(ch) - base + shift) % 26)))
        elif 'a' <= ch <= 'z':
            base = ord('a')
            result.append(chr(base + ((ord(ch) - base + shift) % 26)))
        else:
            result.append(ch)
    return ''.join(result)


def vigenere(text: str, key: str, decrypt: bool = False) -> str:
    if not key:
        return text
    result = []
    key_shifts = [(ord(k.lower()) - ord('a')) % 26 for k in key if k.isalpha()]
    if not key_shifts:
        return text
    j = 0
    for ch in text:
        if ch.isalpha():
            shift = key_shifts[j % len(key_shifts)]
            if decrypt:
                shift = (-shift) % 26
            if ch.isupper():
                base = ord('A')
            else:
                base = ord('a')
            result.append(chr(base + ((ord(ch) - base + shift) % 26)))
            j += 1
        else:
            result.append(ch)
    return ''.join(result)


class CipherForm(forms.Form):
    CIPHER_CHOICES = [
        ('atbash', 'Atbash'),
        ('caesar', 'Caesar'),
        ('vigenere', 'Vigenère'),
    ]
    mode = forms.ChoiceField(choices=[('enc', 'Encrypt'), ('dec', 'Decrypt')])
    cipher = forms.ChoiceField(choices=CIPHER_CHOICES)
    text = forms.CharField(widget=forms.Textarea(attrs={'rows': 5}))
    shift = forms.IntegerField(required=False, min_value=-1000, max_value=1000)
    key = forms.CharField(required=False)


@login_required
def home(request):
    result = None
    qr_text = None
    form = CipherForm(request.POST or None)
    if request.method == 'POST' and 'clear' in request.POST:
        # Reset the form and clear any previous result
        form = CipherForm()
        result = None
    elif request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        plain = data['text']
        if data['cipher'] == 'atbash':
            result = atbash(plain)
        elif data['cipher'] == 'caesar':
            shift = data.get('shift') or 0
            result = caesar(plain, shift if data['mode'] == 'enc' else -shift)
        elif data['cipher'] == 'vigenere':
            key = data.get('key') or ''
            result = vigenere(plain, key, decrypt=(data['mode'] == 'dec'))
        # Build QR text as the opposite transformation of what was requested
        if result is not None:
            mode = data['mode']
            cipher = data['cipher']
            if cipher == 'atbash':
                # Atbash is its own inverse
                qr_text = atbash(result)
            elif cipher == 'caesar':
                shift = data.get('shift') or 0
                # If we encrypted, show decrypted in QR; if decrypted, show encrypted
                qr_text = caesar(result, -shift if mode == 'enc' else shift)
            elif cipher == 'vigenere':
                key = data.get('key') or ''
                qr_text = vigenere(result, key, decrypt=(mode == 'enc'))
    return render(request, 'cipher/home.html', {'form': form, 'result': result, 'qr_text': qr_text})


@login_required
def fruits(request):
    """Render a simple fruits page populated from a public API with real fruit images.

    We enrich each fruit on the current page with a Wikipedia thumbnail when available,
    and fall back to a deterministic placeholder.
    """
    api_url = 'https://www.fruityvice.com/api/fruit/all'
    fruits_data = []
    error_message = None
    try:
        resp = requests.get(api_url, timeout=10)
        resp.raise_for_status()
        fruits_data = resp.json()
    except requests.RequestException:
        error_message = 'Unable to fetch fruits right now. Please try again later.'

    # Filtering by name and nutrition ranges
    q = (request.GET.get('q') or '').strip().lower()
    def get_flt(param_name):
        try:
            v = request.GET.get(param_name)
            return float(v) if v not in (None, "") else None
        except ValueError:
            return None
    cal_min, cal_max = get_flt('cal_min'), get_flt('cal_max')
    carbs_min, carbs_max = get_flt('carbs_min'), get_flt('carbs_max')
    prot_min, prot_max = get_flt('prot_min'), get_flt('prot_max')
    sugar_min, sugar_max = get_flt('sugar_min'), get_flt('sugar_max')

    def within(x, lo, hi):
        if x is None:
            return False
        if lo is not None and x < lo:
            return False
        if hi is not None and x > hi:
            return False
        return True

    if any([q, cal_min is not None, cal_max is not None, carbs_min is not None, carbs_max is not None,
            prot_min is not None, prot_max is not None, sugar_min is not None, sugar_max is not None]):
        filtered = []
        for it in fruits_data:
            name_ok = True
            if q:
                name_ok = q in str(it.get('name', '')).lower() or q in str(it.get('family', '')).lower()
            n = it.get('nutritions') or {}
            cals = n.get('calories'); carbs = n.get('carbohydrates'); prot = n.get('protein'); sugar = n.get('sugar')
            nut_ok = True
            if cal_min is not None or cal_max is not None:
                nut_ok = nut_ok and within(cals, cal_min, cal_max)
            if carbs_min is not None or carbs_max is not None:
                nut_ok = nut_ok and within(carbs, carbs_min, carbs_max)
            if prot_min is not None or prot_max is not None:
                nut_ok = nut_ok and within(prot, prot_min, prot_max)
            if sugar_min is not None or sugar_max is not None:
                nut_ok = nut_ok and within(sugar, sugar_min, sugar_max)
            if name_ok and nut_ok:
                filtered.append(it)
        fruits_data = filtered

    # Pagination (16 per page → 4x4 grid)
    page = request.GET.get('page', 1)
    paginator = Paginator(fruits_data, 16)
    try:
        fruits_page = paginator.page(page)
    except PageNotAnInteger:
        fruits_page = paginator.page(1)
    except EmptyPage:
        fruits_page = paginator.page(paginator.num_pages)

    # Enrich only current page items with image URLs via Wikipedia summary API
    def wiki_thumb(name: str) -> str | None:
        if not name:
            return None
        try:
            r = requests.get(
                f'https://en.wikipedia.org/api/rest_v1/page/summary/{name}',
                headers={'accept': 'application/json'},
                timeout=6,
            )
            if r.ok:
                data = r.json()
                thumb = (data.get('thumbnail') or {}).get('source')
                return thumb
        except requests.RequestException:
            return None
        return None

    enriched = []
    for item in fruits_page.object_list:
        name = str(item.get('name', ''))
        img = wiki_thumb(name)
        if not img:
            img = f"https://picsum.photos/seed/{name.lower() or 'fruit'}/320/180"
        # copy to avoid mutating original response across pages
        item_copy = dict(item)
        item_copy['image_url'] = img
        enriched.append(item_copy)

    # Replace the page object list with enriched entries while keeping pagination metadata
    fruits_page.object_list = enriched

    return render(request, 'cipher/fruits.html', {
        'fruits': fruits_page,
        'error_message': error_message,
        'paginator': paginator,
        'page_obj': fruits_page,
        'params': {
            'q': request.GET.get('q', ''),
            'cal_min': request.GET.get('cal_min', ''), 'cal_max': request.GET.get('cal_max', ''),
            'carbs_min': request.GET.get('carbs_min', ''), 'carbs_max': request.GET.get('carbs_max', ''),
            'prot_min': request.GET.get('prot_min', ''), 'prot_max': request.GET.get('prot_max', ''),
            'sugar_min': request.GET.get('sugar_min', ''), 'sugar_max': request.GET.get('sugar_max', ''),
        }
    })

# Create your views here.

@login_required
def joke_encrypt(request):
    """Fetch a joke and show three encrypted versions with QR codes.
    Allows custom Caesar shift and Vigenère key, and a regenerate button.
    """
    # Read params
    def get_param(name, default):
        if request.method == 'POST':
            return request.POST.get(name, default)
        return request.GET.get(name, default)

    try:
        shift = int(get_param('shift', 3))
    except (TypeError, ValueError):
        shift = 3
    key = (get_param('key', 'KEY') or 'KEY')

    # Fetch joke (always fetch on load; pressing regenerate also posts here)
    joke = None
    try:
        r = requests.get('https://official-joke-api.appspot.com/jokes/random', timeout=10)
        r.raise_for_status()
        data = r.json()
        joke = f"{data.get('setup','')} {data.get('punchline','')}".strip()
    except requests.RequestException:
        joke = 'Why did the developer cross the road? To get to the other IDE.'

    atbash_txt = atbash(joke)
    caesar_txt = caesar(joke, shift)
    vigenere_txt = vigenere(joke, key)

    from urllib.parse import quote
    def qr_url(s: str) -> str:
        return f"https://api.qrserver.com/v1/create-qr-code/?size=180x180&data={quote(s)}"

    return render(request, 'cipher/joke_encrypt.html', {
        'joke': joke,
        'shift': shift,
        'key': key,
        'atbash': atbash_txt, 'atbash_qr': qr_url(atbash_txt),
        'caesar': caesar_txt, 'caesar_qr': qr_url(caesar_txt),
        'vigenere': vigenere_txt, 'vigenere_qr': qr_url(vigenere_txt),
    })


def fetch_word_of_the_day(random: bool = False) -> str:
    """Fetch a quote/word string. If random=True, force a random quote."""
    try:
        # Prefer ZenQuotes: daily or random
        url = 'https://zenquotes.io/api/random' if random else 'https://zenquotes.io/api/today'
        rz = requests.get(url, timeout=10)
        if rz.ok:
            arr = rz.json() or []
            if isinstance(arr, list) and arr:
                q = arr[0].get('q') or ''
                a = arr[0].get('a') or ''
                if q:
                    return f"{q}\n— {a}" if a else q
    except requests.RequestException:
        pass
    # Fallback simple API
    try:
        r2 = requests.get('https://api.quotable.io/random', timeout=10)
        if r2.ok:
            q = r2.json()
            return f"Quote: {q.get('content','')} — {q.get('author','')}"
    except requests.RequestException:
        pass
    return 'Keep learning something new every day.'


@login_required
def send_word_now(request):
    """Manual trigger to send word/quote of the day to your email."""
    msg = fetch_word_of_the_day()
    recipient = request.user.email or settings.DEFAULT_FROM_EMAIL
    try:
        send_mail('Word of the Day', msg, settings.DEFAULT_FROM_EMAIL, [recipient])
        status = 'Email sent to ' + recipient
    except Exception as e:
        status = 'Failed to send: ' + str(e)
    return render(request, 'cipher/word_status.html', {'message': msg, 'status': status})


@login_required
@ensure_csrf_cookie
def word_auto(request):
    """One endpoint that can either send now (?action=now) or show the auto UI."""
    action = request.GET.get('action') or request.POST.get('action')
    if action == 'now':
        override_msg = request.GET.get('q') or request.POST.get('q')
        msg = override_msg or fetch_word_of_the_day()
        recipient = (request.GET.get('to') or request.POST.get('to') or request.user.email or settings.DEFAULT_FROM_EMAIL)
        try:
            send_mail('Word of the Day', msg, settings.DEFAULT_FROM_EMAIL, [recipient])
            status = 'Email sent to ' + recipient
            try:
                SentEmailLog.objects.create(user=request.user, to_email=recipient, subject='Word of the Day', sent_at=timezone.now())
            except Exception:
                pass
        except Exception as e:
            status = 'Failed to send: ' + str(e)
        # Render inside the same auto page for a unified UI
        return render(request, 'cipher/word_auto.html', {'message': msg, 'status': status, 'qod': msg})
    # Otherwise render the scheduler UI
    # Server-side Quote of the Day; support force random via ?refresh=1
    force_random = (request.GET.get('refresh') == '1')
    qod_msg = fetch_word_of_the_day(random=force_random)
    # Allow manual refresh by reloading the page; we always fetch fresh anyway
    cleared_ms = int(request.session.get('word_auto_cleared_at_ms', 0))
    return render(request, 'cipher/word_auto.html', {'qod': qod_msg, 'cleared_ms': cleared_ms})


# In-memory scheduler (dev/demo)
_AUTO_STATE = {
    'running': False,
    'thread': None,
    'to_email': None,
    'interval': 3600,
    'start_at': None,
    'logs': [],
    'user_id': None,
}

def _auto_log(msg: str):
    try:
        ts = datetime.now().strftime('%H:%M:%S')
        entry = f"[{ts}] {msg}"
        _AUTO_STATE['logs'].append(entry)
        if len(_AUTO_STATE['logs']) > 200:
            _AUTO_STATE['logs'] = _AUTO_STATE['logs'][-200:]
    except Exception:
        pass

def _send_word(to_email: str, user_id: int | None):
    # Use a fresh random quote each time for automation
    msg = fetch_word_of_the_day(random=True)
    _auto_log(f"Sending to {to_email}...")
    try:
        send_mail('Quote of the Day', msg, settings.DEFAULT_FROM_EMAIL, [to_email])
        _auto_log('Email sent')
        try:
            SentEmailLog.objects.create(user_id=user_id, to_email=to_email, subject='Quote of the Day', sent_at=timezone.now())
            if user_id:
                AutomationAlert.objects.create(user_id=user_id, level='info', message=f"Quote of the Day sent to {to_email}")
        except Exception:
            pass
    except Exception as e:
        _auto_log(f"Send failed: {e}")

def _scheduler_loop():
    _auto_log('Scheduler started')
    start_at = _AUTO_STATE.get('start_at')
    if isinstance(start_at, datetime):
        delay = max(0, int((start_at - datetime.now()).total_seconds()))
        for _ in range(delay):
            if not _AUTO_STATE['running']:
                _auto_log('Stopped before start time')
                return
            time.sleep(1)
    # initial send
    if _AUTO_STATE.get('to_email'):
        _send_word(_AUTO_STATE['to_email'], _AUTO_STATE.get('user_id'))
    while _AUTO_STATE['running']:
        interval = max(60, int(_AUTO_STATE.get('interval', 3600)))
        for _ in range(interval):
            if not _AUTO_STATE['running']:
                break
            time.sleep(1)
        if not _AUTO_STATE['running']:
            break
        if _AUTO_STATE.get('to_email'):
            _send_word(_AUTO_STATE['to_email'], _AUTO_STATE.get('user_id'))
    _auto_log('Scheduler stopped')


@login_required
def word_auto_status(request):
    return JsonResponse({
        'running': _AUTO_STATE['running'],
        'to_email': _AUTO_STATE['to_email'],
        'logs': _AUTO_STATE['logs'][-50:],
    })


@login_required
def word_auto_start(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    payload = json.loads(request.body.decode('utf-8')) if request.body else request.POST
    to_email = (payload.get('to_email') or '').strip()
    if not to_email:
        return JsonResponse({'error': 'Recipient email is required'}, status=400)
    try:
        interval_minutes = int(payload.get('interval_minutes') or 60)
    except Exception:
        return JsonResponse({'error': 'Invalid interval'}, status=400)
    start_at_str = (payload.get('start_at') or '').strip()
    start_at_dt = None
    if start_at_str:
        try:
            start_at_dt = datetime.fromisoformat(start_at_str)
        except Exception:
            start_at_dt = None
    _AUTO_STATE['to_email'] = to_email
    _AUTO_STATE['interval'] = max(60, interval_minutes*60)
    _AUTO_STATE['start_at'] = start_at_dt
    _AUTO_STATE['user_id'] = request.user.id
    _AUTO_STATE['running'] = True
    t = threading.Thread(target=_scheduler_loop, daemon=True)
    _AUTO_STATE['thread'] = t
    t.start()
    try:
        AutomationAlert.objects.create(user=request.user, level='info', message=f"Auto word sender started to {to_email}")
    except Exception:
        pass
    return JsonResponse({'ok': True, 'running': True})


@login_required
def word_auto_stop(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    _AUTO_STATE['running'] = False
    _AUTO_STATE['user_id'] = None
    try:
        AutomationAlert.objects.create(user=request.user, level='info', message=f"Auto word sender stopped")
    except Exception:
        pass
    return JsonResponse({'ok': True, 'running': False})


@login_required
def word_auto_alerts(request):
    """Return recent AutomationAlert rows for the current user.
    Optional query param: since (epoch ms) to only return newer rows.
    """
    try:
        qs = AutomationAlert.objects.filter(user=request.user)
        since_ms = request.GET.get('since')
        if since_ms:
            try:
                from datetime import datetime
                since_dt = datetime.fromtimestamp(int(since_ms)/1000.0, tz=timezone.get_current_timezone())
                qs = qs.filter(created_at__gt=since_dt)
            except Exception:
                pass
        qs = qs.order_by('-created_at')[:50]
        results = [{
            'level': a.level,
            'message': a.message,
            'created_at': a.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'ts': int(a.created_at.timestamp() * 1000)
        } for a in qs]
    except Exception:
        results = []
    return JsonResponse({'results': results})


@login_required
def word_auto_clear(request):
    """Clear in-memory logs and recent alerts for this user (UI 'Clear')."""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    # clear in-memory
    _AUTO_STATE['logs'] = []
    # clear only very recent alerts to keep DB tidy
    try:
        AutomationAlert.objects.filter(user=request.user).order_by('-created_at')[:50].delete()
    except Exception:
        pass
    import time as _t
    now_ms = int(_t.time() * 1000)
    request.session['word_auto_cleared_at_ms'] = now_ms
    request.session.modified = True
    return JsonResponse({'ok': True, 'now': now_ms})
