#!/bin/bash
#SBATCH --job-name=phase3-embeddings
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=01:00:00
#SBATCH --output=phase3-embeddings-%j.out
set -euo pipefail

# The ONE job that needs a GPU and a model download.  Everything else in Phase 3
# is CPU-only and takes about 17 seconds.
#
# Before running:
#
#   1. pin the revision.  `phase3.embeddings.revision` in config.yaml is empty on
#      purpose and `build-embeddings` refuses to start while it is: a model id
#      alone resolves to whatever the branch head is that day, and a matrix that
#      cannot be reproduced is not a research artifact.
#
#        huggingface-cli download Qwen/Qwen3-Embedding-4B --revision <sha>
#
#      then put that same <sha> in config.yaml.
#
#   2. install the encoder in THIS environment only.  The repository does not pin
#      torch, because installing a multi-gigabyte CUDA wheel to build an exact
#      index is the wrong default:
#
#        pip install torch sentence-transformers transformers
#
#   3. have a CPU build already published (`python -m phase3 build-cpu`).
#      build-embeddings reads units.jsonl and protocol_overview/nodes.jsonl; it
#      does not reopen Phase 1 or Phase 2.
#
# What the job does, in order: select 5,351 documents (5,255 detailed + 96
# overview), measure every one with the LOADED MODEL'S tokenizer at
# truncation=False, abort naming any document over the 8,192-token ceiling,
# encode with the checkpoint's own pooling modules, verify the output dimension
# against config (not against a copy of the matrix), verify L2 norms, and write
# embeddings.npy + rows.jsonl + model_contract.json.

cd "${SLURM_SUBMIT_DIR:-$(pwd)}"

python -m phase3 build-embeddings --device cuda:0 --batch-size 8
python -m phase3 finalize

# `finalize` exits non-zero when a critical gate fails.  The two to watch:
#   P3-F4  no document was truncated
#   P3-F6  the matrix came from the pinned model, not from a test encoder
python -m phase3 status
