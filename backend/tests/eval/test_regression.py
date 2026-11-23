"""Regression over data/eval: every labelled fixture against expected skills and score ranges.

``make eval`` runs the same checks as a script; this test makes them part of ``make test``.
"""

from __future__ import annotations

import dataclasses
import json
import shutil
from pathlib import Path

import pytest

from app.ml.catalog import Catalog, load_catalog
from scripts.evaluate import EvalCase, evaluate, load_cases, load_metadata, main, preliminary_notice

EVAL_DIR = Path(__file__).resolve().parents[3] / "data" / "eval"
CASES = load_cases(EVAL_DIR)


@pytest.fixture(scope="module")
def catalog(data_dir: Path) -> Catalog:
    return load_catalog(data_dir)


def test_there_are_at_least_thirty_cases_across_all_six_roles(catalog: Catalog) -> None:
    assert len(CASES) >= 30
    assert {case.job_id for case in CASES} >= set(catalog.jobs)
    per_role = {job: sum(case.job_id == job for case in CASES) for job in catalog.jobs}
    assert all(count >= 3 for count in per_role.values()), per_role


def test_dev_and_held_out_test_splits_are_about_twenty_and_ten() -> None:
    dev = sum(case.split == "dev" for case in CASES)
    test = sum(case.split == "test" for case in CASES)

    assert (dev, test) == (20, 10)


def test_about_a_third_of_the_cases_are_paraphrase_or_known_keyword_misses() -> None:
    """The semantic tier needs cases the keyword tier gets wrong, or it has nothing to prove."""
    differing = [c for c in CASES if c.expected_keyword_skills != c.true_skills]

    assert len(differing) >= 10, len(differing)


def test_labels_are_internally_consistent(catalog: Catalog) -> None:
    ids = [case.id for case in CASES]
    assert len(ids) == len(set(ids))
    for case in CASES:
        assert (EVAL_DIR / "fixtures" / case.file).is_file(), case.id
        assert case.job_id in catalog.jobs, case.id
        assert case.split in {"dev", "test"}, case.id
        assert case.true_skills <= set(catalog.skills), case.id
        assert case.expected_keyword_skills <= set(catalog.skills), case.id
        low, high = case.expected_score
        assert 0.0 <= low <= high <= 100.0, case.id
        required = {r.skill_id: r.weight for r in catalog.jobs[case.job_id].required}
        by_hand = 100 * sum(w for s, w in required.items() if s in case.expected_keyword_skills)
        assert low <= by_hand / sum(required.values()) <= high, (
            f"{case.id}: range excludes {by_hand}"
        )


@pytest.mark.parametrize("case", CASES, ids=[case.id for case in CASES])
def test_fixture_matches_expected_skills_and_score_range(catalog: Catalog, case: EvalCase) -> None:
    [result] = evaluate(catalog, [case], EVAL_DIR).results
    required = {r.skill_id for r in catalog.jobs[case.job_id].required}

    assert result.matched == case.expected_keyword_skills & required, case.notes
    low, high = case.expected_score
    assert low <= result.score <= high, f"score {result.score} outside {case.expected_score}"


def test_metrics_are_micro_averaged_over_required_skills(catalog: Catalog) -> None:
    report = evaluate(catalog, CASES, EVAL_DIR)

    tp = sum(r.tp for r in report.results)
    fp = sum(r.fp for r in report.results)
    fn = sum(r.fn for r in report.results)
    assert report.precision == pytest.approx(tp / (tp + fp))
    assert report.recall == pytest.approx(tp / (tp + fn))
    assert 0.0 < report.f1 <= 1.0


def test_the_gate_flags_a_wrong_expected_skill_set(catalog: Catalog) -> None:
    case = CASES[0]
    wrong = dataclasses.replace(
        case, expected_keyword_skills=case.expected_keyword_skills - {"python"}
    )

    report = evaluate(catalog, [wrong], EVAL_DIR)

    assert report.regressions == [(case.id, ["unexpectedly matched ['python']"])]


def test_the_gate_flags_a_score_outside_the_pinned_range(catalog: Catalog) -> None:
    case = CASES[0]
    wrong = dataclasses.replace(case, expected_score=(10.0, 20.0))

    actual = evaluate(catalog, [case], EVAL_DIR).results[0].score
    [(_, errors)] = evaluate(catalog, [wrong], EVAL_DIR).regressions

    assert errors == [f"score {actual} outside pinned range [10.0, 20.0]"]


def test_main_passes_on_the_real_data_and_says_the_evaluation_is_preliminary(
    data_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--data-dir", str(data_dir)]) == 0

    output = capsys.readouterr().out
    assert "PRELIMINARY PROTOTYPE EVALUATION" in output
    assert "single author" in output  # 30 cases are enough, but one labeller is not
    assert "precision" in output and "F1" in output


def test_main_split_filter(data_dir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    expected = sum(case.split == "test" for case in CASES)

    assert main(["--data-dir", str(data_dir), "--split", "test"]) == 0

    assert f"n={expected}" in capsys.readouterr().out


def test_main_exits_non_zero_when_a_fixture_regresses(data_dir: Path, tmp_path: Path) -> None:
    copy = tmp_path / "data"
    shutil.copytree(data_dir, copy, ignore=shutil.ignore_patterns("cache"))
    labels = copy / "eval" / "labels.json"
    doc = json.loads(labels.read_text(encoding="utf-8"))
    doc["cases"][0]["expected_score"] = [0.0, 1.0]
    labels.write_text(json.dumps(doc), encoding="utf-8")

    assert main(["--data-dir", str(copy)]) == 1


def test_label_files_must_use_bare_fixture_names(data_dir: Path, tmp_path: Path) -> None:
    copy = tmp_path / "data"
    shutil.copytree(data_dir, copy, ignore=shutil.ignore_patterns("cache"))
    labels = copy / "eval" / "labels.json"
    doc = json.loads(labels.read_text(encoding="utf-8"))
    doc["cases"][0]["file"] = "../../../etc/passwd"
    labels.write_text(json.dumps(doc), encoding="utf-8")

    with pytest.raises(ValueError, match="bare file name"):
        load_cases(copy / "eval")


def test_the_label_file_declares_one_annotator_and_no_agreement_measure(data_dir: Path) -> None:
    metadata = load_metadata(data_dir / "eval")

    assert metadata == {"annotators": 1, "cohens_kappa": None}


@pytest.mark.parametrize(
    ("n", "annotators", "kappa", "expected"),
    [
        (12, 1, None, "only 12 labelled cases"),
        (12, 2, 0.8, "only 12 labelled cases"),
        (30, 1, None, "single author"),
        (30, 2, None, "kappa"),
    ],
)
def test_the_evaluation_stays_preliminary_until_enough_independent_labels(
    n: int, annotators: int, kappa: float | None, expected: str
) -> None:
    notice = preliminary_notice(n, annotators, kappa)

    assert notice is not None
    assert notice.startswith("PRELIMINARY PROTOTYPE EVALUATION")
    assert expected in notice


def test_a_well_supported_evaluation_carries_no_preliminary_notice() -> None:
    assert preliminary_notice(30, 2, 0.82) is None
    assert preliminary_notice(45, 3, 0.7) is None
