"""PyInstaller hook for psutil — ensures Windows DLLs are included."""
from PyInstaller.utils.hooks import collect_dynamic_libs, collect_data_files

binaries = collect_dynamic_libs("psutil")
datas    = collect_data_files("psutil")
