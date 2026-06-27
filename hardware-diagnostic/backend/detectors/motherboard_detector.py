"""Motherboard & PSU detection via WMI / dmidecode / system_profiler."""
from __future__ import annotations

import platform
import subprocess
from dataclasses import dataclass, field


@dataclass
class MotherboardInfo:
    brand: str = ""
    model: str = ""
    chipset: str = ""
    socket: str = ""
    form_factor: str = ""
    bios_version: str = ""
    bios_date: str = ""
    ram_slots_total: int = 0
    ram_slots_used: int = 0
    max_ram_gb: int = 0
    max_ram_speed_mhz: int = 0
    pcie_slots: list[dict] = field(default_factory=list)
    m2_slots: list[dict] = field(default_factory=list)
    sata_ports: int = 0
    serial_number: str = ""
    raw: dict = field(default_factory=dict)


@dataclass
class PSUInfo:
    brand: str = ""
    model: str = ""
    wattage: int = 0
    efficiency_cert: str = ""
    modular: str = ""
    raw: dict = field(default_factory=dict)


def detect_motherboard() -> MotherboardInfo:
    info = MotherboardInfo()
    os_name = platform.system()
    if os_name == "Windows":
        _mobo_windows(info)
    elif os_name == "Linux":
        _mobo_linux(info)
    elif os_name == "Darwin":
        _mobo_macos(info)
    return info


def detect_psu() -> PSUInfo | None:
    """PSU detection is best-effort — only reliable on some Windows configs."""
    os_name = platform.system()
    if os_name == "Windows":
        return _psu_windows()
    return None


# ── Windows ───────────────────────────────────────────────────────────────

def _mobo_windows(info: MotherboardInfo) -> None:
    try:
        import wmi  # type: ignore[import]
        c = wmi.WMI()
        for board in c.Win32_BaseBoard():
            info.brand = (board.Manufacturer or "").strip()
            info.model = (board.Product or "").strip()
            info.serial_number = (board.SerialNumber or "").strip()
            break
        for bios in c.Win32_BIOS():
            info.bios_version = (bios.SMBIOSBIOSVersion or "").strip()
            info.bios_date = (bios.ReleaseDate or "").strip()
            break
        for proc in c.Win32_Processor():
            info.socket = (proc.SocketDesignation or "").strip()
            break
        _infer_chipset_from_model(info)
    except ImportError:
        _mobo_windows_cmd(info)


def _mobo_windows_cmd(info: MotherboardInfo) -> None:
    try:
        out = subprocess.check_output(
            ["wmic", "baseboard", "get", "Manufacturer,Product,SerialNumber", "/value"],
            text=True, timeout=5,
        )
        for line in out.splitlines():
            if "=" not in line:
                continue
            k, _, v = line.partition("=")
            k, v = k.strip(), v.strip()
            if k == "Manufacturer":
                info.brand = v
            elif k == "Product":
                info.model = v
            elif k == "SerialNumber":
                info.serial_number = v
        _infer_chipset_from_model(info)
    except Exception:
        pass


def _psu_windows() -> PSUInfo | None:
    """Try to read PSU info from OHM or estimate from system TDP."""
    try:
        import wmi  # type: ignore[import]
        c = wmi.WMI(namespace=r"root\OpenHardwareMonitor")
        for sensor in c.Hardware():
            if "Power Supply" in (sensor.HardwareType or ""):
                return PSUInfo(model=sensor.Name or "Unknown PSU")
    except Exception:
        pass
    return None


# ── Linux ─────────────────────────────────────────────────────────────────

def _mobo_linux(info: MotherboardInfo) -> None:
    try:
        out = subprocess.check_output(
            ["dmidecode", "-t", "baseboard", "-t", "bios", "-t", "processor"],
            text=True, timeout=5,
        )
    except Exception:
        return

    section = ""
    for line in out.splitlines():
        stripped = line.strip()
        if stripped.startswith("Base Board Information"):
            section = "board"
        elif stripped.startswith("BIOS Information"):
            section = "bios"
        elif stripped.startswith("Processor Information"):
            section = "cpu"

        if section == "board":
            if stripped.startswith("Manufacturer:"):
                info.brand = stripped.split(":", 1)[1].strip()
            elif stripped.startswith("Product Name:"):
                info.model = stripped.split(":", 1)[1].strip()
            elif stripped.startswith("Serial Number:"):
                info.serial_number = stripped.split(":", 1)[1].strip()
        elif section == "bios":
            if stripped.startswith("Version:"):
                info.bios_version = stripped.split(":", 1)[1].strip()
            elif stripped.startswith("Release Date:"):
                info.bios_date = stripped.split(":", 1)[1].strip()
        elif section == "cpu":
            if stripped.startswith("Socket Designation:") and not info.socket:
                info.socket = stripped.split(":", 1)[1].strip()

    _infer_chipset_from_model(info)


# ── macOS ─────────────────────────────────────────────────────────────────

def _mobo_macos(info: MotherboardInfo) -> None:
    try:
        import json
        out = subprocess.check_output(
            ["system_profiler", "SPHardwareDataType", "-json"],
            text=True, timeout=10,
        )
        data = json.loads(out)
        for item in data.get("SPHardwareDataType", []):
            info.model = item.get("machine_name", "")
            info.brand = "Apple"
            info.bios_version = item.get("boot_rom_version", "")
            info.serial_number = item.get("serial_number", "")
            break
    except Exception:
        pass


# ── Chipset inference ─────────────────────────────────────────────────────

_CHIPSET_KEYWORDS: list[tuple[str, str]] = [
    ("Z890", "Z890"), ("Z790", "Z790"), ("Z690", "Z690"),
    ("B760", "B760"), ("H770", "H770"),
    ("X670E", "X670E"), ("X670", "X670"), ("B650E", "B650E"), ("B650", "B650"),
    ("X570", "X570"), ("B550", "B550"), ("A520", "A520"),
    ("Z590", "Z590"), ("B560", "B560"), ("H510", "H510"),
]


def _infer_chipset_from_model(info: MotherboardInfo) -> None:
    model_upper = info.model.upper()
    for keyword, chipset in _CHIPSET_KEYWORDS:
        if keyword in model_upper:
            info.chipset = chipset
            break
