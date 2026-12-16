from string import Formatter
from typing import get_args

import pytest

from investigator.i18n import _TEXT, LANGUAGES, kind_labels, label, sections, t
from investigator.review_models import CitationKind, Confidence, Recommendation, Stance, Verdict, YesNo

# Words spelled the same in Spanish: their label may equal the value.
SAME_IN_SPANISH = {"no", "neutral", "web"}


def _fields(text: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(text) if name}


def test_every_key_has_both_languages() -> None:
    for key, texts in _TEXT.items():
        assert set(texts) == set(LANGUAGES), key
        assert all(value.strip() for value in texts.values()), key


def test_placeholders_match_across_languages() -> None:
    # EC-3: a mismatch would raise KeyError at runtime
    for key, texts in _TEXT.items():
        assert _fields(texts["en"]) == _fields(texts["es"]), key


@pytest.mark.parametrize("enum", [Verdict, Recommendation, Confidence, YesNo, Stance, CitationKind])
def test_every_enum_value_has_a_spanish_label(enum: object) -> None:
    for value in get_args(enum):
        if value not in SAME_IN_SPANISH:
            assert label("es", value) != value, value


def test_english_labels_are_todays_text() -> None:
    assert label("en", "Supported") == "Supported"
    assert label("en", "Not independently verified") == "Not independently verified"
    assert label("en", "not_run") == "not run" and label("en", "data_check") == "data check"
    assert sections("en") == (
        "1. Summary",
        "2. Main claims",
        "3. Evidence check",
        "4. Data and code check",
        "5. Reporting gaps",
        "6. Questions for the authors",
        "7. Recommendation",
    )
    assert kind_labels("en")["unknown"] == "unknown kind (not in sources.csv)"


def test_spanish_verdict_labels() -> None:
    assert [label("es", v) for v in get_args(Verdict)] == [
        "Respaldada",
        "Parcialmente respaldada",
        "No respaldada",
        "No verificada de forma independiente",
        "No evaluable",
    ]
    assert label("es", "Minor revision") == "Revisión menor" and label("es", "High") == "Alta"


def test_unknown_label_falls_back_to_value() -> None:
    # EC-5
    assert label("es", "Some future value") == "Some future value"
    assert label("en", "Some future value") == "Some future value"


def test_sections_have_seven_entries_in_both_languages() -> None:
    for language in LANGUAGES:
        assert len(sections(language)) == 7
    assert sections("es")[0] == "1. Resumen"


def test_t_formats_and_does_not_reparse_values() -> None:
    assert t("en", "warn.code_failed", error="{x}") == "The code could not be reviewed: {x}"
    assert (
        t("es", "warn.few_claims", min=3, n=2) == "Se identificaron menos de 3 afirmaciones principales (2)."
    )
    with pytest.raises(KeyError):
        t("en", "no.such.key")


def test_web_purpose_display() -> None:
    # CR-2: purposes stay English in the data and are translated only for display
    from investigator.i18n import web_purpose

    for value in (
        "code repository",
        "linked supplement",
        "corrections/retractions search",
        "follow-up studies for P1",
    ):
        assert web_purpose("en", value) == value
    assert web_purpose("es", "corrections/retractions search") == "búsqueda de correcciones o retractaciones"
    assert web_purpose("es", "linked supplement") == "suplemento enlazado"
    assert web_purpose("es", "code repository") == "repositorio de código"
    assert web_purpose("es", "follow-up studies for 01_A") == "estudios de seguimiento de 01_A"
    assert web_purpose("es", "something new") == "something new"
