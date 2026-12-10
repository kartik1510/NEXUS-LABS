"""Keyword versus hybrid on the labelled fixtures: threshold sweep, test-split comparison, latency.

Usage (from ``backend/``, needs the ``semantic`` extra and the cached model)::

    python -m scripts.download_model
    python -m scripts.compare_tiers                 # sweep on dev, choose, score the test split
    python -m scripts.compare_tiers --threshold 0.8 # skip the choice and use this threshold

Method: every skill that the keyword tier did not find gets its best resume-sentence similarity.
The threshold is chosen on the **dev** split only (best F1, ties to the higher threshold) and the
**held-out test** split is then scored with that threshold. The hybrid tier's prediction for a
skill is "matched or uncertain"; the keyword tier's is "matched". Intervals are 95% percentile
bootstrap intervals over resumes. Results are written to ``data/eval/results/``.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

from app.ml.catalog import Catalog, load_catalog
from app.ml.normalize import normalize
from scripts.evaluate import (
    REPO_ROOT,
    EvalCase,
    evaluate,
    load_cases,
    load_metadata,
    preliminary_notice,
)
from scripts.metrics import Counts, bootstrap_ci, choose_threshold, micro_prf, paired_bootstrap_diff

THRESHOLDS = [round(0.60 + 0.02 * i, 2) for i in range(16)]  # 0.60 .. 0.90


@dataclass(frozen=True)
class CaseData:
    """One fixture, with everything needed to score either tier at any threshold."""

    case_id: str
    split: str
    required: frozenset[str]
    truth: frozenset[str]  # true skills, restricted to the role's required skills
    matched: frozenset[str]  # required skills the keyword tier found
    similarity: Mapping[str, float]  # best sentence similarity for each skill it did not find


def case_counts(
    required: frozenset[str], truth: frozenset[str], predicted: frozenset[str]
) -> Counts:
    truth, predicted = truth & required, predicted & required
    return len(predicted & truth), len(predicted - truth), len(truth - predicted)


def keyword_counts(data: CaseData) -> Counts:
    return case_counts(data.required, data.truth, data.matched)


def hybrid_predicted(data: CaseData, threshold: float) -> frozenset[str]:
    extra = {skill for skill, value in data.similarity.items() if value >= threshold}
    return data.matched | frozenset(extra & data.required)


def hybrid_counts(data: CaseData, threshold: float) -> Counts:
    return case_counts(data.required, data.truth, hybrid_predicted(data, threshold))


def uncertain_counts(data: CaseData, threshold: float) -> tuple[int, int]:
    """(skills the semantic tier marked uncertain, how many of those are truly present)."""
    uncertain = hybrid_predicted(data, threshold) - data.matched
    return len(uncertain), len(uncertain & data.truth)


@dataclass(frozen=True)
class SweepRow:
    threshold: float
    precision: float
    recall: float
    f1: float
    uncertain: int
    uncertain_present: int


def sweep(data: Sequence[CaseData], thresholds: Sequence[float]) -> list[SweepRow]:
    rows: list[SweepRow] = []
    for threshold in thresholds:
        counts = [hybrid_counts(d, threshold) for d in data]
        precision, recall, f1 = micro_prf(*(sum(c[i] for c in counts) for i in range(3)))
        uncertain = [uncertain_counts(d, threshold) for d in data]
        rows.append(
            SweepRow(
                threshold,
                precision,
                recall,
                f1,
                sum(u[0] for u in uncertain),
                sum(u[1] for u in uncertain),
            )
        )
    return rows


# ------------------------------------------------------------------ real-model orchestration


def collect(
    catalog: Catalog, cases: Sequence[EvalCase], eval_dir: Path, tier: Any
) -> list[CaseData]:
    """Score the keyword tier, then ask ``tier`` (threshold -1, so everything comes back) for the
    best similarity of every skill the keyword tier missed."""
    report = evaluate(catalog, cases, eval_dir)
    collected: list[CaseData] = []
    for result in report.results:
        case = result.case
        text = normalize((eval_dir / "fixtures" / case.file).read_text(encoding="utf-8"))
        missing = sorted(result.required - result.matched)
        evidence = tier.find(text, missing)
        similarity = {skill: float(ev.similarity or 0.0) for skill, ev in evidence.items()}
        collected.append(
            CaseData(
                case.id,
                case.split,
                result.required,
                case.true_skills & result.required,
                result.matched,
                similarity,
            )
        )
    return collected


def _machine() -> dict[str, Any]:
    model = "unknown"
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("model name"):
                model = line.split(":", 1)[1].strip()
                break
    except OSError:
        model = platform.processor() or "unknown"
    try:
        import os

        cores = os.cpu_count()
    except OSError:
        cores = None
    return {
        "cpu": model,
        "logical_cores": cores,
        "os": platform.platform(),
        "python": platform.python_version(),
    }


def measure_latency(
    run: Callable[[], object], repeats: int = 50, warmup: int = 3
) -> dict[str, float]:
    for _ in range(warmup):
        run()
    samples: list[float] = []
    for _ in range(repeats):
        started = time.perf_counter()
        run()
        samples.append((time.perf_counter() - started) * 1000)
    samples.sort()
    return {
        "median_ms": round(statistics.median(samples), 2),
        "p95_ms": round(samples[min(len(samples) - 1, int(0.95 * len(samples)))], 2),
        "runs": float(repeats),
    }


def _row(name: str, counts: Sequence[Counts], seed: int) -> dict[str, Any]:
    totals = [sum(c[i] for c in counts) for i in range(3)]
    precision, recall, f1 = micro_prf(*totals)
    interval = bootstrap_ci(counts, n=2000, seed=seed)
    return {
        "tier": name,
        "tp": totals[0],
        "fp": totals[1],
        "fn": totals[2],
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "ci95": {k: [round(v[0], 4), round(v[1], 4)] for k, v in interval.items()},
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--data-dir", type=Path, default=REPO_ROOT / "data")
    parser.add_argument("--threshold", type=float, default=None, help="skip the dev sweep")
    parser.add_argument("--skip-latency", action="store_true")
    parser.add_argument(
        "--dev-only",
        action="store_true",
        help="print the dev-split sweep and stop; never scores the held-out test split",
    )
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args(argv)

    from app.core.config import Settings
    from app.core.errors import ModelUnavailable
    from app.ml.semantic import SentenceTransformerEncoder
    from app.services.semantic_tier import SemanticTier

    catalog = load_catalog(args.data_dir)
    eval_dir = args.data_dir / "eval"
    cases = load_cases(eval_dir)
    settings = Settings(_env_file=None)
    encoder = SentenceTransformerEncoder(settings.embedding_model)
    tier = SemanticTier(
        encoder, catalog.skills, args.data_dir / "cache", settings.embedding_model, -1.0
    )
    try:
        data = collect(catalog, cases, eval_dir, tier)
    except ModelUnavailable as exc:
        print(
            f"The embedding model is not available: {exc}. Run: python -m scripts.download_model",
            file=sys.stderr,
        )
        return 1

    dev = [d for d in data if d.split == "dev"]
    test = [d for d in data if d.split == "test"]
    rows = sweep(dev, THRESHOLDS)
    chosen = (
        args.threshold
        if args.threshold is not None
        else choose_threshold({r.threshold: r.f1 for r in rows})
    )

    print(
        f"Threshold sweep on the dev split (n={len(dev)}); keyword-only F1 on dev = "
        f"{micro_prf(*(sum(keyword_counts(d)[i] for d in dev) for i in range(3)))[2]:.3f}"
    )
    print(
        f"{'threshold':>9} {'precision':>9} {'recall':>7} {'F1':>6} "
        f"{'uncertain':>9} {'truly present':>13}"
    )
    for r in rows:
        mark = "  <- chosen" if r.threshold == chosen else ""
        print(
            f"{r.threshold:>9.2f} {r.precision:>9.3f} {r.recall:>7.3f} {r.f1:>6.3f} "
            f"{r.uncertain:>9} {r.uncertain_present:>13}{mark}"
        )

    if args.dev_only:
        print(f"\nchosen threshold (best dev F1): {chosen:.2f}. The test split was not scored.")
        return 0

    keyword_per_case = [keyword_counts(d) for d in test]
    hybrid_per_case = [hybrid_counts(d, chosen) for d in test]
    comparison: dict[str, Any] = {
        "threshold": chosen,
        "split": "test",
        "n_cases": len(test),
        "keyword": _row("keyword", keyword_per_case, args.seed),
        "hybrid": _row("hybrid", hybrid_per_case, args.seed),
        "difference_hybrid_minus_keyword_ci95": {
            k: [round(v[0], 4), round(v[1], 4)]
            for k, v in paired_bootstrap_diff(
                keyword_per_case, hybrid_per_case, n=2000, seed=args.seed
            ).items()
        },
    }
    uncertain = [uncertain_counts(d, chosen) for d in test]
    comparison["uncertain_on_test"] = {
        "marked_uncertain": sum(u[0] for u in uncertain),
        "truly_present": sum(u[1] for u in uncertain),
    }
    print(f"\nHeld-out test split (n={len(test)}), threshold {chosen:.2f}")
    for tier_name in ("keyword", "hybrid"):
        t = comparison[tier_name]
        print(
            f"{tier_name:>8}: P {t['precision']:.3f}  R {t['recall']:.3f}  F1 {t['f1']:.3f}"
            f"   95% CI F1 {t['ci95']['f1']}"
        )
    print(
        "difference (hybrid - keyword) 95% CI: "
        f"{comparison['difference_hybrid_minus_keyword_ci95']}"
    )
    u = comparison["uncertain_on_test"]
    print(f"uncertain skills: {u['marked_uncertain']} marked, {u['truly_present']} truly present")

    results_dir = eval_dir / "results"
    results_dir.mkdir(exist_ok=True)
    metadata = load_metadata(eval_dir)
    notice = preliminary_notice(len(cases), metadata["annotators"], metadata["cohens_kappa"])
    header = {
        "generated": date.today().isoformat(),
        "model": settings.embedding_model,
        "preliminary_notice": notice,
        "machine": _machine(),
    }
    (results_dir / "sweep.json").write_text(
        json.dumps(
            {
                **header,
                "split": "dev",
                "rows": [asdict(r) for r in rows],
                "chosen_threshold": chosen,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    if not args.skip_latency:
        comparison["latency"] = _latency(args.data_dir, chosen)
        print(f"latency (full analysis, 50 runs): {comparison['latency']}")
    (results_dir / "comparison.json").write_text(
        json.dumps({**header, **comparison}, indent=2) + "\n", encoding="utf-8"
    )
    if notice:
        print(f"\n{notice}")
    return 0


def _latency(data_dir: Path, threshold: float) -> dict[str, Any]:
    """Median and p95 of one full analysis (parse, match, store), without and with the model."""
    from app.core.config import Settings
    from app.main import create_app
    from app.ml.classifier import Evidence
    from app.services.semantic_tier import build_semantic_tier
    from tests.files import make_pdf

    pdf = make_pdf(
        ["Skills: Python, SQL, Git, REST APIs, Docker.\nBuilt services and wrote unit tests.\n" * 3]
    )

    class NoSemanticMatches:
        """Finds nothing, which leaves the keyword matching on its own."""

        status = "ready"

        def warm(self) -> None:
            pass

        def find(self, text: str, missing_skill_ids: Sequence[str]) -> Mapping[str, Evidence]:
            return {}

    keyword_app = create_app(
        Settings(_env_file=None, database_url="sqlite://", data_dir=data_dir),
        semantic=NoSemanticMatches(),
    )
    keyword = measure_latency(
        lambda: keyword_app.state.service.analyze(pdf, "junior-backend-engineer")
    )
    settings = Settings(
        _env_file=None,
        database_url="sqlite://",
        data_dir=data_dir,
        semantic_threshold=threshold,
    )
    tier = build_semantic_tier(load_catalog(data_dir), settings)
    tier.warm()
    hybrid_app = create_app(settings, semantic=tier)
    hybrid = measure_latency(
        lambda: hybrid_app.state.service.analyze(pdf, "junior-backend-engineer")
    )
    return {"keyword": keyword, "hybrid": hybrid}


if __name__ == "__main__":
    sys.exit(main())
