KEYS = "title ver on k1 k2 share ui to hide exit press open work win yes no lines todo done screen service ocr tr from off compose".split()
T = {
 "en": "Discord Translator|version|Translate messages|On/off key|Exit key|Visible in screen share|Panel language|Translate into|Hide|Exit|Press a key…|Open panel|Translating|Discord|found|not found|Lines read|To translate|done|On screen|Service|reading|translation|Translate from|Offline (private)|#456 translates into",
 "ru": "Переводчик Discord|версия|Перевод сообщений|Клавиша вкл/выкл|Клавиша выхода|Видно на демонстрации|Язык панели|Переводить на|Свернуть|Выйти|Нажми клавишу…|Открыть панель|Перевод работает|Discord|найден|не найден|Строк прочитано|К переводу|переведено|На экране|Сервис|чтение|перевод|Переводить с|Без интернета (приватно)|#456 переводит на",
 "de": "Discord-Übersetzer|Version|Nachrichten übersetzen|Taste Ein/Aus|Taste Beenden|In Bildschirmübertragung sichtbar|Sprache|Übersetzen in|Ausblenden|Beenden|Taste drücken…|Fenster öffnen|Übersetzt|Discord|gefunden|nicht gefunden|Gelesene Zeilen|Zu übersetzen|fertig|Auf dem Bildschirm|Dienst|Lesen|Übersetzung|Übersetzen aus|Offline (privat)|#456 übersetzt in",
 "fr": "Traducteur Discord|version|Traduire les messages|Touche marche/arrêt|Touche quitter|Visible au partage d’écran|Langue|Traduire en|Réduire|Quitter|Appuyez sur une touche…|Ouvrir|Traduction active|Discord|trouvé|introuvable|Lignes lues|À traduire|traduits|À l’écran|Service|lecture|traduction|Traduire depuis|Hors ligne (privé)|#456 traduit en",
 "zh-CN": "Discord 翻译器|版本|翻译消息|开关快捷键|退出快捷键|屏幕共享时可见|界面语言|翻译成|收起|退出|请按键…|打开面板|正在翻译|Discord|已找到|未找到|已读取行数|待翻译|已完成|屏幕上|服务|识别|翻译|源语言|离线（私密）|#456 翻译成",
 "ko": "Discord 번역기|버전|메시지 번역|켜기/끄기 키|종료 키|화면 공유에 표시|패널 언어|번역 언어|숨기기|종료|키를 누르세요…|패널 열기|번역 중|Discord|찾음|없음|읽은 줄|번역 대기|완료|화면 표시|서비스|인식|번역|원본 언어|오프라인(비공개)|#456 번역 언어",
 "kk": "Discord аудармашысы|нұсқа|Хабарламаларды аудару|Қосу/өшіру пернесі|Шығу пернесі|Экранды көрсеткенде көрінеді|Панель тілі|Қай тілге|Жию|Шығу|Пернені басыңыз…|Панельді ашу|Аударылуда|Discord|табылды|табылмады|Оқылған жолдар|Аударылатын|аударылды|Экранда|Қызмет|оқу|аудару|Қай тілден|Интернетсіз (құпия)|#456 аударады",
 "ar": "مترجم Discord|الإصدار|ترجمة الرسائل|مفتاح التشغيل|مفتاح الخروج|ظاهر في مشاركة الشاشة|لغة اللوحة|الترجمة إلى|إخفاء|خروج|اضغط مفتاحًا…|فتح اللوحة|الترجمة تعمل|Discord|موجود|غير موجود|الأسطر المقروءة|للترجمة|تمت|على الشاشة|الخدمة|القراءة|الترجمة|الترجمة من|بدون إنترنت (خاص)|#456 يترجم إلى",
}
NAMES = {"en": "English", "ru": "Русский", "kk": "Қазақша", "de": "Deutsch", "fr": "Français",
         "zh-CN": "中文", "ko": "한국어", "ar": "العربية"}
STRINGS = {code: dict(zip(KEYS, line.split("|"))) for code, line in T.items()}
