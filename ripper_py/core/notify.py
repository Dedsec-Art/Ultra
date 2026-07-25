# core/notify.py  –  Windows Toast-Benachrichtigungen
import subprocess
import sys


def show_toast(title: str, message: str, duration: int = 5) -> None:
    """
    Zeigt Windows Toast-Benachrichtigung.
    Nutzt PowerShell Windows.UI.Notifications (Windows 10+).
    """
    # Escape für PowerShell
    def esc(s: str) -> str:
        return s.replace("'", "''")

    ps_script = f"""
$t = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
$template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent(
    [Windows.UI.Notifications.ToastTemplateType]::ToastText02
)
$textNodes = $template.GetElementsByTagName("text")
$textNodes.Item(0).AppendChild($template.CreateTextNode('{esc(title)}')) | Out-Null
$textNodes.Item(1).AppendChild($template.CreateTextNode('{esc(message)}')) | Out-Null
$toast = [Windows.UI.Notifications.ToastNotification]::new($template)
$notifier = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Ultra')
$notifier.Show($toast)
"""
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive",
             "-ExecutionPolicy", "Bypass", "-Command", ps_script],
            capture_output=True, timeout=8,
            creationflags=0x08000000,
        )
    except Exception:
        pass   # Toast ist optional – kein Absturz bei Fehler


def show_balloon(title: str, message: str) -> None:
    """Fallback: Einfache Windows-Meldung wenn Toast nicht funktioniert."""
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, message, title, 0x40)
    except Exception:
        pass
