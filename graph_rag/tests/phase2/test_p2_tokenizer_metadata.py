"""Preflight must survive the EXACT tokenizer, and report it honestly.

REGRESSION. The `hf_tokenizers` backend returns from `build_token_counter` before
`_parse_assets()` runs — it does not need a parsed merge table, because the `tokenizers`
library owns the vocabulary. `TokenCounter.describe()` published `vocab_sha256` and
`vocab_entries` from exactly two places, the parsed table and the legacy vendored-Qwen2
branch, so on the one backend that is both exact and preferred neither key existed.
`render_markdown()` then indexed `tok['vocab_sha256']` directly:

    KeyError: 'vocab_sha256'   at pipeline.render_markdown()

Preflight died at its last step, on the host that had done the right thing and installed
the real tokenizer. Two independent fixes, tested separately below:

  1. the producer populates stable identity metadata for any tokenizer loaded from real
     asset files, whichever backend read them;
  2. the report reads descriptive metadata with `.get()` and renders `unavailable` for a
     missing display-only field, so a report can never fail a gate it only describes.

These tests build a REAL `tokenizers.Tokenizer` from a tiny synthetic vocabulary rather
than depending on the 11 MB model file, so they run anywhere.
"""
from __future__ import annotations

import hashlib
import json

import pytest

from phase2 import packets as T
from phase2.pipeline import render_markdown

tokenizers = pytest.importorskip("tokenizers", reason="the hf_tokenizers backend needs it")


# ---------------------------------------------------------------------------
# A minimal but genuine tokenizer.json + tokenizer_config.json
# ---------------------------------------------------------------------------

_CHAT_TEMPLATE = (
    "{% for m in messages %}<|im_start|>{{ m['role'] }}\n{{ m['content'] }}"
    "<|im_end|>\n{% endfor %}{% if add_generation_prompt %}<|im_start|>assistant\n"
    "{% endif %}")


def _write_assets(tmp_path):
    """A real byte-level BPE, built and saved by the library, plus a chat template.

    Built through the `tokenizers` API rather than hand-written JSON so the file is
    guaranteed loadable — the point of the fixture is the METADATA path, and a
    hand-rolled vocab that fails to load tests the fixture instead of the code.
    """
    from tokenizers import Tokenizer, decoders, pre_tokenizers, trainers
    from tokenizers.models import BPE

    tok = Tokenizer(BPE())
    tok.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    tok.decoder = decoders.ByteLevel()
    trainer = trainers.BpeTrainer(
        vocab_size=320, special_tokens=["<|im_start|>", "<|im_end|>"],
        initial_alphabet=pre_tokenizers.ByteLevel.alphabet(), show_progress=False)
    tok.train_from_iterator(
        ["ab ab ab", "the EVCC shall send", "hello world", "a b c d"] * 8, trainer)

    d = tmp_path / "qwen3_next"
    d.mkdir(parents=True, exist_ok=True)
    tj = d / T.TOKENIZER_JSON_NAME
    tok.save(str(tj))
    tc = d / "tokenizer_config.json"
    tc.write_text(json.dumps({"chat_template": _CHAT_TEMPLATE}), encoding="utf-8")
    return d, tj, tc


def _hf_counter(tmp_path):
    """A TokenCounter on the exact-tokenizer path, built the way the loader builds it."""
    d, tj, tc = _write_assets(tmp_path)
    assets = T.TokenizerAssets(
        source=T.SOURCE_QWEN3_VENDORED, root=d, tokenizer_json=tj,
        tokenizer_config_json=tc, chat_template_file=None)
    counter = T.TokenCounter(
        backend=T.BACKEND_HF_TOKENIZERS, source=assets.source, assets=assets,
        chat_template=T.build_chat_template(assets))
    return counter, tj, tc


# ---------------------------------------------------------------------------
# 1. the producer
# ---------------------------------------------------------------------------

def test_the_exact_tokenizer_publishes_stable_identity_metadata(tmp_path):
    counter, tj, tc = _hf_counter(tmp_path)
    d = counter.describe()

    assert d["backend"] == T.BACKEND_HF_TOKENIZERS
    assert d["vocab_sha256"] == hashlib.sha256(tj.read_bytes()).hexdigest()
    assert d["tokenizer_config_sha256"] == hashlib.sha256(tc.read_bytes()).hexdigest()
    # authoritative count: the live tokenizer, including added tokens
    from tokenizers import Tokenizer
    assert d["vocab_entries"] == len(Tokenizer.from_file(str(tj)).get_vocab())
    assert d["vocab_entries"] > 0
    assert d["chat_template_sha256"]
    assert d["is_exact_for_served_model"] is True
    assert d["chat_template_is_exact"] is True
    assert d["tokenizer_name"] == counter.model_id
    # the identity must name the tokenizer FILE, never a character ratio
    assert T.TOKENIZER_JSON_NAME in d["tokenizer_id"]
    assert "char_ratio" not in d["tokenizer_id"]


def test_the_identity_is_the_tokenizer_json_digest_not_a_char_ratio(tmp_path):
    """`tokenizer_id` fell through to `char_ratio@3.6` on the exact backend.

    `parsed` is None there, so both earlier branches missed and the ONE exact backend was
    labelled a character estimate — in the run manifest and in every request identity.
    """
    counter, tj, _ = _hf_counter(tmp_path)
    sha = hashlib.sha256(tj.read_bytes()).hexdigest()
    assert counter.tokenizer_id.endswith(f"@{sha[:16]}")


def test_identity_and_describe_agree_on_exactness(tmp_path):
    counter, _, _ = _hf_counter(tmp_path)
    assert counter.identity()["is_exact_for_served_model"] is True
    assert counter.describe()["is_exact_for_served_model"] is True


def test_metadata_does_not_disturb_counting(tmp_path):
    """Populating identity metadata must not move a single token figure.

    The metadata is derived from the asset FILES and is recorded, never consumed by
    `count()`. Asserted rather than assumed, because the whole point of the exact
    tokenizer is that its numbers are the server's numbers.
    """
    counter, _, _ = _hf_counter(tmp_path)
    before = counter.count("ab ab ab")
    counter.describe()
    counter.describe()
    assert counter.count("ab ab ab") == before


# ---------------------------------------------------------------------------
# 2. the report
# ---------------------------------------------------------------------------

def _report(tok: dict) -> dict:
    return {
        "generated_at": "2026-08-01T00:00:00Z",
        "identity": {"build_id": "b1:x", "artifact_set_digest": "as1:y"},
        "safe_to_run": True,
        "tokenizer": tok,
        "configuration": {"llm": {"max_context_tokens": 24000, "max_input_tokens": 16384,
                                  "max_output_tokens": 4096,
                                  "context_safety_margin_tokens": 1024,
                                  "effective_input_ceiling_tokens": 16384}},
        "rendered_packets": {"by_family": {}, "longest_rendered_packet": None,
                             "packets_over_ceiling": [], "packets_over_ceiling_count": 0,
                             "measured_packets": 0, "packet_statuses": {},
                             "packet_build_failures": [],
                             "effective_input_ceiling_tokens": 16384, "chunking": {}},
        # The non-tokenizer sections are given their REAL shape. Only the tokenizer block
        # is varied, because that is what is under test — making every field in the whole
        # report optional would hide a genuine producer bug behind an "unavailable".
        "source_lengths": {},
        "completeness": {"tables_checked": 0, "source_rows": 0, "delivered_rows": 0,
                         "rows_lost": 0, "figures_checked": 0, "figure_problems": []},
        "call_manifest": {"by_prompt_family": {}, "planned_total": 0},
        "checks": [], "problems": [],
        "notes": [], "source_unit_accounting": {}, "tokenizer_selftest": {},
        "report_kind": "context_length_report",
    }


def test_preflight_markdown_renders_for_the_exact_tokenizer(tmp_path):
    """The exact regression: this raised KeyError: 'vocab_sha256'."""
    counter, _, _ = _hf_counter(tmp_path)
    md = render_markdown(_report(counter.describe()))
    assert "# Phase 2 — context length report" in md
    assert "unavailable" not in md.split("## Budget")[0], \
        "every tokenizer field should be populated on the exact path"
    assert counter.describe()["vocab_sha256"][:16] in md


@pytest.mark.parametrize("missing", [
    "vocab_sha256", "vocab_entries", "chat_template_overhead_tokens",
    "chat_template_sha256", "tokenizer_id", "backend", "model_id",
    "is_exact_for_served_model", "chat_template_id",
])
def test_a_missing_display_field_renders_unavailable_instead_of_crashing(tmp_path, missing):
    """A REPORT must never be able to fail a gate it only describes."""
    counter, _, _ = _hf_counter(tmp_path)
    tok = counter.describe()
    tok.pop(missing, None)
    md = render_markdown(_report(tok))          # must not raise
    assert "# Phase 2 — context length report" in md


def test_an_entirely_empty_tokenizer_block_still_renders():
    md = render_markdown(_report({}))
    assert "unavailable" in md
    assert "estimates, not token counts" in md, \
        "with no is_real_bpe_count the report must not imply real counts"
