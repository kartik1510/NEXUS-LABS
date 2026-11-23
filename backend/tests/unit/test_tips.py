"""Rule-based resume tips. They need the resume text, so they are computed once, at upload."""

import pytest

from app.ml.tips import resume_tips

BULLET_WITH_NUMBER = "- Cut API latency by 35% across 12 services, measured over 6 weeks."
BULLET_WITHOUT_NUMBER = "- Worked with the payments team and the design group."


def build_resume(
    *,
    skills_section: bool = True,
    bullets: tuple[str, ...] = (BULLET_WITH_NUMBER,),
    email: str | None = "jane.doe@example.com",
    phone: str | None = "+44 7700 900123",
    paragraphs: int = 15,
) -> str:
    parts = ["Jane Doe", "Software Engineer"]
    if email:
        parts.append(email)
    if phone:
        parts.append(phone)
    parts.append("Summary")
    parts.append("Software engineer with eight years building web services for product teams.")
    parts.append("Experience")
    parts.extend(bullets)
    for index in range(paragraphs):
        parts.append(f"Built and shipped a service that handled traffic for {index + 1} teams.")
    if skills_section:
        parts.append("Skills")
        parts.append("Python, PostgreSQL, Docker, Git")
    return "\n".join(parts)


def codes(text: str) -> list[str]:
    return [tip.code for tip in resume_tips(text)]


def test_a_good_resume_raises_no_tips() -> None:
    good = build_resume()

    assert len(good.split()) >= 150, "the fixture must be long enough not to trip the length rule"
    assert resume_tips(good) == []


def test_a_resume_without_a_skills_section_is_flagged() -> None:
    assert "missing_skills_section" in codes(build_resume(skills_section=False))


def test_bullets_without_any_numbers_are_flagged() -> None:
    assert "no_measurable_bullets" in codes(build_resume(bullets=(BULLET_WITHOUT_NUMBER,)))


def test_bullets_with_numbers_are_not_flagged() -> None:
    assert "no_measurable_bullets" not in codes(build_resume())


def test_a_resume_with_no_bullets_at_all_is_not_flagged_for_bullets() -> None:
    # Nothing to measure is not the same as "your bullets have no outcomes in them".
    assert "no_measurable_bullets" not in codes(build_resume(bullets=()))


def test_a_very_short_resume_is_flagged() -> None:
    assert "too_short" in codes("Jane Doe\nSoftware Engineer\nWorked on software.")


def test_a_very_long_resume_is_flagged() -> None:
    long = build_resume(paragraphs=400)

    assert "too_long" in codes(long)


def test_a_resume_without_contact_details_is_flagged() -> None:
    assert "missing_contact" in codes(build_resume(email=None, phone=None))


def test_an_email_alone_counts_as_contact_details() -> None:
    assert "missing_contact" not in codes(build_resume(phone=None))


def test_a_phone_number_alone_counts_as_contact_details() -> None:
    assert "missing_contact" not in codes(build_resume(email=None))


def test_every_tip_has_a_code_and_a_message() -> None:
    tips = resume_tips("Jane Doe")

    assert tips
    for tip in tips:
        assert tip.code
        assert tip.message


def test_the_tips_come_back_in_a_stable_order() -> None:
    text = build_resume(
        skills_section=False, bullets=(BULLET_WITHOUT_NUMBER,), email=None, phone=None
    )

    assert codes(text) == [
        "missing_skills_section",
        "no_measurable_bullets",
        "missing_contact",
    ]


def test_an_empty_resume_is_only_too_short() -> None:
    assert codes("") == ["too_short"]


def test_tips_are_immutable() -> None:
    tip = resume_tips("Jane Doe")[0]

    with pytest.raises(AttributeError):
        tip.code = "something-else"  # type: ignore[misc]
