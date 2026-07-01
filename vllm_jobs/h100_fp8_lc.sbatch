#!/bin/bash
#SBATCH -M core-hgx
#SBATCH --job-name=qwen235
#SBATCH --gres=gpu:8
#SBATCH --cpus-per-task=64
#SBATCH --mem=512G
#SBATCH --time=12:00:00
#SBATCH --output=%x-%j.log

srun --container-image=docker://vllm/vllm-openai:latest \
     --container-mounts=/cache:/cache,/home:/home \
     --no-container-entrypoint \
     bash -c '
set -e

set -a
source /home/kandaswamy.6/thesis/hf.env
set +a

MODEL="Qwen/Qwen3-235B-A22B-Thinking-2507-FP8"
PORT=8000

export HF_HOME=/cache/hf
export HF_HUB_CACHE=/cache/hf
export HF_XET_CACHE=/cache/hf/xet
export HF_HUB_DISABLE_XET=1
export HUGGING_FACE_HUB_TOKEN="$HF_TOKEN"
export OMP_NUM_THREADS=1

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
echo "GPUs visible:"
nvidia-smi

exec vllm serve "$MODEL" \
  --host 0.0.0.0 \
  --port "$PORT" \
  --dtype auto \
  --tensor-parallel-size 4 \
  --pipeline-parallel-size 2 \
  --gpu-memory-utilization 0.88 \
  --max-model-len 131072 \
  --max-num-seqs 2 \
  --max-num-batched-tokens 131072 \
  --reasoning-parser qwen3
'