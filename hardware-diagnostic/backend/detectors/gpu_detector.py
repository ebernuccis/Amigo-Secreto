"""GPU detection: NVIDIA via pynvml, AMD/Intel via WMI/sysfs, fallback via subprocess."""
from __future__ import annotations

import platform
import subprocess
from dataclasses import dataclass, field


@dataclass
class GPUInfo:
    brand: str = ""
    model: str = ""
    vram_gb: float = 0.0
    vram_type: str = ""
    vram_used_gb: float = 0.0
    driver_version: str = ""
    current_temp_c: float | None = None
    fan_speed_pct: float | None = None
    gpu_usage_pct: float = 0.0
    power_draw_w: float | None = None
    tdp_watts: int = 0
    pcie_slot: str = ""
    tier: str = "unknown"
    benchmark_score: int | None = None
    raw: dict = field(default_factory=dict)


def detect() -> list[GPUInfo]:
    gpus: list[GPUInfo] = []

    nvidia_gpus = _detect_nvidia()
    gpus.extend(nvidia_gpus)

    if not gpus:
        os_name = platform.system()
        if os_name == "Windows":
            gpus.extend(_detect_via_wmi())
        elif os_name == "Linux":
            gpus.extend(_detect_via_sysfs())
        elif os_name == "Darwin":
            gpus.extend(_detect_via_system_profiler())

    return gpus if gpus else [GPUInfo(model="No dedicated GPU detected")]


# ── NVIDIA via pynvml ────────────────────────────────────────────────────

def _detect_nvidia() -> list[GPUInfo]:
    try:
        import pynvml  # type: ignore[import]
        pynvml.nvmlInit()
        count = pynvml.nvmlDeviceGetCount()
        gpus = []
        for i in range(count):
            handle = pynvml.nvmlDeviceGetHandleByIndex(i)
            name = pynvml.nvmlDeviceGetName(handle)
            if isinstance(name, bytes):
                name = name.decode()

            mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
            driver = pynvml.nvmlSystemGetDriverVersion()
            if isinstance(driver, bytes):
                driver = driver.decode()

            gpu = GPUInfo(
                brand="NVIDIA",
                model=name,
                vram_gb=round(mem.total / 1024**3, 1),
                vram_used_gb=round(mem.used / 1024**3, 1),
                driver_version=driver,
            )

            try:
                gpu.current_temp_c = pynvml.nvmlDeviceGetTemperature(
                    handle, pynvml.NVML_TEMPERATURE_GPU
                )
            except pynvml.NVMLError:
                pass

            try:
                util = pynvml.nvmlDeviceGetUtilizationRates(handle)
                gpu.gpu_usage_pct = util.gpu
            except pynvml.NVMLError:
                pass

            try:
                gpu.power_draw_w = pynvml.nvmlDeviceGetPowerUsage(handle) / 1000.0
            except pynvml.NVMLError:
                pass

            try:
                fan = pynvml.nvmlDeviceGetFanSpeed(handle)
                gpu.fan_speed_pct = float(fan)
            except pynvml.NVMLError:
                pass

            gpus.append(gpu)
        pynvml.nvmlShutdown()
        return gpus
    except (ImportError, Exception):
        return []


# ── Windows: WMI fallback ────────────────────────────────────────────────

def _detect_via_wmi() -> list[GPUInfo]:
    try:
        import wmi  # type: ignore[import]
        c = wmi.WMI()
        gpus = []
        for adapter in c.Win32_VideoController():
            brand = _infer_brand(adapter.Name or "")
            vram_bytes = int(adapter.AdapterRAM or 0)
            gpus.append(GPUInfo(
                brand=brand,
                model=(adapter.Name or "").strip(),
                vram_gb=round(vram_bytes / 1024**3, 1),
                driver_version=adapter.DriverVersion or "",
            ))
        return gpus
    except ImportError:
        return _detect_via_wmic_cmd()


def _detect_via_wmic_cmd() -> list[GPUInfo]:
    try:
        out = subprocess.check_output(
            ["wmic", "path", "win32_VideoController", "get",
             "Name,AdapterRAM,DriverVersion", "/value"],
            text=True, timeout=5,
        )
        gpu = GPUInfo()
        gpus = []
        for line in out.splitlines():
            if "=" not in line:
                if gpu.model:
                    gpus.append(gpu)
                    gpu = GPUInfo()
                continue
            k, _, v = line.partition("=")
            k, v = k.strip(), v.strip()
            if k == "Name":
                gpu.model = v
                gpu.brand = _infer_brand(v)
            elif k == "AdapterRAM" and v:
                gpu.vram_gb = round(int(v) / 1024**3, 1)
            elif k == "DriverVersion":
                gpu.driver_version = v
        if gpu.model:
            gpus.append(gpu)
        return gpus
    except Exception:
        return []


# ── Linux: /sys/class/drm ────────────────────────────────────────────────

def _detect_via_sysfs() -> list[GPUInfo]:
    import os
    gpus = []
    drm_path = "/sys/class/drm"
    if not os.path.exists(drm_path):
        return []

    seen = set()
    for entry in os.listdir(drm_path):
        if not entry.startswith("card") or "-" in entry:
            vendor_path = os.path.join(drm_path, entry, "device", "vendor")
            if os.path.exists(vendor_path):
                with open(vendor_path) as f:
                    vendor = f.read().strip()
                if vendor in seen:
                    continue
                seen.add(vendor)
                brand = {"0x10de": "NVIDIA", "0x1002": "AMD", "0x8086": "Intel"}.get(vendor, "Unknown")
                model = _read_sysfs_str(os.path.join(drm_path, entry, "device", "product_name")) or brand + " GPU"
                gpus.append(GPUInfo(brand=brand, model=model))

    return gpus


def _read_sysfs_str(path: str) -> str:
    try:
        with open(path) as f:
            return f.read().strip()
    except Exception:
        return ""


# ── macOS: system_profiler ───────────────────────────────────────────────

def _detect_via_system_profiler() -> list[GPUInfo]:
    try:
        import json
        out = subprocess.check_output(
            ["system_profiler", "SPDisplaysDataType", "-json"],
            text=True, timeout=10,
        )
        data = json.loads(out)
        gpus = []
        for display in data.get("SPDisplaysDataType", []):
            model = display.get("spdisplays_vendor", "") + " " + display.get("spdisplays_device-id", "")
            vram_str = display.get("spdisplays_vram", "0 MB")
            vram_gb = _parse_vram(vram_str)
            gpus.append(GPUInfo(
                brand=_infer_brand(model),
                model=display.get("sppci_model", model).strip(),
                vram_gb=vram_gb,
            ))
        return gpus
    except Exception:
        return []


def _parse_vram(vram_str: str) -> float:
    import re
    m = re.search(r"(\d+)\s*(MB|GB)", vram_str, re.IGNORECASE)
    if not m:
        return 0.0
    val = float(m.group(1))
    return round(val / 1024 if m.group(2).upper() == "MB" else val, 1)


def _infer_brand(name: str) -> str:
    name_lower = name.lower()
    if "nvidia" in name_lower or "geforce" in name_lower or "rtx" in name_lower or "gtx" in name_lower:
        return "NVIDIA"
    if "amd" in name_lower or "radeon" in name_lower or "rx " in name_lower:
        return "AMD"
    if "intel" in name_lower or "arc" in name_lower or "iris" in name_lower:
        return "Intel"
    if "apple" in name_lower:
        return "Apple"
    return "Unknown"
