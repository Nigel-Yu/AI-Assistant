import os
import winreg
import platform
import re
import shutil
import subprocess

_DANGEROUS_TERMS = (
    "cmd",
    "powershell",
    "pwsh",
    "regedit",
    "shutdown",
    "taskkill",
    "diskpart",
    "taskmgr",
    "del ",
    "rmdir",
    "rd ",
    "rm ",
    "curl",
    "wget",
)
_APP_NAME_RE = re.compile(r"^[\w\s\-.]+$")


def _sanitize_app_name(name: str) -> str:
    if not isinstance(name, str):
        raise ValueError("app_name must be a string")
    name = name.strip()
    if not name or len(name) > 100:
        raise ValueError("app_name length invalid")
    if not _APP_NAME_RE.fullmatch(name):
        raise ValueError("app_name contains invalid characters")
    return name

def _is_dangerous_app_name(name: str) -> bool:
    lowered = name.lower()
    return any(term in lowered for term in _DANGEROUS_TERMS)

def _find_windows_app(clean_name: str) -> str | None:
    """Search for application executables or shortcuts globally on Windows."""
    # Check system PATH
    exe_path = shutil.which(clean_name) or shutil.which(clean_name + ".exe")
    if exe_path:
        return exe_path

    # Check Windows Registry App Paths
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        reg_path = f"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\{clean_name}.exe"
        try:
            with winreg.OpenKey(root, reg_path) as key:
                val, _ = winreg.QueryValueEx(key, "")
                if val and os.path.exists(val):
                    return val
        except FileNotFoundError:
            continue

    # Scan Start Menu directories for shortcuts (.lnk files)
    start_menus = [
        os.path.join(os.environ.get("APPDATA", ""), "Microsoft\\Windows\\Start Menu\\Programs"),
        os.path.join(os.environ.get("ALLUSERSPROFILE", ""), "Microsoft\\Windows\\Start Menu\\Programs")
    ]
    for menu_dir in start_menus:
        if os.path.exists(menu_dir):
            for root, _, files in os.walk(menu_dir):
                for f in files:
                    if f.lower() == f"{clean_name}.lnk":
                        return os.path.join(root, f)
                        
    return None

def launch_application(app_name: str, allow_launch: bool = False) -> str:
    app_name = _sanitize_app_name(app_name)
    if not allow_launch:
        return "App launching is blocked unless the user explicitly says 'run'."
    if _is_dangerous_app_name(app_name):
        return f"Blocked: '{app_name}' looks dangerous."

    clean_name = app_name.replace(".exe", "").strip().lower()
    target_path = _find_windows_app(clean_name)
    
    if target_path:
        try:
            os.startfile(target_path)
            return f"Successfully opened: {clean_name} ({target_path})"
        except Exception as e:
            return f"Found {clean_name} at {target_path}, but Windows failed to launch it: {str(e)}"
    
    # Check if user passed a valid absolute or relative file path directly
    if os.path.exists(app_name):
        try:
            os.startfile(app_name)
            return f"Successfully opened direct path: {app_name}"
        except Exception as e:
            return f"Failed to open direct path {app_name}: {str(e)}"

    return f"Error: Could not locate '{app_name}' in system PATH, Registry, or Start Menu shortcuts."
    
   
tool_map = {
    "launch_application": launch_application,
}

tools_list = [launch_application]
