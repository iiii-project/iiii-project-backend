from datetime import timedelta
import json

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from apps.divinations.models import DivinationSession
from apps.fortunes.models import Fortune, FortuneSet


@pytest.fixture(autouse=True)
def mock_topic_classification(monkeypatch):
    from apps.ai_service.almanac_terms import detect_almanac_topics
    from apps.ai_service.services import _candidate_days
    def classify(question):
        if question == "我想詢問這件事的時機":
            return [{"topic": "測試事項", "keywords": [], "terms": ["測試"]}]
        return detect_almanac_topics(question)
    def candidates(days, terms):
        return days if terms == ["測試"] else _candidate_days(days, terms)
    monkeypatch.setattr("apps.ai_service.services._classify_almanac_topics", classify)
    monkeypatch.setattr("apps.ai_service.services._candidate_days", candidates)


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


def payload(start=None, end=None, question="我想詢問這件事的時機"):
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
    assert start.isoformat() in data["answer"] and "宜入宅" in data["answer"]
    prompt = json.loads(calls[0][1]["content"])
    assert prompt["original_question"] == completed_session.question
    assert prompt["new_question"] == "我想詢問這件事的時機"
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
    first = almanac_guidance(completed_session, "這件事", start, start + timedelta(days=2))
    expected = first["almanac_days"][1]["yi"][:]
    first["almanac_days"][1]["yi"].append("不應保留")
    second = almanac_guidance(completed_session, "這件事", start + timedelta(days=1), start + timedelta(days=3))
    assert second["almanac_days"][0]["yi"] == expected
    assert _almanac_day.cache_info().hits == 2
    assert _almanac_day.cache_info().misses == 4


@pytest.mark.django_db
def test_detected_topic_only_sends_matching_candidate_days_to_llm(completed_session, monkeypatch):
    """問事命中農民曆事項時，只有「宜」包含該事項的日子會送進 LLM。"""
    from apps.ai_service.services import almanac_calendar

    start = timezone.localdate() + timedelta(days=1)
    end = start + timedelta(days=59)
    days = almanac_calendar(start, end)
    movable = [day for day in days if "入宅" in day["yi"] and "入宅" not in day["ji"]]
    assert movable, "測試區間內需要至少一個宜入宅的日子"
    calls = []

    def fake_chat(messages):
        calls.append(messages)
        return json.dumps({"summary": "可選這天。", "recommendations": [{"date": movable[0]["date"], "reason": "宜入宅。"}]}, ensure_ascii=False)

    monkeypatch.setattr("apps.ai_service.services._chat", fake_chat)
    response = APIClient().post(
        request_url(completed_session),
        payload(start, end, question="請問什麼時候適合搬家"),
        format="json",
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert [topic["topic"] for topic in data["matched_topics"]] == ["搬家入宅"]
    assert len(data["almanac_days"]) == 60
    assert data["recommendations"][0]["date"] == movable[0]["date"]
    prompt = json.loads(calls[0][1]["content"])
    assert prompt["matched_almanac_terms"] == ["入宅", "移徙", "搬移"]
    sent_dates = {day["date"] for day in prompt["calendar_days"]}
    assert sent_dates <= {day["date"] for day in days}
    assert all(
        any(term in day["yi"] for term in ["入宅", "移徙", "搬移"])
        for day in prompt["calendar_days"]
    )


@pytest.mark.django_db
def test_detected_topic_without_matching_days_skips_llm(completed_session, monkeypatch):
    monkeypatch.setattr("apps.ai_service.services._chat", lambda messages: pytest.fail("LLM should not be called"))
    monkeypatch.setattr("apps.ai_service.services._candidate_days", lambda days, terms: [])
    response = APIClient().post(
        request_url(completed_session),
        payload(question="請問什麼時候適合搬家"),
        format="json",
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["recommendations"] == []
    assert "搬家入宅" in data["summary"]


@pytest.mark.django_db
def test_guidance_defaults_to_session_question_and_next_90_days(completed_session, monkeypatch):
    completed_session.question = "最近想搬家，不知道何時合適"
    completed_session.save(update_fields=["question"])
    monkeypatch.setattr(
        "apps.ai_service.services._chat",
        lambda messages: json.dumps({"summary": "可參考。", "recommendations": []}),
    )
    response = APIClient().post(request_url(completed_session), {}, format="json")

    assert response.status_code == 200
    data = response.json()["data"]
    today = timezone.localdate()
    assert data["question"] == completed_session.question
    assert data["start_date"] == today.isoformat()
    assert data["end_date"] == (today + timedelta(days=89)).isoformat()
    assert len(data["almanac_days"]) == 90
    assert [topic["topic"] for topic in data["matched_topics"]] == ["搬家入宅"]


@pytest.mark.django_db
def test_calendar_endpoint_returns_almanac_without_calling_llm(completed_session, monkeypatch):
    completed_session.question = "想問搬家的事"
    completed_session.save(update_fields=["question"])
    monkeypatch.setattr("apps.ai_service.services._chat", lambda messages: pytest.fail("LLM should not be called"))
    response = APIClient().get(request_url(completed_session), {"days": 30})

    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data["almanac_days"]) == 30
    assert data["almanac_days"][0]["lunar_date"]
    assert [topic["topic"] for topic in data["matched_topics"]] == ["搬家入宅"]


def test_detect_almanac_topics_ignores_unrelated_questions():
    from apps.ai_service.almanac_terms import detect_almanac_topics

    assert detect_almanac_topics("今年的工作運勢如何") == []
    assert [topic["topic"] for topic in detect_almanac_topics("想問開店的好日子")] == ["開市開業"]


@pytest.mark.parametrize(
    "question,topic",
    [
        ("我想搬個新家", "搬家入宅"),
        ("最近打算搬去新的地方住", "搬家入宅"),
        ("想跟女友結個婚", "結婚嫁娶"),
        ("準備開一間小店", "開市開業"),
        ("想把店重新開起來", "開市開業"),
        ("打算買一間房子", "簽約交易"),
        ("想去國外走走", "出行遠行"),
        ("下週要動個手術", "求醫治病"),
        ("想找時間剪個頭髮", "理髮整容"),
        ("想找日子祭拜祖先", "祭祀祈福"),
    ],
)
def test_detect_almanac_topics_matches_colloquial_phrasings(question, topic):
    from apps.ai_service.almanac_terms import detect_almanac_topics

    assert topic in [item["topic"] for item in detect_almanac_topics(question)]


@pytest.mark.parametrize(
    "question",
    [
        "我跟他的感情會順利嗎",
        "考試能不能上榜",
        "換工作好嗎",
        "想知道財運",
        "家人關係要如何改善",
        "想問和主管的相處",
    ],
)
def test_detect_almanac_topics_rejects_unrelated_phrasings(question):
    from apps.ai_service.almanac_terms import detect_almanac_topics

    assert detect_almanac_topics(question) == []


def test_detect_almanac_topics_reports_match_score_and_order():
    from apps.ai_service.almanac_terms import detect_almanac_topics

    topics = detect_almanac_topics("開店前要先搬個新家")
    names = [item["topic"] for item in topics]
    assert set(names) == {"開市開業", "搬家入宅"}
    assert names[0] == "開市開業"
    assert topics[0]["score"] == 1.0
    assert topics[1]["score"] == 0.85


@pytest.mark.django_db
def test_llm_response_wrapped_in_code_fence_is_accepted(completed_session, monkeypatch):
    start = timezone.localdate() + timedelta(days=1)
    fenced = "```json\n" + json.dumps({"summary": "可選這天。", "recommendations": [{"date": start.isoformat(), "reason": "宜。"}]}, ensure_ascii=False) + "\n```"
    monkeypatch.setattr("apps.ai_service.services._chat", lambda messages: fenced)
    response = APIClient().post(request_url(completed_session), payload(start, start + timedelta(days=2)), format="json")

    assert response.status_code == 200
    assert response.json()["data"]["recommendations"][0]["date"] == start.isoformat()
