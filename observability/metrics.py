"""In-process request metrics (JSON /metrics)."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field


@dataclass
class MetricsStore:
    query_total: int = 0
    query_success: int = 0
    query_refused_domain: int = 0
    query_errors: int = 0
    citation_verify_failures: int = 0
    cache_hits_semantic: int = 0
    cache_hits_embedding: int = 0
    stage_latency_ms: dict[str, list[float]] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def record_latency(self, stage: str, start: float) -> None:
        ms = (time.perf_counter() - start) * 1000
        with self._lock:
            self.stage_latency_ms.setdefault(stage, []).append(ms)
            # Keep last 500 samples per stage
            if len(self.stage_latency_ms[stage]) > 500:
                self.stage_latency_ms[stage] = self.stage_latency_ms[stage][-500:]

    def summary(self) -> dict:
        with self._lock:
            lat: dict[str, dict[str, float | int]] = {}
            for stage, samples in self.stage_latency_ms.items():
                if not samples:
                    continue
                lat[stage] = {
                    "count": len(samples),
                    "avg_ms": round(sum(samples) / len(samples), 2),
                    "p95_ms": round(sorted(samples)[int(len(samples) * 0.95) - 1], 2)
                    if len(samples) >= 2
                    else round(samples[0], 2),
                }
            return {
                "queries": {
                    "total": self.query_total,
                    "success": self.query_success,
                    "refused_domain": self.query_refused_domain,
                    "errors": self.query_errors,
                },
                "citation_verify_failures": self.citation_verify_failures,
                "cache": {
                    "semantic_hits": self.cache_hits_semantic,
                    "embedding_hits": self.cache_hits_embedding,
                },
                "stage_latency": lat,
            }


metrics = MetricsStore()
