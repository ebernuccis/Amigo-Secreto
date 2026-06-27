"""
SQLite database manager for components catalog, benchmark scores and prices.
Supports offline-first operation with optional sync.
"""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


DB_DIR = Path(__file__).parent
COMPONENTS_DB = DB_DIR / "components.db"
PRICES_DB = DB_DIR / "prices.db"


class DBManager:

    def __init__(
        self,
        components_path: Path = COMPONENTS_DB,
        prices_path: Path = PRICES_DB,
    ):
        self._comp_path = components_path
        self._price_path = prices_path
        self._init_schemas()

    # ── Context manager ────────────────────────────────────────────────────

    @contextmanager
    def _conn(self, db_path: Path):
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ── Schema initialisation ─────────────────────────────────────────────

    def _init_schemas(self) -> None:
        self._init_components_schema()
        self._init_prices_schema()

    def _init_components_schema(self) -> None:
        sql = """
        CREATE TABLE IF NOT EXISTS cpu_catalog (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            brand TEXT NOT NULL, family TEXT NOT NULL, model TEXT NOT NULL,
            generation TEXT, socket TEXT NOT NULL,
            cores INTEGER NOT NULL, threads INTEGER NOT NULL,
            base_clock_ghz REAL NOT NULL, boost_clock_ghz REAL,
            tdp_watts INTEGER NOT NULL,
            multi_score INTEGER, single_score INTEGER,
            release_year INTEGER, tier TEXT,
            UNIQUE(brand, model)
        );

        CREATE TABLE IF NOT EXISTS gpu_catalog (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            brand TEXT NOT NULL, chipset TEXT NOT NULL,
            vram_gb INTEGER NOT NULL, vram_type TEXT,
            tdp_watts INTEGER NOT NULL, pcie_slot TEXT,
            gpu_score INTEGER, fp32_tflops REAL,
            release_year INTEGER, tier TEXT,
            UNIQUE(brand, chipset)
        );

        CREATE TABLE IF NOT EXISTS ram_catalog (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            brand TEXT NOT NULL, model TEXT NOT NULL,
            ddr_type TEXT NOT NULL, speed_mhz INTEGER NOT NULL,
            capacity_gb INTEGER NOT NULL, cas_latency INTEGER,
            kit_modules INTEGER DEFAULT 2, xmp_support BOOLEAN DEFAULT 0,
            tier TEXT,
            UNIQUE(brand, model, capacity_gb)
        );

        CREATE TABLE IF NOT EXISTS storage_catalog (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            brand TEXT NOT NULL, model TEXT NOT NULL,
            storage_type TEXT NOT NULL, capacity_gb INTEGER NOT NULL,
            seq_read_mbps INTEGER, seq_write_mbps INTEGER,
            rand_read_iops INTEGER, rand_write_iops INTEGER,
            form_factor TEXT, interface TEXT,
            endurance_tbw INTEGER, tier TEXT,
            UNIQUE(brand, model, capacity_gb)
        );

        CREATE TABLE IF NOT EXISTS socket_compatibility (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            socket TEXT NOT NULL, cpu_brand TEXT NOT NULL,
            chipsets TEXT NOT NULL, ddr_support TEXT NOT NULL,
            pcie_gen INTEGER, notes TEXT
        );

        CREATE TABLE IF NOT EXISTS benchmark_scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            component_type TEXT NOT NULL, component_ref TEXT NOT NULL,
            benchmark_name TEXT NOT NULL, score REAL NOT NULL,
            score_date TEXT, source TEXT
        );
        """
        with self._conn(self._comp_path) as conn:
            for stmt in sql.strip().split(";"):
                if stmt.strip():
                    conn.execute(stmt)

    def _init_prices_schema(self) -> None:
        sql = """
        CREATE TABLE IF NOT EXISTS market_prices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            component_type TEXT NOT NULL,
            brand TEXT NOT NULL, model TEXT NOT NULL,
            region TEXT DEFAULT 'US',
            price_usd REAL, price_local REAL, currency TEXT DEFAULT 'USD',
            retailer TEXT, availability TEXT DEFAULT 'available',
            last_updated TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS price_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            component_type TEXT NOT NULL, model TEXT NOT NULL,
            price_usd REAL NOT NULL, recorded_at TEXT NOT NULL
        );
        """
        with self._conn(self._price_path) as conn:
            for stmt in sql.strip().split(";"):
                if stmt.strip():
                    conn.execute(stmt)

    # ── Benchmark queries ─────────────────────────────────────────────────

    def get_benchmark_score(self, component_type: str, model: str) -> float | None:
        with self._conn(self._comp_path) as conn:
            row = conn.execute(
                "SELECT score FROM benchmark_scores "
                "WHERE component_type = ? AND component_ref LIKE ? "
                "ORDER BY score_date DESC LIMIT 1",
                (component_type, f"%{model}%"),
            ).fetchone()
            return float(row["score"]) if row else None

    # ── CPU queries ───────────────────────────────────────────────────────

    def get_cpu(self, model: str) -> dict | None:
        with self._conn(self._comp_path) as conn:
            row = conn.execute(
                "SELECT * FROM cpu_catalog WHERE model LIKE ? LIMIT 1",
                (f"%{model}%",),
            ).fetchone()
            return dict(row) if row else None

    def get_cpus_by_socket(self, socket: str, min_multi_score: int = 0) -> list[dict]:
        with self._conn(self._comp_path) as conn:
            rows = conn.execute(
                "SELECT * FROM cpu_catalog "
                "WHERE socket = ? AND multi_score >= ? "
                "ORDER BY multi_score DESC",
                (socket, min_multi_score),
            ).fetchall()
            return [dict(r) for r in rows]

    # ── GPU queries ───────────────────────────────────────────────────────

    def get_gpu(self, chipset: str) -> dict | None:
        with self._conn(self._comp_path) as conn:
            row = conn.execute(
                "SELECT * FROM gpu_catalog WHERE chipset LIKE ? LIMIT 1",
                (f"%{chipset}%",),
            ).fetchone()
            return dict(row) if row else None

    def get_gpus_by_budget(self, max_price_usd: float) -> list[dict]:
        with self._conn(self._price_path) as pconn:
            priced = pconn.execute(
                "SELECT model, price_usd FROM market_prices "
                "WHERE component_type = 'GPU' AND price_usd <= ? "
                "AND availability = 'available'",
                (max_price_usd,),
            ).fetchall()

        models = [r["model"] for r in priced]
        if not models:
            return []

        placeholders = ",".join("?" * len(models))
        with self._conn(self._comp_path) as conn:
            rows = conn.execute(
                f"SELECT * FROM gpu_catalog WHERE chipset IN ({placeholders}) "
                "ORDER BY gpu_score DESC",
                models,
            ).fetchall()
            return [dict(r) for r in rows]

    # ── Prices ────────────────────────────────────────────────────────────

    def get_price(self, component_type: str, model: str, region: str = "US") -> float | None:
        with self._conn(self._price_path) as conn:
            row = conn.execute(
                "SELECT price_usd FROM market_prices "
                "WHERE component_type = ? AND model LIKE ? AND region = ? "
                "ORDER BY last_updated DESC LIMIT 1",
                (component_type, f"%{model}%", region),
            ).fetchone()
            return float(row["price_usd"]) if row else None

    def upsert_price(
        self, component_type: str, brand: str, model: str,
        price_usd: float, region: str = "US", retailer: str = "",
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._conn(self._price_path) as conn:
            conn.execute(
                """INSERT INTO market_prices
                   (component_type, brand, model, region, price_usd, retailer, last_updated)
                   VALUES (?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT DO UPDATE SET
                   price_usd = excluded.price_usd,
                   last_updated = excluded.last_updated""",
                (component_type, brand, model, region, price_usd, retailer, now),
            )
            conn.execute(
                "INSERT INTO price_history (component_type, model, price_usd, recorded_at) "
                "VALUES (?, ?, ?, ?)",
                (component_type, model, price_usd, now),
            )

    # ── Seed data ─────────────────────────────────────────────────────────

    def seed_from_json(self, json_path: str | Path) -> int:
        """Load component data from a JSON file. Returns number of records inserted."""
        data = json.loads(Path(json_path).read_text(encoding="utf-8"))
        inserted = 0

        with self._conn(self._comp_path) as conn:
            for cpu in data.get("cpus", []):
                try:
                    conn.execute(
                        "INSERT OR IGNORE INTO cpu_catalog "
                        "(brand, family, model, generation, socket, cores, threads, "
                        "base_clock_ghz, boost_clock_ghz, tdp_watts, multi_score, "
                        "single_score, release_year, tier) "
                        "VALUES (:brand, :family, :model, :generation, :socket, :cores, "
                        ":threads, :base_clock_ghz, :boost_clock_ghz, :tdp_watts, "
                        ":multi_score, :single_score, :release_year, :tier)",
                        cpu,
                    )
                    inserted += conn.execute("SELECT changes()").fetchone()[0]
                except sqlite3.IntegrityError:
                    pass

            for gpu in data.get("gpus", []):
                try:
                    conn.execute(
                        "INSERT OR IGNORE INTO gpu_catalog "
                        "(brand, chipset, vram_gb, vram_type, tdp_watts, pcie_slot, "
                        "gpu_score, fp32_tflops, release_year, tier) "
                        "VALUES (:brand, :chipset, :vram_gb, :vram_type, :tdp_watts, "
                        ":pcie_slot, :gpu_score, :fp32_tflops, :release_year, :tier)",
                        gpu,
                    )
                    inserted += conn.execute("SELECT changes()").fetchone()[0]
                except sqlite3.IntegrityError:
                    pass

        return inserted

    # ── Socket compatibility ───────────────────────────────────────────────

    def get_socket_info(self, socket: str) -> dict | None:
        with self._conn(self._comp_path) as conn:
            row = conn.execute(
                "SELECT * FROM socket_compatibility WHERE socket = ?", (socket,)
            ).fetchone()
            if row:
                d = dict(row)
                d["chipsets"] = json.loads(d["chipsets"])
                d["ddr_support"] = json.loads(d["ddr_support"])
                return d
            return None

    def sync_status(self) -> dict:
        with self._conn(self._price_path) as conn:
            row = conn.execute(
                "SELECT MAX(last_updated) as last_sync FROM market_prices"
            ).fetchone()
            return {"last_price_sync": row["last_sync"] if row else None}
