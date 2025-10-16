from django.urls import path
from .views import home, fruits, joke_encrypt, send_word_now, word_auto, word_auto_status, word_auto_start, word_auto_stop, word_auto_alerts, word_auto_clear

urlpatterns = [
    path('', home, name='cipher_home'),
    path('fruits/', fruits, name='fruits_page'),
    path('joke/', joke_encrypt, name='joke_encrypt'),
    path('word-now/', send_word_now, name='send_word_now'),
    path('word-auto/', word_auto, name='word_auto'),
    path('word-auto/status/', word_auto_status, name='word_auto_status'),
    path('word-auto/start/', word_auto_start, name='word_auto_start'),
    path('word-auto/stop/', word_auto_stop, name='word_auto_stop'),
    path('word-auto/alerts/', word_auto_alerts, name='word_auto_alerts'),
    path('word-auto/clear/', word_auto_clear, name='word_auto_clear'),
]


