# Algorithms — Bottleneck Detection & Recommendation Engine

## Algoritmo 1: Detección de Cuellos de Botella

### Conceptos clave

Cada componente recibe un **Performance Index (PI)** normalizado de 0-100
basado en benchmarks de referencia de la base de datos.
El cuello de botella es el componente con PI más bajo que impide que los
componentes con PI más alto expresen todo su potencial.

```
ALGORITHM: detect_bottlenecks(snapshot: SystemSnapshot) -> BottleneckReport

INPUT:
  snapshot  → objeto con todos los componentes del sistema detectados

OUTPUT:
  report    → BottleneckReport con componente limitante y scores

─────────────────────────────────────────────────────────────────

STEP 1: CALCULAR PERFORMANCE INDEX POR COMPONENTE
─────────────────────────────────────────────────
FOR each component C in [CPU, GPU, RAM, Storage]:
    benchmark_ref  = query_db(component_type=C.type, model=C.model)
    category_max   = query_db_max_score(component_type=C.type)
    category_min   = query_db_min_score(component_type=C.type)

    PI[C] = (benchmark_ref.score - category_min) /
            (category_max - category_min) * 100

    # Penalización por antigüedad (>4 años = -5 pts por año adicional)
    age_penalty = max(0, (current_year - C.release_year - 4) * 5)
    PI[C] = max(0, PI[C] - age_penalty)

STEP 2: CALCULAR IMBALANCE SCORE ENTRE PARES CRÍTICOS
──────────────────────────────────────────────────────
# Pares de análisis definidos por impacto conocido
PAIRS = [
    (CPU, GPU,     weight=0.35),   # Gaming / rendering
    (CPU, RAM,     weight=0.20),   # Workstation / multitasking
    (GPU, RAM,     weight=0.15),   # VRAM bandwidth
    (CPU, Storage, weight=0.15),   # Boot / load times
    (RAM, Storage, weight=0.15),   # File I/O intensive workloads
]

FOR each pair (A, B, w) in PAIRS:
    delta = abs(PI[A] - PI[B])
    imbalance[A,B] = delta * w

    # El componente más lento en el par es el posible cuello
    IF PI[A] < PI[B]:
        bottleneck_votes[A] += delta * w
    ELSE:
        bottleneck_votes[B] += delta * w

STEP 3: CALCULAR BOTTLENECK SCORE AGREGADO
──────────────────────────────────────────
total_weight = SUM(weights of all pairs)

FOR each component C:
    BottleneckScore[C] = (bottleneck_votes[C] / total_weight) * 100

    # Bonus penalty si el componente está en threshold crítico
    IF PI[C] < 25:   BottleneckScore[C] *= 1.4   # obsoleto
    IF PI[C] < 10:   BottleneckScore[C] *= 1.8   # crítico

STEP 4: APLICAR CONTEXTO DE USO
──────────────────────────────
# Si el usuario declara tipo de uso, ajustar pesos
IF use_case == "gaming":
    BottleneckScore[GPU] *= 1.3
    BottleneckScore[Storage] *= 0.7

IF use_case == "video_editing":
    BottleneckScore[RAM] *= 1.4
    BottleneckScore[CPU] *= 1.2

IF use_case == "general":
    # Sin ajuste

STEP 5: RANKING FINAL
──────────────────────
ranked = SORT components BY BottleneckScore DESC
limiting_component = ranked[0]

RETURN BottleneckReport(
    limiting_component = limiting_component,
    bottleneck_score   = BottleneckScore[limiting_component],
    pairs_analyzed     = all pair results,
    all_scores         = {C: BottleneckScore[C] for C in components},
    performance_index  = PI,
)
```

---

## Algoritmo 2: Motor de Recomendaciones

```
ALGORITHM: generate_recommendations(
    snapshot: SystemSnapshot,
    bottleneck: BottleneckReport,
    budget_usd: float,
    use_case: str
) -> list[Recommendation]

─────────────────────────────────────────────────────────────────

STEP 1: DETERMINAR COMPONENTES ELEGIBLES PARA UPGRADE
──────────────────────────────────────────────────────
candidates = []

FOR each component C ordered by BottleneckScore DESC:

    # Verificar si el componente es actualizable
    upgrade_options = query_catalog(
        component_type = C.type,
        compatible_with = snapshot.motherboard,  # mismo socket, slots, etc.
        price_max = budget_usd,
        PI_min = PI[C] + 15   # al menos 15 puntos mejor
    )

    IF len(upgrade_options) > 0:
        candidates.append((C, upgrade_options))

STEP 2: FILTRAR POR COMPATIBILIDAD
────────────────────────────────────
FOR each (current, options) in candidates:
    compatible_options = []
    FOR each option O in options:
        IF check_compatibility(O, snapshot):
            # CPU: mismo socket que mobo actual
            # RAM: DDR type correcto, slots disponibles
            # GPU: PCIe slot libre, PSU headroom suficiente
            # Storage: M.2/SATA slot disponible
            compatible_options.append(O)

    IF len(compatible_options) > 0:
        filtered_candidates.append((current, compatible_options))

STEP 3: CALCULAR COSTO-BENEFICIO POR OPCIÓN
─────────────────────────────────────────────
FOR each (current, options) in filtered_candidates:
    FOR each option O in options:
        price = query_market_price(O, region=user_region)
        gain  = PI[O] - PI[current]   # performance delta

        IF price > 0 AND gain > 0:
            O.cost_benefit = gain / price * 100   # %gain per dollar

        # Calcular impacto en sistema total (no solo el componente)
        O.system_impact = estimate_system_delta(
            current_snapshot = snapshot,
            upgrade = O,
            bottleneck_report = bottleneck
        )

STEP 4: SCORE FINAL DE PRIORIDAD
──────────────────────────────────
FOR each option O:
    priority_score = (
        O.cost_benefit         * 0.40 +   # relación costo-beneficio
        bottleneck_alignment   * 0.30 +   # ¿ataca el cuello de botella?
        O.system_impact        * 0.20 +   # impacto en todo el sistema
        use_case_relevance     * 0.10     # alineado con uso declarado
    )

STEP 5: ESTRATEGIAS ESPECIALES
───────────────────────────────
# Regla: si la RAM es < 16 GB, siempre aparece como primera recomendación
IF snapshot.ram.total_gb < 16:
    INSERT ram_upgrade_rec AT priority=1

# Regla: si el disco es HDD y tiene >3 años, recomendar SSD primero
IF snapshot.storage[0].type == "HDD" AND age > 3:
    INSERT ssd_upgrade_rec AT priority=MAX(1, current_priority - 1)

# Regla: si temperatura CPU > 90°C de promedio, recomendar cooling
IF snapshot.thermals.cpu_avg_temp > 90:
    INSERT cooling_rec AT priority=1, note="CRÍTICO"

STEP 6: GENERAR RECOMENDACIONES FINALES
─────────────────────────────────────────
recommendations = SORT by priority_score DESC
                  LIMIT 5   # top 5 recomendaciones

FOR each rec in recommendations:
    ATTACH {
        justification: build_human_readable_reason(rec, bottleneck),
        before_after:  simulate_performance(snapshot, rec),
        alternatives:  [top 2 alternatives in same category & budget]
    }

RETURN recommendations
```

---

## Algoritmo 3: Estimador de Consumo Energético (PSU Check)

```
ALGORITHM: estimate_power_draw(snapshot: SystemSnapshot) -> PowerEstimate

# Valores base de TDP de la DB de componentes
cpu_tdp     = snapshot.cpu.tdp_watts
gpu_tdp     = SUM(g.tdp_watts for g in snapshot.gpu)
ram_power   = snapshot.ram.total_modules * 5   # ~5W por módulo DDR4
storage_hdd = COUNT(s for s in storage if s.type=="HDD") * 8
storage_ssd = COUNT(s for s in storage if "SSD" in s.type) * 3
mobo_base   = 50   # consumo base de placa madre
misc        = 30   # fans, USB, otros periféricos

peak_draw = (
    cpu_tdp * 1.15 +     # 15% overhead en picos
    gpu_tdp * 1.10 +
    ram_power +
    storage_hdd + storage_ssd +
    mobo_base + misc
)

# Regla: PSU debe tener 20-30% de headroom sobre pico estimado
recommended_psu = peak_draw * 1.25

IF snapshot.psu is None:
    psu_status = "UNKNOWN"
ELIF snapshot.psu.wattage < peak_draw:
    psu_status = "UNDERSIZED_CRITICAL"
ELIF snapshot.psu.wattage < recommended_psu:
    psu_status = "UNDERSIZED_WARNING"
ELSE:
    psu_status = "OK"
    headroom_percent = (snapshot.psu.wattage - peak_draw) / snapshot.psu.wattage * 100

RETURN PowerEstimate(
    peak_draw_watts        = peak_draw,
    recommended_psu_watts  = recommended_psu,
    current_psu_watts      = snapshot.psu.wattage if snapshot.psu else None,
    status                 = psu_status,
    headroom_percent       = headroom_percent if psu_status == "OK" else 0
)
```

---

## Puntajes de Referencia (Normalización)

| Componente | Benchmark             | Min ref | Max ref |
|------------|----------------------|---------|---------|
| CPU        | Cinebench R23 nT     | 1 000   | 80 000  |
| GPU        | 3DMark TimeSpy       | 500     | 25 000  |
| RAM        | bandwidth (MB/s)     | 15 000  | 100 000 |
| Storage    | seq_read (MB/s)      | 80      | 14 000  |
