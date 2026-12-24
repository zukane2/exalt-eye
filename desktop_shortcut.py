"""Create a one-time Windows Desktop shortcut for Exalt Eye."""
from __future__ import annotations

import base64
import subprocess
import sys
import threading
from pathlib import Path


def _ps_literal(value: str | Path) -> str:
    """Return a PowerShell single-quoted literal."""
    return "'" + str(value).replace("'", "''") + "'"


def _shortcut_script(icon: Path | None = None) -> str:
    frozen = bool(getattr(sys, "frozen", False))
    target = Path(sys.executable).resolve()
    app_dir = target.parent if frozen else Path(__file__).resolve().parent
    arguments = "" if frozen else f'"{Path(sys.argv[0]).resolve()}"'
    icon_path = Path(icon).resolve() if icon and Path(icon).is_file() else target
    link_name = "Exalt Eye.lnk"
    return "\n".join((
        "$ErrorActionPreference = 'Stop'",
        "$desktop = [Environment]::GetFolderPath('Desktop')",
        "if ([string]::IsNullOrWhiteSpace($desktop)) { throw 'Windows Desktop folder was not found.' }",
        f"$linkPath = Join-Path $desktop {_ps_literal(link_name)}",
        f"$targetPath = {_ps_literal(target)}",
        f"$workingDirectory = {_ps_literal(app_dir)}",
        f"$arguments = {_ps_literal(arguments)}",
        f"$iconPath = {_ps_literal(str(icon_path) + ',0')}",
        "$shell = New-Object -ComObject WScript.Shell",
        "if (Test-Path -LiteralPath $linkPath) {",
        "  $existing = $shell.CreateShortcut($linkPath)",
        "  if ($existing.TargetPath -ieq $targetPath -and $existing.Arguments -eq $arguments) { exit 0 }",
        "  throw 'An existing Exalt Eye.lnk points to a different target; it was not overwritten.'",
        "}",
        "$shortcut = $shell.CreateShortcut($linkPath)",
        "$shortcut.TargetPath = $targetPath",
        "$shortcut.Arguments = $arguments",
        "$shortcut.WorkingDirectory = $workingDirectory",
        "$shortcut.Description = 'Exalt Eye - Path of Exile 2 price overlay'",
        "$shortcut.IconLocation = $iconPath",
        "$shortcut.Save()",
        "if (!(Test-Path -LiteralPath $linkPath)) { throw 'Shortcut creation did not produce a link.' }",
    ))


def _create_shortcut(icon: Path | None = None) -> bool:
    if sys.platform != "win32":
        return False
    script = _shortcut_script(icon)
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    try:
        result = subprocess.run(
            [
                "powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive",
                "-STA", "-ExecutionPolicy", "Bypass", "-EncodedCommand",
                encoded,
            ],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"[shortcut] could not create Desktop shortcut: {exc}")
        return False
    if result.returncode:
        detail = (result.stderr or result.stdout or "PowerShell returned an error").strip()
        print(f"[shortcut] could not create Desktop shortcut: {detail}")
        return False
    print("[shortcut] Desktop shortcut is ready")
    return True


def ensure_async(config: dict, callback=None, icon: Path | None = None):
    """Create the shortcut in the background, once per installation."""
    if sys.platform != "win32" or config.get("desktop_shortcut_created"):
        return None

    def worker():
        try:
            if _create_shortcut(icon) and callable(callback):
                callback()
        except Exception as exc:  # noqa: BLE001 - shortcut must not block startup
            print(f"[shortcut] shortcut creation failed: {exc!r}")

    thread = threading.Thread(target=worker, name="desktop-shortcut", daemon=True)
    thread.start()
    return thread
