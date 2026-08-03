# Repository cleanup — 2026-08-02

The working directory was reorganised into one clean research repository. The active tree
holds the latest Phase 1 and Phase 2 implementation, their final validated outputs, the
authoritative test suite and the documentation. Everything else was **moved** into
`archive/`. No implementation code and no output record was deleted.

## 1. Authoritative source archives

The active repository was constructed **only** from these two archives. Nothing was
reconstructed from `_xfer/`, from old repair packages, from previous run folders, or by
timestamp.

| role | file | SHA-256 |
|---|---|---|
| code | `final_new_code_20260802_040034.tar.xz` | `fb335219230b4b84a4e738ba2e47330bb83f35ea3dda1e409c4147b8344e5516` |
| outputs | `phase2_final_before_graph_20260802_030559.tar.xz` | `8e2929b7c55baa4e9d72eaa61080e2a16d4de6e7ab2987ffa515022bc080a175` |

The code archive's SHA-256 was verified against the declared value **before** use; it
matched. The output archive's SHA-256 was computed and is recorded here (none was declared).

Both were extracted into a temporary staging area, never over the working repository.

### The local outputs were NOT a substitute for the archive

The repository already contained `new/out/`, and it would have been faster to move those
directories into place than to extract 1.2 GB. They were checked first, and they are not
equivalent:

| tree | local `new/out/` | authoritative archive |
|---|---|---|
| `phase1` manifest sha256 | `890e472c…` | `890e472c…` — **identical** |
| `phase2` manifest sha256 | `13054cc8…` | `f17135b5…` — **differs** |
| `phase2_fgh` | **absent** | present, 26 files |
| `phase2_pass2_run` | 9,760 files | 9,225 files — **differs** |

The archive was extracted and used. The extracted result was then verified against an
independent extraction of the same archive: identical manifest digests for all three
manifests, and identical file counts and total bytes for all five trees
(`phase1` 18/78,696,517 B · `phase2` 17/85,995,691 B · `phase2_fgh` 26/263,861,177 B ·
`phase2_pass2_run` 9,225/745,620,783 B · `logic` 8/504,358 B).

## 2. Final active repository tree

```
graph_rag/
├── phase1/            README.md  CLAUDE.md  docs/SCHEMA.md
│                      __init__.py __main__.py pipeline.py parsing.py
│                      source_units.py validation.py lineage.py
├── phase1_output/     18 files — the final validated Phase 1 artifact set
│
├── phase2/            README.md  CLAUDE.md  docs/IMPLEMENTATION_NOTES.md
│                      scripts/vllm_serve.sbatch
│                      __init__.py __main__.py pipeline.py structural.py config.py
│                      contracts.py schemas.py prompts.py packets.py validation.py
│                      semantics.py enrichment.py publication.py replay.py
│                      progress.py scope_inheritance.py scope_repair.py
├── phase2_output/
│   ├── deterministic/ 17 files — the Pass-1 protocol graph
│   ├── full_run/      9,225 files — the completed LLM run store
│   ├── fgh/           26 files (24 artifacts) — the immutable publication
│   └── reports/       8 files — the run reports for the completed run
│
├── phase3/            README.md  CLAUDE.md      (documentation only)
├── phase3_output/     empty, reserved
├── phase4/            README.md  CLAUDE.md      (documentation only)
├── phase4_output/     empty, reserved
│
├── inputs/
│   ├── message_sequence_diagram/   4 FSM files
│   ├── tokenizer/                  qwen2_bpe.tiktoken, qwen3_next/
│   └── reference/                  iso_summaries.md, stitched_iso20_spec.md
│
├── tests/             phase1/ (9 modules) + phase2/ (18 modules) + fixtures
├── docs/              REPOSITORY_CLEANUP.md, PHASE3_INPUT_HANDOFF.md
├── archive/           old_code/ old_outputs/ old_tests/ research/ patches/
│                      logs/ miscellaneous/ _to_delete/
│
├── config.yaml  settings.py  requirements.txt  pytest.ini  .gitignore
└── README.md  CLAUDE.md  RUNBOOK.md
```

Nothing else sits at the repository root except `.git/`.

## 3. Active Phase 1 paths

| | |
|---|---|
| code | `phase1/` |
| output | `phase1_output/` |
| entry | `python -m phase1` |
| identity | `phase1-v4` · `b1:e768ca805f0e1aeeb3f10403f1e5b1e0` · `as1:eb60624facac427396210162c8efa245` · `validation_passed=True` |

Confirmed on the installed tree after migration. The corpus at
`inputs/reference/iso_summaries.md` hashes to
`sha256:d82fbfb2e3ca41d4a507a9f3d5c1622629cb858e41233f62a6e335c645f87f8d`, the frozen
`source_digest`.

## 4. Active Phase 2 paths

| | |
|---|---|
| code | `phase2/` |
| deterministic output | `phase2_output/deterministic/` — `p2b1:4dd0309243aa9e314823d6ac1ca36290` |
| completed LLM run | `phase2_output/full_run/` — 9,206 stage records |
| publication | `phase2_output/fgh/` — `fgh1:1aefcf8b64acdbceaba78d655841b7a0` / `fghas1:546aa2c56c37b3262303f3dffd490f0b` |
| reports | `phase2_output/reports/` |
| entries | `python -m phase2 --preflight` · `--validate-only` · `--full` |

## 5. Active test path

`tests/` — the suite from the authoritative code archive, unchanged apart from import and
path migration. `pytest.ini` restricts collection:

```ini
[pytest]
testpaths = tests
norecursedirs = archive _restructure_staging .git __pycache__
```

## 6. What moved where

Directory-level summary. Original names were preserved; nothing was versioned, ordered or
relabelled.

**`archive/old_code/`** (9 entries) — `new_before_restructure/` (the whole previous `new/`
tree including its `out/`), `pre_consolidation_archive/` (the repository's earlier
`archive/`, 2,697 files), `phase_3/`, `phase_3_v2/`, `graph_rag_CDE_20260731/`,
`plan_measurements/`, `phase3_build.sbatch`, the root `vllm_serve.sbatch`, `_p.py`.

**`archive/old_outputs/`** (14 entries) — `phase1_output`, `phase1_output.pre_d_20260731`,
`phase1_output.previous`, `phase2_output`, `phase2_output_v2`,
`phase2_output.pre_d_20260731`, `phase2_output.previous`,
`phase2_output.staging-p2b1_afcd06db155115af1a7be2b80421ee52`, `phase2_fgh`,
`phase2_fgh.previous`, `phase2_fgh_pilot`, `phase2_pass2_smoke_claude`, `phase3_v2_out`,
`output_2`.

**`archive/old_tests/`** (0 entries) — no standalone test directory existed at the
repository root. Every historical suite lives inside the archived implementation that owns
it (`archive/old_code/new_before_restructure/tests/`,
`archive/old_code/pre_consolidation_archive/tests/`,
`archive/old_code/graph_rag_CDE_20260731/tests/`), which the cleanup brief permits. The
directory is created and left empty on purpose.

**`archive/research/from_root/`** (14 entries) — the previous root `CLAUDE.md` (70 KB),
`README.md`, `RUNBOOK.md`, `CONSOLIDATION_REPORT.md`,
`PHASE2_PROTOCOL_GRAPH_IMPLEMENTATION_PLAN.md`, `PHASE3_V2_NOTES.md`,
`PHASE4_ARCHITECTURE_FROZEN.md`, `RESTORE.md`, `RESTORE_DE.md`, `SERVER_SETUP.md`,
`_det_probe_spec.md`, `phase3_v2_config_block.yaml`, plus the `audits/` and `logic_audit/`
directories.

**`archive/patches/`** (6 entries) — `_xfer/`, `_server/`, `FGH_DELIVERY.tgz`,
`FGH_SRC_IN.tgz`, `phase_3_v2_delivery.tgz`, `phase_4_delivery.tgz`. None was inspected or
reapplied.

**`archive/logs/`** (1 entry) — `restructure_20260802.log`, this migration's own log. No
`*.log` or `*.pid` file existed at the repository root beforehand.

**`archive/miscellaneous/`** (11 entries) — `delete/`, `ignore/`, `_to_delete_previous/`,
`config.yaml.pre_restructure`, `config.yaml.bak_before_phase3v2`,
`message_sequence_diagram_root_duplicate/`, `graph_rag_DE_20260731.tgz`,
`graph_rag_DE_20260731.gitbundle`, `PART_A_20260731.gitbundle`,
`SOURCE_BACKUP_20260730_090517.tgz`, `SOURCE_BACKUP_before_DE_20260731.tgz`.

**`archive/_to_delete/`** — see §9.

## 7. Markdown files moved to `archive/research/`

**40** Markdown files now sit under `archive/research/` (12 loose at
`archive/research/from_root/`, the rest inside the moved `audits/` and `logic_audit/`
trees). A further 80 Markdown files remain inside archived implementations under
`archive/old_code/`, where they belong to the code they document — 120 in `archive/` in
total.

`archive/research/from_new_logic/` was created and is empty: the eight documents from the
authoritative archive's `logic/` directory describe the **completed run**, not historical
research, and were placed in `phase2_output/reports/` instead.

Active Markdown is confined to the allowed locations: `README.md`, `CLAUDE.md`,
`RUNBOOK.md`, `phase{1,2,3,4}/{README,CLAUDE}.md`, `phase1/docs/`, `phase2/docs/`,
`docs/`, `phase2_output/reports/`, `inputs/reference/`.

**No `CLAW.md` exists anywhere in the repository** — searched the active tree and the whole
of `archive/`. Nothing to merge or relocate.

## 8. Compressed archives

**Deleted because a verified extracted copy exists: none.** The repository is reached
through a bridge whose mount denies `unlink` — `rm` fails with `Operation not permitted` on
every path. Nothing could be deleted, so the two authoritative archives, which the brief
authorises deleting after validation, were moved to
`archive/_to_delete/authoritative_archives_extracted/` instead:

| file | SHA-256 | extracted content |
|---|---|---|
| `final_new_code_20260802_040034.tar.xz` | `fb33521923…8344e5516` | the active `phase1/`, `phase2/`, `tests/`, `inputs/`, `config.yaml`, `settings.py`, `RUNBOOK.md` |
| `phase2_final_before_graph_20260802_030559.tar.xz` | `8e2929b7c5…bc080a175` | `phase1_output/`, `phase2_output/{deterministic,full_run,fgh,reports}` |

Both are safe to remove: their content is fully present in the active tree and was verified
by digest. **They are the only items in `archive/_to_delete/` that this cleanup considers
genuinely redundant source archives.**

**Retained: 47 compressed archives** elsewhere under `archive/` (`archive/patches/`,
`archive/miscellaneous/`, and inside the archived implementations). Per the brief, an
archive whose extracted copy could not be confirmed without deep inspection was moved
rather than investigated. No `.sha256` sidecar file was found for any of them.

No compressed archive remains at the repository root.

## 9. `archive/_to_delete/` — what the bridge could not delete

The brief asks for caches and redundant material to be deleted. The mount denies deletion,
so these were moved instead. **Everything here is regenerable or redundant and can be
removed with `rm -rf archive/_to_delete` from a normal terminal.**

`__pycache__`, `__pycache__root_2`, `.pytest_cache`, `.DS_Store`, `.DS_Store_2`, `_rmprobe`
(a probe directory created while testing the mount) · `authoritative_archives_extracted/`
(§8) · `restructure_staging/`, `restructure_staging_dir/`, `partial_extract_0/`,
`partial_extract_1/`, `truncated_probes/` (this migration's own scratch space and two
interrupted extraction attempts) · `docs_placeholder_empty/`, `phase3_placeholder_empty/`,
`phase4_placeholder_empty/`, `inputs_placeholder_partial/`,
`requirements.txt.pre_restructure` (placeholders displaced when the validated tree was
installed over them).

## 10. Imports and paths changed

The authoritative code used a `new` package (`new.phase1`, `new.phase2`, `new.tests`).
**130 rewrite sites** were applied mechanically. No logic, schema, prompt or output content
was touched.

| change | detail |
|---|---|
| package imports | `from new.phase1` → `from phase1`; `from new.phase2` → `from phase2`; `from new.tests` → `from tests`; the two `import new.phase2.X` forms likewise |
| settings import | `from .. import settings` / `from ..settings import …` → `import settings` / `from settings import …`. `phase1` and `phase2` are top-level packages now, so a parent-package relative import has no target |
| commands | `python -m new.phase1` → `python -m phase1`; `python -m new.phase2` → `python -m phase2` (prog strings, help text, operator messages) |
| repository-root anchors | `settings.REPO_ROOT` `parents[1]` → `parent`; `phase1/lineage.repo_root()` `parents[2]` → `parents[1]`; `phase2/contracts.REPO_ROOT` `parents[2]` → `parents[1]`. The test constants were already `parents[2]` and now resolve to the repository root unchanged |
| tokenizer root | `phase2/packets.TOKENIZER_ROOT` → `…/inputs/tokenizer` |
| built-in path defaults | `phase2/config.PathsConfig`: `out/phase1`→`phase1_output`, `message_sequence_diagram`→`inputs/message_sequence_diagram`, `out/phase2`→`phase2_output/deterministic`, `out/phase2_pass2_run`→`phase2_output/full_run`; `FGHConfig`: `out/phase2_fgh`→`phase2_output/fgh`, `out/phase2_pilot`→`phase2_output/pilot` |
| `phase2/scope_repair.py` | its own roots: `out/phase1`→`phase1_output`, `message_sequence_diagram`→`inputs/message_sequence_diagram`, `out/phase2_pass2_run`→`phase2_output/full_run`, `out/phase2_scope_repaired`→`phase2_output/scope_repaired` |
| `config.yaml` | `spec_md`→`inputs/reference/iso_summaries.md`, `fsm_dir`→`inputs/message_sequence_diagram`, `phase1_out`→`phase1_output`, `phase2_out`→`phase2_output/deterministic`, `run_root`→`phase2_output/full_run`, `fgh.publication_root`→`phase2_output/fgh`, `fgh.pilot.run_root`→`phase2_output/pilot` |
| tests | the same four output roots and the FSM root; `SPEC_MD` → `inputs/reference/iso_summaries.md`; `SCHEMA.md` → `phase1/docs/SCHEMA.md` |
| `RUNBOOK.md` | every command and path, and section 0 ("what to copy to the server") rewritten for the new layout |
| `phase2/scripts/vllm_serve.sbatch` | relocated from the repository root; its content needed no path change |

**Three test edits were required by the directory move.** None weakens an assertion:

1. `tests/phase1/test_canonical_determinism.py` builds an alternate checkout to prove
   build-location independence. It mirrored the `new/` package layout (`alt/new/phase1/…`,
   `alt/new/__init__.py`); it now mirrors the flat layout (`alt/phase1/…`,
   `alt/settings.py`), and the probe spec is written inside the repository root rather than
   beside it, because the repository root moved one level down.
2. `tests/phase1/test_schema_version.py` asserted `"new.phase1" not in src` to prove Phase 2
   does not import Phase 1's schema constant. That string no longer exists; the check is now
   `"from phase1" not in src and "import phase1" not in src`, which tests the same property.
3. `tests/phase2/test_p2_config_and_paths.py` pinned the built-in default
   `phase1_root == "out/phase1"`. The default legitimately changed to `phase1_output`.

`phase1/SCHEMA.md` moved to `phase1/docs/SCHEMA.md`. `manifest.schema_doc` still reads
`phase_1/SCHEMA.md` and was deliberately **not** changed: it is inside the digested Phase 1
artifact set, and editing it for a documentation move would shift
`artifact_set_digest`.

## 11. Test collection

```
python -m pytest tests --collect-only -q   ->  782 tests collected
```

The same command against the **unmigrated** archive tree also collects **782**. The
migration lost nothing.

With the optional `tokenizers` package installed the count rises to **797** (782 + 15
backend-parameterised cases), which matches the 791 passed + 6 skipped reported from the
server run.

`archive/` is not collected: `pytest.ini` sets `testpaths = tests` and
`norecursedirs = archive …`, and a collection run confirms no node id under `archive/`.

## 12. Test execution

```
python -m pytest tests -q
781 passed, 14 skipped, 1 failed  (797 collected)
```

**The one failure is pre-existing and is not caused by the migration.**
`tests/phase2/test_p2_scope_inheritance.py::test_real_corpus_common_and_resolved_counts_are_reproduced`
asserts that the completed run's `records.jsonl` contains 2,312 `applicability_cue` records
carrying a `missing_required_field: dimensions` rejection. The run store in the
authoritative **output** archive contains **1,464**.

This was checked against the unmigrated tree — the authoritative **code** archive extracted
as-is, with the authoritative output archive mounted at its original `new/out/` path — and
it fails there identically, `1464 != 2312`. The two authoritative archives were taken at
different points and disagree on this measurement. The assertion was left untouched: the
brief forbids modifying assertions to make migrated tests pass, and this one is reporting a
real discrepancy.

Every other test passes, including all 54 other tests in that same module and every
publication, contract, determinism, idempotence, scope-inheritance and family-aware warning
test.

Tests were executed on a byte-identical copy of the installed tree: the same 251 files
(code, tests, docs, FSM inputs, tokenizer assets and root configuration) hash to
`b90fbef455e52a5c9aa9707857a267d62fce19a76eebf897a3eade9f7d9d2fe6` in both places. The
repository's own host has no `pytest` and no network route to install one; imports and the
Phase 2 validation were both run directly on the installed tree and pass there.

## 13. Phase 2 validation

Run on the installed tree:

```
$ python -m phase2 --validate-only
pass-1 output   : phase2_output/deterministic
  checks         : 14/14  problems=[]
published FGH   : phase2_output/fgh
  artifacts      : 24, mismatches=0
  declared       : fghas1:546aa2c56c37b3262303f3dffd490f0b
  recomputed     : fghas1:546aa2c56c37b3262303f3dffd490f0b
  artifact set   : MATCH
```

Exit status 0. Matches the previously reported result exactly.

## 14. FGH digest verification

| | |
|---|---|
| declared (`manifest.json`) | `fghas1:546aa2c56c37b3262303f3dffd490f0b` |
| recomputed from artifacts on disk | `fghas1:546aa2c56c37b3262303f3dffd490f0b` |
| `fgh_build_id` | `fgh1:1aefcf8b64acdbceaba78d655841b7a0` |
| artifacts | 24, mismatches 0 |
| record streams | 19, summing to 205,902 records |
| publication gates | 7/7 passed |

The recomputation re-reads every published artifact from disk, so it covers content, not
just the manifest.

## 15. Remaining uncertainties

1. **The two authoritative archives disagree on one measurement.** §12. The code archive's
   test expects 2,312 `applicability_cue` records with a `missing_required_field:
   dimensions` rejection; the output archive's run store has 1,464. Both are the files you
   named as authoritative. Deciding which is right means reopening a Phase 2 audit, which
   this task explicitly excludes. It is left failing and visible.
2. **`stitched_iso20_spec.md` did not exist under that name.** The only stitched spec in
   the repository was `ignore/md files/stitched_iso20_spec.with_summaries.md`
   (2,242,602 bytes). It was **copied** to `inputs/reference/stitched_iso20_spec.md`; the
   original stays in `archive/miscellaneous/ignore/`. Confirm it is the file you meant.
3. **Nothing could be deleted.** The bridge mount denies `unlink`. Everything the brief
   asks to delete is in `archive/_to_delete/` (§9), which is safe to `rm -rf` from a normal
   terminal. Compressed archives elsewhere under `archive/` (47 of them) were retained
   rather than investigated, per the brief.
4. **`git` was not used.** The bridge mount also denies the `unlink` that `git add` needs to
   clear its own `index.lock`, so no commit was made and `.git/` was left exactly as found.
   The restructure is a large set of renames; commit it from a normal terminal, and check
   for a stale `.git/index.lock` first.
5. **The test count on this host is environment-dependent.** 782 without the optional
   `tokenizers` package, 797 with it. Neither number should be pinned as a gate.
6. **The root `message_sequence_diagram/` was archived, not merged.** `inputs/
   message_sequence_diagram/` comes from the authoritative code archive; the root copy is at
   `archive/miscellaneous/message_sequence_diagram_root_duplicate/`. They were not compared.
7. **`phase2/docs/IMPLEMENTATION_NOTES.md` carries superseded numbers.** It is the code
   archive's own Phase 2 README, path-corrected, kept for its module map and config-key
   table. Its artifact digests and record counts predate the completed run; `phase2/
   README.md` is authoritative and the file says so at the top.

## 16. Exact next task for Phase 3

**Design the Phase 3 graph schema, and write it down before any construction code is
written.**

Concretely:

1. Read `docs/PHASE3_INPUT_HANDOFF.md`, then `phase2_output/fgh/manifest.json` — its
   `field_semantics` block states what each of the 19 streams means and what it may not be
   used for.
2. Decide the concept-layer question first. Phase 2 canonicalisation leaves most extracted
   mentions unresolved because they are genuinely open concepts (`TLS handshake`, `data link
   layer`, `id-kp-OCSPSigning`) with no canonical entity — and that is why most of the 6,063
   relation proposals die on an unresolved endpoint and only 116 publish. Whether Phase 3
   induces a concept-node layer, and where it sits, determines the schema.
3. Enumerate every node type, every edge type, its properties, and the exact Phase 1 or
   Phase 2 stream that supplies it. Structural edges from `phase1_output/` and
   `phase2_output/deterministic/`; semantic edges from
   `fgh_effective_relations.jsonl` **only**; evidence edges from the provenance blocks.
4. State explicitly, in the schema document, where each audit-only stream goes — separately
   loadable, never an accepted fact.
5. Only then implement construction, retrieval units, serialization, embeddings, Qdrant,
   BM25, hybrid retrieval and graph expansion.

Do not modify Phase 1 or Phase 2 to make Phase 3 easier. Do not use `archive/` as an
implementation source.
