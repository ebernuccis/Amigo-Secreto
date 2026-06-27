"""CPU detection: cross-platform via cpuinfo + psutil, enriched on Windows via WMI."""
from __future__ import annotations

import platform
import subprocess
from dataclasses import dataclass, field

import psutil


@dataclass
class CPUInfo:
    brand: str = ""
    model: str = ""
    socket: str = "Unknown"
    cores_physical: int = 0
    cores_logical: int = 0
    base_clock_ghz: float = 0.0
    boost_clock_ghz: float = 0.0
    current_freq_ghz: float = 0.0
    usage_percent: float = 0.0
    tdp_watts: int = 0
    l1_cache_kb: int = 0
    l2_cache_mb: float = 0.0
    l3_cache_mb: float = 0.0
    architecture: str = ""
    generation: str = ""
    tier: str = "unknown"
    benchmark_score: int | None = None
    raw: dict = field(default_factory=dict)


def detect() -> CPUInfo:
    info = CPUInfo()
    _fill_from_psutil(info)

    os_name = platform.system()
    if os_name == "Windows":
        _fill_from_wmi(info)
    elif os_name == "Linux":
        _fill_from_proc(info)
    elif os_name == "Darwin":
        _fill_from_sysctl(info)

    _infer_generation(info)
    return info


# ── psutil (cross-platform) ────────────────────────────────────────────────

def _fill_from_psutil(info: CPUInfo) -> None:
    info.cores_physical = psutil.cpu_count(logical=False) or 0
    info.cores_logical = psutil.cpu_count(logical=True) or 0
    info.usage_percent = psutil.cpu_percent(interval=0.5)

    freq = psutil.cpu_freq()
    if freq:
        info.current_freq_ghz = round(freq.current / 1000, 2)
        info.base_clock_ghz = round(freq.min / 1000, 2) if freq.min else 0.0
        info.boost_clock_ghz = round(freq.max / 1000, 2) if freq.max else 0.0


# ── Windows: WMI ──────────────────────────────────────────────────────────

def _fill_from_wmi(info: CPUInfo) -> None:
    try:
        import wmi  # type: ignore[import]
        c = wmi.WMI()
        for cpu in c.Win32_Processor():
            info.model = cpu.Name.strip()
            info.brand = "Intel" if "Intel" in info.model else "AMD"
            info.socket = cpu.SocketDesignation or "Unknown"
            info.l2_cache_mb = round((cpu.L2CacheSize or 0) / 1024, 1)
            info.l3_cache_mb = round((cpu.L3CacheSize or 0) / 1024, 1)
            info.architecture = cpu.Architecture or ""
            info.raw["wmi"] = {
                "Name": cpu.Name,
                "Socket": cpu.SocketDesignation,
                "MaxClockSpeed": cpu.MaxClockSpeed,
            }
            break
    except ImportError:
        _fill_from_wmic_cmd(info)


def _fill_from_wmic_cmd(info: CPUInfo) -> None:
    try:
        out = subprocess.check_output(
            ["wmic", "cpu", "get", "Name,SocketDesignation,L2CacheSize,L3CacheSize", "/value"],
            text=True, timeout=5,
        )
        for line in out.splitlines():
            if "=" not in line:
                continue
            k, _, v = line.partition("=")
            k, v = k.strip(), v.strip()
            if k == "Name":
                info.model = v
                info.brand = "Intel" if "Intel" in v else "AMD"
            elif k == "SocketDesignation":
                info.socket = v
            elif k == "L2CacheSize" and v:
                info.l2_cache_mb = round(int(v) / 1024, 1)
            elif k == "L3CacheSize" and v:
                info.l3_cache_mb = round(int(v) / 1024, 1)
    except Exception:
        pass


# ── Linux: /proc/cpuinfo ──────────────────────────────────────────────────

def _fill_from_proc(info: CPUInfo) -> None:
    try:
        with open("/proc/cpuinfo") as f:
            content = f.read()
        for line in content.splitlines():
            if line.startswith("model name") and not info.model:
                info.model = line.split(":", 1)[1].strip()
                info.brand = "Intel" if "Intel" in info.model else "AMD"
            elif line.startswith("cpu MHz") and not info.current_freq_ghz:
                info.current_freq_ghz = round(float(line.split(":")[1].strip()) / 1000, 2)
            elif line.startswith("cache size") and not info.l3_cache_mb:
                size_kb = int(line.split(":")[1].strip().replace(" KB", ""))
                info.l3_cache_mb = round(size_kb / 1024, 1)
    except Exception:
        pass

    # dmidecode for socket (requires root)
    try:
        out = subprocess.check_output(
            ["dmidecode", "-t", "processor"], text=True, timeout=5
        )
        for line in out.splitlines():
            stripped = line.strip()
            if stripped.startswith("Socket Designation:") and not info.socket:
                info.socket = stripped.split(":", 1)[1].strip()
            elif stripped.startswith("Max Speed:") and not info.boost_clock_ghz:
                speed_str = stripped.split(":", 1)[1].strip()
                if "MHz" in speed_str:
                    info.boost_clock_ghz = round(int(speed_str.replace(" MHz", "")) / 1000, 2)
    except Exception:
        pass


# ── macOS: sysctl ──────────────────────────────────────────────────────────

def _fill_from_sysctl(info: CPUInfo) -> None:
    def _sysctl(key: str) -> str:
        try:
            return subprocess.check_output(
                ["sysctl", "-n", key], text=True, timeout=3
            ).strip()
        except Exception:
            return ""

    info.model = _sysctl("machdep.cpu.brand_string")
    info.brand = "Intel" if "Intel" in info.model else "Apple"
    info.l2_cache_mb = round(int(_sysctl("hw.l2cachesize") or 0) / 1024 / 1024, 1)
    info.l3_cache_mb = round(int(_sysctl("hw.l3cachesize") or 0) / 1024 / 1024, 1)


# ── Generation inference ──────────────────────────────────────────────────

_INTEL_GEN_MAP = {
    "14": "Raptor Lake Refresh", "13": "Raptor Lake",
    "12": "Alder Lake", "11": "Rocket Lake",
    "10": "Comet Lake / Ice Lake", "9": "Coffee Lake Refresh",
    "8": "Coffee Lake",
}

_AMD_ZEN_MAP = {
    "9": "Zen 4", "7": "Zen 3", "5": "Zen 2",
    "3": "Zen+", "2": "Zen",
}


def _infer_generation(info: CPUInfo) -> None:
    model = info.model
    if not model:
        return

    if info.brand == "Intel":
        import re
        m = re.search(r"i[3579]-(\d{4,5})", model)
        if m:
            prefix = m.group(1)[:2]
            info.generation = _INTEL_GEN_MAP.get(prefix, f"{prefix}xx series")
        elif "Core Ultra" in model:
            info.generation = "Meteor Lake / Arrow Lake"
    elif info.brand == "AMD":
        import re
        m = re.search(r"Ryzen\s+[3579]\s+(\d{4})", model)
        if m:
            prefix = m.group(1)[0]
            info.generation = _AMD_ZEN_MAP.get(prefix, "Unknown Zen")
        elif "EPYC" in model:
            info.generation = "EPYC Server"
    elif info.brand == "Apple":
        if "M3" in model:
            info.generation = "Apple Silicon M3"
        elif "M2" in model:
            info.generation = "Apple Silicon M2"
        elif "M1" in model:
            info.generation = "Apple Silicon M1"
