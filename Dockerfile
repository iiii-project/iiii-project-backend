FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

# curl/bzip2:docker-entrypoint.sh 用來在容器啟動時自動下載/解壓 Live2D 角色的
# SenseVoice ASR 模型(~1.1GB,故意不進 git/image,第一次啟動時才抓進 volume)。
# ffmpeg:提供 ffprobe,pydub 轉換 edge-tts 產生的 mp3 → wav(對嘴動畫要用)需要
# 這個指令,slim base image 預設沒裝,缺了會讓每一句 TTS 都在轉檔這步失敗。
RUN apt-get update && apt-get install -y --no-install-recommends curl bzip2 ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

RUN mkdir -p /app/models/almanac \
    && base=https://huggingface.co/onnx-community/bge-small-zh-v1.5-ONNX/resolve/9507db33464b5da99a532ac26b2a251767cbc62b \
    && curl -fL --retry 3 "$base/onnx/model_quantized.onnx" -o /app/models/almanac/model.onnx \
    && curl -fL --retry 3 "$base/onnx/model_quantized.onnx_data?download=true" -o /app/models/almanac/model_quantized.onnx_data \
    && curl -fL --retry 3 "$base/tokenizer.json" -o /app/models/almanac/tokenizer.json \
    && printf '%s  %s\n' \
        99a6e522710c00220c89f8c52e0cc5aa09d4cbb1c34c0e932eab3a9dfdc65df3 /app/models/almanac/model.onnx \
        952623481ca8beea884e3d3c9ecaf8a3c7bf1d0c21de29e970cd31af9d37a90b /app/models/almanac/model_quantized.onnx_data \
        3d09c84ebd10306706a79a8276b3ab736a40d8ec03251c7639f4e52c3a1a4f8e /app/models/almanac/tokenizer.json | sha256sum -c -

COPY . .
RUN uv sync --frozen --no-dev
RUN python manage.py collectstatic --noinput

RUN chmod +x docker-entrypoint.sh

EXPOSE 8000

ENTRYPOINT ["./docker-entrypoint.sh"]
