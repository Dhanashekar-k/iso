#!/bin/bash
#SBATCH --job-name=vllm
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=96G
#SBATCH --time=04:00:00
#SBATCH --output=%x-%j.log

MODEL="Qwen/Qwen2.5-32B-Instruct"
PORT=8000

export HF_HUB_CACHE=/cache/hf
export HF_XET_CACHE=/cache/hf/xet
export HF_HUB_DISABLE_XET=1

srun --container-image=docker://vllm/vllm-openai:latest \
     --container-mounts=/cache:/cache,/home:/home \
     --no-container-entrypoint \
     bash -c "export HF_HUB_CACHE=$HF_HUB_CACHE; export HF_XET_CACHE=$HF_XET_CACHE; export HF_HUB_DISABLE_XET=$HF_HUB_DISABLE_XET; exec vllm serve $MODEL --host 0.0.0.0 --port $PORT --dtype auto --gpu-memory-utilization 0.92 --max-model-len 4096 --max-num-seqs 12 --max-num-batched-tokens 4096"
