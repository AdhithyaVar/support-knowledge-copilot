# Python 3.12, not 3.11 or the host's 3.14 — chosen deliberately.
# 3.12-slim has broad, stable prebuilt-wheel coverage for torch/chromadb/
# sentence-transformers on Linux/glibc. The host machine's local venv uses
# 3.14 (very new — see requirements.txt notes on why torch/etc needed
# unpinned '>=' versions there); inside Docker we don't need to match that,
# and 3.14 wheels for this dependency stack are not yet reliably available
# for the Linux container target, which would mean slow/fragile source
# builds instead of fast wheel installs.
FROM python:3.12-slim

WORKDIR /app

# build-essential: some transitive deps (e.g. tokenizers, sentencepiece)
# occasionally need to compile from source depending on available wheels.
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

# CRITICAL, learned the hard way: install CPU-only torch FIRST, from
# PyTorch's dedicated CPU wheel index, BEFORE the general requirements.txt
# install. Without this line, `pip install torch` on Linux resolves the
# default CUDA-enabled build, which transitively pulls ~2GB+ of
# nvidia-cublas/cudnn/cusparse/nccl/triton/etc packages — completely wasted
# here, since every model in this project runs on CPU (no GPU runtime is
# configured in this image or docker-compose.yml, and the code never
# requests CUDA). This single line took a real first build from ~1181s
# down to a fraction of that, and avoids gigabytes of pointless download.
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Overridden per-service in docker-compose.yml (api vs ui use different commands).
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
