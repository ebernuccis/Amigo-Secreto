# Database Schema — Hardware Diagnostic System

## Esquema SQLite: components.db

```sql
-- ─────────────────────────────────────────────
--  TABLA: cpu_catalog
-- ─────────────────────────────────────────────
CREATE TABLE cpu_catalog (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    brand           TEXT NOT NULL,          -- Intel / AMD
    family          TEXT NOT NULL,          -- Core i7 / Ryzen 9
    model           TEXT NOT NULL,          -- 13700K / 7950X
    generation      TEXT NOT NULL,          -- Raptor Lake / Zen 4
    socket          TEXT NOT NULL,          -- LGA1700 / AM5
    cores           INTEGER NOT NULL,
    threads         INTEGER NOT NULL,
    base_clock_ghz  REAL NOT NULL,
    boost_clock_ghz REAL,
    tdp_watts       INTEGER NOT NULL,
    ipc_score       REAL,                   -- normalised 0-100
    multi_score     INTEGER,                -- Cinebench R23 nT
    single_score    INTEGER,                -- Cinebench R23 1T
    release_year    INTEGER,
    tier            TEXT,                   -- budget / mid / high / flagship
    UNIQUE(brand, model)
);

-- ─────────────────────────────────────────────
--  TABLA: gpu_catalog
-- ─────────────────────────────────────────────
CREATE TABLE gpu_catalog (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    brand           TEXT NOT NULL,          -- NVIDIA / AMD / Intel
    chipset         TEXT NOT NULL,          -- RTX 4090 / RX 7900 XTX
    vram_gb         INTEGER NOT NULL,
    vram_type       TEXT NOT NULL,          -- GDDR6 / GDDR6X / HBM2
    tdp_watts       INTEGER NOT NULL,
    pcie_slot       TEXT NOT NULL,          -- PCIe 4.0 x16
    gpu_score       INTEGER,                -- 3DMark TimeSpy
    fp32_tflops     REAL,
    release_year    INTEGER,
    tier            TEXT,
    UNIQUE(brand, chipset)
);

-- ─────────────────────────────────────────────
--  TABLA: ram_catalog
-- ─────────────────────────────────────────────
CREATE TABLE ram_catalog (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    brand           TEXT NOT NULL,
    model           TEXT NOT NULL,
    ddr_type        TEXT NOT NULL,          -- DDR3 / DDR4 / DDR5
    speed_mhz       INTEGER NOT NULL,
    capacity_gb     INTEGER NOT NULL,
    cas_latency     INTEGER,
    kit_modules     INTEGER DEFAULT 2,
    xmp_support     BOOLEAN DEFAULT 0,
    tier            TEXT,
    UNIQUE(brand, model, capacity_gb)
);

-- ─────────────────────────────────────────────
--  TABLA: storage_catalog
-- ─────────────────────────────────────────────
CREATE TABLE storage_catalog (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    brand               TEXT NOT NULL,
    model               TEXT NOT NULL,
    storage_type        TEXT NOT NULL,      -- HDD / SSD_SATA / NVMe_Gen3 / NVMe_Gen4 / NVMe_Gen5
    capacity_gb         INTEGER NOT NULL,
    seq_read_mbps       INTEGER,
    seq_write_mbps      INTEGER,
    rand_read_iops      INTEGER,
    rand_write_iops     INTEGER,
    form_factor         TEXT,               -- 2.5" / M.2 2280 / M.2 2242
    interface           TEXT,               -- SATA III / PCIe 4.0 x4
    endurance_tbw       INTEGER,
    tier                TEXT,
    UNIQUE(brand, model, capacity_gb)
);

-- ─────────────────────────────────────────────
--  TABLA: motherboard_catalog
-- ─────────────────────────────────────────────
CREATE TABLE motherboard_catalog (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    brand               TEXT NOT NULL,
    model               TEXT NOT NULL,
    chipset             TEXT NOT NULL,      -- Z790 / B650E / X670E
    socket              TEXT NOT NULL,
    form_factor         TEXT NOT NULL,      -- ATX / mATX / ITX
    ram_slots           INTEGER NOT NULL,
    max_ram_gb          INTEGER NOT NULL,
    max_ram_speed_mhz   INTEGER,
    pcie_slots          TEXT,               -- JSON: [{"slot":"x16","gen":4},...]
    m2_slots            TEXT,               -- JSON: [{"key":"M","gen":4,"len":"2280"},...]
    sata_ports          INTEGER DEFAULT 4,
    usb_rear_ports      TEXT,               -- JSON summary
    tier                TEXT,
    UNIQUE(brand, model)
);

-- ─────────────────────────────────────────────
--  TABLA: psu_catalog
-- ─────────────────────────────────────────────
CREATE TABLE psu_catalog (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    brand           TEXT NOT NULL,
    model           TEXT NOT NULL,
    wattage         INTEGER NOT NULL,
    efficiency_cert TEXT,                   -- 80+ Bronze/Gold/Platinum/Titanium
    modular         TEXT,                   -- full / semi / non
    form_factor     TEXT DEFAULT 'ATX',
    tier            TEXT,
    UNIQUE(brand, model)
);

-- ─────────────────────────────────────────────
--  TABLA: socket_compatibility
-- ─────────────────────────────────────────────
CREATE TABLE socket_compatibility (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    socket          TEXT NOT NULL,
    cpu_brand       TEXT NOT NULL,
    chipsets        TEXT NOT NULL,          -- JSON array ["Z790","H770","B760"]
    ddr_support     TEXT NOT NULL,          -- JSON array ["DDR4","DDR5"]
    pcie_gen        INTEGER,
    notes           TEXT
);

-- ─────────────────────────────────────────────
--  TABLA: benchmark_scores  (referencia de rendimiento)
-- ─────────────────────────────────────────────
CREATE TABLE benchmark_scores (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    component_type  TEXT NOT NULL,          -- cpu / gpu / ram / storage
    component_ref   TEXT NOT NULL,          -- brand+model identifier
    benchmark_name  TEXT NOT NULL,          -- Cinebench_R23_nT / 3DMark_TS / etc.
    score           REAL NOT NULL,
    score_date      TEXT,
    source          TEXT
);
```

## Esquema SQLite: prices.db

```sql
-- ─────────────────────────────────────────────
--  TABLA: market_prices
-- ─────────────────────────────────────────────
CREATE TABLE market_prices (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    component_type  TEXT NOT NULL,
    brand           TEXT NOT NULL,
    model           TEXT NOT NULL,
    region          TEXT DEFAULT 'US',      -- US / EU / LATAM
    price_usd       REAL,
    price_local     REAL,
    currency        TEXT DEFAULT 'USD',
    retailer        TEXT,
    availability    TEXT DEFAULT 'available', -- available / limited / discontinued
    last_updated    TEXT NOT NULL           -- ISO datetime
);

-- ─────────────────────────────────────────────
--  TABLA: price_history
-- ─────────────────────────────────────────────
CREATE TABLE price_history (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    component_type  TEXT NOT NULL,
    model           TEXT NOT NULL,
    price_usd       REAL NOT NULL,
    recorded_at     TEXT NOT NULL
);
```

## Modelo de Datos en Memoria (Python dataclasses)

```python
@dataclass
class SystemSnapshot:
    timestamp: str
    os_info: OSInfo
    cpu: CPUInfo
    gpu: list[GPUInfo]
    ram: RAMInfo
    storage: list[StorageInfo]
    motherboard: MotherboardInfo
    psu: PSUInfo | None
    thermals: ThermalInfo

@dataclass
class CPUInfo:
    brand: str          # "Intel" | "AMD"
    model: str          # "Core i7-13700K"
    socket: str         # "LGA1700"
    cores_physical: int
    cores_logical: int
    base_clock_ghz: float
    boost_clock_ghz: float
    current_freq_ghz: float
    usage_percent: float
    tdp_watts: int
    benchmark_score: int | None   # from components.db
    tier: str                     # budget/mid/high/flagship

@dataclass
class BottleneckReport:
    limiting_component: str       # "CPU" | "GPU" | "RAM" | "STORAGE"
    bottleneck_score: float       # 0-100, higher = more bottleneck
    pairs_analyzed: list[ComponentPair]
    recommendation_priority: list[str]

@dataclass
class Recommendation:
    category: str                 # "CPU_UPGRADE" | "RAM_ADD" | etc.
    priority: int                 # 1 (highest) - 5 (lowest)
    current_component: str
    suggested_component: str
    estimated_cost_usd: float
    performance_gain_percent: float
    cost_benefit_ratio: float     # gain% / cost$
    justification: str
    compatibility_confirmed: bool
```
