# Hardware Diagnostic System

Sistema de diagnóstico y recomendación de mejoras para computadores.
Detecta automáticamente el hardware instalado, identifica cuellos de botella
y sugiere upgrades priorizados por relación costo-beneficio.

## Características

- **Detección automática** de CPU, GPU, RAM, almacenamiento, placa base
- **Temperaturas en tiempo real** con alertas configurables
- **Análisis de cuellos de botella** con 5 pares de componentes ponderados
- **Motor de recomendaciones** filtrado por presupuesto y tipo de uso
- **Dashboard web** con gráficos interactivos (Chart.js)
- **Exportación a PDF / HTML** del reporte completo
- **Compatible** con Windows, Linux y macOS
- **Offline-first** con base de datos SQLite local
- **Portable** — buildeable como ejecutable sin instalar Python

## Estructura del proyecto

```
hardware-diagnostic/
├── backend/
│   ├── main.py                  # FastAPI server + entrypoint
│   ├── detectors/
│   │   ├── cpu_detector.py
│   │   ├── gpu_detector.py
│   │   ├── ram_detector.py
│   │   ├── storage_detector.py
│   │   ├── thermal_detector.py
│   │   └── motherboard_detector.py
│   ├── analyzers/
│   │   ├── bottleneck_analyzer.py
│   │   └── recommendation_engine.py
│   ├── database/
│   │   ├── db_manager.py
│   │   └── seed_data.json       # CPU + GPU catalog
│   └── exporters/
│       └── pdf_exporter.py
├── frontend/
│   ├── index.html               # Dashboard SPA
│   ├── css/dashboard.css
│   └── js/
│       ├── api.js               # Backend API client
│       ├── charts.js            # Chart.js wrappers
│       └── app.js               # App logic
├── docs/
│   ├── architecture.md          # Diagramas de arquitectura
│   ├── database_schema.md       # Esquemas SQL completos
│   ├── algorithms.md            # Pseudocódigo detallado
│   └── development_phases.md    # Plan de 5 fases
└── requirements.txt
```

## Instalación y uso

```bash
# 1. Instalar dependencias
pip install -r requirements.txt

# 2. Inicializar base de datos con datos de ejemplo
python -c "from backend.database.db_manager import DBManager; DBManager().seed_from_json('backend/database/seed_data.json')"

# 3. Iniciar el servidor (abre el browser automáticamente)
python backend/main.py
```

El dashboard estará disponible en `http://localhost:8000`  
La documentación de la API en `http://localhost:8000/docs`

## API Endpoints

| Método | Ruta | Descripción |
|--------|------|-------------|
| GET | `/api/snapshot` | Escaneo completo de hardware |
| GET | `/api/thermals` | Temperaturas y ventiladores (live) |
| POST | `/api/analyze` | Análisis de cuellos de botella |
| GET | `/api/export/pdf` | Exportar reporte PDF/HTML |
| POST | `/api/db/seed` | Cargar datos de catálogo |
| GET | `/api/db/sync-status` | Estado de sincronización de precios |

### Ejemplo: Análisis

```bash
# Primero escanear
curl http://localhost:8000/api/snapshot

# Luego analizar con presupuesto de $800 para gaming
curl -X POST http://localhost:8000/api/analyze \
  -H "Content-Type: application/json" \
  -d '{"budget_usd": 800, "use_case": "gaming"}'
```

## Algoritmos clave

Ver [docs/algorithms.md](docs/algorithms.md) para los pseudocódigos detallados de:

1. **Performance Index (PI)** — normalización de benchmarks 0-100
2. **Análisis de pares ponderados** — detección de cuellos de botella
3. **Motor de recomendaciones** — ranking por costo-beneficio
4. **Estimador de consumo energético** — verificación de PSU

## Documentación adicional

- [Arquitectura del sistema](docs/architecture.md)
- [Esquema de base de datos](docs/database_schema.md)
- [Plan de desarrollo en fases](docs/development_phases.md)

## Licencia

MIT
