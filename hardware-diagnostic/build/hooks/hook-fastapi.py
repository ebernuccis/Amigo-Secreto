"""PyInstaller hook for FastAPI + Starlette."""
from PyInstaller.utils.hooks import collect_submodules, collect_data_files

hiddenimports  = collect_submodules("fastapi")
hiddenimports += collect_submodules("starlette")
datas          = collect_data_files("fastapi")
datas         += collect_data_files("starlette")
