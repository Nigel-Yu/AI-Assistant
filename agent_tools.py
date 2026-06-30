import os
import subprocess
import shutil
import platform
import re
import time
from typing import Any, Dict, List

# --- Safety configuration -------------------------------------------------
# Set `AGENT_SAFE_MODE=0` in the environment to allow real launches.
# Edit `ALLOWED_APPS` to list only applications you explicitly trust.
SAFE_MODE = os.environ.get("AGENT_SAFE_MODE", "1") not in ("0", "false", "False")
# Toggle audit logging with AGENT_AUDIT=0
AUDIT_ENABLED = os.environ.get("AGENT_AUDIT", "1") not in ("0", "false", "False")

ALLOWED_APPS = {
    # Populate this set with trusted application base names (lowercase, no extension)
    "spotify",
    "notepad",
    "calc",
    "explorer",
}
_AUDIT_LOG_FILENAME = "agent_tools_audit.log"

# Precompile regexes for performance
_APP_NAME_RE = re.compile(r'^[\w\s\-\._]+$')
_EXE_RE = re.compile(r"\.exe$", re.IGNORECASE)


def _sanitize_app_name(name: str) -> str:
    """Allow only a conservative set of characters and reasonable length."""
    if not isinstance(name, str):
        raise ValueError("app_name must be a string")
    name = name.strip()
    if len(name) == 0 or len(name) > 100:
        raise ValueError("app_name length invalid")
    # use precompiled pattern for speed
    if not _APP_NAME_RE.match(name):
        raise ValueError("app_name contains invalid characters")
    return name


def _audit_log(action: str, func_name: str, args: Dict[str, Any], allowed: bool, result: str) -> None:
    """Append a compact audit record to the local audit log.

    This never raises; logging must not interfere with primary operations.
    """
    if not AUDIT_ENABLED:
        return
    try:
        ts = time.time()
        entry = f"{ts}\t{action}\t{func_name}\tallowed={allowed}\targs={args}\tresult={result}\n"
        path = os.path.join(os.getcwd(), _AUDIT_LOG_FILENAME)
        with open(path, "a", encoding="utf-8") as f:
            f.write(entry)
    except Exception:
        pass


def _normalize_app_key(name: str) -> str:
    """Normalize an app name to a simple key used for whitelist checks."""
    base = os.path.basename(name)
    base = _EXE_RE.sub("", base)
    return base.lower()


def launch_application(app_name: str) -> str:
    """Safer, cross-platform application launcher with validation and auditing.

    Behavior:
    - Validates `app_name` characters and length.
    - Requires `app_name` to be present in `ALLOWED_APPS` unless `SAFE_MODE` is False and explicit override is configured.
    - Prefers launching an executable path found via `shutil.which` without a shell.
    - Falls back to platform-native opener (`os.startfile`, `open`, `xdg-open`) when appropriate.
    - In `SAFE_MODE`, does not actually spawn external processes; it only logs the request.
    """
    action = "launch"
    func = "launch_application"
    try:
        app_name = _sanitize_app_name(app_name)
        key = _normalize_app_key(app_name)

        allowed = key in ALLOWED_APPS
        if not allowed and SAFE_MODE:
            result = f"Blocked launch of '{app_name}': not in allowed list (safe mode)"
            _audit_log(action, func, {"app_name": app_name}, allowed=False, result=result)
            return result

        # If executable is on PATH and allowed, launch directly (avoids shell=True)
        exe_path = shutil.which(app_name) or shutil.which(key)
        if exe_path:
            if not allowed and not SAFE_MODE:
                # still require explicit allow unless safe-mode disabled in env
                result = f"Refusing to launch '{app_name}': not in allowed list"
                _audit_log(action, func, {"app_name": app_name}, allowed=False, result=result)
                return result

            if SAFE_MODE:
                result = f"(safe-mode) Would launch executable: {exe_path}"
                _audit_log(action, func, {"app_name": app_name, "exe": exe_path}, allowed=True, result=result)
                return result

            subprocess.Popen([exe_path], shell=False)
            result = f"Launched executable: {exe_path}"
            _audit_log(action, func, {"app_name": app_name, "exe": exe_path}, allowed=True, result=result)
            return result

        system = platform.system()
        if SAFE_MODE:
            result = f"(safe-mode) Would request platform opener for: {app_name} (system={system})"
            _audit_log(action, func, {"app_name": app_name, "system": system}, allowed=allowed, result=result)
            return result

        # At this point SAFE_MODE is False and we proceed only if allowed
        if not allowed:
            result = f"Refusing to launch '{app_name}': not in allowed list"
            _audit_log(action, func, {"app_name": app_name}, allowed=False, result=result)
            return result

        # Windows path or start
        if system == "Windows":
            if os.path.exists(app_name):
                os.startfile(app_name)
                result = f"Opened path: {app_name}"
                _audit_log(action, func, {"app_name": app_name}, allowed=True, result=result)
                return result

            subprocess.Popen(["cmd", "/c", "start", "", app_name], shell=False)
            result = f"Requested start for: {app_name}"
            _audit_log(action, func, {"app_name": app_name}, allowed=True, result=result)
            return result

        if system == "Darwin":
            subprocess.Popen(["open", app_name])
            result = f"Requested open for: {app_name}"
            _audit_log(action, func, {"app_name": app_name}, allowed=True, result=result)
            return result

        # Linux / other Unix
        subprocess.Popen(["xdg-open", app_name])
        result = f"Requested xdg-open for: {app_name}"
        _audit_log(action, func, {"app_name": app_name}, allowed=True, result=result)
        return result

    except Exception as e:
        result = f"Failed to open {app_name}: {str(e)}"
        _audit_log(action, func, {"app_name": app_name}, allowed=False, result=result)
        return result


def list_directory(path: str = ".", max_entries: int = 100, include_hidden: bool = False) -> str:
    """List files inside a specific directory path after validating the path.

    - Ensures `path` exists and is a directory.
    - Prevents escaping the current working directory.
    - Limits the number of returned entries and (by default) hides dotfiles.
    """
    action = "list"
    func = "list_directory"
    try:
        if not isinstance(path, str):
            raise ValueError("path must be a string")

        abs_path = os.path.abspath(path)
        cwd = os.path.abspath(os.getcwd())
        if not abs_path.startswith(cwd):
            result = "Access to paths outside the working directory is not allowed"
            _audit_log(action, func, {"path": path}, allowed=False, result=result)
            return result

        if not os.path.exists(abs_path):
            result = f"Path does not exist: {abs_path}"
            _audit_log(action, func, {"path": path}, allowed=False, result=result)
            return result
        if not os.path.isdir(abs_path):
            result = f"Path is not a directory: {abs_path}"
            _audit_log(action, func, {"path": path}, allowed=False, result=result)
            return result

        entries: List[str] = []
        # Use os.scandir for better performance on large directories
        count = 0
        with os.scandir(abs_path) as it:
            for entry in it:
                name = entry.name
                if not include_hidden and name.startswith('.'):
                    continue
                entries.append(name)
                count += 1
                if max_entries is not None and count >= max_entries:
                    break

        result = f"Files in '{abs_path}': " + ", ".join(entries)
        _audit_log(action, func, {"path": abs_path, "count": len(entries)}, allowed=True, result=result)
        return result

    except Exception as e:
        result = f"Error reading path: {str(e)}"
        _audit_log(action, func, {"path": path}, allowed=False, result=result)
        return result


tool_map = {
    "launch_application": launch_application,
    "list_directory": list_directory,
}


tools_list = [launch_application, list_directory]
