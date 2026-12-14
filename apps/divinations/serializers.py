from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from apps.fortunes.models import FortuneSet
from apps.fortunes.serializers import FortuneSerializer, FortuneSetSerializer

from .models import BlockCast, DivinationSession


def _default_fortune_set_code() -> str:
    default_set = FortuneSet.objects.filter(is_default=True, is_active=True).first()
    return default_set.code if default_set else "SIXTY_JIAZI"


class DivinationCreateSerializer(serializers.Serializer):
    fortune_set_code = serializers.CharField(max_length=50, default=_default_fortune_set_code)
    question = serializers.CharField(min_length=2, max_length=300)
    categories = serializers.ListField(
        child=serializers.ChoiceField(choices=DivinationSession.CATEGORY_CHOICES),
        required=True,
        allow_empty=False,
    )
    interaction_mode = serializers.ChoiceField(choices=DivinationSession.INTERACTION_CHOICES)
    anonymous_user_id = serializers.CharField(max_length=100, allow_blank=True, required=False, default="")
    fortune_number = serializers.IntegerField(min_value=1, required=False)

    def validate_fortune_set_code(self, value):
        if not FortuneSet.objects.filter(code=value, is_active=True, is_public=True).exists():
            raise serializers.ValidationError("找不到可用籤系")
        return value

    def validate(self, attrs):
        if "category" in self.initial_data:
            raise serializers.ValidationError({"category": "請改用 categories。"})
        attrs["categories"] = list(dict.fromkeys(attrs["categories"]))
        attrs["category"] = attrs["categories"][0]
        return attrs


class DivinationSessionSerializer(serializers.ModelSerializer):
    session_id = serializers.CharField(source="session_uuid", read_only=True)
    user = serializers.IntegerField(source="user_id", read_only=True)
    fortune_set = FortuneSetSerializer(read_only=True)
    fortune = FortuneSerializer(read_only=True)
    interpretation = serializers.SerializerMethodField()

    class Meta:
        model = DivinationSession
        fields = [
            "session_id",
            "share_token",
            "user",
            "anonymous_user_id",
            "fortune_set",
            "fortune",
            "question",
            "categories",
            "interaction_mode",
            "status",
            "confirmed",
            "interpretation",
            "ai_interpretation",
            "created_at",
            "updated_at",
            "completed_at",
        ]

    def get_interpretation(self, obj):
        if not obj.ai_interpretation:
            return None
        return {
            "overall_meaning": obj.ai_interpretation,
            "relation_to_question": "",
            "suggested_actions": [],
            "warnings": ["本系統僅供文化體驗及參考。"],
        }


class InterpretRequestSerializer(serializers.Serializer):
    question = serializers.CharField(min_length=2, max_length=300, required=False)
    categories = serializers.ListField(
        child=serializers.ChoiceField(choices=DivinationSession.CATEGORY_CHOICES),
        required=False,
        allow_empty=False,
    )
    divination_result = serializers.DictField(required=False)

    def validate(self, attrs):
        if "category" in self.initial_data:
            raise serializers.ValidationError({"category": "請改用 categories。"})
        categories = attrs.get("categories")
        if categories:
            attrs["categories"] = list(dict.fromkeys(categories))
            attrs["category"] = attrs["categories"][0]

        return attrs


class BlockCastSerializer(serializers.ModelSerializer):
    result_name = serializers.CharField(source="get_result_display", read_only=True)
    confirmed = serializers.BooleanField(source="divination_session.confirmed", read_only=True)
    remaining_attempts = serializers.SerializerMethodField()

    class Meta:
        model = BlockCast
        fields = [
            "attempt_number",
            "block_one",
            "block_two",
            "result",
            "result_name",
            "confirmed",
            "remaining_attempts",
        ]

    def get_remaining_attempts(self, obj):
        if obj.result == "sheng":
            return 0
        return max(0, 3 - obj.attempt_number)


class ChatSerializer(serializers.Serializer):
    message = serializers.CharField(min_length=1, max_length=250)


class AlmanacGuidanceSerializer(serializers.Serializer):
    # 三個欄位都可以省略：省略時沿用這次求籤的問題，並以今天起算的 90 天為範圍，
    # 讓前端在偵測到問事內容屬於農民曆事項時可以直接自動擇日。
    question = serializers.CharField(min_length=2, max_length=300, required=False)
    start_date = serializers.DateField(input_formats=["%Y-%m-%d"], required=False)
    end_date = serializers.DateField(input_formats=["%Y-%m-%d"], required=False)

    def validate(self, attrs):
        today = timezone.localdate()
        attrs.setdefault("start_date", today)
        attrs.setdefault("end_date", attrs["start_date"] + timedelta(days=89))
        start, end = attrs["start_date"], attrs["end_date"]
        if start < timezone.localdate():
            raise serializers.ValidationError({"start_date": "不可選擇過去日期"})
        if end < start:
            raise serializers.ValidationError({"end_date": "結束日期不可早於開始日期"})
        if (end - start).days + 1 > 90:
            raise serializers.ValidationError({"end_date": "日期範圍最多 90 天"})
        return attrs


class StandaloneAlmanacGuidanceSerializer(AlmanacGuidanceSerializer):
    question = serializers.CharField(min_length=2, max_length=300)


class AlmanacCalendarSerializer(serializers.Serializer):
    start_date = serializers.DateField(input_formats=["%Y-%m-%d"], required=False)
    days = serializers.IntegerField(min_value=1, max_value=90, required=False, default=90)

    def validate(self, attrs):
        attrs.setdefault("start_date", timezone.localdate())
        return attrs
