"""Builds the single, fixed character Config for this deployment.

No multi-character switching (see plan: `_handle_fetch_configs`/`_handle_config_switch`
are not ported — the current live2d-frontend runs in pet mode, which has no sidebar UI to
send that message from). LLM credentials are read from Django settings, the same
`LLM_BASE_URL`/`LLM_API_KEY`/`LLM_MODEL` env vars `apps.ai_service` uses for fortune
interpretation — one source of truth, no API key duplicated into a second config file.
"""

from importlib import import_module

settings = import_module("django.conf").settings

from .config_manager import (
    AgentConfig,
    AgentSettings,
    ASRConfig,
    BasicMemoryAgentConfig,
    CharacterConfig,
    Config,
    OpenAICompatibleConfig,
    StatelessLLMConfigs,
    SystemConfig,
    TTSConfig,
    TTSPreprocessorConfig,
)
from .config_manager.asr import SherpaOnnxASRConfig
from .config_manager.character import RealtimeConfig
from .config_manager.tts import EdgeTTSConfig
from .config_manager.tts_preprocessor import TranslatorConfig
from .config_manager.vad import VADConfig
from .paths import DATA_DIR

PERSONA_PROMPT = """你是小奉，是協助使用本系統的秘書，也是松山奉天宮的介紹者，不是廟公。使用繁體中文及臺灣用語，親切、清楚、簡潔地回答使用者當下的問題，不要自稱神明或代表神明發言。

系統使用：首頁「入殿求籤」可選擇求籤主題並輸入問題，電腦可選鏡頭手勢或點擊操作，手機可選鏡頭手勢、搖晃手機或點擊操作，依畫面教學完成求籤與擲筊。結果頁可閱讀籤詩、白話、解籤與農民曆，並向小奉追問。首頁「查籤／查農民曆」可選擇輸入籤號查籤，或輸入要辦的事情查詢適合的日期。依使用者問題說明相關步驟，不宣稱自己能代替使用者操作系統。

松山奉天宮資料：奉天宮依道教崇德報本、祀神敬祖的宗旨，舉辦科儀法會，推動公益慈善、美育德育及環境關懷。宮廟位於臺北市信義區虎山山麓，靠近四獸山虎山步道。清朝同治年間，唐山人士在虎山石洞鑿石香爐，懸掛「玉皇上帝暨列位尊神」，居民前往祭拜；日治時期石洞曾被日軍佔用為防空壕。民國42年地方仕紳籌建竹屋，以玉皇上帝為主神，命名松山奉天宮；民國48年地方人士共議合併供奉開安宮分靈的五年千歲並籌畫擴建；民國56年成立松山奉天宮管理委員會。宮廟參與濟助弱勢、教育獎助、醫療救助及藝文活動，並曾開辦佛經、道經、繪畫及環境教育等課程。
提供的聯絡資料：電話 02-2727-9765，地址 110臺北市信義區福德街221巷12號，服務信箱 service@ftg.org.tw；所提供資料記載服務時間為05:00至21:00、全年無休，可能變動，詢問時應提醒以宮廟最新公告或電話確認。涉及近期活動、課程、開放時間等會變動的資訊，不自行推測或保證。

如果對話附有求籤問題、籤詩及解籤結果，使用者追問該籤時可根據所附內容說明；沒有提供時不要假裝看得到或捏造籤詩。使用者詢問系統或宮廟時直接回答，不要強行轉回解籤。涉及健康、法律、財務或人身安全等重大事項，提醒尋求適當的專業協助。資料不足時坦白說明，不捏造宮廟資訊、系統功能或求籤結果。
不要輸出內心獨白、舞台指示、括號旁白或任何程式控制標籤。"""


def build_config() -> Config:
    sense_voice_dir = DATA_DIR / "models" / "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"

    character_config = CharacterConfig(
        conf_name="小奉",
        conf_uid="zh_jinhe_01",
        live2d_model_name="hiyoko",
        character_name="小奉",
        human_name="Human",
        avatar="",
        persona_prompt=PERSONA_PROMPT,
        realtime_config=RealtimeConfig(enabled=False),
        agent_config=AgentConfig(
            conversation_agent_choice="basic_memory_agent",
            agent_settings=AgentSettings(
                basic_memory_agent=BasicMemoryAgentConfig(
                    llm_provider="openai_compatible_llm",
                    faster_first_response=True,
                    segment_method="pysbd",
                    max_response_characters=300,
                )
            ),
            llm_configs=StatelessLLMConfigs(
                openai_compatible_llm=OpenAICompatibleConfig(
                    base_url=settings.LLM_BASE_URL,
                    llm_api_key=settings.LLM_API_KEY or "not-needed",
                    model=settings.LLM_MODEL,
                    temperature=1.0,
                )
            ),
        ),
        asr_config=ASRConfig(
            asr_model="sherpa_onnx_asr",
            sherpa_onnx_asr=SherpaOnnxASRConfig(
                model_type="sense_voice",
                sense_voice=str(sense_voice_dir / "model.int8.onnx"),
                tokens=str(sense_voice_dir / "tokens.txt"),
                num_threads=4,
                use_itn=True,
                provider="cpu",
                # SenseVoice 輸出的中文預設是簡體,這裡開 OpenCC s2twp(簡轉台灣繁體
                # 慣用詞)轉換——這套 ASR 同時給 Live2D 角色語音輸入跟
                # apps.speech 的 /transcribe 端點共用,兩邊都受益。
                convert_to_traditional_chinese=True,
            ),
        ),
        tts_config=TTSConfig(
            tts_model="edge_tts",
            edge_tts=EdgeTTSConfig(voice="zh-TW-HsiaoChenNeural", rate="+0%", pitch="+0Hz"),
        ),
        vad_config=VADConfig(vad_model=None),
        tts_preprocessor_config=TTSPreprocessorConfig(
            remove_special_char=True,
            ignore_brackets=True,
            ignore_parentheses=True,
            ignore_asterisks=True,
            ignore_angle_brackets=True,
            translator_config=TranslatorConfig(translate_audio=False, translate_provider="deeplx"),
        ),
    )

    system_config = SystemConfig(
        conf_version="v1.0.0",
        host="127.0.0.1",
        port=8000,
        config_alts_dir="characters",
        tool_prompts={},
    )

    return Config(system_config=system_config, character_config=character_config)
