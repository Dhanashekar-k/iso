# Running the Phase 2 full LLM run on the cluster

Two terminals, as you described: one holds the vLLM job, the other runs the pipeline
inside that same job's allocation so the endpoint is `localhost`.

Nothing here is optional except where it says so. Steps 4 and 6 are the two that stop
you from spending eight GPU hours on a run that was never going to close.

---

## 0. What to copy to the server

Copy the repository as-is:

```
~/thesis/GraphRAG/             <- "the repo root"
├── config.yaml  settings.py  requirements.txt
├── phase1/  phase2/  tests/
├── inputs/                    <- reference corpus, FSM files, tokenizer assets
└── phase1_output/             <- Phase 1's frozen build (or rebuild it in ~6 s)
```

Every relative path in `config.yaml` resolves against **the config file's own
directory**, i.e. the repo root, so the layout must be preserved as a unit. In
particular `inputs/reference/iso_summaries.md` must stay where `config.yaml` says it is:
Phase 1 normalises source paths against the repository root, so moving the corpus moves
the recorded `source_path`, which moves `artifact_set_digest` and breaks every comparison
against existing builds.

`inputs/message_sequence_diagram/` is a MANDATORY Phase 2 input and is already in the
tree — do not copy it separately and do not leave it behind. You do not need
`archive/`, and you should not copy it.

`phase2_output/` can be left behind; step 3 rebuilds the deterministic half in seconds.
If you do copy it, remove `phase2_output/full_run/` first — a run root from another
machine will resume against records you did not produce.

**Dependencies.** The pipeline is stdlib plus one package:

```bash
python3 -V                       # 3.10 or newer; verified on 3.10 and 3.11
pip install --user pyyaml
```

`tiktoken` and `transformers` are optional — the token counter has a stdlib backend and
that is the one every frozen measurement was made with. `pytest` is only for the tests.
The HTTP client is `urllib` from the standard library; there is no aiohttp or httpx.

---

## 1. Terminal 1 — start the server

```bash
cd ~/thesis
sbatch vllm_jobs/qwen3_235b_instruct_serve.sbatch
tail -f vllm-qwen3-235b-<JOBID>.log
```

Wait for:

```
Application startup complete.
```

Note the node name it prints (`Node: core-hgx.prescient.internal`) and the job id.

---

## 2. Terminal 2 — get a shell inside the same job

```bash
srun --jobid=<JOBID> --overlap --pty bash
```

`--overlap` is required on recent Slurm to attach to an allocation that already has a
running step. You land on the same node, so `http://localhost:8000` is the server. If
`--overlap` is rejected, `ssh <node>` works too — the job holds the node.

Confirm the server answers **before** anything else:

```bash
curl -s http://localhost:8000/v1/models | head -c 400
```

The `id` in that response is what `phase2.llm.model` must equal. If they differ, every
request is a 400 and the run records `client_4xx` for all of them.

---

## 3. Build Phase 1 and the deterministic Phase 2 graph

```bash
cd ~/thesis/graph_rag
python3 -m phase1
```

Expect, and check:

```
build_id=b1:e768ca805f0e1aeeb3f10403f1e5b1e0
artifact_set_digest=as1:eb60624facac427396210162c8efa245
validation_passed=True
```

Those two digests reproduce on every machine tested so far. **If either differs, stop** —
either the corpus is not the same file or it is not where the config expects it. Do not
continue into Phase 2 with a Phase 1 you cannot account for.

```bash
python3 -m phase2 --preflight
```

Expect:

```
installed .../phase2_output/deterministic (build_id=p2b1:4dd0309243aa9e314823d6ac1ca36290)
planned calls: 9,231
preflight OK — safe to run
```

`preflight OK` is a gate, not a message. A non-zero exit here means the run will not
close its accounting, and running anyway just spends GPUs proving that.

---

## 4. The risk probe — DO THIS BEFORE THE FULL RUN

This is the first time these prompts have ever been sent to this model. The probe sends
the largest packet in every family plus one unit for every (family, source type) that a
per-family smoke would never reach — about 37 calls.

```bash
time python3 -m phase2 --skip-build --full --probe
```

Read the disposition block it prints. What you want:

- `accounting_closes: true`
- `by_disposition` dominated by `accepted` / `accepted_partial`
- `blocked_oversized_input: 0`, `silent_truncation: 0`

What each failure mode means:

| what you see | what it is | what to do |
|---|---|---|
| `parsing_failure` on nearly everything | the model is emitting a reasoning block, or prose around the JSON | you are on a Thinking model. Serve `-Instruct-2507-FP8` |
| `client_4xx` on everything | model name mismatch, or the prompt exceeds `--max-model-len` | compare `/v1/models` to `phase2.llm.model`; confirm `--max-model-len 16384` |
| `schema_failure` clustered in `table_semantics` | the answer was truncated mid-list | `phase2.llm.max_output_tokens` is too low |
| `transport_failure` / timeouts | 235B under load is slower than the timeout | raise `phase2.llm.timeout_seconds` |
| `grounding_failure` scattered | the model paraphrased instead of quoting | real, and a result — do not "fix" it by relaxing the validator |

**Time the probe.** It is the only throughput measurement you will get before
committing. The full run is 9,231 planned units → ~9,243 requests and **26.7M prompt
tokens**; scale from what those 37 calls cost. If the probe suggests more than about six
hours, raise `--time` in the sbatch rather than discovering it at the wall.

Inspect a few actual answers — this is a research run, and the probe is the last cheap
place to read the model's output yourself:

```bash
head -c 2000 phase2_output/full_run/records.jsonl
```

The probe deliberately does **not** publish. A partial run published as a complete
artifact set is a false completeness claim.

---

## 5. Optional: a slightly wider smoke

```bash
python3 -m phase2 --skip-build --full --per-family-limit 2
python3 -m phase2 --skip-build --full --families table_semantics,requirement_assertions --limit 20
```

Both resume, so nothing is re-issued.

---

## 6. The full run

```bash
python3 -m phase2 --skip-build --full
```

You get a live bar on stderr:

```
9,231 generation calls to issue   (0 already answered, reused)   [9,231 planned in total]
  [##########..................] 3,412/9,231  37.0%  ok 3,150  bad 262 (grounding_failure 190, schema_failure 72)  412/min  eta 3:32:18
```

`ok` / `bad` matter as much as the count. The failures this is meant to catch are
**systematic, not gradual** — a reasoning block before the JSON, a context window smaller
than the packets, a model name that does not match — and every one of them produces a bar
that advances perfectly normally while every call fails. If more than 90% of the last 50
calls fail, it stops and says so, with the likely cause, at call ~50 instead of hour six.

`tqdm` is used if it happens to be installed; otherwise it draws its own bar. Nothing to
install. `--no-progress` turns it off.

**Keeping the terminal open is fine, with one caveat.** If your SSH drops, the run dies —
but nothing is lost. `records.jsonl` is flushed per call, so re-issuing the identical
command picks up exactly where it stopped. If you would rather it survive a dropped
connection, `nohup python3 -m phase2 --skip-build --full > phase2_full.log 2>&1 &`
writes periodic progress LINES instead of a repainting bar, so the log stays readable.

### Watching from the second shell, without touching the run

```bash
python3 -m phase2 --progress
```

Reads `records.jsonl` and never writes. Counts DISTINCT `call_id`s, not lines — a
repeated id means the resume did not reuse, or two processes are writing to the same run
root, and a line count hides both:

```
DISTINCT calls done : 3,412  of 9,231 planned  (37.0%)
by disposition      : 3,150 ok / 262 not
by family           : ...
```

**Resume is the same command.** `records.jsonl` is append-only and keyed by
`(call_id, request_digest)`. If the job hits its wall time, start a new server job and
re-issue exactly:

```bash
python3 -m phase2 --skip-build --full
```

Everything already answered is skipped. A `transport_failure` is never reused as an
answer — it is retried. Do **not** pass `--no-resume` unless you intend to pay for the
whole corpus again.

When the run completes, it publishes automatically and prints `fgh_build_id` and
`fgh_artifact_set_digest`.

---

## 7. Verify, then verify somewhere else

```bash
python3 -m phase2 --validate-only
```

Then read the accounting in the run manifest. The invariant that matters:

```
planned = terminal dispositions = responses + terminal transport failures
```

with `planned` coming from `phase2_output/deterministic/preflight/dry_run_manifest.json` — never from
`len(records)`, which closes trivially even when calls have been lost.

**Then rebuild the publication on a second machine and compare `fghas1:`.** That check,
and only that check, is what exposed a `PYTHONHASHSEED`-dependent ordering defect in this
codebase before. It costs two minutes.

---

## Things that will bite you

**The tokenizer is Qwen2's, vendored, and reported as `qwen2_bpe_vendored_unverified`.**
Qwen3 uses the same tokenizer family so the measurements should hold, but "should" is not
"was measured". Cross-check a real packet against the served tokenizer:

```bash
curl -s http://localhost:8000/tokenize \
  -H 'Content-Type: application/json' \
  -d '{"model":"Qwen/Qwen3-235B-A22B-Instruct-2507-FP8","prompt":"..."}' | head -c 200
```

If the server's count is materially higher than preflight's, the 9,216 ceiling is not the
ceiling you think it is.

**Per-role `max_output_tokens` does not reach the wire.** The executor builds one endpoint
client for the whole run from `phase2.llm.*`, so `model_roles.generator.max_output_tokens:
4096` is resolved, reported in `resolved_config.json`, and never sent. `phase2.llm.
max_output_tokens` is now 4096 to compensate, which also gives the verifier and
adjudicator 4096 where 1024 was intended — harmless, since it is a cap and not a target.
This is a pre-existing defect, not something the consolidation introduced.

**`concurrency: 32` must stay at or below the server's `--max-num-seqs`.** It is 64 in the
sbatch, so there is headroom. Raising the pipeline above the server's limit does not make
it faster; it makes requests queue inside vLLM where your timeout is still running.

**Temperature 0 is deliberate.** Qwen recommends 0.7 / top_p 0.8 / top_k 20 for
Qwen3-Instruct-2507 in general use. This run uses greedy decoding because a reproducible
extraction pass is worth more than a marginally better sample, and `Phase2Config.validate()`
enforces temperature 0 whenever `greedy_decoding_supported: true`. If you see repetition
or degradation in the probe, set `greedy_decoding_supported: false` on the affected role,
put the reason in `non_greedy_reason`, and use Qwen's numbers — the validator is built to
accept exactly that trade, recorded.

**Nothing about a full run is reversible for free.** 26.7M prompt tokens is the cost of
finding out that a setting was wrong. That is what step 4 is for.


---

## Phase 3 — build the retrieval substrate

Rewritten 2026-08-03. One process, one build; there is no lock, no staging dance and no
per-stage manifest. `build-cpu` writes a sibling `phase3_output.building/` tree and
renames it, so a killed build cannot leave a half-written publication.

```bash
python -m phase3 analyze            # inspect inputs and config; builds nothing
python -m phase3 build-cpu          # units, both graphs, exact, BM25      ~17 s, CPU
python -m phase3 build-embeddings   # the pinned model, matrix, rows       GPU
python -m phase3 finalize           # validate, then manifest + report
python -m phase3 build              # all three
python -m phase3 validate           # READ-ONLY
python -m phase3 status
python -m pytest tests/phase3 -q    # 125 tests, ~53 s
```

### Current state

`build-cpu` and `validate` run clean: **30 of 31 gates pass**. The failure is `P3-F6` —
the embedding matrix has not been produced by the pinned model.

### To finish the publication (the only step that needs a GPU)

1. Pin the revision. `phase3.embeddings.revision` in `config.yaml` is empty on purpose and
   `build-embeddings` refuses to start while it is:

   ```bash
   huggingface-cli download Qwen/Qwen3-Embedding-4B --revision <sha>
   ```

   Put that same `<sha>` in `config.yaml`.

2. Install the encoder in the GPU environment only — the repository does not pin torch:

   ```bash
   pip install torch sentence-transformers transformers
   ```

3. Run one job:

   ```bash
   sbatch phase3/scripts/build_embeddings.sbatch     # build-embeddings + finalize
   ```

Watch two gates: `P3-F4` (no document was truncated — measured with the model's own
tokenizer at `truncation=False`) and `P3-F6` (the matrix came from the pinned model).

### If something fails

* `EmbeddingError: revision is empty` — step 1 above. This is the guard working.
* `Phase3Error: cannot finalize; missing canonical artifacts` — run `build-cpu` and
  `build-embeddings` first.
* `InputContractError: ... schema ... is not accepted` — an upstream was rebuilt; update
  `phase3.accepted_versions` deliberately, do not widen it to make the error go away.
* `P3-E5` skipped — `bm25s` is not installed. `pip install bm25s`.
* Gate details are in `phase3_output/validation_report.json`; every gate records the
  numbers it measured.

### Not implemented

Phase 4: query understanding, retrieval, fusion, reranking, answers, evaluation. Blocked
until `phase3_output/manifest.json` reports `phase3_complete: true`.

