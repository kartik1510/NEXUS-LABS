"""SkillMatcher: aliases, longest match, negation, offsets, bounded snippets."""

import time
from collections.abc import Iterable
from pathlib import Path

import pytest

from app.ml.catalog import Skill, load_catalog
from app.ml.extractor import MAX_SNIPPET_CHARS, SkillMatcher
from app.ml.normalize import normalize


def skill(
    skill_id: str,
    name: str,
    aliases: Iterable[str] = (),
    *,
    case_sensitive: bool = False,
) -> Skill:
    return Skill(
        id=skill_id,
        name=name,
        category="practices",
        aliases=tuple(aliases),
        description=name,
        case_sensitive=case_sensitive,
    )


@pytest.fixture(scope="module")
def real_matcher(data_dir: Path) -> SkillMatcher:
    return SkillMatcher(load_catalog(data_dir).skills.values())


DOCKER = [skill("docker", "Docker", ["docker compose"])]


def fullwidth(word: str) -> str:
    """Full-width compatibility forms of ASCII letters (NFKC folds them back)."""
    return "".join(chr(ord(c) + 0xFEE0) if c.isascii() and c.isalpha() else c for c in word)


def test_alias_match_and_offsets(real_matcher: SkillMatcher) -> None:
    text = "Trained models with sklearn and pandas."
    hits = real_matcher.extract(text)

    hit = hits["scikit-learn"]
    assert text[hit.start : hit.end] == "sklearn"


def test_separator_variants_match(real_matcher: SkillMatcher) -> None:
    for text in ["scikit learn", "scikit-learn", "Scikit-Learn", "CI CD", "ci-cd", "CI / CD"]:
        hits = real_matcher.extract(text)
        assert ("scikit-learn" in hits) or ("ci-cd" in hits), text


def test_longest_match_wins_javascript_over_java(real_matcher: SkillMatcher) -> None:
    hits = real_matcher.extract("Wrote JavaScript for the UI")

    assert "javascript" in hits
    assert "java" not in hits


def test_java_and_javascript_both_found_when_both_present(real_matcher: SkillMatcher) -> None:
    hits = real_matcher.extract("Java/JavaScript developer")

    assert {"java", "javascript"} <= set(hits)


def test_special_names_each_hit_once(real_matcher: SkillMatcher) -> None:
    text = "Worked in C++ and C#, plus Node.js. Again C++ and Node.js."
    hits = real_matcher.extract(text)

    assert text[hits["c-plus-plus"].start : hits["c-plus-plus"].end] == "C++"
    assert text[hits["c-sharp"].start : hits["c-sharp"].end] == "C#"
    assert text[hits["nodejs"].start : hits["nodejs"].end] == "Node.js"
    assert text.index("C++") == hits["c-plus-plus"].start  # first occurrence


def test_substrings_do_not_match(real_matcher: SkillMatcher) -> None:
    hits = real_matcher.extract("Used NoSQL stores, MySQL, and notgit tooling")

    assert "sql" not in hits
    assert "mysql" in hits
    assert "git" not in hits


@pytest.mark.parametrize(
    ("text", "expect_docker"),
    [
        ("No experience with Docker", False),
        ("Worked without Docker for years", False),
        ("I have never used Docker", False),
        ("Candidates lack Docker", False),
        ("Not a Docker user", False),
        ("No complaints. Used Docker daily", True),  # cue in a different sentence
        ("Used Docker daily", True),
        ("There was no time, no budget, no sleep, no plan, no luck, no one; Docker saved us", True),
        ("No one on the team had ever heard of the thing in question, but I used Docker", True),
    ],
)
def test_negation_cues(text: str, expect_docker: bool) -> None:
    hits = SkillMatcher(DOCKER).extract(text)

    assert ("docker" in hits) is expect_docker


def test_known_limitation_not_only_x_but_y_drops_the_skill() -> None:
    """The spec's rule is blunt: a cue within 6 tokens drops the match."""
    hits = SkillMatcher(DOCKER).extract("Not only Python but Docker too")

    assert "docker" not in hits


def test_later_non_negated_occurrence_still_counts() -> None:
    text = "Never used Docker. Later I used Docker daily."
    hits = SkillMatcher(DOCKER).extract(text)

    assert hits["docker"].start == text.rindex("Docker")


def test_negated_long_match_does_not_leak_the_shorter_alias() -> None:
    hits = SkillMatcher(DOCKER).extract("No Docker Compose experience")

    assert hits == {}


def test_single_character_forms_ignored() -> None:
    skills = [skill("rlang", "R", ["r"]), skill("c", "C")]
    hits = SkillMatcher(skills).extract("plan r b, R&D, grade C, section C")

    assert hits == {}


def test_case_sensitive_english_word_skills() -> None:
    skills = [
        skill("express", "Express", ["Express.js"], case_sensitive=True),
        skill("spark", "Spark", ["Apache Spark"], case_sensitive=True),
    ]
    matcher = SkillMatcher(skills)

    assert matcher.extract("express interest in sparkling water") == {}
    assert set(matcher.extract("Built APIs with Express and Apache Spark")) == {"express", "spark"}


def test_bounded_snippet_without_punctuation() -> None:
    filler = "worked on many different internal projects over the years " * 90
    text = f"{filler}Docker {filler}"
    hit = SkillMatcher(DOCKER).extract(text)["docker"]

    assert len(text) > 5000
    assert len(hit.snippet) <= MAX_SNIPPET_CHARS
    assert "Docker" in hit.snippet
    assert text[hit.snippet_start : hit.snippet_start + len(hit.snippet)] == hit.snippet
    assert hit.snippet_start <= hit.start < hit.end <= hit.snippet_start + len(hit.snippet)


def test_short_sentence_is_the_snippet() -> None:
    text = "Intro line.\nBuilt APIs with Docker and Python\nMore."
    hit = SkillMatcher(DOCKER).extract(text)["docker"]

    assert hit.snippet == "Built APIs with Docker and Python"


def test_empty_and_whitespace_text() -> None:
    matcher = SkillMatcher(DOCKER)

    assert matcher.extract("") == {}
    assert matcher.extract("  \n\t  ") == {}


def test_hostile_text_is_matched_after_normalisation(real_matcher: SkillMatcher) -> None:
    raw = f"{fullwidth('Docker')}, Pyt\x00hon and scikit{chr(0x2011)}learn, C{chr(0x200B)}++"
    hits = real_matcher.extract(normalize(raw))

    assert {"docker", "python", "scikit-learn", "c-plus-plus"} <= set(hits)


def test_many_candidates_stay_fast() -> None:
    text = "Docker " * 50_000
    started = time.perf_counter()
    hits = SkillMatcher(DOCKER).extract(text)
    elapsed = time.perf_counter() - started

    assert hits["docker"].start == 0
    assert elapsed < 3.0


def test_pathological_input_stays_fast(real_matcher: SkillMatcher) -> None:
    text = "ci " * 30_000 + "a-" * 30_000
    started = time.perf_counter()
    real_matcher.extract(text)

    assert time.perf_counter() - started < 3.0


def test_a_wrapped_line_does_not_hide_a_negation() -> None:
    """PDF text wraps mid-sentence; 'never' on one line still negates 'Docker' on the next."""
    assert SkillMatcher(DOCKER).extract("so I have never\nworked with Docker.") == {}


def test_a_new_capitalised_line_is_still_a_new_sentence() -> None:
    assert "docker" in SkillMatcher(DOCKER).extract("No complaints\nUsed Docker daily")


@pytest.mark.parametrize(
    ("text", "skill_id"),
    [
        ("Set up continuous\nintegration for the team.", "ci-cd"),
        ("Studied Machine\nLearning at university.", "machine-learning"),
        ("Used scikit-\nlearn for models.", "scikit-learn"),
        ("Built APIs. Scikit - learn models.", "scikit-learn"),
    ],
)
def test_a_match_wrapped_over_lines_keeps_the_whole_match_inside_the_snippet(
    real_matcher: SkillMatcher, text: str, skill_id: str
) -> None:
    hit = real_matcher.extract(text)[skill_id]

    snippet_end = hit.snippet_start + len(hit.snippet)
    assert hit.snippet_start <= hit.start < hit.end <= snippet_end
    assert text[hit.start : hit.end] in hit.snippet.replace("\n", "\n")


def test_a_long_run_of_separators_is_not_a_skill_name(real_matcher: SkillMatcher) -> None:
    assert "scikit-learn" not in real_matcher.extract("scikit" + "-" * 600 + "learn")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Python+Django", {"python", "django"}),
        ("Java+Spring Boot+MySQL", {"java", "spring-boot", "mysql"}),
        ("React+Redux", {"react", "redux"}),
        ("HTML+CSS+JavaScript", {"html", "css", "javascript"}),
        ("Python + Django", {"python", "django"}),
    ],
)
def test_plus_joined_skill_lists_match_each_skill(
    real_matcher: SkillMatcher, text: str, expected: set[str]
) -> None:
    assert expected <= set(real_matcher.extract(text))


def test_c_plus_plus_still_matches_once_and_is_not_split(real_matcher: SkillMatcher) -> None:
    hits = real_matcher.extract("Worked in C++ and C++11 code.")

    assert [text for text in ("c-plus-plus",) if text in hits] == ["c-plus-plus"]
    assert "c" not in hits


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("SKILLS: PYTHON, PANDAS, EXCEL, SQL", {"python", "pandas", "excel", "sql"}),
        ("REACT, REDUX, FLASK", {"react", "redux", "flask"}),
        ("ADVANCED EXCEL AND EXPRESS.JS", {"excel", "express"}),
    ],
)
def test_all_caps_forms_of_case_sensitive_skills_match(
    real_matcher: SkillMatcher, text: str, expected: set[str]
) -> None:
    assert expected <= set(real_matcher.extract(text))


@pytest.mark.parametrize(
    "text",
    ["I react quickly to bugs.", "We excel at teamwork.", "I express myself through design."],
)
def test_lower_case_english_words_still_do_not_match(real_matcher: SkillMatcher, text: str) -> None:
    hits = set(real_matcher.extract(text))

    assert not hits & {"react", "excel", "express"}
