# Goal 3 Step 1 Planner

This package implements Step 1 of the Goal 3 security attack generation pipeline:

**user query → ISO 15118-20 protocol-aware planner JSON → saved JSON file**

It assumes Self-RAG retrieval is already implemented elsewhere. This planner does not retrieve evidence and does not generate the final attack. It only produces a structured retrieval/attack-analysis plan.

## Install

```bash
pip install -r requirements.txt
```

## Configure OpenAI API

Copy `.env.example` to `.env` and set:

```env
LLM_PROVIDER=openai
OPENAI_API_KEY=your_openai_api_key_here
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4.1-mini
LLM_TEMPERATURE=0.1
LLM_MAX_TOKENS=3000
LLM_JSON_MODE=true
```

## Configure local vLLM later

Start vLLM with:

```bash
CUDA_VISIBLE_DEVICES=0,1,2,3,4,5,6,7 python -m vllm.entrypoints.openai.api_server --model Qwen/Qwen2.5-VL-72B-Instruct --tensor-parallel-size 8 --host 127.0.0.1 --port 8000 --dtype bfloat16 --gpu-memory-utilization 0.9 --max-model-len 32000 --max-num-seqs 1 --enforce-eager --trust-remote-code
```

Then set `.env`:

```env
LLM_PROVIDER=vllm
OPENAI_API_KEY=EMPTY
OPENAI_BASE_URL=http://127.0.0.1:8000/v1
OPENAI_MODEL=Qwen/Qwen2.5-VL-72B-Instruct
LLM_TEMPERATURE=0.1
LLM_MAX_TOKENS=3000
LLM_JSON_MODE=false
```

## Run

```bash
python scripts/run_planner.py --query "Generate a security attack that leads to loss of personal information" --mode "PnC authorization privacy"
```

Another example:

```bash
python scripts/run_planner.py --query "Generate a Dolev-Yao style attack causing privacy leakage during wireless charging setup" --mode "WPT wireless pre-TLS SDP"
```

The output planner JSON is saved in `outputs/`.

## Notes

- `goal3/llm_client.py` is separate, so you can swap OpenAI and local vLLM easily.
- `goal3/planner.py` keeps the planner prompt and ISO protocol/TOC context together, as requested.
- The included TOC contains major protocol parts and the major application-layer contents from Clause 8.
- The planner is designed to produce one slice only for the first implementation.
