import json
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.divinations.models import DivinationSession


URL = "/api/v1/almanac/guidance/"


@pytest.fixture(autouse=True)
def mock_topic_classification(monkeypatch):
    from apps.ai_service.almanac_terms import detect_almanac_topics
    monkeypatch.setattr("apps.ai_service.services._classify_almanac_topics", detect_almanac_topics)


@pytest.mark.django_db
def test_standalone_guidance_fuzzy_match_and_default_dates(monkeypatch):
    calls = []

    def chat(messages):
        calls.append(messages)
        context = json.loads(messages[1]["content"])
        return json.dumps({"summary": "參考宜忌。", "recommendations": [{"date": context["calendar_days"][0]["date"], "reason": "適合搬家。"}]})

    monkeypatch.setattr("apps.ai_service.services._chat", chat)
    before = DivinationSession.objects.count()
    response = APIClient().post(URL, {"question": "最近打算搬去新的地方住"}, format="json")
    assert response.status_code == 200
    data = response.json()["data"]
    today = timezone.localdate()
    assert data["start_date"] == today.isoformat()
    assert data["end_date"] == (today + timedelta(days=89)).isoformat()
    assert len(data["almanac_days"]) == 90
    assert data["matched_topics"][0]["topic"] == "搬家入宅"
    context = json.loads(calls[0][1]["content"])
    assert "fortune" not in context and "original_question" not in context
    assert all(any(term in day["yi"] for term in context["matched_almanac_terms"]) and not any(term in day["ji"] for term in context["matched_almanac_terms"]) for day in context["calendar_days"])
    assert data["recommendations"][0]["date"] in {day["date"] for day in context["calendar_days"]}
    assert data["recommendations"][0]["date"] in data["answer"]
    assert data["recommendations"][0]["reason"] in data["answer"]
    assert DivinationSession.objects.count() == before


@pytest.mark.django_db
@pytest.mark.parametrize("body", [{}, {"question": ""}, {"question": "a"}, {"question": "a" * 301}, {"question": "搬家", "end_date": "2000-01-01"}])
def test_standalone_validation(body):
    assert APIClient().post(URL, body, format="json").status_code == 400


@pytest.mark.django_db
def test_standalone_unknown_topic_skips_llm(monkeypatch):
    monkeypatch.setattr("apps.ai_service.services._chat", lambda messages: pytest.fail("unexpected LLM call"))
    response = APIClient().post(URL, {"question": "考試能不能上榜"}, format="json")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["matched_topics"] == [] and data["recommendations"] == []
    assert "搬家" in data["summary"]
    assert data["answer"] == data["summary"]


@pytest.mark.django_db
def test_standalone_no_candidate_skips_llm(monkeypatch):
    monkeypatch.setattr("apps.ai_service.services._candidate_days", lambda days, terms: [])
    monkeypatch.setattr("apps.ai_service.services._chat", lambda messages: pytest.fail("unexpected LLM call"))
    response = APIClient().post(URL, {"question": "想搬家"}, format="json")
    assert response.status_code == 200
    assert response.json()["data"]["recommendations"] == []


@pytest.mark.django_db
def test_standalone_rejects_unavailable_llm_date(monkeypatch):
    monkeypatch.setattr("apps.ai_service.services._chat", lambda messages: json.dumps({"summary": "參考", "recommendations": [{"date": "2000-01-01", "reason": "宜"}]}))
    response = APIClient().post(URL, {"question": "想搬家"}, format="json")
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "AI_RESPONSE_INVALID"
