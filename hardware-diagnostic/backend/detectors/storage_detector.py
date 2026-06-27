"""Storage detection: psutil for partitions + smartmontools/WMI for health."""
from __future__ import annotations

import platform
import re
import subprocess
from dataclasses import dataclass, field


@dataclass
class StorageInfo:
    device: str = ""
    model: str = ""
    brand: str = ""
    storage_type: str = ""     # HDD / SSD_SATA / NVMe_Gen3 / NVMe_Gen4 / NVMe_Gen5
    capacity_gb: float = 0.0
    used_gb: float = 0.0
    free_gb: float = 0.0
    usage_percent: float = 0.0
    form_factor: str = ""      # 2.5" / 3.5" / M.2 2280
    interface: str = ""        # SATA III / PCIe 4.0 x4
    seq_read_mbps: int = 0
    seq_write_mbps: int = 0
    health_status: str = "Unknown"   # OK / Warning / Critical / Unknown
    temperature_c: int | None = None
    power_on_hours: int | None = None
    reallocated_sectors: int = 0
    raw: dict = field(default_factory=dict)


def detect() -> list[StorageInfo]:
    import psutil
    disks: list[StorageInfo] = []
    seen_devices: set[str] = set()

    for part in psutil.disk_partitions(all=False):
        device = part.device
        if device in seen_devices:
            continue
        seen_devices.add(device)

        try:
            usage = psutil.disk_usage(part.mountpoint)
        except PermissionError:
            continue

        info = StorageInfo(
            device=device,
            capacity_gb=round(usage.total / 1024**3, 1),
            used_gb=round(usage.used / 1024**3, 1),
            free_gb=round(usage.free / 1024**3, 1),
            usage_percent=usage.percent,
        )
        disks.append(info)

    # Enrich with model / type info
    os_name = platform.system()
    if os_name == "Windows":
        _enrich_windows(disks)
    elif os_name == "Linux":
        _enrich_linux(disks)
    elif os_name == "Darwin":
        _enrich_macos(disks)

    # Attempt SMART health on all disks
    for disk in disks:
        _get_smart(disk)

    return disks


# ── Windows ───────────────────────────────────────────────────────────────

def _enrich_windows(disks: list[StorageInfo]) -> None:
    try:
        import wmi  # type: ignore[import]
        c = wmi.WMI()
        wmi_disks = {d.DeviceID: d for d in c.Win32_DiskDrive()}
        for disk in disks:
            dev_id = disk.device.replace("\\", "").replace(":", "")
            for wmi_dev in wmi_disks.values():
                if wmi_dev.MediaType:
                    disk.model = (wmi_dev.Model or "").strip()
                    disk.brand = _infer_brand(disk.model)
                    disk.storage_type = _classify_type_windows(wmi_dev.MediaType, disk.model)
                    disk.interface = _classify_interface(disk.model, wmi_dev.InterfaceType or "")
    except ImportError:
        _enrich_windows_cmd(disks)


def _enrich_windows_cmd(disks: list[StorageInfo]) -> None:
    try:
        out = subprocess.check_output(
            ["wmic", "diskdrive", "get", "Model,MediaType,InterfaceType", "/value"],
            text=True, timeout=5,
        )
        model = media = iface = ""
        for line in out.splitlines():
            if "=" not in line:
                if model and disks:
                    disks[0].model = model
                    disks[0].brand = _infer_brand(model)
                    disks[0].storage_type = _classify_type_windows(media, model)
                    disks[0].interface = _classify_interface(model, iface)
                model = media = iface = ""
                continue
            k, _, v = line.partition("=")
            k, v = k.strip(), v.strip()
            if k == "Model":
                model = v
            elif k == "MediaType":
                media = v
            elif k == "InterfaceType":
                iface = v
    except Exception:
        pass


def _classify_type_windows(media_type: str, model: str) -> str:
    media_lower = (media_type or "").lower()
    if "fixed" in media_lower:
        return _classify_by_model_name(model)
    if "removable" in media_lower:
        return "USB"
    return _classify_by_model_name(model)


# ── Linux ─────────────────────────────────────────────────────────────────

def _enrich_linux(disks: list[StorageInfo]) -> None:
    try:
        import json
        out = subprocess.check_output(["lsblk", "-J", "-o", "NAME,MODEL,ROTA,TRAN,SIZE,TYPE"],
                                      text=True, timeout=5)
        data = json.loads(out)
        for dev in data.get("blockdevices", []):
            if dev.get("type") != "disk":
                continue
            for disk in disks:
                if dev.get("name", "") in disk.device:
                    disk.model = (dev.get("model") or "").strip()
                    disk.brand = _infer_brand(disk.model)
                    rota = dev.get("rota", "1")
                    tran = dev.get("tran", "")
                    if tran == "nvme":
                        disk.storage_type = "NVMe_Gen4"
                        disk.interface = "PCIe NVMe"
                        disk.form_factor = "M.2 2280"
                    elif rota == "0":
                        disk.storage_type = "SSD_SATA"
                        disk.interface = "SATA III"
                    else:
                        disk.storage_type = "HDD"
                        disk.interface = "SATA III"
    except Exception:
        pass


# ── macOS ─────────────────────────────────────────────────────────────────

def _enrich_macos(disks: list[StorageInfo]) -> None:
    try:
        import json
        out = subprocess.check_output(
            ["system_profiler", "SPStorageDataType", "-json"],
            text=True, timeout=10,
        )
        data = json.loads(out)
        for item in data.get("SPStorageDataType", []):
            for disk in disks:
                if item.get("bsd_name", "") in disk.device:
                    disk.model = item.get("device_model", "").strip()
                    disk.brand = _infer_brand(disk.model)
                    medium = item.get("spstorage_solid_state", "no")
                    disk.storage_type = "SSD_SATA" if medium == "yes" else "HDD"
    except Exception:
        pass


# ── SMART (cross-platform via smartctl) ───────────────────────────────────

def _get_smart(disk: StorageInfo) -> None:
    device = disk.device
    if platform.system() == "Windows":
        device = device.replace("\\Device\\Harddisk", "\\\\.\\PhysicalDrive").rstrip("\\Partition0")

    try:
        out = subprocess.check_output(
            ["smartctl", "-A", "-H", device], text=True, timeout=8,
            stderr=subprocess.DEVNULL,
        )
        _parse_smart_output(disk, out)
    except (FileNotFoundError, subprocess.TimeoutExpired, subprocess.CalledProcessError):
        pass


def _parse_smart_output(disk: StorageInfo, output: str) -> None:
    health_match = re.search(r"SMART overall-health.*?:\s+(\w+)", output)
    if health_match:
        status = health_match.group(1).upper()
        disk.health_status = "OK" if status == "PASSED" else "Critical"

    for line in output.splitlines():
        if "190 Airflow_Temperature" in line or "194 Temperature" in line:
            parts = line.split()
            if len(parts) >= 10:
                try:
                    disk.temperature_c = int(parts[9])
                except ValueError:
                    pass
        elif "9 Power_On_Hours" in line:
            parts = line.split()
            if len(parts) >= 10:
                try:
                    disk.power_on_hours = int(parts[9])
                except ValueError:
                    pass
        elif "5 Reallocated_Sector" in line:
            parts = line.split()
            if len(parts) >= 10:
                try:
                    disk.reallocated_sectors = int(parts[9])
                    if disk.reallocated_sectors > 0:
                        disk.health_status = "Warning"
                    if disk.reallocated_sectors > 50:
                        disk.health_status = "Critical"
                except ValueError:
                    pass


# ── Helpers ───────────────────────────────────────────────────────────────

def _infer_brand(model: str) -> str:
    model_l = model.lower()
    brands = {
        "samsung": "Samsung", "seagate": "Seagate", "western digital": "WD",
        "wd": "WD", "toshiba": "Toshiba", "sandisk": "SanDisk",
        "kingston": "Kingston", "crucial": "Crucial", "hgst": "HGST",
        "micron": "Micron", "sk hynix": "SK Hynix", "intel": "Intel",
        "transcend": "Transcend", "adata": "ADATA", "corsair": "Corsair",
        "sabrent": "Sabrent", "teamgroup": "TeamGroup",
    }
    for key, brand in brands.items():
        if key in model_l:
            return brand
    return "Unknown"


def _classify_by_model_name(model: str) -> str:
    model_l = model.lower()
    if "nvme" in model_l or "m.2" in model_l or "pcie" in model_l:
        return "NVMe_Gen4"
    if "ssd" in model_l:
        return "SSD_SATA"
    return "HDD"


def _classify_interface(model: str, iface_type: str) -> str:
    model_l = model.lower()
    if "nvme" in model_l:
        return "PCIe NVMe"
    if "sata" in iface_type.lower() or "ssd" in model_l:
        return "SATA III"
    if "scsi" in iface_type.lower():
        return "SCSI"
    return "SATA III"
