#!/bin/bash
#SBATCH --job-name=vllm-longctx
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --nodelist=core-hgx
#SBATCH --gres=gpu:8
#SBATCH --cpus-per-task=32
#SBATCH --mem=256G
#SBATCH --time=08:00:00
#SBATCH --output=%x-%j.log

srun \
  --container-image=docker://vllm/vllm-openai:latest \
  --container-mounts=/cache:/cache,/home:/home \
  --no-container-entrypoint \
  bash -c '
set -euo pipefail

MODEL="Qwen/Qwen3-235B-A22B-Thinking-2507-FP8"
PORT=8000

export HF_HOME=/cache/hf
export HF_HUB_CACHE=/cache/hf
export HF_HUB_DISABLE_XET=1

# Avoid the FlashInfer block-FP8 kernel that previously crashed
# during multi-GPU CUDA-graph warmup on the H100 node.
export VLLM_BLOCKSCALE_FP8_GEMM_FLASHINFER=0

mkdir -p "$HF_HOME"

echo "Host: $(hostname)"
echo "Visible GPUs:"
nvidia-smi -L

echo "Starting Qwen3-235B:"
echo "  Tensor parallel:   4"
echo "  Pipeline parallel: 2"
echo "  Total GPUs:        8"
echo "  Maximum context:   262144"

exec vllm serve "$MODEL" \
  --served-model-name "$MODEL" \
  --host 0.0.0.0 \
  --port "$PORT" \
  --dtype auto \
  --tensor-parallel-size 4 \
  --pipeline-parallel-size 2 \
  --distributed-executor-backend mp \
  --gpu-memory-utilization 0.92 \
  --max-model-len 262144 \
  --max-num-seqs 1 \
  --max-num-batched-tokens 16384 \
  --enable-chunked-prefill \
  --enable-reasoning \
  --reasoning-parser deepseek_r1
'