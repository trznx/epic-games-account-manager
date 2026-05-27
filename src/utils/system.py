"""
Sistem yardımcı fonksiyonları - Windows Startup yönetimi
Registry KULLANMAZ - Startup klasörüne kısayol koyar (daha güvenli, antivirüs dostu)
"""
import sys
import os

def get_startup_folder():
    """Windows Startup klasörünün yolunu döndürür"""
    return os.path.join(os.environ.get("APPDATA", ""), 
                        r"Microsoft\Windows\Start Menu\Programs\Startup")

def get_shortcut_path(app_name="EpicAccountSwitcher"):
    """Startup klasöründeki kısayol dosyasının yolunu döndürür"""
    return os.path.join(get_startup_folder(), f"{app_name}.lnk")

def check_startup(app_name="EpicAccountSwitcher"):
    """Başlangıçta çalışıp çalışmadığını kontrol et"""
    try:
        shortcut_path = get_shortcut_path(app_name)
        return os.path.exists(shortcut_path)
    except:
        return False

def toggle_startup(enable: bool, app_name="EpicAccountSwitcher", script_path=None):
    """
    Başlangıç ayarını değiştir.
    Registry yerine Startup klasörüne kısayol koyar/siler.
    Bu yöntem antivirüsler tarafından şüpheli görülmez.
    """
    try:
        shortcut_path = get_shortcut_path(app_name)
        
        if enable:
            # Hedef exe veya script yolunu belirle
            if getattr(sys, 'frozen', False):
                # Exe olarak çalışıyor
                target_path = sys.executable
            else:
                # Script olarak çalışıyor
                if not script_path:
                    return False, "Script path required"
                target_path = script_path
            
            # Windows Shell ile kısayol oluştur
            success = create_shortcut(target_path, shortcut_path, app_name)
            if success:
                return True, "enabled"
            else:
                return False, "Could not create shortcut"
        else:
            # Kısayolu sil
            if os.path.exists(shortcut_path):
                os.remove(shortcut_path)
            return True, "disabled"
            
    except PermissionError:
        return False, "Permission denied"
    except Exception as e:
        return False, str(e)

def create_shortcut(target_path, shortcut_path, description=""):
    """
    Windows kısayolu (.lnk) oluşturur.
    COM nesnesi kullanır (pywin32 gerekmez).
    """
    try:
        import subprocess
        
        # Çalışma dizini (exe'nin bulunduğu klasör)
        working_dir = os.path.dirname(target_path)
        
        # Yolları escape et (PowerShell için güvenli hale getir)
        target_path_safe = target_path.replace("'", "''")
        shortcut_path_safe = shortcut_path.replace("'", "''")
        working_dir_safe = working_dir.replace("'", "''")
        description_safe = description.replace("'", "''")
        
        # PowerShell komutu (tek tırnak kullan, daha güvenli)
        ps_command = f'''
$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut('{shortcut_path_safe}')
$Shortcut.TargetPath = '{target_path_safe}'
$Shortcut.WorkingDirectory = '{working_dir_safe}'
$Shortcut.Description = '{description_safe}'
$Shortcut.Save()
'''
        
        # PowerShell'i gizli çalıştır
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0  # SW_HIDE
        
        # creationflags ekle - PyInstaller ile uyumluluk için
        CREATE_NO_WINDOW = 0x08000000
        
        result = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_command],
            capture_output=True,
            text=True,
            startupinfo=startupinfo,
            creationflags=CREATE_NO_WINDOW,
            timeout=15
        )
        
        # Kısayol dosyasının oluşturulup oluşturulmadığını kontrol et
        if result.returncode == 0 and os.path.exists(shortcut_path):
            return True
        return False
        
    except subprocess.TimeoutExpired:
        return False
    except FileNotFoundError:
        # PowerShell bulunamazsa
        return False
    except Exception:
        return False
