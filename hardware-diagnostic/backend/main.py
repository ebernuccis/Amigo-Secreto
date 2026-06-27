"""
FastAPI server — Hardware Diagnostic System main entry point.

Endpoints:
  GET  /api/snapshot           Full hardware scan
  GET  /api/thermals           Live temperatures (lightweight, for polling)
  POST /api/analyze            Run bottleneck + recommendation analysis
  GET  /api/export/pdf         Export last report as PDF/HTML
  GET  /api/db/sync-status     Last price DB sync info
  POST /api/db/seed            Seed DB from built-in JSON
"""
from __future__ import annotations

import json
import os
import platform
import sys
import webbrowser
from dataclasses import asdict
from pathlib import Path
from threading import Timer
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# When frozen by PyInstaller, __file__ is inside sys._MEIPASS bundle.
# We need to locate the real resource root (frontend, database) at runtime.
if getattr(sys, "frozen", False):
    # Running as a PyInstaller bundle
    _BUNDLE = Path(sys._MEIPASS)          # type: ignore[attr-defined]
    ROOT = _BUNDLE
    sys.path.insert(0, str(_BUNDLE / "backend"))
    # User-writable data dir lives next to the .exe
    _EXE_DIR = Path(sys.executable).parent
    _DATA_DIR = _EXE_DIR / "data"
else:
    ROOT = Path(__file__).parent.parent
    _DATA_DIR = ROOT / "hardware-diagnostic" / "backend" / "database"
    sys.path.insert(0, str(ROOT / "backend"))

_DATA_DIR.mkdir(parents=True, exist_ok=True)

from detectors import cpu_detector, gpu_detector, ram_detector, storage_detector
from detectors import thermal_detector, motherboard_detector
from analyzers.bottleneck_analyzer import BottleneckAnalyzer
from analyzers.recommendation_engine import RecommendationEngine
from database.db_manager import DBManager, COMPONENTS_DB, PRICES_DB
from exporters.pdf_exporter import export_pdf

# ── App setup ─────────────────────────────────────────────────────────────

app = FastAPI(
    title="Hardware Diagnostic API",
    description="Cross-platform hardware detection, bottleneck analysis and upgrade recommendations",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve frontend
FRONTEND = ROOT / "frontend"
if FRONTEND.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND), html=True), name="frontend")

# ── Shared instances ───────────────────────────────────────────────────────

# When frozen, store DBs in the user-writable data dir next to the .exe
db = DBManager(
    components_path=_DATA_DIR / "components.db",
    prices_path=_DATA_DIR / "prices.db",
)
bottleneck_analyzer = BottleneckAnalyzer(db_manager=db)
rec_engine = RecommendationEngine(db_manager=db)

_last_snapshot: dict | None = None

# ── Request / Response models ─────────────────────────────────────────────

class AnalysisRequest(BaseModel):
    budget_usd: float = 500.0
    use_case: str = "general"
    region: str = "US"


# ── Routes ────────────────────────────────────────────────────────────────

@app.get("/api/snapshot")
async def get_snapshot() -> dict:
    """Run a full hardware scan and return structured JSON."""
    global _last_snapshot
    try:
        cpu = cpu_detector.detect()
        gpus = gpu_detector.detect()
        ram = ram_detector.detect()
        storage = storage_detector.detect()
        mobo = motherboard_detector.detect_motherboard()
        psu = motherboard_detector.detect_psu()
        thermals = thermal_detector.detect()

        snapshot = {
            "timestamp": _now_iso(),
            "os_info": {
                "system": platform.system(),
                "release": platform.release(),
                "version": platform.version(),
                "machine": platform.machine(),
                "node": platform.node(),
            },
            "cpu": asdict(cpu),
            "gpu": [asdict(g) for g in gpus],
            "ram": asdict(ram),
            "storage": [asdict(s) for s in storage],
            "motherboard": asdict(mobo),
            "psu": asdict(psu) if psu else None,
            "thermals": asdict(thermals),
        }
        _last_snapshot = snapshot
        return snapshot
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/thermals")
async def get_thermals() -> dict:
    """Lightweight live temperature / fan polling endpoint."""
    try:
        thermals = thermal_detector.detect()
        return asdict(thermals)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/analyze")
async def analyze(request: AnalysisRequest) -> dict:
    """Run bottleneck + recommendation analysis on the last snapshot."""
    global _last_snapshot
    if _last_snapshot is None:
        raise HTTPException(
            status_code=400,
            detail="No snapshot available. Call /api/snapshot first.",
        )

    try:
        snap = _last_snapshot
        cpu_model = snap["cpu"].get("model", "")
        gpu_model = snap["gpu"][0].get("model", "") if snap["gpu"] else ""

        # Estimate RAM bandwidth from speed and channels
        ram_speed = snap["ram"].get("speed_mhz", 3200)
        dual = snap["ram"].get("dual_channel", True)
        ram_bw = ram_speed * (2 if dual else 1) * 8 / 1000  # MB/s rough estimate

        # Storage seq read
        storage_speed = (
            snap["storage"][0].get("seq_read_mbps", 150)
            if snap["storage"] else 150
        )
        if storage_speed == 0:
            # Estimate from type
            stype = snap["storage"][0].get("storage_type", "HDD") if snap["storage"] else "HDD"
            storage_speed = {"HDD": 150, "SSD_SATA": 550, "NVMe_Gen3": 3500,
                             "NVMe_Gen4": 7000, "NVMe_Gen5": 12000}.get(stype, 150)

        bottleneck = bottleneck_analyzer.analyze(
            cpu_model=cpu_model,
            gpu_model=gpu_model,
            ram_bandwidth_mbps=ram_bw,
            storage_seq_read_mbps=float(storage_speed),
            use_case=request.use_case,
        )

        from types import SimpleNamespace
        snap_ns = _dict_to_namespace(snap)
        recs = rec_engine.generate(
            snapshot=snap_ns,
            bottleneck=bottleneck,
            budget_usd=request.budget_usd,
            use_case=request.use_case,
        )

        result = {
            "bottleneck": _dataclass_to_dict(bottleneck),
            "recommendations": _dataclass_to_dict(recs),
        }
        if _last_snapshot:
            _last_snapshot.update(result)
        return result

    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/export/pdf")
async def export_report(format: str = Query("pdf", regex="^(pdf|html)$")) -> FileResponse:
    """Export the last analyzed snapshot as PDF (or HTML fallback)."""
    if _last_snapshot is None:
        raise HTTPException(status_code=400, detail="No data to export. Run /api/snapshot first.")

    out_path = Path("/tmp") / f"hw_report_{_now_ts()}.{format}"
    exported = export_pdf(_last_snapshot, out_path)
    return FileResponse(
        path=str(exported),
        filename=exported.name,
        media_type="application/pdf" if format == "pdf" else "text/html",
    )


@app.post("/api/db/seed")
async def seed_database() -> dict:
    seed_file = Path(__file__).parent / "database" / "seed_data.json"
    if not seed_file.exists():
        raise HTTPException(status_code=404, detail="Seed data file not found")
    count = db.seed_from_json(seed_file)
    return {"inserted": count, "message": f"Seeded {count} records"}


@app.get("/api/db/sync-status")
async def sync_status() -> dict:
    return db.sync_status()


@app.get("/api/health")
async def health() -> dict:
    return {"status": "ok", "version": "1.0.0", "platform": platform.system()}


# ── Utilities ─────────────────────────────────────────────────────────────

def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


def _now_ts() -> str:
    from datetime import datetime
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _dataclass_to_dict(obj: Any) -> Any:
    try:
        return asdict(obj)
    except TypeError:
        if hasattr(obj, "__dict__"):
            return {k: _dataclass_to_dict(v) for k, v in obj.__dict__.items()}
        if isinstance(obj, list):
            return [_dataclass_to_dict(i) for i in obj]
        return obj


def _dict_to_namespace(d: dict):
    from types import SimpleNamespace
    if isinstance(d, dict):
        return SimpleNamespace(**{k: _dict_to_namespace(v) for k, v in d.items()})
    if isinstance(d, list):
        return [_dict_to_namespace(i) for i in d]
    return d


# ── Entrypoint ────────────────────────────────────────────────────────────

def _free_port(preferred: int = 8000) -> int:
    """Return preferred port if free, otherwise find a random free one."""
    import socket
    for p in [preferred] + list(range(8001, 8020)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    raise RuntimeError("No free port found in 8000-8020")


def _seed_on_first_run() -> None:
    """Auto-seed the DB when running for the first time (no CPU records yet)."""
    try:
        seed_candidates = [
            ROOT / "backend" / "database" / "seed_data.json",   # dev mode
            ROOT / "database" / "seed_data.json",                # frozen bundle
        ]
        for seed in seed_candidates:
            if seed.exists():
                db.seed_from_json(seed)
                return
    except Exception:
        pass


def run() -> None:
    import uvicorn

    _seed_on_first_run()

    port = _free_port(int(os.environ.get("HW_DIAG_PORT", 8000)))
    url = f"http://localhost:{port}"

    def _open_browser():
        webbrowser.open(url)

    Timer(1.5, _open_browser).start()

    if not getattr(sys, "frozen", False):
        print(f"\n  Hardware Diagnostic System")
        print(f"  Dashboard: {url}")
        print(f"  API docs:  {url}/docs\n")

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        # uvicorn needs this when frozen to avoid multiprocessing issues on Windows
        workers=1,
    )


if __name__ == "__main__":
    run()
