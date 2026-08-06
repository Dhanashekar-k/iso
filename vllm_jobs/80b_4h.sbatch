#!/bin/bash
#SBATCH --job-name=vllm-qwen3-next-80b-tp4
#SBATCH --clusters=core-hgx
#SBATCH --gres=gpu:4
#SBATCH --cpus-per-task=32
#SBATCH --mem=400G
#SBATCH --time=04:00:00
#SBATCH --output=%x-%j.log

srun \
  --container-image=docker://vllm/vllm-openai:latest \
  --container-mounts=/cache:/cache,/home:/home \
  --no-container-entrypoint \
  bash -c '
set -euo pipefail

set -a
source /home/kandaswamy.6/thesis/hf.env
set +a

MODEL="Qwen/Qwen3-Next-80B-A3B-Instruct"
PORT=8000

export HF_HOME=/cache/hf
export HF_HUB_CACHE=/cache/hf
export HF_XET_CACHE=/cache/hf/xet
export HF_HUB_DISABLE_XET=1
export HUGGING_FACE_HUB_TOKEN="${HF_TOKEN:-}"

export VLLM_ENGINE_READY_TIMEOUT_S=7200
export VLLM_FLASHINFER_ALLREDUCE_BACKEND=trtllm

mkdir -p "$HF_HOME" "$HF_XET_CACHE"

if [ -z "${HF_TOKEN:-}" ]; then
  echo "ERROR: HF_TOKEN not found inside container"
  exit 1
fi

exec vllm serve "$MODEL" \
  --host 0.0.0.0 \
  --port "$PORT" \
  --dtype bfloat16 \
  --tensor-parallel-size 4 \
  --data-parallel-size 1 \
  --gpu-memory-utilization 0.90 \
  --max-model-len 24000 \
  --max-num-seqs 32 \
  --max-num-batched-tokens 32768 \
  --compilation-config "{\"cudagraph_mode\":\"PIECEWISE\"}" \
  --generation-config vllm
'