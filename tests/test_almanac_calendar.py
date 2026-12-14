from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.divinations.models import DivinationSession


@pytest.mark.django_db
def test_public_calendar_defaults_to_90_days_without_session_or_llm(monkeypatch):
    monkeypatch.setattr("apps.ai_service.services._chat", lambda messages: pytest.fail("LLM should not be called"))
    before = DivinationSession.objects.count()
    response = APIClient().get("/api/v1/almanac/")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    data = body["data"]
    today = timezone.localdate()
    assert data["start_date"] == today.isoformat()
    assert data["end_date"] == (today + timedelta(days=89)).isoformat()
    assert data["almanac_source"] == "lunar-python 1.4.9"
    assert len(data["almanac_days"]) == 90
    assert data["almanac_days"][0]["date"] == today.isoformat()
    assert set(data["almanac_days"][0]) == {"date", "lunar_date", "yi", "ji"}
    assert DivinationSession.objects.count() == before


@pytest.mark.django_db
def test_public_calendar_custom_range_matches_calendar_service():
    from datetime import date
    from apps.ai_service.services import almanac_calendar

    start = "2026-01-01"
    response = APIClient().get("/api/v1/almanac/", {"start_date": start, "days": 3})
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["start_date"] == start
    assert data["end_date"] == "2026-01-03"
    assert data["almanac_days"] == almanac_calendar(date(2026, 1, 1), date(2026, 1, 3))


@pytest.mark.django_db
@pytest.mark.parametrize("params", [
    {"days": 0}, {"days": 91}, {"days": "abc"}, {"start_date": "not-a-date"},
])
def test_public_calendar_rejects_invalid_parameters(params):
    response = APIClient().get("/api/v1/almanac/", params)
    assert response.status_code == 400
    assert response.json()["success"] is False
