#!/bin/bash
#SBATCH --job-name=vllm-qwen72b-l40s
#SBATCH --clusters=edge-lmd-1
#SBATCH --gres=gpu:4
#SBATCH --cpus-per-task=32
#SBATCH --mem=256G
#SBATCH --time=12:00:00
#SBATCH --output=%x-%j.log

srun --container-image=docker://vllm/vllm-openai:latest \
     --container-mounts=/cache:/cache,/home:/home \
     --no-container-entrypoint \
     bash -c '
set -a
source /home/kandaswamy.6/thesis/hf.env
set +a

MODEL="Qwen/Qwen2.5-72B-Instruct"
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
echo "HF_HOME=$HF_HOME"
echo "HF_HUB_CACHE=$HF_HUB_CACHE"
echo "HF_XET_CACHE=$HF_XET_CACHE"
echo "HF_TOKEN loaded"

exec vllm serve "$MODEL" \
  --host 0.0.0.0 \
  --port "$PORT" \
  --dtype auto \
  --tensor-parallel-size 4 \
  --gpu-memory-utilization 0.90 \
  --max-model-len 16384 \
  --max-num-seqs 32 \
  --max-num-batched-tokens 8192
'