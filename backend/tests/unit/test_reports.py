"""Acceptance checks for an accurate report, its queue projection and its PDF."""

from datetime import UTC, datetime
from io import BytesIO

import pytest
from pydantic import ValidationError
from pypdf import PdfReader

from app.services.conversation import Intake, Symptom
from app.services.reports import Report, build_report, render_pdf


@pytest.fixture
def ravi():
    return Intake(
        name="Ravi",
        age=35,
        gender="Male",
        symptoms=[
            Symptom(
                name="headache",
                frequency="Frequently",
                frequency_detail="3 times per week",
                severity=7,
                duration="3 weeks",
                notes="Usually after work.",
            ),
            Symptom(name="dizziness"),
        ],
        history="None",
        medications="None",
        lifestyle="6 hours of sleep",
    )


def read_pdf(report):
    pdf = render_pdf(report)
    assert pdf.startswith(b"%PDF-")
    reader = PdfReader(BytesIO(pdf))
    return [" ".join(page.extract_text().split()) for page in reader.pages]


def test_report_reflects_exactly_the_reported_facts(ravi):
    report = build_report(ravi)
    assert report.name == "Ravi"
    assert report.age == 35
    assert report.gender == "Male"
    assert report.history == "None"
    assert report.medications == "None"
    assert report.lifestyle == "6 hours of sleep"
    assert report.symptoms == ravi.symptoms
    assert not report.urgent
    assert Report.model_validate_json(report.model_dump_json()) == report
    assert set(report.summary().model_dump()) == {
        "id",
        "created_at",
        "reviewed_at",
        "urgent",
        "name",
        "age",
        "gender",
    }
    assert report.summary().id == report.id


def test_regeneration_after_correction_preserves_previous_snapshot(ravi):
    initial = build_report(ravi)
    ravi.symptoms[0].severity = 5
    corrected = build_report(ravi)
    assert initial.symptoms[0].severity == 7
    assert corrected.symptoms[0].severity == 5
    assert initial.id != corrected.id
    assert corrected.symptoms[1].severity is None


def test_ravi_report_fits_on_one_page_and_keeps_symptoms_separate(ravi):
    [page] = read_pdf(build_report(ravi))
    assert "Ravi 35 Male" in page
    assert "Headache 3 times per week Frequently 7/10 3 weeks" in page
    assert "Dizziness Not recorded Not recorded Not recorded" in page
    assert page.count("7/10") == 1
    assert "Additional notes Headache Usually after work." in page
    assert "Medical history None Medications None Lifestyle 6 hours of sleep" in page
    assert "Awaiting review" in page
    assert "Urgent" not in page


def test_interrupted_visit_preserves_urgent_phrase_without_filling_gaps():
    warning = "My face is drooping."
    report = build_report(Intake(), urgent_reason=warning)
    assert report.summary().urgent
    assert report.urgent_reason == warning
    assert report.symptoms == []
    assert report.name is None
    assert report.medications is None
    [page] = read_pdf(report)
    assert "Urgent" in page
    assert warning in page
    assert "No structured symptoms recorded" in page
    assert "Medications Not recorded" in page


def test_invalid_urgent_flag_and_missing_reason_rejected(ravi):
    with pytest.raises(ValidationError):
        build_report(ravi, urgent_reason="  ")
    with pytest.raises(ValidationError):
        Report.model_validate({**build_report(ravi).model_dump(), "urgent": True})


def test_reviewer_status_and_local_time(ravi):
    report = build_report(ravi)
    report.reviewed_at = datetime(2026, 1, 5, 20, tzinfo=UTC)
    [page] = read_pdf(report)
    assert "Reviewed 06 Jan 2026 · 01:30 IST" in page
    assert "Awaiting review" not in page


def test_patient_text_is_literal_and_long_notes_continue_onto_next_page(ravi):
    literal = "<b>Ravi & Co</b>"
    ravi.name = literal
    ravi.symptoms[0].notes = "Aches\n" * 110 + "Final note."
    ravi.medications = '<img src="file:///private-data">'
    pages = read_pdf(build_report(ravi))
    assert len(pages) > 1
    assert literal in pages[0]
    assert sum(page.count("Aches") for page in pages) == 110
    assert "Final note." in pages[-1]
    assert ravi.medications in pages[-1]
