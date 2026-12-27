[Setup]
AppId=TranslatorDiscord
AppName=Chat Translator for Discord
AppVersion=1.0
DefaultDirName={autopf}\Chat Translator for Discord
DisableDirPage=no
DisableProgramGroupPage=yes
OutputBaseFilename=TranslatorDiscordSetup
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\TranslatorDiscord.exe
ShowLanguageDialog=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
AppMutex=DiscordTranslatorRu
WizardStyle=modern
Compression=lzma2/fast

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"; LicenseFile: "license_ru.txt"
Name: "en"; MessagesFile: "compiler:Default.isl"; LicenseFile: "license_en.txt"

[Tasks]
Name: "desktop"; Description: "{cm:CreateDesktopIcon}"
Name: "extraocr"; Description: "OCR: Deutsch, Français, 中文, 한국어, العربية"; Flags: unchecked

[Files]
Source: "dist\TranslatorDiscord\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "model\*"; DestDir: "{app}\model"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Chat Translator for Discord"; Filename: "{app}\TranslatorDiscord.exe"
Name: "{autodesktop}\Chat Translator for Discord"; Filename: "{app}\TranslatorDiscord.exe"; Tasks: desktop

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -Command ""Add-WindowsCapability -Online -Name 'Language.OCR~~~en-US~0.0.1.0'; Add-WindowsCapability -Online -Name 'Language.OCR~~~ru-RU~0.0.1.0'"""; Flags: runhidden waituntilterminated; StatusMsg: "OCR..."
Filename: "powershell.exe"; Parameters: "-NoProfile -Command ""Add-WindowsCapability -Online -Name 'Language.OCR~~~de-DE~0.0.1.0'; Add-WindowsCapability -Online -Name 'Language.OCR~~~fr-FR~0.0.1.0'; Add-WindowsCapability -Online -Name 'Language.OCR~~~zh-CN~0.0.1.0'; Add-WindowsCapability -Online -Name 'Language.OCR~~~ko-KR~0.0.1.0'; Add-WindowsCapability -Online -Name 'Language.OCR~~~ar-SA~0.0.1.0'"""; Flags: runhidden waituntilterminated; StatusMsg: "OCR..."; Tasks: extraocr
Filename: "{app}\TranslatorDiscord.exe"; Description: "{cm:LaunchProgram,Chat Translator for Discord}"; Flags: postinstall nowait skipifsilent
