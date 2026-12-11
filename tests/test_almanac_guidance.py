from datetime import timedelta
import json

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from apps.divinations.models import DivinationSession
from apps.fortunes.models import Fortune, FortuneSet


@pytest.fixture
def completed_session(db):
    fortune_set = FortuneSet.objects.get(code="SIXTY_JIAZI")
    fortune = Fortune.objects.create(fortune_set=fortune_set, number=1, poem="春風得意", title="春風")
    return DivinationSession.objects.create(
        fortune_set=fortune_set,
        fortune=fortune,
        question="工作發展如何？",
        category="career",
        interaction_mode="click",
        status="completed",
        confirmed=True,
        ai_interpretation="工作宜穩健規劃。",
    )


def request_url(session):
    return f"/api/v1/divinations/{session.session_uuid}/almanac-guidance/"


def payload(start=None, end=None, question="我想詢問搬家日期"):
    start = start or timezone.localdate() + timedelta(days=1)
    end = end or start + timedelta(days=2)
    return {"question": question, "start_date": start.isoformat(), "end_date": end.isoformat()}


@pytest.mark.django_db
def test_almanac_guidance_returns_calendar_data_and_valid_llm_recommendations(completed_session, monkeypatch):
    start = timezone.localdate() + timedelta(days=1)
    response_json = json.dumps({"summary": "參考宜忌選日。", "recommendations": [{"date": start.isoformat(), "reason": "宜入宅。"}]}, ensure_ascii=False)
    calls = []

    def fake_chat(messages):
        calls.append(messages)
        return response_json

    monkeypatch.setattr("apps.ai_service.services._chat", fake_chat)
    response = APIClient().post(request_url(completed_session), payload(start, start + timedelta(days=2)), format="json")

    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data["almanac_days"]) == 3
    assert data["almanac_days"][0]["date"] == start.isoformat()
    assert data["almanac_days"][0]["yi"]
    assert data["almanac_source"] == "lunar-python 1.4.9"
    assert data["recommendations"][0]["date"] == start.isoformat()
    prompt = json.loads(calls[0][1]["content"])
    assert prompt["original_question"] == completed_session.question
    assert prompt["new_question"] == "我想詢問搬家日期"
    assert prompt["fortune"]["interpretation"] == completed_session.ai_interpretation
    assert prompt["calendar_days"][0]["yi"] == data["almanac_days"][0]["yi"]


@pytest.mark.django_db
def test_almanac_guidance_rejects_invalid_date_ranges_without_calling_llm(completed_session, monkeypatch):
    calls = []
    monkeypatch.setattr("apps.ai_service.services._chat", lambda messages: calls.append(messages) or "{}")
    today = timezone.localdate()
    cases = [
        payload(today - timedelta(days=1), today),
        payload(today + timedelta(days=2), today + timedelta(days=1)),
        payload(today, today + timedelta(days=90)),
    ]

    for item in cases:
        response = APIClient().post(request_url(completed_session), item, format="json")
        assert response.status_code == 400
    assert not calls


@pytest.mark.django_db
def test_almanac_guidance_rejects_recommendations_outside_requested_dates(completed_session, monkeypatch):
    outside = timezone.localdate() + timedelta(days=20)
    monkeypatch.setattr(
        "apps.ai_service.services._chat",
        lambda messages: json.dumps({"summary": "參考。", "recommendations": [{"date": outside.isoformat(), "reason": "宜入宅。"}]}),
    )
    response = APIClient().post(request_url(completed_session), payload(), format="json")
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "AI_RESPONSE_INVALID"


@pytest.mark.django_db
def test_almanac_guidance_rejects_malformed_llm_response(completed_session, monkeypatch):
    monkeypatch.setattr("apps.ai_service.services._chat", lambda messages: "不是 JSON")
    response = APIClient().post(request_url(completed_session), payload(), format="json")
    assert response.status_code == 502


@pytest.mark.django_db
def test_almanac_guidance_requires_completed_interpretation(completed_session, monkeypatch):
    completed_session.status = "confirmed"
    completed_session.save(update_fields=["status"])
    monkeypatch.setattr("apps.ai_service.services._chat", lambda messages: pytest.fail("LLM should not be called"))
    response = APIClient().post(request_url(completed_session), payload(), format="json")
    assert response.status_code == 409


@pytest.mark.django_db
def test_almanac_guidance_preserves_session_access_control(completed_session, monkeypatch):
    owner = get_user_model().objects.create_user(username="almanac-owner", password="test-password")
    completed_session.user = owner
    completed_session.save(update_fields=["user"])
    monkeypatch.setattr("apps.ai_service.services._chat", lambda messages: pytest.fail("LLM should not be called"))
    response = APIClient().post(request_url(completed_session), payload(), format="json")
    assert response.status_code == 403


@pytest.mark.django_db
def test_almanac_guidance_rejects_duplicate_or_unavailable_llm_dates(completed_session, monkeypatch):
    start = timezone.localdate() + timedelta(days=1)
    monkeypatch.setattr(
        "apps.ai_service.services._chat",
        lambda messages: json.dumps({"summary": "參考。", "recommendations": [
            {"date": start.isoformat(), "reason": "適合。"},
            {"date": start.isoformat(), "reason": "重複。"},
        ]}),
    )
    response = APIClient().post(request_url(completed_session), payload(start, start), format="json")
    assert response.status_code == 502


@pytest.mark.django_db
def test_overlapping_calendar_days_are_cached_without_sharing_mutable_results(completed_session, monkeypatch):
    from apps.ai_service.services import _almanac_day, almanac_guidance

    _almanac_day.cache_clear()
    monkeypatch.setattr("apps.ai_service.services._chat", lambda messages: '{"summary":"參考", "recommendations":[]}')
    start = timezone.localdate() + timedelta(days=1)
    first = almanac_guidance(completed_session, "搬家", start, start + timedelta(days=2))
    expected = first["almanac_days"][1]["yi"][:]
    first["almanac_days"][1]["yi"].append("不應保留")
    second = almanac_guidance(completed_session, "搬家", start + timedelta(days=1), start + timedelta(days=3))
    assert second["almanac_days"][0]["yi"] == expected
    assert _almanac_day.cache_info().hits == 2
    assert _almanac_day.cache_info().misses == 4
