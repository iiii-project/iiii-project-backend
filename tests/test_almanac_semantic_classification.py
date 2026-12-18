import json

import pytest
from rest_framework.test import APIClient

from apps.ai_service.services import _classify_almanac_topics
from config.exceptions import DomainError


@pytest.mark.parametrize("response", ["not json", '{}', '{"topics":["不存在的類別"]}', '{"topics":"動土修造"}'])
def test_semantic_classifier_rejects_invalid_response(monkeypatch, response):
    monkeypatch.setattr("apps.ai_service.services._chat", lambda messages: response)
    with pytest.raises(DomainError) as error:
        _classify_almanac_topics("想把家裡的牆重新刷漆")
    assert error.value.default_code == "AI_RESPONSE_INVALID"


def test_semantic_classifier_allows_only_canonical_categories(monkeypatch):
    calls = []
    def fake(messages):
        calls.append(messages)
        return '```json\n{"topics":["動土修造","動土修造"]}\n```'
    monkeypatch.setattr("apps.ai_service.services._chat", fake)
    result = _classify_almanac_topics("家裡的牆要重新刷漆")
    assert [item["topic"] for item in result] == ["動土修造"]
    assert result[0]["terms"] == ["動土", "修造", "豎柱", "上梁"]
    assert json.loads(calls[0][1]["content"])["question"] == "家裡的牆要重新刷漆"


@pytest.mark.django_db
def test_semantic_classification_filters_renovation_days(monkeypatch):
    calls = []
    def fake(messages):
        calls.append(messages)
        context = json.loads(messages[1]["content"])
        if "categories" in context:
            return '{"topics":["動土修造"]}'
        day = context["calendar_days"][0]
        return json.dumps({"summary": "可安排修造。", "recommendations": [{"date": day["date"], "reason": "宜修造。"}]}, ensure_ascii=False)
    monkeypatch.setattr("apps.ai_service.services._chat", fake)
    response = APIClient().post("/api/v1/almanac/guidance/", {"question": "房子牆面想重新刷漆，何時請師傅來做好？"}, format="json")
    assert response.status_code == 200
    data = response.json()["data"]
    assert [topic["topic"] for topic in data["matched_topics"]] == ["動土修造"]
    context = json.loads(calls[1][1]["content"])
    terms = data["matched_topics"][0]["terms"]
    assert all(any(term in day["yi"] for term in terms) and not any(term in day["ji"] for term in terms) for day in context["calendar_days"])
    assert data["recommendations"][0]["date"] in {day["date"] for day in context["calendar_days"]}


@pytest.mark.django_db
def test_unrelated_question_has_no_recommendations(monkeypatch):
    monkeypatch.setattr("apps.ai_service.services._chat", lambda messages: '{"topics":[]}')
    response = APIClient().post("/api/v1/almanac/guidance/", {"question": "明天會下雨嗎？"}, format="json")
    assert response.status_code == 200
    assert response.json()["data"]["matched_topics"] == []
    assert response.json()["data"]["recommendations"] == []
