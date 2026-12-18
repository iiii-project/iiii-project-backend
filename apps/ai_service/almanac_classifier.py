import os
import threading
from functools import lru_cache
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from .almanac_terms import ALMANAC_TOPICS

_MODEL_DIR = Path(os.environ.get("ALMANAC_MODEL_DIR", "/app/models/almanac"))
_LOCK = threading.Lock()
_EXTRA = {
    "動土修造": ["請師傅粉刷房子的牆壁", "重新翻新房屋", "請人修理家裡的房子", "拆除牆壁進行施工", "浴室拆掉重新施工"],
    "出行遠行": ["搭飛機去國外度假", "安排出國旅行"],
}
_NEGATIVE = [
    "明天會下雨嗎", "最近的運勢如何", "我的財運好不好", "感情不順該怎麼辦",
    "老闆不喜歡我該怎麼辦", "我未來的事業如何", "這件事情會成功嗎",
    "我不打算結婚", "我不想搬家", "我不想開店", "我不準備出國",
    "我不想裝修房子", "我不想買房子", "不要安排手術", "取消婚禮",
    "他已經結婚了", "朋友搬家了", "什麼是農民曆", "房子長什麼樣",
]


class _Classifier:
    def __init__(self):
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(_MODEL_DIR / "model.onnx"), sess_options=options, providers=["CPUExecutionProvider"])
        self.tokenizer = Tokenizer.from_file(str(_MODEL_DIR / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=128)
        self.tokenizer.enable_padding()
        texts = []
        self.labels = []
        for index, topic in enumerate(ALMANAC_TOPICS):
            for example in topic["keywords"]:
                texts.append("我想要" + example)
                self.labels.append(index)
            for example in _EXTRA.get(topic["topic"], []):
                texts.append(example)
                self.labels.append(index)
        self.positive = self.embed(texts)
        self.negative = self.embed(_NEGATIVE)

    def embed(self, texts):
        encoded = self.tokenizer.encode_batch(texts)
        ids = np.asarray([item.ids for item in encoded], dtype=np.int64)
        mask = np.asarray([item.attention_mask for item in encoded], dtype=np.int64)
        inputs = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        output = self.session.run(None, {item.name: inputs[item.name] for item in self.session.get_inputs()})[0][:, 0, :]
        norms = np.linalg.norm(output, axis=1, keepdims=True)
        if not np.isfinite(output).all() or np.any(norms == 0):
            raise ValueError("Invalid embedding")
        return output / norms

    def classify(self, question):
        with _LOCK:
            vector = self.embed([question])[0]
        scores = self.positive @ vector
        negative = float(np.max(self.negative @ vector))
        best = {}
        for label, score in zip(self.labels, scores):
            best[label] = max(best.get(label, -1.0), float(score))
        top = max(best.values())
        if top < 0.62 or negative >= top - 0.02:
            return []
        indices = [i for i, score in best.items() if score >= 0.62 and (score == top or (score >= 0.75 and score >= top - 0.04)) and score > negative + 0.02]
        return [{"topic": ALMANAC_TOPICS[i]["topic"], "keywords": [], "terms": list(ALMANAC_TOPICS[i]["terms"])} for i in indices]


@lru_cache(maxsize=1)
def _classifier():
    return _Classifier()


def classify_almanac_topics(question):
    if not question.strip():
        return []
    if len(question) > 512:
        raise ValueError("Question too long for classification")
    return _classifier().classify(question)
