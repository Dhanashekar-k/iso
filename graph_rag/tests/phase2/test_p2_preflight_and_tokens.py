"""Tests for the Phase 2 readiness layer: tokenization, chunking, config, work plan,
the grounding fixes the conformance probe exposed, and the verification guard.

These are deliberately assertion-heavy about SEMANTICS, not just about JSON shape. A test
that only checks "it returned a dict" would have passed while every one of the defects
found this round was live.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from phase2 import packets as T
from phase2.config import (ALL_FAMILIES, ChunkingConfig, LLMConfig,
                                          Phase2Config, load_config)
from phase2.packets import build_work_plan
from phase2 import packets as CH
from phase2.prompts import _tokens, _walk_ids, verify_token

REPO = Path(__file__).resolve().parents[2]
PHASE1 = REPO / "phase1_output"

corpus = pytest.mark.phase1_corpus


# ---------------------------------------------------------------------------
# Tokenization
# ---------------------------------------------------------------------------

def _clear_tokenizer_caches() -> None:
    """Every `lru_cache` on the tokenizer construction path.

    `build_token_counter` is keyed on its ARGUMENTS ONLY, not on the filesystem, so a test
    that moves `QWEN3_VENDORED_DIR`, `VOCAB_PATH` or `hf_cache_roots` is invisible to a
    cached counter. Clearing before AND after is what makes these tests independent of the
    order pytest happens to run them in — a counter built by an earlier test must not be
    handed to a later one that has patched discovery out from under it, and a counter built
    under patched discovery must not survive into the rest of the suite.
    """
    T.build_token_counter.cache_clear()
    T._load_ranks.cache_clear()
    T.parse_tokenizer_json.cache_clear()


def _blind_exact_tokenizer_discovery(monkeypatch, tmp_path):
    """Disable EVERY exact-asset discovery path `build_token_counter()` uses.

    The boundary was read off the loader, not guessed. `build_token_counter` calls
    `load_tokenizer_assets(vendored_dir=None)` -> `find_tokenizer_assets(vendored_dir=None,
    cache_roots=None)`, which searches exactly two places and defaults both from module
    globals resolved AT CALL TIME:

        1. `QWEN3_VENDORED_DIR / TOKENIZER_JSON_NAME`   the in-repo vendored copy
        2. for each root in `hf_cache_roots()`:
               `root / HF_REPO_DIRNAME / snapshots / <commit> / TOKENIZER_JSON_NAME`

    `hf_cache_roots()` itself reads `HF_HUB_CACHE`, `HF_HOME`, `TRANSFORMERS_CACHE` and
    `~/.cache/huggingface/hub`, so replacing the FUNCTION covers all four at once and does
    not depend on which of them a given host happens to set. Patching only the legacy
    `VOCAB_PATH` — which is what this test used to do — misses both paths entirely, which
    is why it passed on a machine without the model and failed on the GPU host that had it.

    Returns the empty directory now standing in for the vendored copy.
    """
    empty = tmp_path / "no_tokenizer_here"
    empty.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(T, "QWEN3_VENDORED_DIR", empty)
    monkeypatch.setattr(T, "hf_cache_roots", lambda: [])
    return empty


class TestTokenization:
    @pytest.fixture(autouse=True)
    def _isolate_tokenizer_caches(self):
        _clear_tokenizer_caches()
        yield
        _clear_tokenizer_caches()

    def test_vocabulary_is_the_declared_one(self):
        """A token count from an unidentified vocabulary is not a token count."""
        import hashlib
        raw = T.VOCAB_PATH.read_bytes()
        assert hashlib.sha256(raw).hexdigest() == T.VOCAB_SHA256
        assert sum(1 for line in raw.splitlines() if line.strip()) == T.VOCAB_ENTRIES

    def test_the_served_model_constant_matches_the_configured_model(self):
        """`packets.MODEL_ID` is the authoritative served-model constant. It must agree
        with what the deployment is actually configured to call.

        This is the assertion that has teeth. Every tokenizer search path is derived from
        `MODEL_ID` (`HF_REPO_DIRNAME = "models--" + MODEL_ID.replace("/", "--")`), so a
        constant that drifts from `phase2.llm.model` means the process looks for one
        model's tokenizer and sends its packets to another — measuring one model and
        calling another, which is the exact failure the strict tokenizer gate exists to
        prevent.
        """
        cfg = load_config(REPO / "config.yaml")
        assert T.MODEL_ID == cfg.llm.model, (
            f"packets.MODEL_ID is {T.MODEL_ID!r} but phase2.llm.model is "
            f"{cfg.llm.model!r}; the tokenizer search path and the served model have "
            f"drifted apart")
        assert T.HF_REPO_DIRNAME == "models--" + cfg.llm.model.replace("/", "--")
        # The legacy Qwen2 id is a DIFFERENT model and must never be the served one.
        assert T.MODEL_ID != T.LEGACY_QWEN2_MODEL_ID

    def test_counter_reports_its_provenance(self):
        """The counter this host actually builds must name the model it counts for.

        This assertion used to be the literal `"Qwen/Qwen2.5-72B-Instruct"`, which was the
        LEGACY fallback's id. It was written when the fallback was what any machine got.
        On a host with the served model's tokenizer installed the correct answer is
        `packets.MODEL_ID`, so the literal made a correctly-configured host fail.

        The expectation is now derived from the authoritative constant — cross-checked
        against `phase2.llm.model` by the test above — and the exact path is asserted
        strictly rather than described loosely.
        """
        if T.find_tokenizer_assets() is None:
            pytest.skip(
                "no exact tokenizer assets on this host; see "
                f"{T.tokenizer_search_paths()}. The strict exact-path assertions run "
                "everywhere in test_the_exact_asset_backed_counter_reports_itself_exactly")
        c = T.build_token_counter()
        d = c.describe()

        assert d["model_id"] == T.MODEL_ID
        assert d["is_real_bpe_count"] is True
        assert d["token_source"] in T.EXACT_SOURCES
        assert "vocab_sha256" in d

        # THE EXACT ASSET-BACKED TOKENIZER, asserted and not merely described.
        assert d["backend"] == T.BACKEND_HF_TOKENIZERS == "hf_tokenizers"
        assert d["is_exact_for_served_model"] is True
        assert d["chat_template_is_exact"] is True
        # `tokenizer_id` must identify tokenizer.json by content, not fall through to
        # `char_ratio@3.6` — which is what it did on the one exact backend until the
        # metadata fix, mislabelling the exact tokenizer in every request identity.
        assert d["tokenizer_id"].startswith(f"{T.MODEL_ID}:{T.TOKENIZER_JSON_NAME}@")
        assert "char_ratio" not in d["tokenizer_id"]
        assert d["tokenizer_json"].endswith(T.TOKENIZER_JSON_NAME)

    def test_the_exact_asset_backed_counter_reports_itself_exactly(self, tmp_path):
        """The same strict assertions, on a host that does not have the 11 MB model file.

        Built from a REAL `tokenizers.Tokenizer` over a tiny trained vocabulary plus a real
        chat template, exactly as `test_p2_tokenizer_metadata.py` does — so the exact-path
        contract is exercised in every environment and not only on the GPU host.
        """
        tokenizers = pytest.importorskip(
            "tokenizers", reason="the hf_tokenizers backend needs it")
        from tokenizers import Tokenizer, decoders, pre_tokenizers, trainers
        from tokenizers.models import BPE

        tok = Tokenizer(BPE())
        tok.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
        tok.decoder = decoders.ByteLevel()
        tok.train_from_iterator(
            ["the EVCC shall send", "ab ab ab", "hello world"] * 8,
            trainers.BpeTrainer(vocab_size=320,
                                special_tokens=["<|im_start|>", "<|im_end|>"],
                                initial_alphabet=pre_tokenizers.ByteLevel.alphabet(),
                                show_progress=False))
        d = tmp_path / "qwen3_next"
        d.mkdir(parents=True)
        tj = d / T.TOKENIZER_JSON_NAME
        tok.save(str(tj))
        tc = d / T.TOKENIZER_CONFIG_NAME
        tc.write_text(json.dumps({"chat_template": (
            "{% for m in messages %}<|im_start|>{{ m['role'] }}\n{{ m['content'] }}"
            "<|im_end|>\n{% endfor %}{% if add_generation_prompt %}"
            "<|im_start|>assistant\n{% endif %}")}), encoding="utf-8")

        assets = T.TokenizerAssets(
            source=T.SOURCE_QWEN3_VENDORED, root=d, tokenizer_json=tj,
            tokenizer_config_json=tc, chat_template_file=None)
        c = T.TokenCounter(backend=T.BACKEND_HF_TOKENIZERS, source=assets.source,
                           assets=assets, chat_template=T.build_chat_template(assets))
        desc = c.describe()

        assert desc["model_id"] == T.MODEL_ID
        assert desc["backend"] == "hf_tokenizers"
        assert desc["is_exact_for_served_model"] is True
        assert desc["is_real_bpe_count"] is True
        assert desc["token_source"] in T.EXACT_SOURCES
        assert desc["tokenizer_id"].startswith(
            f"{T.MODEL_ID}:{T.TOKENIZER_JSON_NAME}@")
        assert "char_ratio" not in desc["tokenizer_id"]
        # The identity digest IS the digest of tokenizer.json.
        import hashlib
        sha = hashlib.sha256(tj.read_bytes()).hexdigest()
        assert desc["tokenizer_id"].endswith(sha[:16])
        assert desc["vocab_sha256"] == sha

    def test_estimate_is_refused_unless_explicitly_allowed(self, monkeypatch, tmp_path):
        """A report must never contain estimates where it promised token counts.

        HERMETIC, and it was not. The previous version monkeypatched only the LEGACY
        `VOCAB_PATH` to a nonexistent Qwen2 file. That is the third of three sources
        `build_token_counter()` consults, and on the GPU host the FIRST one —
        `new/tokenizer/qwen3_next/tokenizer.json` — was still discoverable, so the call
        succeeded and `pytest.raises(TokenizerUnavailable)` failed. The test proved
        strictness only on a machine that could not have violated it anyway.

        All three sources are now disabled, and each precondition is asserted rather than
        assumed, so a discovery path added later cannot silently re-arm the test.
        """
        monkeypatch.delenv("PHASE2_ALLOW_VENDORED_TOKENIZER", raising=False)
        empty = _blind_exact_tokenizer_discovery(monkeypatch, tmp_path)
        missing_vocab = tmp_path / "nonexistent" / "vocab.tiktoken"
        monkeypatch.setattr(T, "VOCAB_PATH", missing_vocab)
        _clear_tokenizer_caches()

        # 1. the escape hatch is unset.
        assert "PHASE2_ALLOW_VENDORED_TOKENIZER" not in __import__("os").environ
        # 2. no exact tokenizer asset is discoverable, by either route.
        assert T.find_tokenizer_assets() is None
        searched = T.tokenizer_search_paths()
        assert searched == [str(empty / T.TOKENIZER_JSON_NAME)], searched
        assert not Path(searched[0]).exists()
        # 3. no explicitly-allowed fallback is available either.
        assert not missing_vocab.exists()
        with pytest.raises(T.TokenizerUnavailable):
            T._load_ranks()
        T._load_ranks.cache_clear()

        # 4. therefore the strict default refuses, and names what it looked for.
        with pytest.raises(T.TokenizerUnavailable) as exc:
            T.build_token_counter(allow_estimate=False)
        assert str(empty / T.TOKENIZER_JSON_NAME) in str(exc.value)

        # And the labelled estimate is reachable ONLY by asking for it.
        c = T.build_token_counter(allow_estimate=True)
        assert c.is_real is False
        assert c.source == T.SOURCE_ESTIMATE
        assert "LABELLED ESTIMATE" in c.describe()["basis"]
        assert c.describe()["is_exact_for_served_model"] is False

    def test_the_env_escape_hatch_alone_does_not_reach_the_estimate(
            self, monkeypatch, tmp_path):
        """`PHASE2_ALLOW_VENDORED_TOKENIZER=1` buys the LEGACY BPE, never a char ratio.

        The complementary half of the test above: with the exact assets blinded but the
        vendored Qwen2 vocabulary present, the escape hatch yields a REAL BPE count from a
        different model — labelled unverified and `is_exact_for_served_model: False`, both
        of which reach the run manifest — and never silently degrades to an estimate.
        """
        _blind_exact_tokenizer_discovery(monkeypatch, tmp_path)
        monkeypatch.setenv("PHASE2_ALLOW_VENDORED_TOKENIZER", "1")
        _clear_tokenizer_caches()

        assert T.find_tokenizer_assets() is None
        assert T.VOCAB_PATH.is_file(), "the legacy vocabulary ships with the repository"

        c = T.build_token_counter()
        d = c.describe()
        assert c.is_real is True
        assert d["token_source"] == T.SOURCE_VENDORED
        assert d["model_id"] == T.LEGACY_QWEN2_MODEL_ID
        assert d["is_exact_for_served_model"] is False
        assert d["vocab_sha256"] == T.VOCAB_SHA256
        assert "FALLBACK IN USE" in d["verification_note"]

    def test_the_env_escape_hatch_is_the_only_thing_that_relaxes_the_gate(
            self, monkeypatch, tmp_path):
        """Same host, same blinded assets: unset refuses, set succeeds. Nothing else moves.

        Proves the two tests above differ by exactly one environment variable, so neither
        can be passing for an incidental reason.
        """
        _blind_exact_tokenizer_discovery(monkeypatch, tmp_path)
        monkeypatch.delenv("PHASE2_ALLOW_VENDORED_TOKENIZER", raising=False)
        _clear_tokenizer_caches()
        with pytest.raises(T.TokenizerUnavailable):
            T.build_token_counter()

        monkeypatch.setenv("PHASE2_ALLOW_VENDORED_TOKENIZER", "1")
        _clear_tokenizer_caches()
        assert T.build_token_counter().source == T.SOURCE_VENDORED

    def test_digits_split_individually_as_qwen2_does(self):
        """Qwen2 splits every digit; Qwen1 took runs of up to three. Getting this wrong
        silently understates every numeric-heavy table."""
        c = T.build_token_counter()
        assert c.count("12345") == 5

    def test_chat_template_overhead_is_counted(self):
        c = T.build_token_counter()
        body = c.count("system") + c.count("user")
        assert c.count_request("system", "user") == body + T.CHAT_TEMPLATE_OVERHEAD_TOKENS

    def test_stdlib_backend_matches_tiktoken_on_edge_cases(self):
        """The stdlib pretokenizer is a hand-written implementation of Qwen2's regex. If
        it drifts, every offline token count silently becomes wrong."""
        edge = ["a  b", "a   \n\n  b", "\n\n\n", "   ", "x   ", "don't It's",
                "12345 6.7.8 V2G20-1234", "ISO 15118-20:2022", "e.g. i.e.", "café naïve",
                "FAILED_EVPowerProfileViolatio", "|---|---|", "0x1F", "3,5 s", "\t\t"]
        rep = T.selftest_backends_agree(edge)
        if not rep.get("ran"):
            pytest.skip(rep.get("reason", "tiktoken absent"))
        assert rep["agree"], rep["mismatches"]

    @corpus
    def test_stdlib_backend_matches_tiktoken_on_real_corpus(self):
        samples = []
        with (PHASE1 / "normative_units.jsonl").open(encoding="utf-8") as fh:
            for line in fh:
                r = json.loads(line)
                if r.get("normative_text"):
                    samples.append(r["normative_text"])
        with (PHASE1 / "tables.jsonl").open(encoding="utf-8") as fh:
            for i, line in enumerate(fh):
                if i >= 60:
                    break
                samples.append(line)
        rep = T.selftest_backends_agree(samples[:600])
        if not rep.get("ran"):
            pytest.skip(rep.get("reason", "tiktoken absent"))
        assert rep["agree"], rep["mismatches"][:3]


# ---------------------------------------------------------------------------
# Chunking — the losslessness contract
# ---------------------------------------------------------------------------

class TestChunking:
    def test_a_unit_that_fits_is_not_split(self):
        cs = CH.chunk_text("short body", unit_id="u", kind="k", max_chars=1000,
                           overlap_chars=100)
        assert len(cs) == 1
        assert cs.was_split is False
        assert cs.completeness["split"] is False

    def test_split_is_lossless_and_overlapping(self):
        text = ("Paragraph one about the SECC.\n\n" * 60) + "Final sentence."
        cs = CH.chunk_text(text, unit_id="u", kind="k", max_chars=500, overlap_chars=80)
        assert cs.was_split
        # every chunk after the first carries overlap
        assert all(c.overlap_prefix_chars > 0 for c in cs.chunks[1:])
        assert cs.completeness["overlap_present"] is True
        # and the source is reconstructible — this is the no-silent-truncation proof
        cs.assert_lossless(text)
        rebuilt = "".join(c.text[c.overlap_prefix_chars:] for c in cs.chunks)
        assert rebuilt == text

    def test_dropping_a_chunk_is_detected(self):
        """The losslessness proof must actually fail when content is lost."""
        text = "abc def ghi " * 200
        cs = CH.chunk_text(text, unit_id="u", kind="k", max_chars=300, overlap_chars=50)
        cs.chunks.pop(1)
        with pytest.raises(CH.ChunkingError):
            cs.assert_lossless(text)

    def test_overlap_not_smaller_than_chunk_is_refused(self):
        with pytest.raises(CH.ChunkingError):
            CH.chunk_text("x" * 100, unit_id="u", kind="k", max_chars=100,
                          overlap_chars=100)

    def test_normative_unit_splits_on_segments_never_characters(self):
        segs = [{"block_id": f"block:{i}", "text": f"Segment {i} text. " * 20}
                for i in range(6)]
        cs = CH.split_normative_unit(segs, requirement_id="V2G20-1", max_chars=400)
        assert cs.was_split
        assert cs.completeness["split_basis"].startswith("ordered_source_segments")
        # every segment appears in exactly one group, in order
        seen = [i for c in cs.chunks for i in c.provenance["segment_indices"]]
        assert seen == list(range(6))
        cs.assert_lossless("".join(s["text"] for s in segs))

    def test_oversized_single_segment_is_kept_whole_and_flagged(self):
        segs = [{"block_id": "block:1", "text": "x" * 900}]
        cs = CH.split_normative_unit(segs, requirement_id="V2G20-2", max_chars=100)
        assert cs.completeness["oversized_segments_kept_whole"] == ["block:1"]
        cs.assert_lossless("x" * 900)

    def test_every_chunk_keeps_section_identity(self):
        cs = CH.chunk_section_prose("word " * 4000, section_id="section:8.3",
                                    clause_path="8.3", block_ids=["block:1", "block:2"],
                                    max_chars=600, overlap_chars=60)
        assert cs.was_split
        for c in cs.chunks:
            assert c.provenance["section_id"] == "section:8.3"
            assert c.provenance["clause_path"] == "8.3"
            assert c.provenance["block_ids"] == ["block:1", "block:2"]

    def test_figure_chunks_keep_figure_id_and_caption(self):
        cs = CH.chunk_figure_description("desc " * 3000, figure_id="figure:12",
                                         caption="Figure 12 — WPT setup",
                                         max_chars=600, overlap_chars=60)
        assert cs.was_split
        for c in cs.chunks:
            assert c.provenance["figure_id"] == "figure:12"
            assert c.provenance["caption"] == "Figure 12 — WPT setup"

    def test_table_row_planning_loses_no_row_and_preserves_order(self):
        doc = {"table_id": "table:9", "caption": "Semantics for X",
               "column_order": ["Element Name", "Type", "Semantics"],
               "rows": [{"row_id": f"table:9:row:{i}",
                         "cells": [f"F{i}", "simpleType", "S" * 300]} for i in range(40)]}
        plan = CH.plan_table_by_rows(doc, max_chars=2000)
        assert plan["rows_lost"] == 0
        assert plan["planned_row_count"] == plan["source_row_count"] == 40
        assert plan["row_order_preserved"] is True
        flat = [rid for g in plan["groups"] for rid in g["row_ids"]]
        assert flat == [r["row_id"] for r in doc["rows"]]

    def test_caption_and_header_repeat_on_every_row_group(self):
        doc = {"table_id": "table:9", "caption": "Semantics for X",
               "column_order": ["Element Name", "Type", "Semantics"],
               "rows": [{"row_id": f"table:9:row:{i}", "cells": ["F", "T", "S" * 400]}
                        for i in range(30)]}
        plan = CH.plan_table_by_rows(doc, max_chars=1500)
        assert plan["group_count"] > 1
        for g in plan["groups"]:
            assert g["caption"] == "Semantics for X"
            assert g["column_order"] == ["Element Name", "Type", "Semantics"]
            assert g["caption_and_header_repeated"] is True

    def test_row_larger_than_the_budget_records_a_partial_disposition(self):
        """Never truncate a Type or Semantics cell without recording it."""
        doc = {"table_id": "table:9", "caption": "c", "column_order": ["Element Name"],
               "rows": [{"row_id": "table:9:row:0", "cells": ["x" * 9000]}]}
        plan = CH.plan_table_by_rows(doc, max_chars=1200)
        assert plan["partial_rows"], "an oversized row must be declared, not silently cut"
        assert plan["partial_rows"][0]["disposition"] == \
            "accepted_partial_requires_cell_aware_split"
        assert plan["rows_lost"] == 0

    def test_cell_aware_split_repeats_identity_and_drops_no_cell(self):
        row = {"row_id": "table:9:row:0",
               "cells_by_header": {"Element Name": "EVMaximumCurrent",
                                   "Type": "simpleType\nnumericIDType",
                                   "Semantics": "S" * 3000}}
        cs = CH.split_row_cell_aware(row, table_id="table:9", caption="Semantics for X",
                                     column_order=["Element Name", "Type", "Semantics"],
                                     max_chars=400, owner_id="message:XReq",
                                     owner_kind="message")
        labels = {c.provenance["cell_label"] for c in cs.chunks}
        assert labels == {"Element Name", "Type", "Semantics"}
        for c in cs.chunks:
            p = c.provenance
            assert p["table_id"] == "table:9"
            assert p["row_id"] == "table:9:row:0"
            assert p["caption"] == "Semantics for X"
            assert p["owner_id"] == "message:XReq"
            assert p["column_order"] == ["Element Name", "Type", "Semantics"]
        assert cs.completeness["truncated"] is False
        assert cs.completeness["disposition"] == "accepted_partial"

    def test_overlap_duplicates_are_reconciled_not_double_counted(self):
        claims = [
            {"field": "referenced_messages", "value": "SessionSetupReq",
             "quote": "q", "chunk_id": "c1", "chunk_index": 1},
            {"field": "referenced_messages", "value": "SessionSetupReq",
             "quote": "q", "chunk_id": "c0", "chunk_index": 0},
            {"field": "referenced_messages", "value": "AuthorizationReq",
             "quote": "r", "chunk_id": "c1", "chunk_index": 1},
        ]
        out = CH.dedupe_overlap_claims(claims)
        assert out["unique_claims"] == 2
        assert out["duplicate_claims_reconciled"] == 1
        dup = [c for c in out["claims"] if c["value"] == "SessionSetupReq"][0]
        # the survivor keeps the EARLIEST chunk and records both supporters
        assert dup["chunk_index"] == 0
        assert sorted(dup["supporting_chunk_ids"]) == ["c0", "c1"]


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

class TestConfig:
    def test_defaults_match_the_documented_deployment(self):
        cfg = Phase2Config()
        assert cfg.llm.model == "Qwen/Qwen2.5-72B-Instruct"
        assert cfg.llm.endpoint == "http://localhost:8000/v1"
        assert cfg.llm.concurrency == 8
        assert cfg.llm.max_context_tokens == 12288
        assert cfg.llm.max_input_tokens == 9216
        assert cfg.llm.max_output_tokens == 2048
        assert cfg.llm.context_safety_margin_tokens == 1024
        assert cfg.chunking.source_unit_max_chars == 4000
        assert cfg.chunking.text_overlap_chars == 400
        assert cfg.validate() == []

    def test_deterministic_sampling_is_explicit(self):
        """Qwen2.5 ships temperature 0.7 / top_p 0.8. Relying on repository defaults
        would make an extraction pass irreproducible."""
        cfg = Phase2Config()
        assert cfg.llm.temperature == 0.0
        assert cfg.llm.top_p == 1.0
        assert cfg.llm.seed is not None

    def test_budget_that_does_not_close_is_rejected(self):
        cfg = Phase2Config(llm=LLMConfig(max_context_tokens=8192, max_input_tokens=9216))
        errs = cfg.validate()
        assert any("budget does not close" in e for e in errs)

    def test_effective_ceiling_reserves_the_answer(self):
        llm = LLMConfig(max_context_tokens=12288, max_input_tokens=12000,
                        max_output_tokens=2048, context_safety_margin_tokens=1024)
        # declared input budget is bigger than what actually remains
        assert llm.effective_input_ceiling == 12288 - 2048 - 1024

    def test_overlap_must_be_smaller_than_the_chunk(self):
        cfg = Phase2Config(chunking=ChunkingConfig(source_unit_max_chars=1000,
                                                   text_overlap_chars=1000))
        assert any("must be smaller than" in e for e in cfg.validate())

    def test_a_disabled_family_must_carry_a_reason(self):
        cfg = Phase2Config(enabled_families=tuple(f for f in ALL_FAMILIES
                                                  if f != "stage_narrative"))
        errs = cfg.validate()
        assert any("disabled without a recorded reason" in e for e in errs)
        cfg.disabled_family_reasons["stage_narrative"] = "not needed for this run"
        assert cfg.validate() == []

    def test_cli_overrides_beat_everything_and_none_is_ignored(self, tmp_path):
        p = tmp_path / "c.yaml"
        p.write_text("phase2:\n  llm:\n    concurrency: 4\n", encoding="utf-8")
        cfg = load_config(p, env={}, overrides={"llm.concurrency": None})
        assert cfg.llm.concurrency == 4          # a None override must not clobber
        cfg = load_config(p, env={}, overrides={"llm.concurrency": 16})
        assert cfg.llm.concurrency == 16
        assert cfg.sources["llm.concurrency"] == "cli"

    def test_environment_beats_file(self, tmp_path):
        p = tmp_path / "c.yaml"
        p.write_text("phase2:\n  llm:\n    model: from-file\n", encoding="utf-8")
        cfg = load_config(p, env={"PHASE2_LLM_MODEL": "from-env"})
        assert cfg.llm.model == "from-env"
        assert cfg.sources["llm.model"] == "env:PHASE2_LLM_MODEL"

    def test_unknown_family_is_an_error_not_a_silent_no_op(self):
        cfg = Phase2Config(enabled_families=("not_a_family",))
        assert any("unknown family names" in e for e in cfg.validate())


# ---------------------------------------------------------------------------
# Grounding regressions — every one of these was a live defect
# ---------------------------------------------------------------------------

class TestGroundingFixes:
    def test_identifier_ending_a_sentence_can_be_grounded(self):
        """192 of 1,620 normative units (11.9%) end a sentence with an ISO identifier.
        While `.` was absorbed into the token, none of them could be grounded, and one
        ungrounded mention quarantines the whole envelope."""
        body = ("[V2G20-029] The SECC may stop the mechanism when "
                "V2G_SECC_CommunicationSetup_Timer is equal or larger than "
                "V2G_SECC_CommunicationSetup_Performance_Time.")
        assert verify_token("V2G_SECC_CommunicationSetup_Performance_Time", body)
        assert verify_token("V2G_SECC_CommunicationSetup_Timer", body)
        for t in ("AuthorizationSetupRes", "AC_ChargeLoopRes", "CertificateInstallationReq"):
            assert verify_token(t, f"The EVCC shall send the {t}.")

    def test_whole_token_discrimination_still_holds(self):
        """The trailing-punctuation strip must NOT weaken substring discrimination."""
        assert not verify_token("AC", "the capacity of the cable")
        assert not verify_token("Req", "this field is Required")
        assert not verify_token("SessionSetupReq", "SessionSetupRequest is different")

    def test_internal_dots_and_hyphens_survive(self):
        assert verify_token("8.3.5.3.8", "refer to 8.3.5.3.8.")
        assert verify_token("V2G20-1234", "see [V2G20-1234] above")
        assert verify_token("ACDP_ConnectRes.ResponseCode",
                            "the field ACDP_ConnectRes.ResponseCode is set.")

    def test_tokens_never_return_bare_punctuation(self):
        assert "" not in _tokens("word. -- other.")

    def test_walk_ids_finds_ids_at_any_depth_and_admits_no_prose(self):
        record = {"stage_id": "stage:AC:Authorization",
                  "evidence": [{"source_unit_id": "requirement:V2G20-2644",
                                "section_id": "section:8.6.4.1",
                                "note": "this is prose, not an id"}],
                  "nested": {"deep": [{"x": "transition:AC:9"}]}}
        found = set()
        _walk_ids(record, found)
        assert "section:8.6.4.1" in found
        assert "requirement:V2G20-2644" in found
        assert "transition:AC:9" in found
        assert "stage:AC:Authorization" in found
        assert "this is prose, not an id" not in found


# ---------------------------------------------------------------------------
# Corpus-level: work plan, verification guard, token gate
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def built():
    from phase2.structural import validate_fsm_input
    from phase2.structural import load_phase1
    from phase2.structural import build_pass1
    fsm_root = Path(__file__).resolve().parents[2] / "message_sequence_diagram"
    if not fsm_root.exists():
        pytest.skip(f"FSM input not present at {fsm_root}")
    p1 = load_phase1(PHASE1)
    _rep, docs = validate_fsm_input(fsm_root)
    return p1, build_pass1(p1, docs)


@corpus
class TestWorkPlan:
    def test_plan_is_deterministic(self, built):
        p1, result = built
        cfg = Phase2Config()
        a = build_work_plan(result, p1, cfg)
        b = build_work_plan(result, p1, cfg)
        assert [u.to_dict() for u in a.units] == [u.to_dict() for u in b.units]

    def test_no_duplicate_planned_calls(self, built):
        p1, result = built
        plan = build_work_plan(result, p1, Phase2Config())
        assert plan.duplicate_keys() == []

    def test_every_exclusion_carries_a_reason(self, built):
        p1, result = built
        plan = build_work_plan(result, p1, Phase2Config())
        for family, rec in plan.excluded.items():
            assert rec.get("reason"), f"{family} excluded units without a reason"

    def test_verification_volume_is_a_projection_not_a_plan(self, built):
        """A forecast must never be summed into `planned_total` as if it were known."""
        p1, result = built
        plan = build_work_plan(result, p1, Phase2Config())
        rv = plan.projections["relation_verify"]
        assert rv["is_a_projection_not_a_plan"] is True
        assert not any(u.family == "relation_verify" for u in plan.units)
        man = plan.to_manifest(cfg=Phase2Config(), lineage={})
        assert man["planned_total"] == len(plan.units)
        assert man["expected_total_calls_including_projection"] > man["planned_total"]

    def test_disabling_a_family_removes_exactly_its_calls(self, built):
        p1, result = built
        full = build_work_plan(result, p1, Phase2Config())
        reduced_cfg = Phase2Config(
            enabled_families=tuple(f for f in ALL_FAMILIES if f != "field_semantics"),
            disabled_family_reasons={"field_semantics": "test"})
        reduced = build_work_plan(result, p1, reduced_cfg)
        removed = full.by("family")["field_semantics"]
        assert reduced.planned_total == full.planned_total - removed
        assert "field_semantics" not in reduced.by("family")

    def test_applicability_cue_is_last_resort_only(self, built):
        """It must be planned only where a dimension is genuinely unresolved, never for
        every unit — that would spend six figures of calls re-deriving Phase 1."""
        p1, result = built
        plan = build_work_plan(result, p1, Phase2Config())
        planned = {u.unit_id for u in plan.units if u.family == "applicability_cue"}
        for uid in list(planned)[:200]:
            node = result.store.nodes[uid]
            assert any(d.resolution_status == "unknown"
                       for d in (node.applicability or [])), uid


@corpus
class TestVerificationGuard:
    def test_unresolved_source_passage_is_skipped_not_spent(self, built):
        """A verification packet with no source passage can only ever return
        `insufficient`. Sending it converts a packet-construction failure into what looks
        like verifier strictness and silently suppresses a true edge."""
        from phase2.enrichment import plan_call
        from phase2.packets import PacketBuilder
        p1, result = built
        b = PacketBuilder(p1, result)
        msgs = sorted(k for k, n in result.store.nodes.items()
                      if n.canonical_type == "message")[:2]
        pkt = b.relation_verify(msgs[0], "SENT_BY", msgs[1],
                                evidence_quote="anything",
                                source_passage_id="requirement:DOES-NOT-EXIST")
        assert pkt.metadata["source_passage_resolved"] is False
        assert pkt.status == "primary_evidence_empty"
        call = plan_call("relation_verify", pkt)
        assert call.skip_reason is not None
        assert "verification_packet_has_no_source_passage" in call.skip_reason

    def test_resolved_source_passage_is_not_skipped(self, built):
        from phase2.enrichment import plan_call
        from phase2.packets import PacketBuilder
        p1, result = built
        b = PacketBuilder(p1, result)
        req = next(k for k, n in sorted(result.store.nodes.items())
                   if n.canonical_type == "requirement" and (n.source_text or "").strip())
        msgs = sorted(k for k, n in result.store.nodes.items()
                      if n.canonical_type == "message")[:2]
        pkt = b.relation_verify(msgs[0], "SENT_BY", msgs[1],
                                evidence_quote="q", source_passage_id=req)
        assert pkt.metadata["source_passage_resolved"] is True
        assert plan_call("relation_verify", pkt).skip_reason is None


@corpus
class TestTokenGate:
    def test_token_gate_is_enforced_on_the_complete_rendered_request(self, built):
        """Characters cannot enforce a token budget, so they no longer try.

        The character ceiling was calibrated at 3.6 chars/token while the densest real
        packets run at 2.91, so 36,000 characters can be ~12,400 real tokens. In the
        9,231-call run that gate blocked three valid `table_semantics` packets as
        `context_too_large` — 36,736 and 37,341 rendered chars, about 12.8k tokens —
        against a configured 16,384-token ceiling with 4k to spare, because the constant
        it compared against lived in schemas.py and could not be reached from config.yaml.

        Without a counter there is now NO size verdict, reported as
        `tokenizer_measurement_failed`. An absent measurement is reported as absent rather
        than substituted with a different one."""
        from phase2.packets import PacketBuilder
        from phase2.prompts import REGISTRY
        from phase2.prompts import render
        p1, result = built
        b = PacketBuilder(p1, result)
        counter = T.build_token_counter()
        pkt = b.passage_enrichment("table:B.15")
        # no counter: no measurement, and therefore no verdict
        r_chars = render(REGISTRY["passage_enrichment"], pkt)
        assert r_chars.measurements["size_gate"] == "tokenizer_measurement_failed"
        assert r_chars.packet_status == "ok", "no verdict is not a 'too large' verdict"
        # token gate: real measurement, and it is what decides
        pkt2 = b.passage_enrichment("table:B.15")
        r_tok = render(REGISTRY["passage_enrichment"], pkt2, token_counter=counter,
                       token_ceiling=9216)
        assert r_tok.measurements["size_gate"] == "tokens"
        assert r_tok.measurements["tokenizer_input_tokens"] > 0
        assert r_tok.measurements["token_ceiling"] == 9216
        # and a tight ceiling must actually reject
        pkt3 = b.passage_enrichment("table:B.15")
        r_small = render(REGISTRY["passage_enrichment"], pkt3, token_counter=counter,
                         token_ceiling=100)
        assert r_small.packet_status == "context_too_large"
        assert "tokenizer_input_tokens" in (
            r_small.measurements.get("context_too_large_reason") or "")

    def test_character_gate_behaviour_is_unchanged_without_a_counter(self, built):
        """The frozen Pass-1 build renders without a tokenizer; its measurements must be
        byte-identical to what they were before the token gate existed."""
        from phase2.packets import PacketBuilder
        from phase2.prompts import REGISTRY
        from phase2.prompts import render
        p1, result = built
        b = PacketBuilder(p1, result)
        r = render(REGISTRY["requirement_semantics"],
                   b.requirement_semantics("V2G20-029"))
        m = r.measurements
        assert m["over_rendered_input_budget"] == (
            m["rendered_input_chars"] > m["rendered_input_max_chars"])
        assert m["estimated_input_tokens"] == round(m["rendered_input_chars"] / 3.6)


# ---------------------------------------------------------------------------
# Abstention taxonomy
# ---------------------------------------------------------------------------

@corpus
class TestAbstentionExpectation:
    def test_applicability_cue_declares_abstention_normal(self, built):
        """4,276 of 10,852 planned calls are applicability_cue. Scoring their normal
        correct answer as `unexpected_abstention` would bury the accounting."""
        from phase2.enrichment import plan_call
        from phase2.packets import PacketBuilder
        from phase2.prompts import REGISTRY
        assert REGISTRY["applicability_cue"].abstention_is_expected_by_default is True
        assert REGISTRY["applicability_cue"].abstention_default_reason
        p1, result = built
        b = PacketBuilder(p1, result)
        uid = next(k for k, n in sorted(result.store.nodes.items())
                   if n.canonical_type == "requirement" and (n.source_text or "").strip()
                   and any(d.resolution_status == "unknown"
                           for d in (n.applicability or [])))
        assert plan_call("applicability_cue", b.applicability_cue(uid)) \
            .abstention_is_expected is True

    def test_extraction_families_do_not_get_the_free_pass(self, built):
        from phase2.enrichment import plan_call
        from phase2.packets import PacketBuilder
        from phase2.prompts import REGISTRY
        # `relation_generate` is deliberately absent: it PROPOSES rather than extracts,
        # and its empty answer is normal. See test_proposal_families_do_get_it_and_say_why.
        for name in ("requirement_semantics", "field_semantics", "passage_enrichment",
                     "transition_semantics", "relation_verify", "stage_narrative"):
            assert REGISTRY[name].abstention_is_expected_by_default is False, name

    def test_proposal_families_do_get_it_and_say_why(self):
        """`relation_generate` is a PROPOSAL family; an empty answer is its normal one.

        191 of its 520 calls in the 9,231-call run returned a byte-identical empty edge
        set and every one was scored `unexpected_abstention` — its second-largest outcome.
        Inspection showed nothing was lost: for a `requirement` source, 7 of the 10
        abstained relation types were unemittable by construction (endpoint-illegal, or
        zero candidates in all 191 packets). The family's own instruction says emitting
        nothing is valid. The free pass is granted here and, as for every family that has
        it, it must be paid for with a written reason.
        """
        from phase2.prompts import REGISTRY
        fam = REGISTRY["relation_generate"]
        assert fam.abstention_is_expected_by_default is True
        assert fam.abstention_default_reason.strip(), "the pass requires a stated reason"

    def test_an_extraction_family_call_does_not_get_it(self, built):
        from phase2.enrichment import plan_call
        from phase2.packets import PacketBuilder
        p1, result = built
        b = PacketBuilder(p1, result)
        call = plan_call("requirement_semantics", b.requirement_semantics("V2G20-029"))
        assert call.abstention_is_expected is False