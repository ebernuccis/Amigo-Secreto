# Hardware Diagnostic System — Architecture

## 1. Diagrama de Componentes

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        HARDWARE DIAGNOSTIC SYSTEM                        │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐   │
│  │                      CAPA DE PRESENTACIÓN                         │   │
│  │                                                                    │   │
│  │   ┌──────────────┐   ┌──────────────┐   ┌──────────────────────┐ │   │
│  │   │  Dashboard   │   │  Alertas &   │   │  Recomendaciones     │ │   │
│  │   │  Principal   │   │  Monitores   │   │  & Comparativas      │ │   │
│  │   └──────┬───────┘   └──────┬───────┘   └──────────┬───────────┘ │   │
│  │          │                  │                        │             │   │
│  │   ┌──────▼──────────────────▼────────────────────────▼─────────┐  │   │
│  │   │              API Client (fetch / WebSocket)                  │  │   │
│  │   └──────────────────────────┬──────────────────────────────────┘  │   │
│  └─────────────────────────────┼────────────────────────────────────┘   │
│                                │  HTTP / WS (localhost:8000)             │
│  ┌─────────────────────────────▼────────────────────────────────────┐   │
│  │                      CAPA DE NEGOCIO (FastAPI)                    │   │
│  │                                                                    │   │
│  │  ┌─────────────────┐  ┌──────────────────┐  ┌─────────────────┐  │   │
│  │  │  HW Detectors   │  │  Analyzers        │  │  Report Engine  │  │   │
│  │  │                 │  │                   │  │                 │  │   │
│  │  │  ├ cpu.py       │  │  ├ bottleneck.py  │  │  ├ pdf.py       │  │   │
│  │  │  ├ gpu.py       │  │  ├ compat.py      │  │  └ json.py      │  │   │
│  │  │  ├ ram.py       │  │  └ recommend.py   │  └─────────────────┘  │   │
│  │  │  ├ storage.py   │  └──────────────────┘                        │   │
│  │  │  ├ mobo.py      │                                               │   │
│  │  │  ├ psu.py       │  ┌──────────────────────────────────────┐    │   │
│  │  │  └ thermal.py   │  │       DB Manager (SQLite + JSON)      │    │   │
│  │  └─────────────────┘  └──────────────────────────────────────┘    │   │
│  └────────────────────────────────────────────────────────────────┘   │
│                                                                          │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                      CAPA DE DATOS                                │   │
│  │                                                                    │   │
│  │  ┌───────────────┐  ┌───────────────┐  ┌──────────────────────┐  │   │
│  │  │  components   │  │   prices.db   │  │   OS Native APIs     │  │   │
│  │  │  .db (SQLite) │  │   (SQLite)    │  │                      │  │   │
│  │  │               │  │               │  │  Windows: WMI/WMIC   │  │   │
│  │  │  CPU catalog  │  │  Market data  │  │  Linux:  /proc/sys   │  │   │
│  │  │  GPU catalog  │  │  Price cache  │  │  macOS:  ioreg/smc   │  │   │
│  │  │  RAM catalog  │  │  Last updated │  │                      │  │   │
│  │  │  Score table  │  │               │  │  psutil (cross-plat) │  │   │
│  │  └───────────────┘  └───────────────┘  └──────────────────────┘  │   │
│  └─────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────┘
```

## 2. Flujo de Datos Principal

```
START
  │
  ▼
[1] DETECCIÓN DE HARDWARE
  ├─ OS Detection (platform module)
  ├─ CPU  → pywin32/cpuinfo/dmidecode
  ├─ GPU  → GPUtil / pynvml / WMI
  ├─ RAM  → psutil + wmi/dmidecode
  ├─ Storage → psutil + smartmontools
  ├─ Mobo → dmidecode / WMI
  ├─ PSU  → WMI / hwinfo (estimate)
  └─ Temps → psutil / OpenHardwareMonitor
  │
  ▼
[2] NORMALIZACIÓN & SCORING
  ├─ Map raw data → HardwareComponent objects
  ├─ Query components.db for benchmark scores
  └─ Calculate PerformanceIndex per component
  │
  ▼
[3] ANÁLISIS DE COMPATIBILIDAD
  ├─ Socket matrix check (CPU ↔ Mobo)
  ├─ RAM slots / max capacity check
  ├─ PCIe / M.2 availability
  ├─ PSU headroom (current vs max TDP)
  └─ Physical size constraints
  │
  ▼
[4] DETECCIÓN DE CUELLOS DE BOTELLA
  ├─ Compute BottleneckScore for each pair
  ├─ Rank components by performance tier
  └─ Identify limiting component(s)
  │
  ▼
[5] MOTOR DE RECOMENDACIONES
  ├─ Filter upgrades by budget
  ├─ Rank by cost-benefit ratio
  ├─ Verify compatibility with current hardware
  └─ Project performance delta
  │
  ▼
[6] PRESENTACIÓN
  ├─ REST API → JSON → Dashboard
  ├─ WebSocket → live temps/fans
  └─ Export → PDF / JSON
```

## 3. Arquitectura de Despliegue

```
┌─────────────────────────────────────────────────────────┐
│  Modo PORTABLE (sin instalación)                          │
│                                                           │
│  hardware_diagnostic.exe / .AppImage / .dmg              │
│  (PyInstaller bundle)                                     │
│     │                                                     │
│     ├── Embedded Python 3.11                              │
│     ├── FastAPI server → localhost:8000                   │
│     ├── Opens browser automatically                       │
│     └── SQLite DB (components.db, prices.db)             │
│                                                           │
│  ┌─────────────────────────────────────────────────────┐ │
│  │  Sincronización opcional (cuando hay internet)       │ │
│  │                                                       │ │
│  │  prices.db ←── scraper / API calls → market data     │ │
│  │  components.db ←── GitHub releases → updates          │ │
│  └─────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────┘
```
