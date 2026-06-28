#!/bin/bash
#SBATCH --job-name=vllm-longctx
#SBATCH --gres=gpu:8
#SBATCH --cpus-per-task=32
#SBATCH --mem=256G
#SBATCH --time=08:00:00
#SBATCH --output=%x-%j.log

MODEL="Qwen/Qwen3-235B-A22B-Thinking-2507-FP8"
PORT=8000

export HF_HUB_CACHE=/cache/hf
export HF_XET_CACHE=/cache/hf/xet
export HF_HUB_DISABLE_XET=1

srun --container-image=docker://vllm/vllm-openai:latest \
     --container-mounts=/cache:/cache,/home:/home \
     --no-container-entrypoint \
     bash -c "export HF_HUB_CACHE=$HF_HUB_CACHE; export HF_XET_CACHE=$HF_XET_CACHE; export HF_HUB_DISABLE_XET=$HF_HUB_DISABLE_XET; exec vllm serve $MODEL --host 0.0.0.0 --port $PORT --dtype auto --tensor-parallel-size 8 --gpu-memory-utilization 0.92 --max-model-len 262144 --max-num-seqs 1 --max-num-batched-tokens 16384"