"""Regression and metrics over the labelled fixtures in ``data/eval``.

Usage (from ``backend/``)::

    python -m scripts.evaluate [--split dev|test|all] [--data-dir PATH]

Exit code 1 if any fixture no longer produces its pinned skills and score range, so
``make eval`` doubles as a regression gate. Precision, recall and F1 are micro-averaged over
the role's *required* skills against ``true_skills`` (the labelled ground truth).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.ml.catalog import Catalog, load_catalog
from app.ml.classifier import Status, classify, keyword_score
from app.ml.extractor import SkillMatcher
from app.ml.normalize import normalize

REPO_ROOT = Path(__file__).resolve().parents[2]
MIN_CASES_FOR_ACCURACY_CLAIMS = 30


@dataclass(frozen=True)
class EvalCase:
    id: str
    file: str
    job_id: str
    split: str
    true_skills: frozenset[str]
    expected_keyword_skills: frozenset[str]
    expected_score: tuple[float, float]
    notes: str


@dataclass(frozen=True)
class CaseResult:
    case: EvalCase
    required: frozenset[str]
    matched: frozenset[str]
    score: float
    tp: int
    fp: int
    fn: int

    @property
    def regression_errors(self) -> list[str]:
        """How this fixture differs from its pinned expectations (empty = pass)."""
        expected = self.case.expected_keyword_skills & self.required
        errors: list[str] = []
        if self.matched - expected:
            errors.append(f"unexpectedly matched {sorted(self.matched - expected)}")
        if expected - self.matched:
            errors.append(f"no longer matched {sorted(expected - self.matched)}")
        low, high = self.case.expected_score
        if not low <= self.score <= high:
            errors.append(f"score {self.score} outside pinned range [{low}, {high}]")
        return errors


@dataclass(frozen=True)
class EvalReport:
    results: tuple[CaseResult, ...]

    @staticmethod
    def _ratio(numerator: int, denominator: int) -> float:
        return numerator / denominator if denominator else 0.0

    @property
    def precision(self) -> float:
        tp = sum(r.tp for r in self.results)
        return self._ratio(tp, tp + sum(r.fp for r in self.results))

    @property
    def recall(self) -> float:
        tp = sum(r.tp for r in self.results)
        return self._ratio(tp, tp + sum(r.fn for r in self.results))

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0

    @property
    def regressions(self) -> list[tuple[str, list[str]]]:
        return [(r.case.id, r.regression_errors) for r in self.results if r.regression_errors]


def load_metadata(eval_dir: Path) -> dict[str, Any]:
    """Facts about how the labels were produced: ``annotators`` and ``cohens_kappa``."""
    doc = json.loads((eval_dir / "labels.json").read_text(encoding="utf-8"))
    return {"annotators": int(doc.get("annotators", 1)), "cohens_kappa": doc.get("cohens_kappa")}


def preliminary_notice(n_cases: int, annotators: int, kappa: float | None) -> str | None:
    """Why the numbers must not be quoted as accuracy, or None when they may be.

    Two conditions, from the plan: at least 30 labelled cases, and independent labels from
    at least two people with their agreement (Cohen's kappa) measured.
    """
    prefix = "PRELIMINARY PROTOTYPE EVALUATION: "
    if n_cases < MIN_CASES_FOR_ACCURACY_CLAIMS:
        return (
            f"{prefix}only {n_cases} labelled cases (< {MIN_CASES_FOR_ACCURACY_CLAIMS}). "
            "Do not quote these numbers as accuracy."
        )
    if annotators < 2:
        return (
            f"{prefix}{n_cases} cases, but the labels come from a single author, so no "
            "inter-annotator agreement was measured. Do not quote these numbers as accuracy."
        )
    if kappa is None:
        return (
            f"{prefix}{n_cases} cases labelled by {annotators} people, but Cohen's kappa "
            "(agreement between them) has not been recorded. "
            "Do not quote these numbers as accuracy."
        )
    return None


def load_cases(eval_dir: Path) -> list[EvalCase]:
    """Read ``labels.json``; raises ``ValueError`` on a malformed label file."""
    doc = json.loads((eval_dir / "labels.json").read_text(encoding="utf-8"))
    cases: list[EvalCase] = []
    for raw in doc["cases"]:
        file = raw["file"]
        if Path(file).name != file:
            raise ValueError(f"{raw['id']}: fixture file must be a bare file name, got {file!r}")
        true_skills = frozenset(raw["true_skills"])
        low, high = raw["expected_score"]
        cases.append(
            EvalCase(
                id=raw["id"],
                file=file,
                job_id=raw["job_id"],
                split=raw["split"],
                true_skills=true_skills,
                expected_keyword_skills=frozenset(raw.get("expected_keyword_skills", true_skills)),
                expected_score=(float(low), float(high)),
                notes=raw.get("notes", ""),
            )
        )
    return cases


def evaluate(catalog: Catalog, cases: Sequence[EvalCase], eval_dir: Path) -> EvalReport:
    """Run the keyword tier over ``cases`` (text fixtures read from ``eval_dir/fixtures``)."""
    matcher = SkillMatcher(catalog.skills.values())
    results: list[CaseResult] = []
    for case in cases:
        job = catalog.jobs[case.job_id]
        text = normalize((eval_dir / "fixtures" / case.file).read_text(encoding="utf-8"))
        skill_results = classify(job, matcher.extract(text))
        required = {r.skill_id for r in job.required}
        matched = frozenset(r.skill_id for r in skill_results if r.status is Status.MATCHED)
        truth = case.true_skills & required
        results.append(
            CaseResult(
                case=case,
                required=frozenset(required),
                matched=matched,
                score=keyword_score(skill_results),
                tp=len(matched & truth),
                fp=len(matched - truth),
                fn=len(truth - matched),
            )
        )
    return EvalReport(tuple(results))


def _print_report(report: EvalReport, label: str, notice: str | None) -> None:
    print(f"{'case':42} {'split':5} {'score':>6}  {'P':>4} {'R':>4}  result")
    for result in report.results:
        errors = result.regression_errors
        tp, fp, fn = result.tp, result.fp, result.fn
        p = tp / (tp + fp) if tp + fp else 0.0
        r = tp / (tp + fn) if tp + fn else 0.0
        status = "PASS" if not errors else "FAIL: " + "; ".join(errors)
        row = f"{result.case.id:42} {result.case.split:5} {result.score:6.1f}"
        print(f"{row}  {p:4.2f} {r:4.2f}  {status}")
    print(
        f"\nmicro-averaged over required skills ({label}, n={len(report.results)}): "
        f"precision {report.precision:.3f}  recall {report.recall:.3f}  F1 {report.f1:.3f}"
    )
    if notice:
        print(notice)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0] if __doc__ else None)
    parser.add_argument("--split", choices=["dev", "test", "all"], default="all")
    parser.add_argument("--data-dir", type=Path, default=REPO_ROOT / "data")
    args = parser.parse_args(argv)

    catalog = load_catalog(args.data_dir)
    cases = [c for c in load_cases(args.data_dir / "eval") if args.split in ("all", c.split)]
    report = evaluate(catalog, cases, args.data_dir / "eval")
    metadata = load_metadata(args.data_dir / "eval")
    # The caveat depends on the whole label set, not on the split being shown.
    total = len(load_cases(args.data_dir / "eval"))
    notice = preliminary_notice(total, metadata["annotators"], metadata["cohens_kappa"])
    _print_report(report, args.split, notice)
    return 1 if report.regressions else 0


if __name__ == "__main__":
    sys.exit(main())
