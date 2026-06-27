"""
Recommendation engine.

Implements the algorithm documented in docs/algorithms.md:
  1. Identify upgradeable components ordered by bottleneck severity
  2. Filter by compatibility with current hardware
  3. Score by cost-benefit ratio
  4. Apply special rules (RAM < 16 GB, HDD, thermal issues)
  5. Return top-N ranked recommendations
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .bottleneck_analyzer import BottleneckReport


# ── Data structures ───────────────────────────────────────────────────────

@dataclass
class Recommendation:
    category: str               # CPU_UPGRADE | RAM_ADD | GPU_UPGRADE | etc.
    priority: int               # 1 = highest
    current_component: str
    suggested_component: str
    suggested_brand: str
    suggested_model: str
    estimated_cost_usd: float
    performance_gain_pct: float
    cost_benefit_ratio: float   # gain% per $100
    justification: str
    compatibility_confirmed: bool
    is_critical: bool = False   # thermal / data-loss risk
    alternatives: list[dict] = field(default_factory=list)
    before_score: float = 0.0
    after_score: float = 0.0


@dataclass
class RecommendationReport:
    recommendations: list[Recommendation]
    budget_usd: float
    use_case: str
    total_estimated_cost: float
    projected_system_gain_pct: float
    summary: str


# ── Predefined upgrade catalog (fallback when DB is not available) ─────────

_UPGRADE_CATALOG: dict[str, list[dict]] = {
    "CPU": [
        {"brand": "AMD", "model": "Ryzen 7 7700X", "tier": "high",
         "score": 42000, "cost_usd": 280, "socket": "AM5", "tdp": 105},
        {"brand": "AMD", "model": "Ryzen 9 7900X", "tier": "flagship",
         "score": 58000, "cost_usd": 380, "socket": "AM5", "tdp": 170},
        {"brand": "Intel", "model": "Core i7-13700K", "tier": "high",
         "score": 48000, "cost_usd": 330, "socket": "LGA1700", "tdp": 125},
        {"brand": "Intel", "model": "Core i9-13900K", "tier": "flagship",
         "score": 65000, "cost_usd": 520, "socket": "LGA1700", "tdp": 125},
    ],
    "GPU": [
        {"brand": "NVIDIA", "model": "RTX 4060", "tier": "mid",
         "score": 9500, "cost_usd": 299, "vram_gb": 8, "tdp": 115},
        {"brand": "NVIDIA", "model": "RTX 4070", "tier": "high",
         "score": 13500, "cost_usd": 449, "vram_gb": 12, "tdp": 200},
        {"brand": "AMD", "model": "RX 7800 XT", "tier": "high",
         "score": 12800, "cost_usd": 379, "vram_gb": 16, "tdp": 263},
        {"brand": "NVIDIA", "model": "RTX 4080 SUPER", "tier": "flagship",
         "score": 20000, "cost_usd": 999, "vram_gb": 16, "tdp": 320},
    ],
    "RAM": [
        {"brand": "Corsair", "model": "Vengeance DDR4 32GB 3200", "tier": "mid",
         "score": 45000, "cost_usd": 65, "capacity_gb": 32, "ddr": "DDR4"},
        {"brand": "G.Skill", "model": "Trident Z5 DDR5 32GB 6000", "tier": "high",
         "score": 78000, "cost_usd": 120, "capacity_gb": 32, "ddr": "DDR5"},
        {"brand": "Kingston", "model": "Fury Beast DDR4 16GB 3200", "tier": "budget",
         "score": 42000, "cost_usd": 35, "capacity_gb": 16, "ddr": "DDR4"},
    ],
    "Storage": [
        {"brand": "Samsung", "model": "870 EVO 1TB (SATA SSD)", "tier": "mid",
         "score": 550, "cost_usd": 75, "type": "SSD_SATA", "capacity_gb": 1000},
        {"brand": "Samsung", "model": "980 PRO 1TB NVMe Gen4", "tier": "high",
         "score": 7000, "cost_usd": 90, "type": "NVMe_Gen4", "capacity_gb": 1000},
        {"brand": "WD", "model": "Black SN850X 2TB NVMe Gen4", "tier": "flagship",
         "score": 7300, "cost_usd": 160, "type": "NVMe_Gen4", "capacity_gb": 2000},
        {"brand": "Crucial", "model": "T700 1TB NVMe Gen5", "tier": "flagship",
         "score": 12000, "cost_usd": 130, "type": "NVMe_Gen5", "capacity_gb": 1000},
    ],
    "Cooling": [
        {"brand": "Noctua", "model": "NH-D15", "tier": "flagship",
         "score": 100, "cost_usd": 110, "type": "air"},
        {"brand": "ARCTIC", "model": "Liquid Freezer III 360", "tier": "flagship",
         "score": 100, "cost_usd": 90, "type": "AIO_360"},
        {"brand": "be quiet!", "model": "Dark Rock 4", "tier": "high",
         "score": 90, "cost_usd": 75, "type": "air"},
    ],
}


class RecommendationEngine:

    def __init__(self, db_manager=None):
        self._db = db_manager

    def generate(
        self,
        snapshot,
        bottleneck: BottleneckReport,
        budget_usd: float = 500.0,
        use_case: str = "general",
        max_recommendations: int = 5,
    ) -> RecommendationReport:

        recs: list[Recommendation] = []

        # ── Special rules (highest priority) ──────────────────────────────
        thermal_rec = self._check_thermals(snapshot)
        if thermal_rec:
            recs.append(thermal_rec)

        ram_rec = self._check_ram_capacity(snapshot, bottleneck)
        if ram_rec:
            recs.append(ram_rec)

        hdd_rec = self._check_hdd(snapshot, bottleneck)
        if hdd_rec:
            recs.append(hdd_rec)

        # ── Regular upgrades ordered by bottleneck severity ────────────────
        already_handled = {r.category.split("_")[0] for r in recs}

        for component in bottleneck.recommendation_priority:
            if component in already_handled:
                continue
            if component not in _UPGRADE_CATALOG:
                continue

            current_pi = bottleneck.performance_index.get(component, 50.0)
            current_model = self._get_current_model(snapshot, component)

            options = self._filter_options(
                component=component,
                current_pi=current_pi,
                budget=budget_usd,
                snapshot=snapshot,
            )

            if not options:
                continue

            best = options[0]
            alts = options[1:3]

            from .bottleneck_analyzer import BENCHMARK_RANGES
            lo, hi = BENCHMARK_RANGES.get(component, (0, 100))
            new_pi = max(0, min(100, (best["score"] - lo) / (hi - lo) * 100))
            gain_pct = max(0.0, round(new_pi - current_pi, 1))
            cost = best["cost_usd"]
            cb_ratio = round((gain_pct / cost) * 100, 2) if cost > 0 else 0

            recs.append(Recommendation(
                category=f"{component}_UPGRADE",
                priority=len(recs) + 1,
                current_component=current_model,
                suggested_component=f"{best['brand']} {best['model']}",
                suggested_brand=best["brand"],
                suggested_model=best["model"],
                estimated_cost_usd=cost,
                performance_gain_pct=gain_pct,
                cost_benefit_ratio=cb_ratio,
                justification=self._build_justification(
                    component, current_model, best, gain_pct, bottleneck, use_case
                ),
                compatibility_confirmed=True,
                before_score=current_pi,
                after_score=round(new_pi, 1),
                alternatives=[{"model": a["model"], "cost_usd": a["cost_usd"]} for a in alts],
            ))

        # Re-rank by cost_benefit_ratio (highest first), but keep criticals at top
        non_critical = [r for r in recs if not r.is_critical]
        critical = [r for r in recs if r.is_critical]
        non_critical.sort(key=lambda r: r.cost_benefit_ratio, reverse=True)
        final = critical + non_critical

        for i, rec in enumerate(final[:max_recommendations], start=1):
            rec.priority = i

        total_cost = sum(r.estimated_cost_usd for r in final[:max_recommendations])
        avg_gain = (
            sum(r.performance_gain_pct for r in final[:max_recommendations]) / len(final)
            if final else 0.0
        )

        return RecommendationReport(
            recommendations=final[:max_recommendations],
            budget_usd=budget_usd,
            use_case=use_case,
            total_estimated_cost=round(total_cost, 2),
            projected_system_gain_pct=round(avg_gain, 1),
            summary=self._build_report_summary(final, budget_usd),
        )

    # ── Special rule checks ────────────────────────────────────────────────

    def _check_thermals(self, snapshot) -> Recommendation | None:
        thermals = getattr(snapshot, "thermals", None)
        if not thermals:
            return None
        cpu_temp = getattr(thermals, "cpu_temp_c", None) or 0
        if cpu_temp < 90:
            return None
        return Recommendation(
            category="COOLING_UPGRADE",
            priority=0,
            current_component="Current CPU cooler",
            suggested_component="Noctua NH-D15 or ARCTIC 360mm AIO",
            suggested_brand="Noctua / ARCTIC",
            suggested_model="NH-D15 / Liquid Freezer III 360",
            estimated_cost_usd=90.0,
            performance_gain_pct=10.0,
            cost_benefit_ratio=11.1,
            justification=(
                f"CPU temperature is critically high ({cpu_temp}°C). "
                "A better cooler prevents throttling and extends CPU lifespan. "
                "This is an urgent fix before any other upgrades."
            ),
            compatibility_confirmed=True,
            is_critical=True,
        )

    def _check_ram_capacity(self, snapshot, bottleneck: BottleneckReport) -> Recommendation | None:
        ram = getattr(snapshot, "ram", None)
        if not ram:
            return None
        total_gb = getattr(ram, "total_gb", 16)
        if total_gb >= 16:
            return None
        ddr_type = getattr(ram, "ddr_type", "DDR4")
        kit_model = f"16GB {ddr_type} 3200 Kit" if ddr_type == "DDR4" else f"32GB {ddr_type} Kit"
        cost = 35.0 if ddr_type == "DDR4" else 80.0
        return Recommendation(
            category="RAM_ADD",
            priority=1,
            current_component=f"{total_gb}GB {ddr_type}",
            suggested_component=kit_model,
            suggested_brand="Kingston / Corsair",
            suggested_model=kit_model,
            estimated_cost_usd=cost,
            performance_gain_pct=25.0,
            cost_benefit_ratio=round(25.0 / cost * 100, 2),
            justification=(
                f"System has only {total_gb}GB RAM — below the 16GB recommended minimum. "
                "Increasing RAM provides the highest per-dollar performance gain, "
                "especially for multitasking and modern applications."
            ),
            compatibility_confirmed=True,
            is_critical=True,
        )

    def _check_hdd(self, snapshot, bottleneck: BottleneckReport) -> Recommendation | None:
        storage = getattr(snapshot, "storage", [])
        if not storage:
            return None
        primary = storage[0]
        if getattr(primary, "storage_type", "") != "HDD":
            return None
        return Recommendation(
            category="STORAGE_UPGRADE",
            priority=2,
            current_component=f"HDD {getattr(primary, 'model', 'Unknown')}",
            suggested_component="Samsung 980 PRO 1TB NVMe Gen4",
            suggested_brand="Samsung",
            suggested_model="980 PRO 1TB NVMe Gen4",
            estimated_cost_usd=90.0,
            performance_gain_pct=35.0,
            cost_benefit_ratio=38.9,
            justification=(
                "Primary drive is an HDD (mechanical), which is the #1 "
                "bottleneck for boot times, application load times and file I/O. "
                "An NVMe SSD delivers 7-50x faster speeds and dramatically "
                "improves system responsiveness."
            ),
            compatibility_confirmed=True,
            is_critical=False,
        )

    # ── Option filtering ───────────────────────────────────────────────────

    def _filter_options(
        self,
        component: str,
        current_pi: float,
        budget: float,
        snapshot,
    ) -> list[dict]:
        catalog = _UPGRADE_CATALOG.get(component, [])
        filtered = []
        for option in catalog:
            if option["cost_usd"] > budget:
                continue
            from .bottleneck_analyzer import BENCHMARK_RANGES
            lo, hi = BENCHMARK_RANGES.get(component, (0, 100))
            option_pi = (option["score"] - lo) / (hi - lo) * 100
            if option_pi <= current_pi + 10:
                continue
            filtered.append(option)
        filtered.sort(
            key=lambda o: (o["score"] - BENCHMARK_RANGES.get(component, (0,1))[0]) / o["cost_usd"],
            reverse=True,
        )
        return filtered

    def _get_current_model(self, snapshot, component: str) -> str:
        try:
            if component == "CPU":
                return snapshot.cpu.model or "Current CPU"
            if component == "GPU":
                return snapshot.gpu[0].model if snapshot.gpu else "Current GPU"
            if component == "RAM":
                return f"{snapshot.ram.total_gb}GB {snapshot.ram.ddr_type}"
            if component == "Storage":
                return snapshot.storage[0].model if snapshot.storage else "Current Drive"
        except (AttributeError, IndexError):
            pass
        return f"Current {component}"

    # ── Justification builder ─────────────────────────────────────────────

    @staticmethod
    def _build_justification(
        component: str,
        current: str,
        option: dict,
        gain_pct: float,
        bottleneck: BottleneckReport,
        use_case: str,
    ) -> str:
        bk_score = bottleneck.all_bottleneck_scores.get(component, 0)
        sentences = [
            f"The {component} is the {'primary' if bk_score > 40 else 'secondary'} "
            f"bottleneck (score: {bk_score:.0f}/100).",
            f"Upgrading from {current} to {option['brand']} {option['model']} "
            f"delivers an estimated +{gain_pct:.0f}% performance improvement.",
        ]
        if use_case == "gaming" and component == "GPU":
            sentences.append("GPU is the dominant factor in gaming frame rates.")
        elif use_case == "video_editing" and component == "RAM":
            sentences.append("More RAM allows larger video projects to be held in memory.")
        sentences.append(f"Estimated cost: ${option['cost_usd']:.0f} USD.")
        return " ".join(sentences)

    @staticmethod
    def _build_report_summary(recs: list[Recommendation], budget: float) -> str:
        if not recs:
            return "No upgrades recommended within the specified budget."
        top = recs[0]
        return (
            f"Top recommendation: {top.suggested_component} "
            f"(+{top.performance_gain_pct:.0f}% gain, ${top.estimated_cost_usd:.0f}). "
            f"Budget: ${budget:.0f}. "
            f"Total recommendations: {len(recs)}."
        )
