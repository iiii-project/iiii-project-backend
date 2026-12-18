import os
from pathlib import Path

import pytest
from rest_framework.test import APIClient

from apps.ai_service.services import _classify_almanac_topics
from config.exceptions import DomainError


@pytest.fixture
def real_model():
    path = Path(os.environ.get("ALMANAC_MODEL_DIR", "/app/models/almanac"))
    if not (path / "model.onnx").exists():
        pytest.skip("Set ALMANAC_MODEL_DIR to the pinned ONNX model directory")


@pytest.mark.parametrize(("question", "expected"), [
    ("家裡的牆重新刷漆請師傅來", ["動土修造"]),
    ("浴室要打掉重做，什麼時候請師傅進場？", ["動土修造"]),
    ("浴室磁磚打掉重新整理，找工人哪天施工？", ["動土修造"]),
    ("想跟男朋友共組家庭舉辦儀式", ["結婚嫁娶"]),
    ("我準備將所有家具運往新的住處", ["搬家入宅"]),
    ("何時開始營業迎接顧客", ["開市開業"]),
    ("安排飛往日本度假", ["出行遠行"]),
    ("我要把頭髮剪短", ["理髮整容"]),
    ("買新房子什麼時候好", ["簽約交易"]),
    ("明天會下雨嗎", []),
    ("最近財運怎麼樣", []),
    ("我跟男友感情不順怎麼辦", []),
    ("老闆對我不滿意怎麼辦", []),
    ("不打算結婚", []),
    ("我想搬家和結婚", ["搬家入宅", "結婚嫁娶"]),
])
def test_real_model_unseen_paraphrases_and_negatives(real_model, question, expected, monkeypatch):
    monkeypatch.setattr("apps.ai_service.services._chat", lambda *args: pytest.fail("classifier called chat"))
    assert [item["topic"] for item in _classify_almanac_topics(question)] == expected


def test_classifier_failure_is_not_misreported_as_no_match(monkeypatch):
    def fail(question):
        raise OSError("model missing")
    monkeypatch.setattr("apps.ai_service.services.classify_almanac_topics", fail)
    with pytest.raises(DomainError) as error:
        _classify_almanac_topics("想要搬家")
    assert error.value.default_code == "ALMANAC_CLASSIFIER_UNAVAILABLE"


@pytest.mark.django_db
def test_semantic_classification_filters_renovation_days(real_model, monkeypatch):
    monkeypatch.setattr("apps.ai_service.services._chat", lambda *args: pytest.fail("unexpected chat call"))
    response = APIClient().post("/api/v1/almanac/guidance/", {"question": "家裡的牆重新刷漆請師傅來"}, format="json")
    assert response.status_code == 200
    data = response.json()["data"]
    assert [topic["topic"] for topic in data["matched_topics"]] == ["動土修造"]
    terms = data["matched_topics"][0]["terms"]
    days = {day["date"]: day for day in data["almanac_days"]}
    assert data["recommendations"]
    for recommendation in data["recommendations"]:
        day = days[recommendation["date"]]
        assert any(term in day["yi"] for term in terms)
        assert not any(term in day["ji"] for term in terms)



@pytest.mark.django_db
def test_unrelated_question_has_no_recommendations(real_model, monkeypatch):
    monkeypatch.setattr("apps.ai_service.services._chat", lambda *args: pytest.fail("unexpected chat call"))
    response = APIClient().post("/api/v1/almanac/guidance/", {"question": "明天會下雨嗎？"}, format="json")
    assert response.status_code == 200
    assert response.json()["data"]["matched_topics"] == []
    assert response.json()["data"]["recommendations"] == []
