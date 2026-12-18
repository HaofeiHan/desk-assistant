"""Read live system info. Everything is optional: missing values come back as None."""
import os
import shutil
import socket
import subprocess
import time

_NET = {"ts": 0, "ok": False}


def _read(path):
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read().strip()
    except OSError:
        return None


def _run(cmd, timeout=1.5):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip() if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def online(ttl=15):
    """Cheap connectivity check (TCP to a public resolver), cached."""
    if time.time() - _NET["ts"] < ttl:
        return _NET["ok"]
    ok = False
    try:
        socket.create_connection(("1.1.1.1", 443), timeout=1.5).close()
        ok = True
    except OSError:
        ok = False
    _NET.update(ts=time.time(), ok=ok)
    return ok


def _ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return None


def _mem():
    txt = _read("/proc/meminfo")
    if not txt:
        return None, None
    vals = {}
    for line in txt.splitlines():
        k, _, v = line.partition(":")
        parts = v.split()
        if parts and parts[0].isdigit():
            vals[k] = int(parts[0]) * 1024
    return vals.get("MemTotal"), vals.get("MemAvailable")


def snapshot():
    t = _read("/sys/class/thermal/thermal_zone0/temp")
    temp = round(int(t) / 1000.0, 1) if t and t.lstrip("-").isdigit() else None
    try:
        load = round(os.getloadavg()[0], 2)
    except (OSError, AttributeError):
        load = None
    cores = os.cpu_count() or 1
    total, avail = _mem()
    up = _read("/proc/uptime")
    uptime = int(float(up.split()[0])) if up else None
    try:
        du = shutil.disk_usage("/")
        disk = {"total": du.total, "free": du.free}
    except OSError:
        disk = None
    model = _read("/proc/device-tree/model")
    ssid = _run(["iwgetid", "-r"])
    power = None
    th = _run(["vcgencmd", "get_throttled"])
    if th and "=" in th:
        try:
            v = int(th.split("=", 1)[1], 16)
            power = {"under_voltage_now": bool(v & 0x1), "under_voltage_seen": bool(v & 0x10000),
                     "throttled_now": bool(v & 0x4), "raw": th.split("=", 1)[1]}
        except ValueError:
            power = None
    return {
        "model": (model or "").replace("\x00", "") or None,
        "hostname": socket.gethostname(),
        "ip": _ip(),
        "ssid": ssid,
        "online": online(),
        "temp_c": temp,
        "load1": load,
        "cpu_pct": round(min(100.0, load / cores * 100)) if load is not None else None,
        "mem_total": total,
        "mem_avail": avail,
        "uptime_s": uptime,
        "disk": disk,
        "power": power,
    }
