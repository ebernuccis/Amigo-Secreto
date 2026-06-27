"""RAM detection: psutil for capacity, WMI/dmidecode for type and speed."""
from __future__ import annotations

import platform
import subprocess
from dataclasses import dataclass, field


@dataclass
class RAMModuleInfo:
    slot: str = ""
    capacity_gb: float = 0.0
    ddr_type: str = ""       # DDR3 / DDR4 / DDR5
    speed_mhz: int = 0
    manufacturer: str = ""
    part_number: str = ""
    configured_voltage: float = 0.0


@dataclass
class RAMInfo:
    total_gb: float = 0.0
    available_gb: float = 0.0
    used_gb: float = 0.0
    usage_percent: float = 0.0
    modules: list[RAMModuleInfo] = field(default_factory=list)
    ddr_type: str = ""       # dominant type
    speed_mhz: int = 0
    total_modules: int = 0
    dual_channel: bool = False
    raw: dict = field(default_factory=dict)


def detect() -> RAMInfo:
    import psutil
    vm = psutil.virtual_memory()
    info = RAMInfo(
        total_gb=round(vm.total / 1024**3, 1),
        available_gb=round(vm.available / 1024**3, 1),
        used_gb=round(vm.used / 1024**3, 1),
        usage_percent=vm.percent,
    )

    os_name = platform.system()
    if os_name == "Windows":
        _fill_from_wmi(info)
    elif os_name == "Linux":
        _fill_from_dmidecode(info)
    elif os_name == "Darwin":
        _fill_from_system_profiler(info)

    info.total_modules = len(info.modules)
    if info.modules:
        info.ddr_type = _dominant(m.ddr_type for m in info.modules)
        speeds = [m.speed_mhz for m in info.modules if m.speed_mhz]
        info.speed_mhz = max(speeds) if speeds else 0
        info.dual_channel = info.total_modules >= 2

    return info


# ── Windows: WMI ──────────────────────────────────────────────────────────

def _fill_from_wmi(info: RAMInfo) -> None:
    try:
        import wmi  # type: ignore[import]
        c = wmi.WMI()
        for stick in c.Win32_PhysicalMemory():
            cap_gb = round(int(stick.Capacity or 0) / 1024**3, 1)
            speed = int(stick.Speed or 0)
            mem_type = _wmi_memory_type(int(stick.SMBIOSMemoryType or 0))
            info.modules.append(RAMModuleInfo(
                slot=stick.DeviceLocator or "",
                capacity_gb=cap_gb,
                ddr_type=mem_type,
                speed_mhz=speed,
                manufacturer=(stick.Manufacturer or "").strip(),
                part_number=(stick.PartNumber or "").strip(),
                configured_voltage=round(int(stick.ConfiguredVoltage or 0) / 1000, 2),
            ))
    except ImportError:
        _fill_from_wmic_cmd(info)


def _fill_from_wmic_cmd(info: RAMInfo) -> None:
    try:
        out = subprocess.check_output(
            ["wmic", "memorychip", "get",
             "Capacity,Speed,DeviceLocator,SMBIOSMemoryType,Manufacturer", "/value"],
            text=True, timeout=5,
        )
        mod = RAMModuleInfo()
        for line in out.splitlines():
            if "=" not in line:
                if mod.capacity_gb:
                    info.modules.append(mod)
                    mod = RAMModuleInfo()
                continue
            k, _, v = line.partition("=")
            k, v = k.strip(), v.strip()
            if k == "Capacity" and v:
                mod.capacity_gb = round(int(v) / 1024**3, 1)
            elif k == "Speed" and v:
                mod.speed_mhz = int(v)
            elif k == "DeviceLocator":
                mod.slot = v
            elif k == "SMBIOSMemoryType" and v:
                mod.ddr_type = _wmi_memory_type(int(v))
            elif k == "Manufacturer":
                mod.manufacturer = v
        if mod.capacity_gb:
            info.modules.append(mod)
    except Exception:
        pass


def _wmi_memory_type(code: int) -> str:
    return {24: "DDR3", 26: "DDR4", 34: "DDR5"}.get(code, "DDR4")


# ── Linux: dmidecode ──────────────────────────────────────────────────────

def _fill_from_dmidecode(info: RAMInfo) -> None:
    try:
        out = subprocess.check_output(
            ["dmidecode", "-t", "memory"], text=True, timeout=5
        )
    except Exception:
        return

    mod = RAMModuleInfo()
    in_device = False

    for line in out.splitlines():
        stripped = line.strip()
        if stripped.startswith("Memory Device"):
            if mod.capacity_gb:
                info.modules.append(mod)
            mod = RAMModuleInfo()
            in_device = True
            continue

        if not in_device:
            continue

        if stripped.startswith("Locator:") and "Bank" not in stripped:
            mod.slot = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("Size:"):
            size_str = stripped.split(":", 1)[1].strip()
            if "No Module" not in size_str and size_str != "Unknown":
                parts = size_str.split()
                val = int(parts[0])
                unit = parts[1] if len(parts) > 1 else "MB"
                mod.capacity_gb = round(val / 1024 if unit == "MB" else val, 1)
        elif stripped.startswith("Type:") and "DDR" in stripped:
            mod.ddr_type = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("Speed:"):
            speed_str = stripped.split(":", 1)[1].strip()
            if "MT/s" in speed_str:
                mod.speed_mhz = int(speed_str.replace(" MT/s", ""))
        elif stripped.startswith("Manufacturer:"):
            mod.manufacturer = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("Part Number:"):
            mod.part_number = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("Configured Voltage:"):
            v_str = stripped.split(":", 1)[1].strip().replace(" V", "")
            try:
                mod.configured_voltage = float(v_str)
            except ValueError:
                pass

    if mod.capacity_gb:
        info.modules.append(mod)


# ── macOS: system_profiler ───────────────────────────────────────────────

def _fill_from_system_profiler(info: RAMInfo) -> None:
    try:
        import json
        out = subprocess.check_output(
            ["system_profiler", "SPMemoryDataType", "-json"],
            text=True, timeout=10,
        )
        data = json.loads(out)
        for item in data.get("SPMemoryDataType", []):
            for bank in item.get("_items", []):
                size_str = bank.get("dimm_size", "0 GB")
                cap_gb = _parse_size_gb(size_str)
                speed_str = bank.get("dimm_speed", "0 MHz").replace(" MHz", "")
                mod = RAMModuleInfo(
                    slot=bank.get("_name", ""),
                    capacity_gb=cap_gb,
                    ddr_type=bank.get("dimm_type", ""),
                    speed_mhz=int(speed_str) if speed_str.isdigit() else 0,
                    manufacturer=bank.get("dimm_manufacturer", ""),
                    part_number=bank.get("dimm_part_number", ""),
                )
                if cap_gb:
                    info.modules.append(mod)
    except Exception:
        pass


def _parse_size_gb(size_str: str) -> float:
    import re
    m = re.search(r"(\d+)\s*(MB|GB|TB)", size_str, re.IGNORECASE)
    if not m:
        return 0.0
    val = float(m.group(1))
    unit = m.group(2).upper()
    return round(val / 1024 if unit == "MB" else val * 1024 if unit == "TB" else val, 1)


def _dominant(iterable) -> str:
    from collections import Counter
    items = list(iterable)
    if not items:
        return ""
    return Counter(items).most_common(1)[0][0]
