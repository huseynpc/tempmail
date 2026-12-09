import hashlib
import os
import platform
import subprocess
from typing import Dict, Optional


def _norm(val: Optional[str]) -> str:
    if not val:
        return ""
    cleaned = " ".join(str(val).strip().upper().split())
    if cleaned in ("", "NONE", "NULL", "UNKNOWN", "TO BE FILLED BY O.E.M.", "DEFAULT STRING", "NOT SPECIFIED"):
        return ""
    return cleaned


def _run_ps(command: str, timeout: int = 4) -> str:
    if os.name != "nt":
        return ""
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode == 0:
            return proc.stdout.strip()
    except Exception:
        return ""
    return ""


def _read_machine_guid() -> str:
    if os.name != "nt":
        return ""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as key:
            val, _ = winreg.QueryValueEx(key, "MachineGuid")
            return _norm(val)
    except Exception:
        return ""


def collect_hardware_signals() -> Dict[str, str]:
    signals: Dict[str, str] = {
        "machine_guid": _read_machine_guid(),
        "system_uuid": "",
        "board_serial": "",
        "bios_serial": "",
        "disk_serial": "",
    }
    if os.name != "nt":
        return signals

    signals["system_uuid"] = _norm(
        _run_ps("(Get-CimInstance -ClassName Win32_ComputerSystemProduct -ErrorAction SilentlyContinue).UUID")
    )
    signals["board_serial"] = _norm(
        _run_ps("(Get-CimInstance -ClassName Win32_BaseBoard -ErrorAction SilentlyContinue).SerialNumber")
    )
    signals["bios_serial"] = _norm(
        _run_ps("(Get-CimInstance -ClassName Win32_BIOS -ErrorAction SilentlyContinue).SerialNumber")
    )
    disk_raw = _run_ps(
        "(Get-CimInstance -ClassName Win32_DiskDrive -ErrorAction SilentlyContinue | Select-Object -First 1).SerialNumber"
    )
    signals["disk_serial"] = _norm(disk_raw)
    return signals


def generate_hardware_fingerprint() -> str:
    signals = collect_hardware_signals()
    present = [f"{k}={v}" for k, v in sorted(signals.items()) if v]
    if not present:
        fallback = f"FALLBACK|{platform.node()}|{platform.machine()}|{platform.version()}"
        return hashlib.sha256(fallback.encode("utf-8")).hexdigest()
    payload = "|".join(present)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
