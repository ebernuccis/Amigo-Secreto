# Plan de Desarrollo en Fases

## Fase 1 — MVP Core (Semanas 1–3)
**Objetivo:** Herramienta funcional de detección y reporte básico.

| Tarea | Responsable | Estado |
|-------|-------------|--------|
| Detección CPU cross-platform (psutil + WMI/dmidecode) | Backend | ✅ |
| Detección GPU (pynvml + WMI fallback) | Backend | ✅ |
| Detección RAM (psutil + dmidecode) | Backend | ✅ |
| Detección almacenamiento (psutil + lsblk) | Backend | ✅ |
| Detección placa base y BIOS | Backend | ✅ |
| Lectura de temperaturas y ventiladores | Backend | ✅ |
| API FastAPI con endpoint `/api/snapshot` | Backend | ✅ |
| Dashboard HTML básico (sin análisis) | Frontend | ✅ |
| Base de datos SQLite con esquema | DB | ✅ |
| Seed data (50 CPUs + 30 GPUs) | DB | ✅ |

**Entregable:** `python backend/main.py` → abre dashboard con hardware detectado.

---

## Fase 2 — Motor de Análisis (Semanas 4–6)
**Objetivo:** Algoritmos de cuello de botella y recomendaciones funcionales.

| Tarea | Descripción |
|-------|-------------|
| Performance Index normalizado | Benchmarks CI R23 / 3DMark mapeados a 0-100 |
| Algoritmo de pares ponderados | 5 pares con pesos según impacto |
| Ajustes por caso de uso | gaming / video / data science / office |
| Motor de recomendaciones | Top-5 por relación costo-beneficio |
| Reglas especiales | Thermal critical, RAM < 16GB, HDD detection |
| Verificación de compatibilidad | Socket, DDR type, PCIe gen, PSU headroom |
| Endpoint `/api/analyze` | POST con budget + use_case |
| Dashboard: tab Análisis | Gráficos de BK score + pares |
| Dashboard: tab Recomendaciones | Cards con justificación + before/after |

**Entregable:** Análisis completo con recomendaciones priorizadas.

---

## Fase 3 — Exportación y Base de Precios (Semanas 7–8)
**Objetivo:** Reportes exportables + datos de mercado actualizables.

| Tarea | Descripción |
|-------|-------------|
| PDF export (ReportLab) | Reporte formateado con tablas y summary |
| HTML fallback export | Para sistemas sin ReportLab |
| Price DB scraper | Módulo opcional que actualiza prices.db |
| Price sync endpoint | `GET /api/db/sync-status` + scheduler |
| Soporte multi-región | Precios US / EU / LATAM |
| Dashboard: footer con fecha sync | Indicator de actualización de precios |

**Entregable:** Reporte PDF completo exportable + precios actualizados.

---

## Fase 4 — Portabilidad y Distribución (Semanas 9–10)
**Objetivo:** Ejecutable portable sin necesidad de instalar Python.

| Tarea | Descripción |
|-------|-------------|
| PyInstaller bundle (Windows) | `HardwareDx.exe` autónomo |
| AppImage / Flatpak (Linux) | `HardwareDx.AppImage` |
| macOS .app bundle | Empaquetado con `py2app` |
| Auto-update de DB | Descarga seed_data.json desde GitHub releases |
| Pruebas en hardware real | Test en 10+ configuraciones distintas |
| Documentación de usuario | Wiki + README detallado |

**Entregable:** Instalador portable para los 3 sistemas operativos.

---

## Fase 5 — Funciones Avanzadas (Semanas 11–14)
**Objetivo:** Características premium para usuarios avanzados.

| Tarea | Descripción |
|-------|-------------|
| Soporte laptops | Detección de batería, throttling térmico |
| Histórico de snapshots | Guardar y comparar escaneos en el tiempo |
| WebSocket para live temps | Actualización en tiempo real del dashboard |
| Integración con benchmarks online | Comparar con percentil global |
| API pública REST | Para integración con otras herramientas |
| Tests unitarios (pytest) | Cobertura > 80% en analyzers |
| CI/CD con GitHub Actions | Auto-build de releases multiplataforma |

---

## Stack Tecnológico Completo

### Backend
| Capa | Tecnología | Razón |
|------|-----------|-------|
| API  | FastAPI + Uvicorn | Async, auto-docs, rápido |
| HW Windows | `wmi` + `pywin32` | Acceso a WMI nativo |
| HW Linux | `psutil` + `dmidecode` | Cross-distro |
| HW macOS | `system_profiler` + `sysctl` | Nativo Apple |
| NVIDIA GPU | `pynvml` | Librería oficial NVIDIA |
| Storage health | `smartmontools` (smartctl) | Estándar de la industria |
| DB | `sqlite3` (stdlib) | Sin dependencias extra |
| PDF | `ReportLab` | Mejor lib PDF para Python |
| Packaging | `PyInstaller` | Portable sin Python |

### Frontend
| Capa | Tecnología | Razón |
|------|-----------|-------|
| UI | HTML5 + CSS3 Vanilla | Portable, sin build tools |
| Charts | Chart.js 4 | Ligero, sin dependencias |
| API calls | Fetch API | Nativo, sin jQuery |
| Styling | CSS custom properties | Dark theme nativo |

### Base de Datos
| DB | Contenido | Sync |
|----|-----------|------|
| `components.db` | Catálogo CPU/GPU/RAM/Storage + benchmarks | Releases GitHub |
| `prices.db` | Precios de mercado + historial | Scraper opcional |

---

## Estimación de Esfuerzo

| Fase | Semanas | Personas | Complejidad |
|------|---------|----------|-------------|
| 1 — MVP Core | 3 | 2 | Media |
| 2 — Análisis | 3 | 2 | Alta |
| 3 — Exportación | 2 | 1 | Baja |
| 4 — Portabilidad | 2 | 1 | Media |
| 5 — Avanzado | 4 | 2-3 | Alta |
| **Total** | **14** | **2** | — |
