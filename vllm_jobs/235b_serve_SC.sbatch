#!/bin/bash
#SBATCH --job-name=vllm-qwen235b
#SBATCH --clusters=core-hgx
#SBATCH --gres=gpu:8
#SBATCH --cpus-per-task=32
#SBATCH --mem=256G
#SBATCH --time=12:00:00
#SBATCH --output=%x-%j.log

srun --container-image=docker://vllm/vllm-openai:latest \
     --container-mounts=/cache:/cache,/home:/home \
     --no-container-entrypoint \
     bash -c '
set -a
source /home/kandaswamy.6/thesis/.env
set +a

MODEL="Qwen/Qwen3-235B-A22B-Thinking-2507-FP8"
PORT=8000

export HF_HOME=/cache/hf
export HF_HUB_CACHE=/cache/hf
export HF_XET_CACHE=/cache/hf/xet
export HF_HUB_DISABLE_XET=1
export HUGGING_FACE_HUB_TOKEN="$HF_TOKEN"

mkdir -p /cache/hf /cache/hf/xet

if [ -z "${HF_TOKEN:-}" ]; then
  echo "ERROR: HF_TOKEN not found inside container"
  exit 1
fi

echo "Node: $(hostname)"
echo "Starting vLLM for: $MODEL"

exec vllm serve "$MODEL" \
  --host 0.0.0.0 \
  --port "$PORT" \
  --dtype auto \
  --tensor-parallel-size 4 \
  --pipeline-parallel-size 2 \
  --gpu-memory-utilization 0.90 \
  --max-model-len 20000 \
  --max-num-seqs 48 \
  --max-num-batched-tokens 32768 \
  --reasoning-parser deepseek_r1 \
  --enforce-eager
'