#!/bin/bash
#SBATCH --job-name=vllm-qwen3-235b
#SBATCH --clusters=core-hgx
#SBATCH --gres=gpu:8
#SBATCH --cpus-per-task=32
#SBATCH --mem=256G
#SBATCH --time=08:00:00
#SBATCH --output=%x-%j.log
#
# vLLM server for the Phase 2 full run.
#
# WHAT CHANGED FROM THE 235B-THINKING SCRIPT, AND WHY
# ---------------------------------------------------
# 1. MODEL: Thinking-2507 -> Instruct-2507.
#    `new/phase2/prompts.py::validate_output` calls `json.loads` on the assistant
#    message with no <think> stripping and no code-fence stripping. A Thinking model
#    emits its reasoning first, so EVERY call returns `parsing_failure: invalid_json`.
#    vLLM's `--reasoning-parser deepseek_r1` can move reasoning into
#    `reasoning_content`, but it expects BOTH <think> and </think> while the
#    Thinking-2507 chat template pre-fills the opening tag — so it mis-parses this
#    exact family (vllm-project/vllm#27118, closed as not planned). The Instruct-2507
#    card states it "supports only non-thinking mode and does not generate
#    <think></think> blocks", which is what these prompts were written against.
#
# 2. --max-model-len 6144 -> 16384.
#    max-model-len is input PLUS output. The pipeline's enforced input ceiling is 9,216
#    tokens and it sends max_tokens=4096. Measured against the real 9,231 packets, a
#    6,144 window rejects 2,687 of them (29.1%) with a 400 — including 100% of
#    `requirement_assertions` (1,620) and 100% of `table_semantics` (272). At 16,384:
#    zero rejected. This is nearly free: the KV pool measured 1,774,560 tokens, which is
#    still ~108 concurrent requests at 16k.
#
# 3. TP8, no pipeline parallelism.
#    PP=2 splits the model across two stages and each stage waits on the other. On ONE
#    node there is no reason to pay that; TP=8 is what Qwen's own serving docs use for
#    this model on 8 GPUs. Weights measured 27.95 GiB/GPU under TP4+PP2, so TP8 fits the
#    same envelope. If TP8 errors or OOMs, fall back to the TP4/PP2 line at the bottom.
#
# 4. --enforce-eager dropped.
#    It disables CUDA graphs, which costs decode throughput on every one of ~9,243
#    calls. Put it back only if you hit a kernel/graph failure.
#
# 5. --generation-config vllm.
#    Your log shows: "Default vLLM sampling parameters have been overridden by the
#    model's generation_config.json". The pipeline sends temperature and top_p
#    explicitly but not top_k, so the model repo's top_k would silently survive. This
#    makes vLLM's own defaults authoritative and the run reproducible.
#
# 6. --time 1h -> 8h. 26.7M prompt tokens plus generation. One hour is not a run.

set -euo pipefail

srun --container-image=docker://vllm/vllm-openai:latest \
     --container-mounts=/cache:/cache,/home:/home \
     --no-container-entrypoint \
     bash -c '
set -a
# Your .env has CRLF line endings ("line 8: $'"'"'\r'"'"': command not found"). It is harmless
# for now, but a CR on the end of a value silently corrupts it. Run: dos2unix .env
source /home/kandaswamy.6/thesis/.env
set +a

MODEL="Qwen/Qwen3-235B-A22B-Instruct-2507-FP8"
PORT=8000

export HF_HOME=/cache/hf
export HF_HUB_CACHE=/cache/hf
export HF_XET_CACHE=/cache/hf/xet
export HF_HUB_DISABLE_XET=1
export HUGGING_FACE_HUB_TOKEN="$HF_TOKEN"
export VLLM_LOGGING_LEVEL=INFO

mkdir -p /cache/hf /cache/hf/xet

if [ -z "${HF_TOKEN:-}" ]; then
  echo "ERROR: HF_TOKEN not found inside container"
  exit 1
fi

echo "=============================================================="
echo "Node:       $(hostname)"
echo "Endpoint:   http://$(hostname):'"$PORT"'/v1   (localhost from inside this job)"
echo "Model:      $MODEL"
echo "=============================================================="

exec vllm serve "$MODEL" \
  --host 0.0.0.0 \
  --port "$PORT" \
  --served-model-name "$MODEL" \
  --dtype auto \
  --tensor-parallel-size 8 \
  --gpu-memory-utilization 0.90 \
  --max-model-len 16384 \
  --max-num-seqs 64 \
  --max-num-batched-tokens 16384 \
  --generation-config vllm \
  --disable-log-requests

# --- fallback if TP8 fails on this node -------------------------------------
# Replace the two parallelism lines above with:
#   --tensor-parallel-size 4 \
#   --pipeline-parallel-size 2 \
#   --enforce-eager \
'
