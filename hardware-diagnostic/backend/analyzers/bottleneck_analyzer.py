"""
Bottleneck detection engine.

Implements the algorithm documented in docs/algorithms.md:
  1. Compute Performance Index (PI) per component from DB scores
  2. Analyze component pairs with weighted imbalance scoring
  3. Apply use-case modifiers
  4. Produce ranked BottleneckReport
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


# ── Data structures ───────────────────────────────────────────────────────

@dataclass
class ComponentScore:
    component: str          # "CPU" | "GPU" | "RAM" | "Storage"
    model: str
    pi: float               # 0-100 Performance Index
    raw_score: float
    tier: str
    release_year: int = 2020
    age_penalty: float = 0.0


@dataclass
class PairResult:
    component_a: str
    component_b: str
    pi_a: float
    pi_b: float
    delta: float
    bottleneck_side: str    # which side is weaker
    weight: float
    weighted_contribution: float


@dataclass
class BottleneckReport:
    limiting_component: str
    bottleneck_score: float         # 0-100
    performance_index: dict[str, float]
    all_bottleneck_scores: dict[str, float]
    pairs_analyzed: list[PairResult]
    use_case: str
    recommendation_priority: list[str]   # ordered from most to least urgent
    summary: str


# ── Benchmark reference ranges (from algorithms.md) ───────────────────────

BENCHMARK_RANGES: dict[str, tuple[float, float]] = {
    "CPU": (1_000, 80_000),       # Cinebench R23 nT
    "GPU": (500, 25_000),         # 3DMark TimeSpy
    "RAM": (15_000, 100_000),     # Bandwidth MB/s
    "Storage": (80, 14_000),      # Seq read MB/s
}

# Component pairs: (A, B, weight)
ANALYSIS_PAIRS: list[tuple[str, str, float]] = [
    ("CPU", "GPU", 0.35),
    ("CPU", "RAM", 0.20),
    ("GPU", "RAM", 0.15),
    ("CPU", "Storage", 0.15),
    ("RAM", "Storage", 0.15),
]

# Use-case multipliers per component
USE_CASE_MULTIPLIERS: dict[str, dict[str, float]] = {
    "gaming": {
        "GPU": 1.30, "CPU": 1.10, "RAM": 1.00, "Storage": 0.70,
    },
    "video_editing": {
        "CPU": 1.20, "RAM": 1.40, "GPU": 1.10, "Storage": 1.00,
    },
    "data_science": {
        "RAM": 1.50, "CPU": 1.30, "GPU": 1.20, "Storage": 0.80,
    },
    "office": {
        "Storage": 1.20, "RAM": 1.10, "CPU": 0.90, "GPU": 0.50,
    },
    "general": {
        "CPU": 1.00, "GPU": 1.00, "RAM": 1.00, "Storage": 1.00,
    },
}


class BottleneckAnalyzer:

    def __init__(self, db_manager=None):
        self._db = db_manager

    def analyze(
        self,
        cpu_model: str,
        gpu_model: str,
        ram_bandwidth_mbps: float,
        storage_seq_read_mbps: float,
        cpu_release_year: int = 2020,
        gpu_release_year: int = 2020,
        use_case: str = "general",
        raw_scores: dict[str, float] | None = None,
    ) -> BottleneckReport:
        """
        Main entry point. raw_scores can override DB lookup for any component.
        """
        scores = raw_scores or {}

        cpu_score = scores.get("CPU") or self._lookup_score("CPU", cpu_model)
        gpu_score = scores.get("GPU") or self._lookup_score("GPU", gpu_model)
        ram_score = scores.get("RAM") or ram_bandwidth_mbps
        sto_score = scores.get("Storage") or storage_seq_read_mbps

        component_scores: dict[str, ComponentScore] = {
            "CPU": self._build_cs("CPU", cpu_model, cpu_score, cpu_release_year),
            "GPU": self._build_cs("GPU", gpu_model, gpu_score, gpu_release_year),
            "RAM": ComponentScore("RAM", "Installed RAM", self._normalize("RAM", ram_score), ram_score, ""),
            "Storage": ComponentScore("Storage", "Primary Drive", self._normalize("Storage", sto_score), sto_score, ""),
        }

        pi = {c: cs.pi for c, cs in component_scores.items()}
        bk_votes: dict[str, float] = {c: 0.0 for c in pi}
        pairs: list[PairResult] = []

        for comp_a, comp_b, weight in ANALYSIS_PAIRS:
            pi_a = pi[comp_a]
            pi_b = pi[comp_b]
            delta = abs(pi_a - pi_b)
            weaker = comp_a if pi_a < pi_b else comp_b
            contribution = delta * weight
            bk_votes[weaker] += contribution
            pairs.append(PairResult(
                component_a=comp_a, component_b=comp_b,
                pi_a=pi_a, pi_b=pi_b,
                delta=round(delta, 2),
                bottleneck_side=weaker,
                weight=weight,
                weighted_contribution=round(contribution, 2),
            ))

        total_weight = sum(w for _, _, w in ANALYSIS_PAIRS)
        bk_scores: dict[str, float] = {}
        multipliers = USE_CASE_MULTIPLIERS.get(use_case, USE_CASE_MULTIPLIERS["general"])

        for comp, votes in bk_votes.items():
            base = (votes / total_weight) * 100
            # Apply critical thresholds
            if pi[comp] < 25:
                base *= 1.4
            if pi[comp] < 10:
                base *= 1.8
            # Apply use-case modifier
            bk_scores[comp] = round(base * multipliers.get(comp, 1.0), 2)

        ranked = sorted(bk_scores.items(), key=lambda x: x[1], reverse=True)
        limiting = ranked[0][0]
        priority_order = [c for c, _ in ranked]

        summary = self._build_summary(limiting, pi, bk_scores, use_case)

        return BottleneckReport(
            limiting_component=limiting,
            bottleneck_score=bk_scores[limiting],
            performance_index=pi,
            all_bottleneck_scores=bk_scores,
            pairs_analyzed=pairs,
            use_case=use_case,
            recommendation_priority=priority_order,
            summary=summary,
        )

    # ── Helpers ────────────────────────────────────────────────────────────

    def _normalize(self, component: str, score: float) -> float:
        lo, hi = BENCHMARK_RANGES[component]
        if hi == lo:
            return 50.0
        return round(max(0.0, min(100.0, (score - lo) / (hi - lo) * 100)), 2)

    def _build_cs(
        self, comp: str, model: str, raw: float, release_year: int
    ) -> ComponentScore:
        pi = self._normalize(comp, raw)
        age = max(0, date.today().year - release_year - 4)
        penalty = age * 5.0
        pi_adj = max(0.0, pi - penalty)
        return ComponentScore(
            component=comp, model=model, pi=pi_adj,
            raw_score=raw, tier=self._tier(pi_adj),
            release_year=release_year, age_penalty=penalty,
        )

    def _lookup_score(self, component: str, model: str) -> float:
        if self._db:
            score = self._db.get_benchmark_score(component, model)
            if score:
                return score
        return self._fallback_score(component, model)

    def _fallback_score(self, component: str, model: str) -> float:
        """Rough heuristic when DB is not available."""
        lo, hi = BENCHMARK_RANGES[component]
        return (lo + hi) / 2

    @staticmethod
    def _tier(pi: float) -> str:
        if pi >= 75:
            return "flagship"
        if pi >= 55:
            return "high"
        if pi >= 35:
            return "mid"
        if pi >= 15:
            return "budget"
        return "obsolete"

    @staticmethod
    def _build_summary(
        limiting: str, pi: dict[str, float],
        bk_scores: dict[str, float], use_case: str,
    ) -> str:
        pi_str = ", ".join(f"{k}: {v:.0f}" for k, v in sorted(pi.items()))
        return (
            f"Use case: {use_case}. "
            f"Primary bottleneck: {limiting} "
            f"(bottleneck score {bk_scores[limiting]:.1f}/100). "
            f"Performance indices — {pi_str}."
        )
