# Chat Translator for Discord

Перевод сообщений прямо поверх окна Discord (Windows 10/11). Неофициальная программа, не связана с Discord Inc.

## Установка
Скачайте `TranslatorDiscordSetup.exe` в разделе **Releases** и запустите. Python не нужен.
Windows может предупредить о неизвестном издателе: у программы нет цифровой подписи.

## Как пользоваться
- **F8** включает и выключает перевод, **F9** закрывает программу.
- Напишите в поле ввода `привет #456`: текст заменится переводом. Отправляете вы сами.
- Настройки и языки — значок возле часов.

## Приватность
- Программа читает открытое окно Discord с экрана.
- По умолчанию перевод выполняется на вашем компьютере.
- Если выключить «Без интернета», текст чатов отправляется в Google и MyMemory.
- Для `#456` программа следит за набором этой метки и заменяет текст в поле ввода. Набранное не сохраняется.

## Ограничения
Это ранняя версия: возможны ошибки распознавания и наложения текста. Используйте на свой риск и соблюдайте правила Discord.

## Сборка из исходников
Нужны Windows, Python 3.12 и интернет. Запустите `BUILD.bat`.

## Компоненты и лицензии
Исходный код: GPL-3.0 (файл LICENSE). PyQt6 (GPL-3.0), M2M-100 (MIT), CTranslate2 (MIT), SentencePiece (Apache-2.0),
OpenCV (Apache-2.0), winocr (MIT), wordfreq (код Apache-2.0, данные CC BY-SA 4.0), mss (MIT), NumPy (BSD),
Pillow (MIT-CMU), Noto Sans (OFL).

---

## English
Unofficial on-screen translator for the Discord desktop app on Windows. Download the installer from **Releases**.
F8 toggles translation, F9 exits, `text #456` replaces your message with its translation.
Translation is offline by default; turning “Offline” off sends chat text to Google and MyMemory. Early version, no warranty.
