"""Thermal monitoring: temperatures, fan speeds and voltages."""
from __future__ import annotations

import platform
import subprocess
from dataclasses import dataclass, field


@dataclass
class FanInfo:
    label: str = ""
    speed_rpm: int = 0


@dataclass
class ThermalInfo:
    cpu_temp_c: float | None = None
    cpu_avg_temp_c: float | None = None
    gpu_temps_c: list[float] = field(default_factory=list)
    fans: list[FanInfo] = field(default_factory=list)
    mobo_temp_c: float | None = None
    voltages: dict[str, float] = field(default_factory=dict)
    status: str = "OK"   # OK / Warning / Critical
    warnings: list[str] = field(default_factory=list)


# Thresholds
CPU_WARN_C = 80
CPU_CRIT_C = 95
GPU_WARN_C = 85
GPU_CRIT_C = 95


def detect() -> ThermalInfo:
    info = ThermalInfo()

    os_name = platform.system()
    if os_name == "Windows":
        _fill_windows(info)
    elif os_name == "Linux":
        _fill_linux(info)
    elif os_name == "Darwin":
        _fill_macos(info)

    _evaluate_status(info)
    return info


# ── Linux ─────────────────────────────────────────────────────────────────

def _fill_linux(info: ThermalInfo) -> None:
    try:
        import psutil
        sensors = psutil.sensors_temperatures()
        cpu_temps = []

        for chip, entries in sensors.items():
            for entry in entries:
                label_l = (entry.label or chip).lower()
                if any(k in label_l for k in ("core", "cpu", "package")):
                    cpu_temps.append(entry.current)
                elif "gpu" in label_l:
                    info.gpu_temps_c.append(entry.current)
                elif "mb" in label_l or "mobo" in label_l or "board" in label_l:
                    info.mobo_temp_c = entry.current

        if cpu_temps:
            info.cpu_temp_c = max(cpu_temps)
            info.cpu_avg_temp_c = round(sum(cpu_temps) / len(cpu_temps), 1)

        # Fan speeds
        try:
            fans = psutil.sensors_fans()
            for chip, entries in fans.items():
                for entry in entries:
                    info.fans.append(FanInfo(
                        label=entry.label or chip,
                        speed_rpm=entry.current,
                    ))
        except Exception:
            pass

        # Voltages (may not be available everywhere)
        try:
            volts = psutil.sensors_battery()
            if volts:
                info.voltages["battery_percent"] = volts.percent
        except Exception:
            pass

    except (ImportError, AttributeError):
        _fill_linux_sysfs(info)


def _fill_linux_sysfs(info: ThermalInfo) -> None:
    import os
    hwmon_base = "/sys/class/hwmon"
    if not os.path.exists(hwmon_base):
        return

    cpu_temps = []
    for hwmon in sorted(os.listdir(hwmon_base)):
        hwmon_path = os.path.join(hwmon_base, hwmon)
        name_path = os.path.join(hwmon_path, "name")
        name = _read_str(name_path).lower()

        for i in range(1, 20):
            temp_path = os.path.join(hwmon_path, f"temp{i}_input")
            label_path = os.path.join(hwmon_path, f"temp{i}_label")
            if not os.path.exists(temp_path):
                break
            raw = _read_str(temp_path)
            if not raw.isdigit():
                continue
            temp_c = int(raw) / 1000.0
            label = _read_str(label_path).lower()

            if "coretemp" in name or "k10temp" in name or "cpu" in label or "core" in label:
                cpu_temps.append(temp_c)
            elif "gpu" in name or "gpu" in label:
                info.gpu_temps_c.append(temp_c)

        for i in range(1, 10):
            fan_path = os.path.join(hwmon_path, f"fan{i}_input")
            label_path = os.path.join(hwmon_path, f"fan{i}_label")
            if not os.path.exists(fan_path):
                break
            rpm = _read_str(fan_path)
            if rpm.isdigit():
                label = _read_str(label_path) or f"{name} Fan {i}"
                info.fans.append(FanInfo(label=label, speed_rpm=int(rpm)))

    if cpu_temps:
        info.cpu_temp_c = max(cpu_temps)
        info.cpu_avg_temp_c = round(sum(cpu_temps) / len(cpu_temps), 1)


def _read_str(path: str) -> str:
    try:
        with open(path) as f:
            return f.read().strip()
    except Exception:
        return ""


# ── Windows ───────────────────────────────────────────────────────────────

def _fill_windows(info: ThermalInfo) -> None:
    # pynvml covers GPU temps (already done in gpu_detector)
    # For CPU, try OpenHardwareMonitor WMI bridge
    try:
        import wmi  # type: ignore[import]
        c = wmi.WMI(namespace=r"root\OpenHardwareMonitor")
        cpu_temps = []
        for sensor in c.Sensor():
            s_type = sensor.SensorType
            s_name = (sensor.Name or "").lower()
            val = float(sensor.Value or 0)
            if s_type == "Temperature":
                if "cpu" in s_name or "core" in s_name:
                    cpu_temps.append(val)
                elif "gpu" in s_name:
                    info.gpu_temps_c.append(val)
                elif "motherboard" in s_name or "mb" in s_name:
                    info.mobo_temp_c = val
            elif s_type == "Fan":
                info.fans.append(FanInfo(label=sensor.Name, speed_rpm=int(val)))
            elif s_type == "Voltage":
                info.voltages[sensor.Name] = val
        if cpu_temps:
            info.cpu_temp_c = max(cpu_temps)
            info.cpu_avg_temp_c = round(sum(cpu_temps) / len(cpu_temps), 1)
    except Exception:
        pass


# ── macOS ─────────────────────────────────────────────────────────────────

def _fill_macos(info: ThermalInfo) -> None:
    try:
        out = subprocess.check_output(
            ["sudo", "powermetrics", "-n", "1", "--samplers", "thermal", "-i", "500"],
            text=True, timeout=8, stderr=subprocess.DEVNULL,
        )
        import re
        cpu_match = re.search(r"CPU die temperature:\s+([\d.]+)", out)
        if cpu_match:
            info.cpu_temp_c = float(cpu_match.group(1))
            info.cpu_avg_temp_c = info.cpu_temp_c
        gpu_match = re.search(r"GPU die temperature:\s+([\d.]+)", out)
        if gpu_match:
            info.gpu_temps_c.append(float(gpu_match.group(1)))
    except Exception:
        pass


# ── Status Evaluation ─────────────────────────────────────────────────────

def _evaluate_status(info: ThermalInfo) -> None:
    if info.cpu_temp_c is not None:
        if info.cpu_temp_c >= CPU_CRIT_C:
            info.status = "Critical"
            info.warnings.append(
                f"CPU temperature critical: {info.cpu_temp_c}°C (threshold: {CPU_CRIT_C}°C)"
            )
        elif info.cpu_temp_c >= CPU_WARN_C:
            if info.status == "OK":
                info.status = "Warning"
            info.warnings.append(
                f"CPU temperature high: {info.cpu_temp_c}°C (threshold: {CPU_WARN_C}°C)"
            )

    for gpu_temp in info.gpu_temps_c:
        if gpu_temp >= GPU_CRIT_C:
            info.status = "Critical"
            info.warnings.append(f"GPU temperature critical: {gpu_temp}°C")
        elif gpu_temp >= GPU_WARN_C and info.status == "OK":
            info.status = "Warning"
            info.warnings.append(f"GPU temperature high: {gpu_temp}°C")
