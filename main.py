import ctypes
import os
import sys


def show_missing_dependency_error(module_name: str):
    message = (
        "Missing dependency: {0}\n\n"
        "Run `python -m pip install -r requirements.txt` and try again."
    ).format(module_name)
    try:
        import tkinter.messagebox

        tkinter.messagebox.showerror("Epic Games Account Switcher", message)
    except Exception:
        print(message, file=sys.stderr)


if getattr(sys, "frozen", False):
    os.chdir(os.path.dirname(sys.executable))


MUTEX_NAME = "EpicGamesSwitcher_SingleInstance_Mutex"


def is_already_running():
    try:
        kernel32 = ctypes.windll.kernel32
        mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
        last_error = kernel32.GetLastError()
        if last_error == 183:
            kernel32.CloseHandle(mutex)
            return True
        return False
    except Exception:
        return False


def bring_existing_to_front():
    try:
        user32 = ctypes.windll.user32
        possible_titles = [
            "Epic Games Account Switcher",
            "Epic Games Hesap Degistirici",
            "Epic Games Account Manager",
            "Epic Games Hesap Yoneticisi",
            "Gestionnaire de Comptes Epic Games",
            "Epic Games Kontoverwaltung",
            "Gestor de Cuentas Epic Games",
        ]
        for title in possible_titles:
            hwnd = user32.FindWindowW(None, title)
            if hwnd:
                user32.ShowWindow(hwnd, 9)
                user32.SetForegroundWindow(hwnd)
                return True
    except Exception:
        pass
    return False


if __name__ == "__main__":
    if is_already_running():
        bring_existing_to_front()
        sys.exit(0)

    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("epicgamesswitcher.app.v2")
    except Exception:
        pass

    try:
        from src.desktop.app import EpicAccountSwitcherDesktopApp
    except ImportError as exc:
        missing_name = getattr(exc, "name", None) or "unknown"
        show_missing_dependency_error(missing_name)
        sys.exit(1)

    app = EpicAccountSwitcherDesktopApp()
    try:
        app.run()
    except KeyboardInterrupt:
        sys.exit(0)
