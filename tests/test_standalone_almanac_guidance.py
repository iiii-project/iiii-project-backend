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
    monkeypatch.setattr("apps.ai_service.services._chat", lambda *args, **kwargs: pytest.fail("unexpected LLM call"))


@pytest.mark.django_db
def test_standalone_guidance_fuzzy_match_and_default_dates(monkeypatch):
    before = DivinationSession.objects.count()
    response = APIClient().post(URL, {"question": "最近打算搬去新的地方住"}, format="json")
    assert response.status_code == 200
    data = response.json()["data"]
    today = timezone.localdate()
    assert data["start_date"] == today.isoformat()
    assert data["end_date"] == (today + timedelta(days=89)).isoformat()
    assert len(data["almanac_days"]) == 90
    assert data["matched_topics"][0]["topic"] == "搬家入宅"
    terms = ["入宅", "移徙", "搬移"]
    eligible = [day for day in data["almanac_days"]
                if any(term in day["yi"] for term in terms)
                and not any(term in day["ji"] for term in terms)]
    assert len(eligible) > 5
    expected = [{"date": day["date"], "reason": "宜" + "、".join(term for term in terms if term in day["yi"]) + "。"}
                for day in eligible[:5]]
    assert data["recommendations"] == expected
    for item in expected:
        assert item["date"] in data["answer"] and item["reason"] in data["answer"]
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
