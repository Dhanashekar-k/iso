"""Phase 2 — packet construction, splitting, measurement and the work plan.

Turns the Pass-1 graph into the exact set of requests a run would send: which units are
in scope (the work plan and its source-unit accounting), what each packet contains, how
an oversized one splits on its own structural seams, and how big the COMPLETE rendered
request is in real tokenizer tokens. Size enforcement is token based; the character
ceiling alone is not a limit. Losslessness is proved by reconstruction before a split is
returned.

"""
from __future__ import annotations

import base64
import os
import functools
import hashlib
import unicodedata
from pathlib import Path
from typing import Any, Iterable, Optional
import json
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional, Sequence
import copy as _copy

from .structural import Phase1Source
from .contracts import (LLM_ELIGIBLE_RELATIONS, RELATIONS,
                        DETERMINISTIC_AUTHORITY_DIMENSIONS)
from .schemas import APPLICABILITY_DIMENSION_VALUES, FIELD_GROUNDABLE_CATEGORIES
from .schemas import authority_class_for
from .prompts import EvidenceItem, EvidencePacket, PacketError, structured_item
from .prompts import complete_figure_document, complete_table_document, group_field_ids_by_owning_message, mark_target_row, row_id_for
from .prompts import REGISTRY
from .config import ALL_FAMILIES, Phase2Config


# ============================================================================
#  phase_2.p2core.tokenization
# ============================================================================
# Token counting for the Phase 2 target model — the model's OWN tokenizer, its OWN chat
# template, and arithmetic that is stated rather than implied.
#
# WHY THIS MODULE EXISTS, AND WHAT THE LAST RUN MEASURED
# ------------------------------------------------------
# Every Phase 2 size decision was once made on a LABELLED character ratio (chars / 3.6).
# A 9,231-call run settled what that costs:
#
#   * estimated vs actual prompt tokens diverged by 15–25% on real packets —
#     7,059 -> 8,563, 7,622 -> 8,943, 4,957 -> 6,124. Those ratios are exactly what
#     chars/3.6 produces against text that really runs at ~2.9–3.0 chars/token
#     (3.6 / 2.91 = 1.24), so the divergence is the RATIO, not the BPE;
#   * three `table_semantics` packets were refused as `context_too_large` by a CHARACTER
#     gate (`rendered_input_max_chars = 36_000`, derived from a hardcoded
#     `INPUT_TOKEN_ALLOWANCE = 10_000` in `schemas.py`) while the configured TOKEN ceiling
#     was 16,384. Their rendered sizes were 36,736 and 37,341 characters. Nothing about
#     them was too large for the endpoint; the gate was measuring the wrong quantity
#     against the wrong number.
#
# So: one tokenizer, loaded from the exact model, applied to the exact text the endpoint
# receives (chat template included), compared against the exact configured ceilings with
# every term of the arithmetic reported. Characters no longer decide anything.
#
# THE ACTIVE MODEL
# ----------------
# `Qwen/Qwen3-Next-80B-A3B-Instruct`, served by vLLM with `max_model_len: 24000`. The
# client budget is `max_input_tokens: 16384`, `max_output_tokens: 4096`,
# `context_safety_margin_tokens: 1024`, and per-family output reservations
# (`table_semantics: 6144`).
#
# WHERE THE TOKENIZER COMES FROM — LOCAL ONLY, NEVER THE NETWORK
# ---------------------------------------------------------------
# In search order, first hit wins, each recorded under its own source label so a report
# can never be read without knowing which file produced it:
#
#   (a) `new/tokenizer/qwen3_next/tokenizer.json` (+ `tokenizer_config.json`)
#       -> SOURCE_QWEN3_VENDORED
#   (b) the local Hugging Face hub cache,
#       `<hub>/models--Qwen--Qwen3-Next-80B-A3B-Instruct/snapshots/<rev>/`
#       honouring HF_HUB_CACHE / HF_HOME / TRANSFORMERS_CACHE
#       -> SOURCE_QWEN3_HF_CACHE
#   (c) neither -> :class:`TokenizerUnavailable`, naming both paths and the exact `scp`
#       that populates (a).
#
# Nothing here ever touches the network: `transformers` is only ever called with
# `local_files_only=True`, and only inside :func:`verify_against_hf`, which is a check a
# human runs on the GPU host — not part of any run.
#
# THREE READING BACKENDS, IN PREFERENCE ORDER, ALL OVER THE SAME FILES
# --------------------------------------------------------------------
#   1. `tokenizers` (`Tokenizer.from_file`) — the reference implementation. Used when
#      importable, because then normalisation, pretokenisation, byte-level mapping and
#      added-token handling are the model's own code rather than ours.
#   2. `tiktoken` over the merge table parsed out of `tokenizer.json`. The parse is
#      correct by construction: the pretokenizer regex, the byte-level alphabet, the
#      merge ORDER and the added tokens all come from the file, and anything the parser
#      does not recognise raises instead of being assumed.
#   3. A pure-stdlib BPE over the same parsed table, so preflight runs on a host with no
#      wheels at all. It is only accepted when the file's pretokenizer regex is the one
#      :func:`pretokenize` implements (or when `regex` is importable), never on a guess.
#
# The legacy vendored Qwen2 BPE (`new/tokenizer/qwen2_bpe.tiktoken`) is retained ONLY as
# an explicitly requested fallback (`build_token_counter(allow_vendored_fallback=True)`)
# and keeps its old `qwen2_bpe_vendored_unverified` label. It is not reached by default:
# silently counting with a tokenizer nobody verified is the defect this section exists to
# remove.
#
# Nothing here is imported by the canonical Pass-1 build. Token counting is additive: it
# produces measurements and can block a call, but it never alters a frozen artifact.
# ----------------------------------------------------------------------------

# `os` and `re` are used only by this section (cache-root discovery and chat-template
# inspection); imported here rather than at module top so the tokenizer section stays a
# self-contained unit.
import os as _os
import re as _re

#: The model actually being served. Every count, every ceiling and every manifest line in
#: this section is about THIS model; `LEGACY_QWEN2_MODEL_ID` exists only to label numbers
#: produced by the retained fallback vocabulary.
MODEL_ID = "Qwen/Qwen3-Next-80B-A3B-Instruct"
LEGACY_QWEN2_MODEL_ID = "Qwen/Qwen2.5-72B-Instruct"

#: `models--<org>--<name>`, the on-disk repo directory the HF hub cache uses.
HF_REPO_DIRNAME = "models--" + MODEL_ID.replace("/", "--")

TOKENIZER_ROOT = Path(__file__).resolve().parent.parent / "inputs" / "tokenizer"

#: (a) — the vendored copy of the real tokenizer. Two files: `tokenizer.json` is
#: mandatory, `tokenizer_config.json` supplies the chat template.
QWEN3_VENDORED_DIR = TOKENIZER_ROOT / "qwen3_next"
TOKENIZER_JSON_NAME = "tokenizer.json"
TOKENIZER_CONFIG_NAME = "tokenizer_config.json"
#: transformers >= 4.43 may ship the template beside the config instead of inside it.
CHAT_TEMPLATE_FILE_NAMES = ("chat_template.jinja", "chat_template.json")

#: The retained legacy asset. Not used unless a caller asks for it by name.
VOCAB_PATH = TOKENIZER_ROOT / "qwen2_bpe.tiktoken"
VOCAB_SHA256 = "b2b1b8dfb5cc5f024bafc373121c6aba3f66f9a5a0269e243470a1de16a33186"
VOCAB_ENTRIES = 151_643

#: The Qwen2 pretokenizer as it appears in that family's ``tokenizer.json``. Qwen3 ships
#: the same grammar, but this string is NEVER assumed: the parser reads the pattern out of
#: the file it loaded and compares it to this one to decide whether the hand-written
#: :func:`pretokenize` is a legal implementation of it.
QWEN2_PRETOKENIZER_PATTERN = (
    r"""(?i:'s|'t|'re|'ve|'m|'ll|'d)|[^\r\n\p{L}\p{N}]?\p{L}+|\p{N}| ?"""
    r"""[^\s\p{L}\p{N}]+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s+"""
)

#: The ChatML wrapper for a two-message (system + user) request with the assistant turn
#: opened. Used when the model's own template cannot be RENDERED (no Jinja) but the
#: template text proves the model is ChatML, and as the declared shape of the fallback.
CHATML_SKELETON_PARTS = ("<|im_start|>system\n", "<|im_end|>\n",
                         "<|im_start|>user\n", "<|im_end|>\n",
                         "<|im_start|>assistant\n")

#: MEASURED, not assumed: encoding those five fragments with the Qwen byte-level BPE gives
#: 3 + 2 + 3 + 2 + 3 = 13 tokens ([151644, 8948, 198] / [151645, 198] / [151644, 872, 198]
#: / [151645, 198] / [151644, 77091, 198]). The previous value in this file was 21, which
#: overstated every request by 8 tokens — small, but it was a guess, and a guess is not a
#: measurement. Counters that can encode compute this from their own vocabulary at
#: construction; this constant is the declared value for the estimate backend, which
#: cannot.
CHAT_TEMPLATE_OVERHEAD_TOKENS = 13

# -- source labels. One per distinct provenance; they are copied into every report -------
SOURCE_QWEN3_VENDORED = "qwen3_next_vendored_tokenizer_json"
SOURCE_QWEN3_HF_CACHE = "qwen3_next_hf_cache_snapshot"
SOURCE_QWEN3_VERIFIED = "qwen3_next_verified_against_transformers"
SOURCE_VENDORED = "qwen2_bpe_vendored_unverified"
SOURCE_VERIFIED = "qwen2_bpe_verified_against_hf"
SOURCE_ESTIMATE = "labelled_char_ratio_estimate"

#: Sources that are the ACTUAL tokenizer of the served model. Only these may be described
#: as exact; everything else is labelled and treated as an approximation.
EXACT_SOURCES = frozenset({SOURCE_QWEN3_VENDORED, SOURCE_QWEN3_HF_CACHE,
                           SOURCE_QWEN3_VERIFIED})


class TokenizerUnavailable(RuntimeError):
    """Raised when a real token count was demanded and no vocabulary could be loaded."""


# ---------------------------------------------------------------------------
# Locating the tokenizer files — local search only, never a download
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TokenizerAssets:
    """The files one tokenizer was loaded from, and which search step found them."""
    source: str
    root: Path
    tokenizer_json: Path
    tokenizer_config_json: Optional[Path]
    chat_template_file: Optional[Path]
    revision: Optional[str] = None

    def describe(self) -> dict[str, Any]:
        return {
            "token_source": self.source,
            "tokenizer_dir": str(self.root),
            "tokenizer_json": str(self.tokenizer_json),
            "tokenizer_config_json": (str(self.tokenizer_config_json)
                                      if self.tokenizer_config_json else None),
            "chat_template_file": (str(self.chat_template_file)
                                   if self.chat_template_file else None),
            "hf_revision": self.revision,
        }


def hf_cache_roots() -> list[Path]:
    """Every hub cache root to search, in the order huggingface_hub itself resolves them.

    `HF_HUB_CACHE` wins outright; otherwise `HF_HOME/hub`; `TRANSFORMERS_CACHE` is the
    legacy variable and has meant both `<dir>` and `<dir>/hub` across versions, so both
    readings are searched. `~/.cache/huggingface/hub` is always searched last, because a
    host that has the model at all almost certainly has it there.
    """
    out: list[Path] = []

    def add(p: Optional[Path]) -> None:
        if p is None:
            return
        p = Path(p).expanduser()
        if p not in out:
            out.append(p)

    env = _os.environ.get
    if env("HF_HUB_CACHE"):
        add(Path(env("HF_HUB_CACHE")))
    if env("HF_HOME"):
        add(Path(env("HF_HOME")) / "hub")
    if env("TRANSFORMERS_CACHE"):
        add(Path(env("TRANSFORMERS_CACHE")))
        add(Path(env("TRANSFORMERS_CACHE")) / "hub")
    add(Path.home() / ".cache" / "huggingface" / "hub")
    return out


def _companions(root: Path) -> tuple[Optional[Path], Optional[Path]]:
    """`tokenizer_config.json` and a standalone chat-template file, if they are there."""
    cfg = root / TOKENIZER_CONFIG_NAME
    tpl = next((root / n for n in CHAT_TEMPLATE_FILE_NAMES if (root / n).is_file()), None)
    return (cfg if cfg.is_file() else None), tpl


def _hf_snapshot_dirs(repo_root: Path) -> list[tuple[Optional[str], Path]]:
    """Snapshot directories of one cached repo, best revision first.

    `refs/main` is consulted first and its commit used, which is the revision
    huggingface_hub would resolve and therefore the one vLLM loaded on the serving host.
    Remaining snapshots follow in sorted order so the choice is deterministic rather than
    filesystem-order dependent.
    """
    snaps = repo_root / "snapshots"
    if not snaps.is_dir():
        return []
    ordered: list[tuple[Optional[str], Path]] = []
    ref = repo_root / "refs" / "main"
    if ref.is_file():
        try:
            commit = ref.read_text(encoding="utf-8").strip()
        except OSError:
            commit = ""
        if commit and (snaps / commit).is_dir():
            ordered.append((commit, snaps / commit))
    for d in sorted(p for p in snaps.iterdir() if p.is_dir()):
        if all(d != p for _, p in ordered):
            ordered.append((d.name, d))
    return ordered


def find_tokenizer_assets(*, vendored_dir: Optional[Path] = None,
                          cache_roots: Optional[Sequence[Path]] = None
                          ) -> Optional[TokenizerAssets]:
    """First hit of the (a) vendored / (b) HF-cache search, or None.

    Returns rather than raises, so a caller can report the whole search. The raising
    entry point is :func:`load_tokenizer_assets`.
    """
    vend = Path(vendored_dir) if vendored_dir is not None else QWEN3_VENDORED_DIR
    tj = vend / TOKENIZER_JSON_NAME
    if tj.is_file():
        cfg, tpl = _companions(vend)
        return TokenizerAssets(source=SOURCE_QWEN3_VENDORED, root=vend,
                               tokenizer_json=tj, tokenizer_config_json=cfg,
                               chat_template_file=tpl)
    roots = list(cache_roots) if cache_roots is not None else hf_cache_roots()
    for root in roots:
        repo = Path(root) / HF_REPO_DIRNAME
        for commit, snap in _hf_snapshot_dirs(repo):
            tj = snap / TOKENIZER_JSON_NAME
            if tj.is_file():
                cfg, tpl = _companions(snap)
                return TokenizerAssets(source=SOURCE_QWEN3_HF_CACHE, root=snap,
                                       tokenizer_json=tj, tokenizer_config_json=cfg,
                                       chat_template_file=tpl, revision=commit)
    return None


def tokenizer_search_paths(*, vendored_dir: Optional[Path] = None,
                           cache_roots: Optional[Sequence[Path]] = None) -> list[str]:
    """Exactly what was looked at, in order. Goes into the error and into the manifest."""
    vend = Path(vendored_dir) if vendored_dir is not None else QWEN3_VENDORED_DIR
    roots = list(cache_roots) if cache_roots is not None else hf_cache_roots()
    return ([str(vend / TOKENIZER_JSON_NAME)]
            + [str(Path(r) / HF_REPO_DIRNAME / "snapshots" / "*" / TOKENIZER_JSON_NAME)
               for r in roots])


def populate_instructions(*, vendored_dir: Optional[Path] = None) -> str:
    """The exact command a human runs to fix a missing tokenizer.

    An error that says what is missing but not how to supply it costs a round trip to a
    cluster, so the remote path, the two files and the destination are spelled out.
    """
    vend = Path(vendored_dir) if vendored_dir is not None else QWEN3_VENDORED_DIR
    remote = f"~/.cache/huggingface/hub/{HF_REPO_DIRNAME}/snapshots/*/"
    return (
        f"mkdir -p {vend} && \\\n"
        f"  scp <user>@<gpu-host>:'{remote}{TOKENIZER_JSON_NAME}' \\\n"
        f"      <user>@<gpu-host>:'{remote}{TOKENIZER_CONFIG_NAME}' \\\n"
        f"      {vend}/")


def load_tokenizer_assets(*, vendored_dir: Optional[Path] = None,
                          cache_roots: Optional[Sequence[Path]] = None
                          ) -> TokenizerAssets:
    """(a) then (b), else raise naming both paths and the `scp` that populates (a)."""
    found = find_tokenizer_assets(vendored_dir=vendored_dir, cache_roots=cache_roots)
    if found is not None:
        return found
    searched = tokenizer_search_paths(vendored_dir=vendored_dir, cache_roots=cache_roots)
    raise TokenizerUnavailable(
        f"No tokenizer for {MODEL_ID} was found locally, and this process will not "
        f"download one. Searched, in order:\n  "
        + "\n  ".join(searched)
        + "\n\nPopulate the vendored copy from the host that serves the model:\n\n"
        + populate_instructions(vendored_dir=vendored_dir)
        + "\n\nEvery Phase 2 size decision is made with this tokenizer; running without "
          "it means measuring one model and calling another.")


# ---------------------------------------------------------------------------
# Parsing `tokenizer.json` — correct by construction, loud on anything unexpected
# ---------------------------------------------------------------------------

def _byte_to_unicode() -> dict[int, str]:
    """The GPT-2 / Qwen byte-level alphabet: byte value -> the character that stands for it.

    Verified against the full 151,643-entry Qwen vocabulary: encoding every token's bytes
    through this table and decoding them back reproduces all 151,643 tokens exactly, and
    all 256 single-byte tokens are present.
    """
    bs = (list(range(ord("!"), ord("~") + 1))
          + list(range(0xA1, 0xAD))
          + list(range(0xAE, 0x100)))
    cs = list(bs)
    n = 0
    for b in range(256):
        if b not in bs:
            bs.append(b)
            cs.append(256 + n)
            n += 1
    return {b: chr(c) for b, c in zip(bs, cs)}


_BYTE_ENCODER = _byte_to_unicode()
_BYTE_DECODER = {v: k for k, v in _BYTE_ENCODER.items()}


def _decode_byte_level(token: str, *, where: str) -> bytes:
    try:
        return bytes(_BYTE_DECODER[ch] for ch in token)
    except KeyError as exc:                                   # noqa: PERF203
        raise TokenizerUnavailable(
            f"{where}: vocabulary entry {token!r} contains {exc.args[0]!r}, which is not "
            f"in the byte-level alphabet. This file is not a byte-level BPE of the kind "
            f"this parser handles; install the `tokenizers` package so the model's own "
            f"implementation is used.") from exc


@dataclass(frozen=True)
class ParsedTokenizer:
    """Everything `tokenizer.json` says that changes a token count.

    ``merge_ranks`` is keyed by RAW BYTES and ordered by MERGE PRIORITY (base alphabet
    first, then the merges in file order) — not by vocabulary id. tiktoken uses one number
    for both priority and id; conflating them is only safe when a vocabulary happens to be
    numbered in merge order, which is an assumption about a file rather than a fact about
    the format. ``rank_to_id`` restores the official ids for :meth:`TokenCounter.ids`, so
    counting is right by construction and ids stay comparable to the reference tokenizer.
    """
    merge_ranks: dict[bytes, int]
    rank_to_id: tuple[int, ...]
    specials: dict[str, int]
    pattern: str
    normalizer: Optional[str]
    vocab_size: int
    added_token_count: int
    unmerged_token_count: int
    sha256: str
    path: str

    @property
    def pattern_is_qwen2(self) -> bool:
        # Compared EXACTLY. The pattern contains significant literal spaces (`` ?[^\s…``),
        # so any "normalise the whitespace first" comparison would call two different
        # grammars equal and hand the stdlib backend a pattern it does not implement.
        return self.pattern == QWEN2_PRETOKENIZER_PATTERN


def _find_split_pattern(node: Any) -> Optional[str]:
    """Pull the Split regex out of a (possibly nested Sequence) pre_tokenizer."""
    if isinstance(node, dict):
        if node.get("type") == "Split":
            pat = node.get("pattern")
            if isinstance(pat, dict) and "Regex" in pat:
                return str(pat["Regex"])
            if isinstance(pat, dict) and "String" in pat:
                return _re.escape(str(pat["String"]))
        for key in ("pretokenizers", "pre_tokenizers"):
            for child in node.get(key) or ():
                hit = _find_split_pattern(child)
                if hit is not None:
                    return hit
    return None


def _has_type(node: Any, wanted: str) -> bool:
    if isinstance(node, dict):
        if node.get("type") == wanted:
            return True
        for key in ("pretokenizers", "pre_tokenizers"):
            if any(_has_type(c, wanted) for c in (node.get(key) or ())):
                return True
    return False


@functools.lru_cache(maxsize=4)
def parse_tokenizer_json(path: str, size: int, mtime_ns: int) -> ParsedTokenizer:
    """Parse a standard HF fast-tokenizer JSON into a merge table we can count with.

    ``size``/``mtime_ns`` are part of the cache key only — a replaced file is re-parsed
    rather than served from cache. Every structural surprise raises
    :class:`TokenizerUnavailable`: a token count from a file we only partly understood is
    worse than no token count, because it looks like a measurement.
    """
    p = Path(path)
    raw = p.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    try:
        doc = json.loads(raw.decode("utf-8"))
    except Exception as exc:                                  # noqa: BLE001
        raise TokenizerUnavailable(f"{path}: not readable as JSON: {exc}") from exc

    model = doc.get("model") or {}
    if model.get("type") != "BPE":
        raise TokenizerUnavailable(
            f"{path}: model.type={model.get('type')!r}, expected 'BPE'. "
            f"{MODEL_ID} is byte-level BPE; refusing to count with a parser that does not "
            f"match the file.")

    vocab = model.get("vocab")
    merges = model.get("merges")
    if not isinstance(vocab, dict) or not isinstance(merges, list):
        raise TokenizerUnavailable(
            f"{path}: model.vocab / model.merges missing or of unexpected type.")

    # Added tokens (specials) are matched BEFORE the BPE model, so they must be kept out
    # of the merge table and registered separately; leaving them in makes them mergeable
    # with ordinary text and silently changes counts near a template boundary.
    added: dict[str, int] = {}
    for entry in doc.get("added_tokens") or ():
        if isinstance(entry, dict) and "content" in entry and "id" in entry:
            added[str(entry["content"])] = int(entry["id"])

    norm = doc.get("normalizer")
    norm_type = None if norm is None else str(norm.get("type", "unknown"))
    if norm_type not in (None, "NFC"):
        raise TokenizerUnavailable(
            f"{path}: normalizer type {norm_type!r} is not one this parser applies. "
            f"Normalisation changes token counts; install `tokenizers` so the model's own "
            f"normaliser runs.")

    pattern = _find_split_pattern(doc.get("pre_tokenizer"))
    if pattern is None:
        raise TokenizerUnavailable(
            f"{path}: no Split regex found in pre_tokenizer. The pretokenizer decides "
            f"where merges may not cross; guessing it would silently misreport every "
            f"count.")
    if not _has_type(doc.get("pre_tokenizer"), "ByteLevel"):
        raise TokenizerUnavailable(
            f"{path}: pre_tokenizer has no ByteLevel stage, so vocabulary entries are not "
            f"in the byte-level alphabet this parser decodes.")

    # ---- ranks in MERGE order -------------------------------------------------------
    # Base alphabet first (single bytes, ordered by their official id so the table is
    # reproducible), then one rank per merge in file order. That ordering IS the BPE
    # priority; the official id is carried alongside for `ids()`.
    base: list[tuple[int, bytes]] = []
    for tok, tid in vocab.items():
        if tok in added:
            continue
        b = _decode_byte_level(tok, where=path)
        if len(b) == 1:
            base.append((int(tid), b))
    if len(base) != 256:
        raise TokenizerUnavailable(
            f"{path}: byte-level alphabet has {len(base)} single-byte tokens, expected "
            f"256. Text containing a missing byte would be unencodable.")

    merge_ranks: dict[bytes, int] = {}
    rank_to_id: list[int] = []
    for tid, b in sorted(base):
        merge_ranks[b] = len(rank_to_id)
        rank_to_id.append(tid)

    for i, m in enumerate(merges):
        if isinstance(m, str):
            left, _, right = m.partition(" ")
        elif isinstance(m, (list, tuple)) and len(m) == 2:
            left, right = str(m[0]), str(m[1])
        else:
            raise TokenizerUnavailable(
                f"{path}: model.merges[{i}] has unexpected shape {type(m).__name__}.")
        merged = left + right
        tid = vocab.get(merged)
        if tid is None:
            raise TokenizerUnavailable(
                f"{path}: merge {i} produces {merged!r}, which is not in model.vocab. "
                f"The file is internally inconsistent.")
        lb = _decode_byte_level(left, where=path)
        rb = _decode_byte_level(right, where=path)
        if lb not in merge_ranks or rb not in merge_ranks:
            raise TokenizerUnavailable(
                f"{path}: merge {i} ({left!r} + {right!r}) refers to a piece that no "
                f"earlier rule produces; merges are not in dependency order.")
        pair = lb + rb
        if pair in merge_ranks:
            continue                    # duplicate rule; the first (higher) rank governs
        merge_ranks[pair] = len(rank_to_id)
        rank_to_id.append(int(tid))

    # Entries that are neither a single byte nor the product of a merge can never be
    # emitted by the merge loop. They are counted and reported rather than ignored, so a
    # vocabulary with a surprising number of them is visible instead of silent.
    unmerged = 0
    for tok, tid in vocab.items():
        if tok in added:
            continue
        b = _decode_byte_level(tok, where=path)
        if b not in merge_ranks:
            merge_ranks[b] = len(rank_to_id)
            rank_to_id.append(int(tid))
            unmerged += 1

    # tiktoken returns special ids verbatim, so a special id that collides with a rank
    # would be indistinguishable from an ordinary token.
    clash = sorted(set(added.values()) & set(range(len(rank_to_id))))
    if clash:
        raise TokenizerUnavailable(
            f"{path}: added-token ids {clash[:5]} collide with merge ranks; this parser "
            f"cannot represent that vocabulary. Install `tokenizers`.")

    return ParsedTokenizer(
        merge_ranks=merge_ranks, rank_to_id=tuple(rank_to_id), specials=added,
        pattern=pattern, normalizer=norm_type, vocab_size=len(vocab),
        added_token_count=len(added), unmerged_token_count=unmerged,
        sha256=digest, path=str(p))


def _parse_assets(assets: TokenizerAssets) -> ParsedTokenizer:
    st = assets.tokenizer_json.stat()
    return parse_tokenizer_json(str(assets.tokenizer_json), st.st_size, st.st_mtime_ns)


# ---------------------------------------------------------------------------
# The chat template — what the endpoint wraps the messages in
# ---------------------------------------------------------------------------
#
# vLLM's `/v1/chat/completions` applies the MODEL'S chat template server-side, so the
# tokens the endpoint charges for are the tokens of the RENDERED conversation, not of the
# two strings we hand it. Leaving the wrapper out understates every request by the same
# amount; more importantly, it makes the number we report a different quantity from the
# number the server enforces.

CHAT_TEMPLATE_MODE_JINJA = "jinja_rendered_from_model_template"
CHAT_TEMPLATE_MODE_SKELETON = "chatml_skeleton_measured_from_template_markers"
CHAT_TEMPLATE_MODE_ASSUMED = "assumed_chatml_no_template_file"
CHAT_TEMPLATE_MODE_NONE = "none_estimate_backend"


def _read_chat_template(assets: Optional[TokenizerAssets]) -> tuple[Optional[str], str]:
    """(template text, where it came from). A standalone file wins over the config key."""
    if assets is None:
        return None, "none"
    if assets.chat_template_file is not None:
        try:
            text = assets.chat_template_file.read_text(encoding="utf-8")
        except OSError as exc:
            raise TokenizerUnavailable(
                f"{assets.chat_template_file}: unreadable ({exc}).") from exc
        if assets.chat_template_file.suffix == ".json":
            try:
                doc = json.loads(text)
                text = doc.get("chat_template") if isinstance(doc, dict) else text
            except Exception:                                 # noqa: BLE001
                pass
        if text:
            return str(text), assets.chat_template_file.name
    if assets.tokenizer_config_json is not None:
        try:
            cfg = json.loads(assets.tokenizer_config_json.read_text(encoding="utf-8"))
        except Exception as exc:                              # noqa: BLE001
            raise TokenizerUnavailable(
                f"{assets.tokenizer_config_json}: not readable as JSON ({exc}). The chat "
                f"template lives here; a request measured without it is not the request "
                f"the endpoint receives.") from exc
        tpl = cfg.get("chat_template")
        if isinstance(tpl, list):                # some repos ship a list of named templates
            named = {d.get("name"): d.get("template") for d in tpl if isinstance(d, dict)}
            tpl = named.get("default") or next(iter(named.values()), None)
        if isinstance(tpl, str) and tpl.strip():
            return tpl, TOKENIZER_CONFIG_NAME
    return None, "absent"


@dataclass(frozen=True)
class ChatTemplate:
    """The template, its identity, and how faithfully we can apply it."""
    text: Optional[str]
    origin: str
    mode: str
    sha256: str
    note: str
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def name(self) -> str:
        if self.text is None:
            return "chatml_default"
        return f"{MODEL_ID}:{self.origin}"

    def describe(self) -> dict[str, Any]:
        return {
            "chat_template_id": self.name,
            "chat_template_sha256": self.sha256,
            "chat_template_origin": self.origin,
            "chat_template_mode": self.mode,
            "chat_template_is_exact": self.mode == CHAT_TEMPLATE_MODE_JINJA,
            "chat_template_note": self.note,
            **self.extra,
        }

    def render(self, messages: Sequence[dict[str, str]], *,
               add_generation_prompt: bool = True, **kwargs: Any) -> str:
        """Render with Jinja exactly as `transformers.apply_chat_template` would."""
        if self.text is None:
            raise TokenizerUnavailable("no chat template to render")
        env = _jinja_env()
        tpl = env.from_string(self.text)
        return tpl.render(messages=list(messages),
                          add_generation_prompt=add_generation_prompt,
                          tools=None, documents=None, **kwargs)


def _jinja_env():
    """The same environment `transformers` builds, so a template behaves identically.

    `trim_blocks`/`lstrip_blocks` are not cosmetic here: they decide whether the newline
    after a `{%- ... %}` block survives into the rendered prompt, which is a real token.
    """
    import jinja2                                             # noqa: PLC0415
    from jinja2.sandbox import ImmutableSandboxedEnvironment   # noqa: PLC0415

    def raise_exception(message: str):
        raise ValueError(message)

    def strftime_now(fmt: str) -> str:
        import datetime                                       # noqa: PLC0415
        return datetime.datetime.now().strftime(fmt)

    env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True,
                                        extensions=["jinja2.ext.loopcontrols"])
    env.globals["raise_exception"] = raise_exception
    env.globals["strftime_now"] = strftime_now
    return env


def build_chat_template(assets: Optional[TokenizerAssets]) -> ChatTemplate:
    """Read the model's template and decide, once, how it will be applied.

    The decision is made at CONSTRUCTION and recorded, so preflight and the run cannot end
    up in different modes, and so a report always states which of the three it was.
    """
    text, origin = _read_chat_template(assets)
    if text is None:
        return ChatTemplate(
            text=None, origin=origin, mode=CHAT_TEMPLATE_MODE_ASSUMED,
            sha256=hashlib.sha256(b"").hexdigest(),
            note=("no chat_template found beside the tokenizer, so the standard ChatML "
                  "two-message wrapper is assumed and its token cost measured with this "
                  "vocabulary. NOT read from the model: if the served template differs, "
                  "every request is off by the difference."))
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    try:
        probe = ChatTemplate(text=text, origin=origin, mode=CHAT_TEMPLATE_MODE_JINJA,
                             sha256=digest, note="")
        rendered = probe.render([{"role": "system", "content": "s"},
                                 {"role": "user", "content": "u"}])
        if "s" not in rendered or "u" not in rendered:
            raise ValueError("rendered output does not contain the message contents")
        return ChatTemplate(
            text=text, origin=origin, mode=CHAT_TEMPLATE_MODE_JINJA, sha256=digest,
            note=("rendered with Jinja exactly as transformers.apply_chat_template does "
                  "(ImmutableSandboxedEnvironment, trim_blocks, lstrip_blocks, "
                  "add_generation_prompt=True); the measured request is the rendered "
                  "conversation, not the bare strings."))
    except Exception as exc:                                  # noqa: BLE001
        # No Jinja, or a template this environment cannot execute. Fall back to measuring
        # the wrapper the template's own markers prove it uses, and say so.
        if "<|im_start|>" in text and "<|im_end|>" in text:
            return ChatTemplate(
                text=text, origin=origin, mode=CHAT_TEMPLATE_MODE_SKELETON, sha256=digest,
                note=(f"the model's template could not be rendered here ({type(exc).__name__}: "
                      f"{exc}); it contains the ChatML markers, so the fixed two-message "
                      f"ChatML wrapper is measured with this vocabulary and added. This "
                      f"MISSES anything the template adds conditionally (default system "
                      f"text, tool blocks), so it is a LOWER BOUND on the overhead. "
                      f"Install jinja2 for an exact figure."),
                extra={"chat_template_render_error": f"{type(exc).__name__}: {exc}"})
        raise TokenizerUnavailable(
            f"the chat template from {origin} cannot be rendered here "
            f"({type(exc).__name__}: {exc}) and does not use ChatML markers, so its "
            f"per-request overhead cannot be measured. Install jinja2 (>=3.0) on this "
            f"host: reporting the bare token count as the request size is what made the "
            f"last run's estimates 15-25% low.") from exc


# ---------------------------------------------------------------------------
# Pretokenizer — pure stdlib, no `regex` dependency
# ---------------------------------------------------------------------------

# `\s` in the Rust regex crate (what tiktoken uses) is the Unicode White_Space property.
# Python's ``str.isspace()`` is NOT the same set — it additionally returns True for
# U+001C..U+001F. Spelling the set out is the difference between matching Qwen's
# segmentation and being subtly wrong on control characters, which do occur in OCR text.
_WHITESPACE = frozenset(
    "\t\n\x0b\x0c\r \x85\xa0 "
    + "".join(chr(c) for c in range(0x2000, 0x200B))
    + "    　"
)
_CONTRACTIONS = ("'s", "'t", "'re", "'ve", "'m", "'ll", "'d")


def _is_letter(ch: str) -> bool:
    return unicodedata.category(ch)[0] == "L"


def _is_number(ch: str) -> bool:
    return unicodedata.category(ch)[0] == "N"


def _is_space(ch: str) -> bool:
    return ch in _WHITESPACE


def pretokenize(text: str) -> list[str]:
    """Split ``text`` exactly as :data:`QWEN2_PRETOKENIZER_PATTERN` would.

    The alternatives are tried in the pattern's order, which is significant: the digit
    rule matches ONE character (Qwen2 splits every digit separately, unlike Qwen1's
    ``\\p{N}{1,3}``), and the "whitespace not followed by non-whitespace" rule must be
    tried before the general whitespace rule or trailing runs merge wrongly.
    """
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]

        # 1. (?i:'s|'t|'re|'ve|'m|'ll|'d)
        if ch in "'’" and ch == "'":
            low = text[i:i + 3].lower()
            hit = next((c for c in _CONTRACTIONS if low.startswith(c)), None)
            if hit:
                out.append(text[i:i + len(hit)])
                i += len(hit)
                continue

        # 2. [^\r\n\p{L}\p{N}]?\p{L}+
        j = i
        if ch not in "\r\n" and not _is_letter(ch) and not _is_number(ch):
            j = i + 1
        if j < n and _is_letter(text[j]):
            k = j
            while k < n and _is_letter(text[k]):
                k += 1
            out.append(text[i:k])
            i = k
            continue

        # 3. \p{N}  — exactly one digit
        if _is_number(ch):
            out.append(ch)
            i += 1
            continue

        # 4.  ?[^\s\p{L}\p{N}]+[\r\n]*
        j = i + 1 if (ch == " " and i + 1 < n) else i
        if j < n:
            c2 = text[j]
            if not _is_space(c2) and not _is_letter(c2) and not _is_number(c2):
                k = j
                while k < n and not _is_space(text[k]) and not _is_letter(text[k]) \
                        and not _is_number(text[k]):
                    k += 1
                while k < n and text[k] in "\r\n":
                    k += 1
                out.append(text[i:k])
                i = k
                continue

        # 5. \s*[\r\n]+
        if _is_space(ch):
            k = i
            while k < n and _is_space(text[k]):
                k += 1
            # longest \s* ending in a [\r\n]+ run
            last_nl = -1
            p = i
            while p < k:
                if text[p] in "\r\n":
                    q = p
                    while q < k and text[q] in "\r\n":
                        q += 1
                    last_nl = q
                    p = q
                else:
                    p += 1
            if last_nl > 0:
                out.append(text[i:last_nl])
                i = last_nl
                continue
            # 6. \s+(?!\S)  — the whole run reaches end-of-text
            if k >= n:
                out.append(text[i:k])
                i = k
                continue
            # 6b. \s+(?!\S) with a lookahead: keep all but the final space, which belongs
            # to the following token under rule 2/4.
            if k - i > 1:
                out.append(text[i:k - 1])
                i = k - 1
                continue
            # 7. \s+
            out.append(text[i:k])
            i = k
            continue

        out.append(ch)  # unreachable for well-formed input; never drop a character
        i += 1
    return out


# ---------------------------------------------------------------------------
# Byte-pair merge — pure stdlib
# ---------------------------------------------------------------------------

#: Merge tables the stdlib backend may be asked to use, keyed by a stable name so the
#: memoised merge loop can be shared without passing an unhashable dict through it.
_RANK_TABLES: dict[str, dict[bytes, int]] = {}
LEGACY_TABLE_KEY = "qwen2_bpe_vendored"


@functools.lru_cache(maxsize=1)
def _load_ranks() -> dict[bytes, int]:
    """The legacy vendored Qwen2 merge table. Only reached via the opt-in fallback."""
    if not VOCAB_PATH.exists():
        raise TokenizerUnavailable(
            f"BPE vocabulary not found at {VOCAB_PATH}. It ships with the repository; "
            f"if it is missing, restore it or pass --tokenizer-vocab.")
    raw = VOCAB_PATH.read_bytes()
    got = hashlib.sha256(raw).hexdigest()
    if got != VOCAB_SHA256:
        raise TokenizerUnavailable(
            f"BPE vocabulary at {VOCAB_PATH} has sha256 {got}, expected {VOCAB_SHA256}. "
            f"Refusing to report token counts from an unidentified vocabulary.")
    ranks: dict[bytes, int] = {}
    for line in raw.splitlines():
        if not line.strip():
            continue
        tok, rank = line.split()
        ranks[base64.b64decode(tok)] = int(rank)
    _RANK_TABLES[LEGACY_TABLE_KEY] = ranks
    return ranks


@functools.lru_cache(maxsize=262_144)
def _bpe_ranks(piece: bytes, table_key: str) -> tuple[int, ...]:
    """Ranks (not ids) of one pretoken under one merge table. Memoised — text repeats."""
    ranks = _RANK_TABLES[table_key]
    if len(piece) == 1:
        return (ranks[piece],)
    direct = ranks.get(piece)
    if direct is not None:
        return (direct,)
    # Standard byte-pair merge: repeatedly merge the adjacent pair with the lowest rank.
    parts: list[bytes] = [piece[i:i + 1] for i in range(len(piece))]
    while len(parts) > 1:
        best_rank, best_at = None, -1
        for i in range(len(parts) - 1):
            r = ranks.get(parts[i] + parts[i + 1])
            if r is not None and (best_rank is None or r < best_rank):
                best_rank, best_at = r, i
        if best_at < 0:
            break
        parts[best_at:best_at + 2] = [parts[best_at] + parts[best_at + 1]]
    return tuple(ranks[p] for p in parts)


@functools.lru_cache(maxsize=262_144)
def _bpe_len(piece: bytes) -> int:
    """Number of BPE tokens for one pretoken under the LEGACY vendored table."""
    return len(_bpe_ids(piece))


@functools.lru_cache(maxsize=262_144)
def _bpe_ids(piece: bytes) -> tuple[int, ...]:
    """Ids of one pretoken under the LEGACY vendored table (rank == id there)."""
    _load_ranks()
    return _bpe_ranks(piece, LEGACY_TABLE_KEY)


# ---------------------------------------------------------------------------
# Backends
# ---------------------------------------------------------------------------

BACKEND_HF_TOKENIZERS = "hf_tokenizers"
BACKEND_TIKTOKEN_JSON = "tiktoken_from_tokenizer_json"
BACKEND_STDLIB_JSON = "stdlib_from_tokenizer_json"
BACKEND_TIKTOKEN_LEGACY = "tiktoken"
BACKEND_STDLIB_LEGACY = "stdlib"
BACKEND_ESTIMATE = "estimate"

_REAL_BACKENDS = frozenset({BACKEND_HF_TOKENIZERS, BACKEND_TIKTOKEN_JSON,
                            BACKEND_STDLIB_JSON, BACKEND_TIKTOKEN_LEGACY,
                            BACKEND_STDLIB_LEGACY})


@dataclass(frozen=True)
class RequestMeasurement:
    """One request, measured. ``total_tokens`` is what the endpoint charges for."""
    total_tokens: int
    system_tokens: int
    user_tokens: int
    body_tokens: int
    template_overhead_tokens: int
    template_mode: str
    exact: bool
    token_source: str

    def describe(self) -> dict[str, Any]:
        return {
            "request_tokens": self.total_tokens,
            "system_tokens": self.system_tokens,
            "user_tokens": self.user_tokens,
            "body_tokens": self.body_tokens,
            "chat_template_overhead_tokens": self.template_overhead_tokens,
            "chat_template_mode": self.template_mode,
            "measurement_is_exact": self.exact,
            "token_source": self.token_source,
        }


class TokenCounter:
    """Counts tokens for the Phase 2 target model.

    ``source`` labels where the numbers came from and is copied into every report, so a
    figure can never be read without its provenance. There is exactly one construction
    path — :func:`build_token_counter` — so preflight and the run cannot diverge on which
    tokenizer, which template, or which defaults they used.
    """

    def __init__(self, *, backend: str, source: str, model_id: str = MODEL_ID,
                 chars_per_token: Optional[float] = None,
                 assets: Optional[TokenizerAssets] = None,
                 parsed: Optional[ParsedTokenizer] = None,
                 chat_template: Optional[ChatTemplate] = None) -> None:
        self.backend = backend
        self.source = source
        self.model_id = model_id
        self.chars_per_token = chars_per_token
        self.assets = assets
        self.parsed = parsed
        self._enc = None
        self._tk = None
        self._table_key: Optional[str] = None
        #: Cache for `_exact_asset_metadata()`. The digests are file reads; doing them once
        #: keeps `describe()` cheap enough to call from every report path.
        self._asset_meta: Optional[dict[str, Any]] = None
        self._specials: dict[str, int] = {}
        self._special_re: Optional[Any] = None
        self._normalize = False

        if backend == BACKEND_HF_TOKENIZERS:
            from tokenizers import Tokenizer                   # noqa: PLC0415
            self._tk = Tokenizer.from_file(str(assets.tokenizer_json))
        elif backend == BACKEND_TIKTOKEN_JSON:
            import tiktoken                                    # noqa: PLC0415
            self._enc = tiktoken.Encoding(
                name="qwen3_next", pat_str=parsed.pattern,
                mergeable_ranks=parsed.merge_ranks,
                special_tokens=dict(parsed.specials))
            self._specials = dict(parsed.specials)
            self._normalize = parsed.normalizer == "NFC"
        elif backend == BACKEND_STDLIB_JSON:
            self._table_key = f"qwen3:{parsed.sha256[:16]}"
            _RANK_TABLES[self._table_key] = parsed.merge_ranks
            self._specials = dict(parsed.specials)
            self._normalize = parsed.normalizer == "NFC"
        elif backend == BACKEND_TIKTOKEN_LEGACY:
            import tiktoken                                    # noqa: PLC0415
            self._specials = {"<|endoftext|>": 151_643, "<|im_start|>": 151_644,
                              "<|im_end|>": 151_645}
            self._enc = tiktoken.Encoding(
                name="qwen2", pat_str=QWEN2_PRETOKENIZER_PATTERN,
                mergeable_ranks=_load_ranks(), special_tokens=dict(self._specials))
        elif backend == BACKEND_STDLIB_LEGACY:
            _load_ranks()
            self._table_key = LEGACY_TABLE_KEY
            self._specials = {"<|endoftext|>": 151_643, "<|im_start|>": 151_644,
                              "<|im_end|>": 151_645}

        if self._specials:
            self._special_re = _re.compile(
                "(" + "|".join(_re.escape(s) for s in
                               sorted(self._specials, key=len, reverse=True)) + ")")

        # The template is part of the counter, not of the caller: a counter that can be
        # used without one is a counter that will be.
        self.chat_template = chat_template if chat_template is not None else ChatTemplate(
            text=None, origin="absent",
            mode=(CHAT_TEMPLATE_MODE_NONE if backend == BACKEND_ESTIMATE
                  else CHAT_TEMPLATE_MODE_ASSUMED),
            sha256=hashlib.sha256(b"").hexdigest(),
            note="constructed without tokenizer assets; ChatML wrapper assumed")
        self._fixed_overhead = self._measure_fixed_overhead()

    # -- counting ---------------------------------------------------------
    def _pieces(self, text: str) -> list[tuple[bool, str]]:
        """Split into (is_special, chunk). Added tokens are matched before the BPE model
        in every HF tokenizer, so text that literally contains ``<|im_end|>`` becomes one
        token there and must here too."""
        if not self._special_re:
            return [(False, text)]
        return [(bool(i % 2), part)
                for i, part in enumerate(self._special_re.split(text)) if part]

    def ids(self, text: str) -> list[int]:
        """Official vocabulary ids, comparable to the reference tokenizer's."""
        if self._normalize:
            # The file declared a normalizer; applying it is part of tokenizing, and
            # skipping it changes counts on any text with decomposed accents (the corpus
            # has them: "café", "naïve" arrive from OCR both ways).
            text = unicodedata.normalize("NFC", text)
        if self.backend == BACKEND_HF_TOKENIZERS:
            return list(self._tk.encode(text, add_special_tokens=False).ids)
        if self.backend == BACKEND_TIKTOKEN_JSON:
            ranks = self._enc.encode(text, allowed_special=set(self._specials))
            n = len(self.parsed.rank_to_id)
            return [self.parsed.rank_to_id[r] if r < n else r for r in ranks]
        if self.backend == BACKEND_TIKTOKEN_LEGACY:
            return self._enc.encode(text, allowed_special=set(self._specials))
        if self.backend in (BACKEND_STDLIB_JSON, BACKEND_STDLIB_LEGACY):
            out: list[int] = []
            for is_special, chunk in self._pieces(text):
                if is_special:
                    out.append(self._specials[chunk])
                    continue
                for piece in pretokenize(chunk):
                    ranks = _bpe_ranks(piece.encode("utf-8"), self._table_key)
                    if self.parsed is not None:
                        out.extend(self.parsed.rank_to_id[r] for r in ranks)
                    else:
                        out.extend(ranks)
            return out
        raise TokenizerUnavailable(
            f"backend {self.backend!r} produces no ids (it is an estimate only)")

    def count(self, text: str) -> int:
        """Tokens in one fragment. Special-token strings count as one token each, which
        is what the endpoint's tokenizer does."""
        if not text:
            return 0
        if self._normalize:
            text = unicodedata.normalize("NFC", text)
        if self.backend == BACKEND_HF_TOKENIZERS:
            return len(self._tk.encode(text, add_special_tokens=False).ids)
        if self.backend in (BACKEND_TIKTOKEN_JSON, BACKEND_TIKTOKEN_LEGACY):
            return len(self._enc.encode(text, allowed_special=set(self._specials)))
        if self.backend in (BACKEND_STDLIB_JSON, BACKEND_STDLIB_LEGACY):
            total = 0
            for is_special, chunk in self._pieces(text):
                if is_special:
                    total += 1
                    continue
                total += sum(len(_bpe_ranks(p.encode("utf-8"), self._table_key))
                             for p in pretokenize(chunk))
            return total
        return int(round(len(text) / float(self.chars_per_token or 3.6)))

    # -- the chat template ------------------------------------------------
    def _measure_fixed_overhead(self) -> int:
        """The wrapper's cost with empty message bodies, measured with THIS vocabulary.

        Reported for transparency and used directly by the non-Jinja modes. In Jinja mode
        the authoritative figure is still per-request (total minus body), because merges
        at the seam between the wrapper and the content are content dependent.
        """
        mode = self.chat_template.mode
        if mode == CHAT_TEMPLATE_MODE_NONE or not self.is_real:
            return CHAT_TEMPLATE_OVERHEAD_TOKENS
        if mode == CHAT_TEMPLATE_MODE_JINJA:
            try:
                empty = self.chat_template.render(
                    [{"role": "system", "content": ""}, {"role": "user", "content": ""}])
                return self.count(empty)
            except Exception:                                 # noqa: BLE001
                return sum(self.count(p) for p in CHATML_SKELETON_PARTS)
        return sum(self.count(p) for p in CHATML_SKELETON_PARTS)

    def render_request(self, system: str, user: str) -> Optional[str]:
        """The exact string the endpoint tokenizes, when we can produce it."""
        if self.chat_template.mode != CHAT_TEMPLATE_MODE_JINJA:
            return None
        return self.chat_template.render([{"role": "system", "content": system},
                                          {"role": "user", "content": user}])

    def measure_request(self, system: str, user: str) -> RequestMeasurement:
        """System + user + chat-template overhead, with the terms kept separate.

        The caller passes the COMPLETE strings — system instructions, user prompt, schema
        and contract text, and the rendered evidence packet are all already inside them by
        the time `prompts.render()` is done; nothing here re-derives them.
        """
        sys_n, usr_n = self.count(system), self.count(user)
        body = sys_n + usr_n
        rendered = None
        if self.chat_template.mode == CHAT_TEMPLATE_MODE_JINJA:
            try:
                rendered = self.render_request(system, user)
            except Exception as exc:                          # noqa: BLE001
                raise TokenizerUnavailable(
                    f"the model's chat template failed to render this request "
                    f"({type(exc).__name__}: {exc}); refusing to report the bare body "
                    f"count as the request size.") from exc
        if rendered is not None:
            total = self.count(rendered)
            return RequestMeasurement(
                total_tokens=total, system_tokens=sys_n, user_tokens=usr_n,
                body_tokens=body, template_overhead_tokens=total - body,
                template_mode=self.chat_template.mode, exact=self.is_exact,
                token_source=self.source)
        return RequestMeasurement(
            total_tokens=body + self._fixed_overhead, system_tokens=sys_n,
            user_tokens=usr_n, body_tokens=body,
            template_overhead_tokens=self._fixed_overhead,
            template_mode=self.chat_template.mode, exact=False,
            token_source=self.source)

    def count_request(self, system: str, user: str) -> int:
        """Tokens the endpoint actually receives, chat template included."""
        return self.measure_request(system, user).total_tokens

    # -- provenance -------------------------------------------------------
    @property
    def is_real(self) -> bool:
        """True when the number is a BPE count rather than a character ratio."""
        return self.backend in _REAL_BACKENDS

    @property
    def is_exact(self) -> bool:
        """True only when this is the served model's own tokenizer AND its own template.

        The distinction matters: a Qwen2 BPE count is a real token count of a DIFFERENT
        model, and the last run showed what happens when a number that is nearly right is
        reported as though it were right.
        """
        return (self.source in EXACT_SOURCES
                and self.chat_template.mode == CHAT_TEMPLATE_MODE_JINJA)

    def describe(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "model_id": self.model_id,
            "token_source": self.source,
            "backend": self.backend,
            "is_real_bpe_count": self.is_real,
            "is_exact_for_served_model": self.is_exact,
            "tokenizer_id": self.tokenizer_id,
            "chat_template_overhead_tokens": self._fixed_overhead,
            "chat_template_overhead_basis": (
                "measured with this vocabulary on the rendered wrapper with empty message "
                "bodies; the per-request figure in RequestMeasurement is authoritative"),
            **self.chat_template.describe(),
        }
        if self.assets is not None:
            d.update(self.assets.describe())
            d.update(self._exact_asset_metadata())
        if self.parsed is not None:
            d.update({
                "tokenizer_json_sha256": self.parsed.sha256,
                "vocab_entries": self.parsed.vocab_size,
                "added_token_count": self.parsed.added_token_count,
                "unmerged_token_count": self.parsed.unmerged_token_count,
                "normalizer": self.parsed.normalizer,
                "pretokenizer_pattern": self.parsed.pattern,
                "pretokenizer_pattern_sha256": hashlib.sha256(
                    self.parsed.pattern.encode("utf-8")).hexdigest(),
                "pretokenizer_matches_qwen2": self.parsed.pattern_is_qwen2,
            })
        if self.backend in (BACKEND_TIKTOKEN_LEGACY, BACKEND_STDLIB_LEGACY):
            d.update({
                "vocab_path": str(VOCAB_PATH),
                "vocab_sha256": VOCAB_SHA256,
                "vocab_entries": VOCAB_ENTRIES,
                "pretokenizer_pattern": QWEN2_PRETOKENIZER_PATTERN,
                "verification_note": (
                    f"FALLBACK IN USE. This is the byte-level BPE of the Qwen2 family "
                    f"({LEGACY_QWEN2_MODEL_ID}), vendored from a PyPI distribution and "
                    f"never verified against {MODEL_ID}. It was requested explicitly via "
                    f"build_token_counter(allow_vendored_fallback=True). Supply the real "
                    f"tokenizer:\n{populate_instructions()}"),
            })
        if self.backend == BACKEND_ESTIMATE:
            d["basis"] = (
                f"characters / {self.chars_per_token} — a LABELLED ESTIMATE, not a token "
                f"count. The real vocabulary could not be loaded. The last run measured "
                f"this ratio 15-25% low on real packets (dense table text runs at ~2.9 "
                f"chars/token, not {self.chars_per_token}).")
        return d

    def _exact_asset_metadata(self) -> dict[str, Any]:
        """Stable identity metadata for a tokenizer loaded from real asset FILES.

        WHY THIS EXISTS. `describe()` used to publish `vocab_sha256` and `vocab_entries`
        from exactly two places: the `parsed` table (the tiktoken/stdlib backends) and the
        legacy vendored-Qwen2 branch. The `hf_tokenizers` backend returns from
        `build_token_counter` BEFORE `_parse_assets()` runs — it does not need a parsed
        merge table, because the `tokenizers` library owns the vocabulary — so on the one
        backend that is both exact and preferred, neither key existed.

        `render_markdown()` then indexed `tok['vocab_sha256']` directly and preflight died
        with `KeyError: 'vocab_sha256'` at the last step of an otherwise clean run, on the
        host that had done the right thing and installed the real tokenizer.

        The metadata is derived from the files themselves, so it is identical whichever
        backend read them: the digest of `tokenizer.json` IS the vocabulary identity. None
        of this participates in counting — it is recorded and reported, never consumed by
        `count()` — so populating it cannot move a single token figure.
        """
        assets = self.assets
        if assets is None:
            return {}
        if self._asset_meta is not None:
            return self._asset_meta

        def _sha(path: Optional[Path]) -> Optional[str]:
            try:
                return hashlib.sha256(Path(path).read_bytes()).hexdigest() if path else None
            except OSError:
                return None

        vocab_sha = _sha(assets.tokenizer_json)
        # Entry count, in preference order: the live tokenizer object (authoritative — it
        # includes added tokens exactly as the model sees them), then the parsed table.
        entries: Optional[int] = None
        if self._tk is not None:
            try:
                entries = len(self._tk.get_vocab())
            except Exception:                                # noqa: BLE001
                entries = None
        if entries is None and self.parsed is not None:
            entries = self.parsed.vocab_size

        meta: dict[str, Any] = {
            "vocab_sha256": vocab_sha,
            "vocab_entries": entries,
            "tokenizer_config_sha256": _sha(assets.tokenizer_config_json),
            "chat_template_sha256": self.chat_template.sha256,
            "chat_template_is_exact": (
                self.chat_template.mode == CHAT_TEMPLATE_MODE_JINJA),
            "is_exact_for_served_model": self.is_exact,
            "backend": self.backend,
            "tokenizer_id": self.tokenizer_id,
            "tokenizer_name": self.model_id,
        }
        self._asset_meta = meta
        return meta

    @property
    def tokenizer_id(self) -> str:
        """A name plus a content digest — enough to pin a run to one exact tokenizer."""
        if self.parsed is not None:
            return f"{self.model_id}:{TOKENIZER_JSON_NAME}@{self.parsed.sha256[:16]}"
        # ASSETS WITHOUT A PARSED TABLE. The `hf_tokenizers` backend never parses the merge
        # table, so this used to fall through two branches to `char_ratio@3.6` — labelling
        # the ONE exact backend as a character estimate, in the manifest and in every
        # request identity. The digest of `tokenizer.json` is the identity either way.
        if self.assets is not None:
            try:
                sha = hashlib.sha256(
                    Path(self.assets.tokenizer_json).read_bytes()).hexdigest()
                return f"{self.model_id}:{TOKENIZER_JSON_NAME}@{sha[:16]}"
            except OSError:
                pass
        if self.backend in (BACKEND_TIKTOKEN_LEGACY, BACKEND_STDLIB_LEGACY):
            return f"{LEGACY_QWEN2_MODEL_ID}:qwen2_bpe.tiktoken@{VOCAB_SHA256[:16]}"
        return f"{self.model_id}:char_ratio@{self.chars_per_token}"

    def identity(self) -> dict[str, Any]:
        """The two identities a run manifest and a request digest need."""
        return {
            "model_id": self.model_id,
            "tokenizer_id": self.tokenizer_id,
            "token_source": self.source,
            "backend": self.backend,
            "chat_template_id": self.chat_template.name,
            "chat_template_sha256": self.chat_template.sha256,
            "chat_template_mode": self.chat_template.mode,
            "is_exact_for_served_model": self.is_exact,
        }


@functools.lru_cache(maxsize=8)
def build_token_counter(*, allow_estimate: bool = False,
                        allow_vendored_fallback: bool = False,
                        chars_per_token: float = 3.6,
                        vendored_dir: Optional[str] = None) -> TokenCounter:
    """THE construction path. Preflight, the splitter and the run all call exactly this.

    Order:
      1. the served model's own tokenizer from (a) the vendored directory or (b) the local
         HF cache — `tokenizers` if importable, else the parsed merge table under
         `tiktoken`, else the same table under the stdlib BPE;
      2. only if ``allow_vendored_fallback`` or ``allow_estimate``, the legacy Qwen2
         vocabulary, still labelled ``qwen2_bpe_vendored_unverified``. A caller that has
         said estimates are acceptable is certainly not harmed by a real BPE count, and
         this keeps `--allow-estimated-tokens` meaning exactly what it meant before;
      3. only if ``allow_estimate``, the labelled character ratio — last, because the
         last run measured it 15-25% low.

    With neither flag this raises :class:`TokenizerUnavailable` and prints the `scp`.
    That is deliberate: the previous default silently counted with an unverified Qwen2
    vocabulary and no chat template, and a 9,231-call run then disagreed with the server
    by 15-25%. Failing here costs one command; not failing here cost a run.

    The result is cached, so every stage of a run shares one counter object, one merge
    table and one chat template. The cache is keyed on the arguments only, not on the
    filesystem: a test that moves :data:`VOCAB_PATH` or drops files in must call
    ``build_token_counter.cache_clear()`` (and ``_load_ranks.cache_clear()``) to be seen.
    """
    # ESCAPE HATCH, DELIBERATELY EXPLICIT AND DELIBERATELY LOUD.
    #
    # `PHASE2_ALLOW_VENDORED_TOKENIZER=1` lets preflight, the packet inventory and the
    # deterministic tests run on a machine that does not have the served model's tokenizer
    # — a development box, or this repository before the two files have been copied off the
    # GPU host. It is an environment variable rather than a flag because it has to reach
    # five call sites across two modules, and because a value that has to be typed into the
    # shell on purpose is harder to leave on by accident than a default argument.
    #
    # It does NOT make the measurement exact and never claims to. The counter it produces
    # still reports `qwen2_bpe_vendored_unverified` and `is_exact_for_served_model: False`,
    # both of which land in the run manifest, so an artifact set built under it is
    # identifiable as such afterwards. Do not set it for the real run: the 9,231-call run
    # was measured with exactly this vocabulary and disagreed with the server by 15-25%.
    if os.environ.get("PHASE2_ALLOW_VENDORED_TOKENIZER", "").strip() in ("1", "true", "yes"):
        allow_vendored_fallback = True
    try:
        assets = load_tokenizer_assets(
            vendored_dir=Path(vendored_dir) if vendored_dir else None)
    except TokenizerUnavailable:
        if not (allow_vendored_fallback or allow_estimate):
            raise
        try:
            return _legacy_counter()
        except TokenizerUnavailable:
            if not allow_estimate:
                raise
            return TokenCounter(backend=BACKEND_ESTIMATE, source=SOURCE_ESTIMATE,
                                chars_per_token=chars_per_token)
    template = build_chat_template(assets)

    # 1. the model's own implementation, when this host has it.
    try:
        import tokenizers                                      # noqa: F401,PLC0415
        return TokenCounter(backend=BACKEND_HF_TOKENIZERS, source=assets.source,
                            assets=assets, chat_template=template)
    except ImportError:
        pass

    parsed = _parse_assets(assets)
    try:
        import tiktoken                                        # noqa: F401,PLC0415
        return TokenCounter(backend=BACKEND_TIKTOKEN_JSON, source=assets.source,
                            assets=assets, parsed=parsed, chat_template=template)
    except ImportError:
        pass

    # 3. Pure stdlib. Only legitimate when the file's own pretokenizer is the grammar
    # `pretokenize()` implements — otherwise the segmentation is wrong and so is every
    # count, quietly.
    if not parsed.pattern_is_qwen2:
        raise TokenizerUnavailable(
            f"{assets.tokenizer_json}: its pretokenizer regex is not the Qwen2 grammar "
            f"that the stdlib backend implements, and neither `tokenizers` nor `tiktoken` "
            f"is installed. Install one of them; a hand-rolled split of an unknown "
            f"pattern is not a token count.\n  file pattern: {parsed.pattern}")
    return TokenCounter(backend=BACKEND_STDLIB_JSON, source=assets.source,
                        assets=assets, parsed=parsed, chat_template=template)


def _legacy_counter() -> TokenCounter:
    """The retained Qwen2 fallback, with the ChatML wrapper measured from its own vocab."""
    _load_ranks()
    template = ChatTemplate(
        text=None, origin="absent", mode=CHAT_TEMPLATE_MODE_ASSUMED,
        sha256=hashlib.sha256(b"").hexdigest(),
        note=("legacy vendored Qwen2 vocabulary; no template file ships with it, so the "
              "standard ChatML two-message wrapper is assumed and measured (13 tokens)."))
    try:
        import tiktoken                                        # noqa: F401,PLC0415
        return TokenCounter(backend=BACKEND_TIKTOKEN_LEGACY, source=SOURCE_VENDORED,
                            model_id=LEGACY_QWEN2_MODEL_ID, chat_template=template)
    except ImportError:
        return TokenCounter(backend=BACKEND_STDLIB_LEGACY, source=SOURCE_VENDORED,
                            model_id=LEGACY_QWEN2_MODEL_ID, chat_template=template)


# ---------------------------------------------------------------------------
# The ceiling decision — named outcomes, and every term of the arithmetic
# ---------------------------------------------------------------------------
#
# One boolean "too large" hid three different failures behind one word, and the run report
# could not distinguish "this packet is genuinely bigger than the input ceiling" from
# "this packet plus a 6,144-token answer would not fit the 24,000-token window" from "we
# could not measure it". They have different fixes: split, re-budget, and repair the host.
#
# The regression this must make obvious: a `table_semantics` packet of 10,372 exact input
# tokens is ALLOWED, because 10,372 <= 16,384 and 10,372 + 6,144 + 1,024 = 17,540 <=
# 24,000. Under the old character gate the same packet was refused at 37,341 characters
# against a 36,000-character ceiling that no configured token limit implied.

OUTCOME_OK = "ok"
OUTCOME_INPUT_CEILING_EXCEEDED = "input_ceiling_exceeded"
OUTCOME_CONTEXT_RESERVATION_EXCEEDED = "context_reservation_exceeded"
OUTCOME_TOKENIZER_MEASUREMENT_FAILED = "tokenizer_measurement_failed"
OUTCOME_RENDERING_FAILED = "rendering_failed"
OUTCOME_SERVER_CONTEXT_REJECTED = "server_context_rejected"

#: Every outcome that blocks a call. `ok` is the only one that does not.
BLOCKING_OUTCOMES = frozenset({
    OUTCOME_INPUT_CEILING_EXCEEDED, OUTCOME_CONTEXT_RESERVATION_EXCEEDED,
    OUTCOME_TOKENIZER_MEASUREMENT_FAILED, OUTCOME_RENDERING_FAILED,
    OUTCOME_SERVER_CONTEXT_REJECTED})

#: Outcomes a bigger context window or a smaller packet would fix, as opposed to outcomes
#: that mean this host is broken. The splitter should only try to split the first kind.
SPLITTABLE_OUTCOMES = frozenset({OUTCOME_INPUT_CEILING_EXCEEDED,
                                 OUTCOME_CONTEXT_RESERVATION_EXCEEDED})


@dataclass(frozen=True)
class ContextDecision:
    """Everything needed to report a blocked (or allowed) call, with no re-derivation.

    Every number a reader would otherwise have to reconstruct is present: the estimate the
    old path would have produced, the exact rendered input, the configured input ceiling,
    the family's output reservation, the safety margin, their total, the model's context
    window, and which tokenizer and template produced the measurement.
    """
    outcome: str
    allowed: bool
    reason: str
    family: Optional[str]
    exact_input_tokens: Optional[int]
    estimated_input_tokens: Optional[int]
    max_input_tokens: int
    output_reservation_tokens: int
    safety_margin_tokens: int
    reserved_total_tokens: Optional[int]
    max_context_tokens: int
    input_headroom_tokens: Optional[int]
    context_headroom_tokens: Optional[int]
    token_source: str
    tokenizer_id: str
    chat_template_id: str
    chat_template_sha256: str
    chat_template_mode: str
    measurement_is_exact: bool
    chat_template_overhead_tokens: Optional[int] = None
    error: Optional[str] = None

    @property
    def blocked(self) -> bool:
        return not self.allowed

    def describe(self) -> dict[str, Any]:
        """Flat, JSON-safe, and named the same way in every report."""
        return {
            "context_outcome": self.outcome,
            "allowed": self.allowed,
            "reason": self.reason,
            "family": self.family,
            "exact_input_tokens": self.exact_input_tokens,
            "estimated_input_tokens": self.estimated_input_tokens,
            "max_input_tokens": self.max_input_tokens,
            "output_reservation_tokens": self.output_reservation_tokens,
            "safety_margin_tokens": self.safety_margin_tokens,
            "reserved_total_tokens": self.reserved_total_tokens,
            "max_context_tokens": self.max_context_tokens,
            "input_headroom_tokens": self.input_headroom_tokens,
            "context_headroom_tokens": self.context_headroom_tokens,
            "chat_template_overhead_tokens": self.chat_template_overhead_tokens,
            "token_source": self.token_source,
            "tokenizer_id": self.tokenizer_id,
            "chat_template_id": self.chat_template_id,
            "chat_template_sha256": self.chat_template_sha256,
            "chat_template_mode": self.chat_template_mode,
            "measurement_is_exact": self.measurement_is_exact,
            "error": self.error,
            "decided_by": "tokens",
        }


def _limits(llm: Any, family: Optional[str], max_input_tokens: Optional[int],
            max_context_tokens: Optional[int], output_reservation_tokens: Optional[int],
            safety_margin_tokens: Optional[int]) -> tuple[int, int, int, int]:
    """Resolve the four ceilings from an ``LLMConfig`` and/or explicit overrides.

    Reading them off the config object is what keeps preflight and the run on the same
    numbers: `output_tokens_for(family)` is the one place a per-family reservation lives.
    """
    if llm is not None:
        max_input_tokens = (int(llm.max_input_tokens) if max_input_tokens is None
                            else max_input_tokens)
        max_context_tokens = (int(llm.max_context_tokens) if max_context_tokens is None
                              else max_context_tokens)
        if output_reservation_tokens is None:
            output_reservation_tokens = int(llm.output_tokens_for(family))
        if safety_margin_tokens is None:
            safety_margin_tokens = int(llm.context_safety_margin_tokens)
    missing = [n for n, v in (("max_input_tokens", max_input_tokens),
                              ("max_context_tokens", max_context_tokens),
                              ("output_reservation_tokens", output_reservation_tokens),
                              ("safety_margin_tokens", safety_margin_tokens))
               if v is None]
    if missing:
        raise ValueError(f"decide_context: pass llm= or all of {missing}")
    return (int(max_input_tokens), int(max_context_tokens),
            int(output_reservation_tokens), int(safety_margin_tokens))


def decide_context(*, counter: TokenCounter, system: str, user: str,
                   family: Optional[str] = None, llm: Any = None,
                   max_input_tokens: Optional[int] = None,
                   max_context_tokens: Optional[int] = None,
                   output_reservation_tokens: Optional[int] = None,
                   safety_margin_tokens: Optional[int] = None,
                   estimated_input_tokens: Optional[int] = None) -> ContextDecision:
    """Measure one rendered request and decide, by TOKENS, whether it may be sent.

    ``system``/``user`` are the complete rendered strings from `prompts.render()`; the
    chat template is applied here, inside the counter, so the number compared against the
    ceilings is the number the endpoint charges.

    Two independent ceilings, reported separately because they have different remedies:
      * ``input_ceiling_exceeded``       exact input > max_input_tokens
      * ``context_reservation_exceeded`` exact input + output reservation + margin
                                         > max_context_tokens
    A character count decides nothing here, and cannot: none is consulted.
    """
    lim_in, lim_ctx, out_res, margin = _limits(
        llm, family, max_input_tokens, max_context_tokens,
        output_reservation_tokens, safety_margin_tokens)
    ident = counter.identity()

    def _mk(outcome: str, allowed: bool, reason: str, exact: Optional[int],
            reserved: Optional[int], overhead: Optional[int] = None,
            error: Optional[str] = None) -> ContextDecision:
        return ContextDecision(
            outcome=outcome, allowed=allowed, reason=reason, family=family,
            exact_input_tokens=exact, estimated_input_tokens=estimated_input_tokens,
            max_input_tokens=lim_in, output_reservation_tokens=out_res,
            safety_margin_tokens=margin, reserved_total_tokens=reserved,
            max_context_tokens=lim_ctx,
            input_headroom_tokens=None if exact is None else lim_in - exact,
            context_headroom_tokens=None if reserved is None else lim_ctx - reserved,
            token_source=ident["token_source"], tokenizer_id=ident["tokenizer_id"],
            chat_template_id=ident["chat_template_id"],
            chat_template_sha256=ident["chat_template_sha256"],
            chat_template_mode=ident["chat_template_mode"],
            measurement_is_exact=bool(ident["is_exact_for_served_model"]),
            chat_template_overhead_tokens=overhead, error=error)

    try:
        m = counter.measure_request(system, user)
    except Exception as exc:                                  # noqa: BLE001
        # A failed measurement is NOT a size verdict. It blocks the call and says why, so
        # a broken host never looks like a corpus of oversized packets.
        return _mk(OUTCOME_TOKENIZER_MEASUREMENT_FAILED, False,
                   f"the request could not be measured: {type(exc).__name__}: {exc}",
                   None, None, error=f"{type(exc).__name__}: {exc}")

    exact = m.total_tokens
    reserved = exact + out_res + margin
    arithmetic = (f"{exact} exact input + {out_res} {family or 'default'} output "
                  f"reservation + {margin} safety margin = {reserved}")

    if exact > lim_in:
        return _mk(OUTCOME_INPUT_CEILING_EXCEEDED, False,
                   f"exact rendered input {exact} tokens exceeds max_input_tokens "
                   f"{lim_in} by {exact - lim_in} (measured with {m.token_source}, chat "
                   f"template {m.template_mode})",
                   exact, reserved, m.template_overhead_tokens)
    if reserved > lim_ctx:
        return _mk(OUTCOME_CONTEXT_RESERVATION_EXCEEDED, False,
                   f"{arithmetic}, which exceeds max_context_tokens {lim_ctx} by "
                   f"{reserved - lim_ctx}; the input fits the input ceiling but not "
                   f"alongside the reserved answer",
                   exact, reserved, m.template_overhead_tokens)
    return _mk(OUTCOME_OK, True,
               f"{arithmetic} <= max_context_tokens {lim_ctx}, and {exact} <= "
               f"max_input_tokens {lim_in}",
               exact, reserved, m.template_overhead_tokens)


def rendering_failed(exc: BaseException, *, counter: TokenCounter,
                     family: Optional[str] = None, llm: Any = None,
                     max_input_tokens: Optional[int] = None,
                     max_context_tokens: Optional[int] = None,
                     output_reservation_tokens: Optional[int] = None,
                     safety_margin_tokens: Optional[int] = None) -> ContextDecision:
    """The packet never rendered, so there is nothing to measure. Not a size verdict."""
    lim_in, lim_ctx, out_res, margin = _limits(
        llm, family, max_input_tokens, max_context_tokens,
        output_reservation_tokens, safety_margin_tokens)
    ident = counter.identity()
    return ContextDecision(
        outcome=OUTCOME_RENDERING_FAILED, allowed=False,
        reason=f"the packet could not be rendered: {type(exc).__name__}: {exc}",
        family=family, exact_input_tokens=None, estimated_input_tokens=None,
        max_input_tokens=lim_in, output_reservation_tokens=out_res,
        safety_margin_tokens=margin, reserved_total_tokens=None,
        max_context_tokens=lim_ctx, input_headroom_tokens=None,
        context_headroom_tokens=None, token_source=ident["token_source"],
        tokenizer_id=ident["tokenizer_id"], chat_template_id=ident["chat_template_id"],
        chat_template_sha256=ident["chat_template_sha256"],
        chat_template_mode=ident["chat_template_mode"],
        measurement_is_exact=False, error=f"{type(exc).__name__}: {exc}")


def server_context_rejected(detail: str, *, counter: TokenCounter,
                            decision: Optional[ContextDecision] = None,
                            family: Optional[str] = None, llm: Any = None,
                            max_input_tokens: Optional[int] = None,
                            max_context_tokens: Optional[int] = None,
                            output_reservation_tokens: Optional[int] = None,
                            safety_margin_tokens: Optional[int] = None
                            ) -> ContextDecision:
    """The server refused the request on length after we allowed it.

    Kept distinct from the local ceilings on purpose: it is the one outcome that proves
    our measurement disagrees with the endpoint's, which is exactly the condition the last
    run was in and could not name. Pass the original ``decision`` so the disagreement is
    recorded with the numbers we believed.
    """
    if decision is not None:
        return _replace_decision(decision, detail)
    lim_in, lim_ctx, out_res, margin = _limits(
        llm, family, max_input_tokens, max_context_tokens,
        output_reservation_tokens, safety_margin_tokens)
    ident = counter.identity()
    return ContextDecision(
        outcome=OUTCOME_SERVER_CONTEXT_REJECTED, allowed=False,
        reason=f"the server rejected this request on context length: {detail}",
        family=family, exact_input_tokens=None, estimated_input_tokens=None,
        max_input_tokens=lim_in, output_reservation_tokens=out_res,
        safety_margin_tokens=margin, reserved_total_tokens=None,
        max_context_tokens=lim_ctx, input_headroom_tokens=None,
        context_headroom_tokens=None, token_source=ident["token_source"],
        tokenizer_id=ident["tokenizer_id"], chat_template_id=ident["chat_template_id"],
        chat_template_sha256=ident["chat_template_sha256"],
        chat_template_mode=ident["chat_template_mode"],
        measurement_is_exact=False, error=detail)


def _replace_decision(decision: ContextDecision, detail: str) -> ContextDecision:
    """`dataclasses.replace` on a frozen decision; Python 3.10 has no `copy.replace`."""
    from dataclasses import replace as _dc_replace              # noqa: PLC0415
    return _dc_replace(
        decision, outcome=OUTCOME_SERVER_CONTEXT_REJECTED, allowed=False,
        reason=(f"the server rejected this request on context length although it measured "
                f"{decision.exact_input_tokens} input tokens locally: {detail}"),
        error=detail)


# ---------------------------------------------------------------------------
# Self-checks
# ---------------------------------------------------------------------------

def selftest_backends_agree(samples: Iterable[str]) -> dict[str, Any]:
    """Prove every backend available on this host produces identical ids.

    Whichever of `tokenizers`, `tiktoken` and the stdlib merge loop can be built over the
    SAME files are compared against each other. With only one available the check reports
    that it could not run rather than passing vacuously.
    """
    samples = list(samples)
    built: dict[str, TokenCounter] = {}
    assets = find_tokenizer_assets()
    if assets is not None:
        template = build_chat_template(assets)
        parsed = None
        try:
            import tokenizers                                  # noqa: F401,PLC0415
            built[BACKEND_HF_TOKENIZERS] = TokenCounter(
                backend=BACKEND_HF_TOKENIZERS, source=assets.source, assets=assets,
                chat_template=template)
        except ImportError:
            pass
        try:
            parsed = _parse_assets(assets)
        except TokenizerUnavailable:
            parsed = None
        if parsed is not None:
            try:
                import tiktoken                                # noqa: F401,PLC0415
                built[BACKEND_TIKTOKEN_JSON] = TokenCounter(
                    backend=BACKEND_TIKTOKEN_JSON, source=assets.source, assets=assets,
                    parsed=parsed, chat_template=template)
            except ImportError:
                pass
            if parsed.pattern_is_qwen2:
                built[BACKEND_STDLIB_JSON] = TokenCounter(
                    backend=BACKEND_STDLIB_JSON, source=assets.source, assets=assets,
                    parsed=parsed, chat_template=template)
    else:
        try:
            _load_ranks()
        except TokenizerUnavailable as exc:
            return {"ran": False, "reason": f"no tokenizer to test: {exc}"}
        built[BACKEND_STDLIB_LEGACY] = TokenCounter(
            backend=BACKEND_STDLIB_LEGACY, source=SOURCE_VENDORED,
            model_id=LEGACY_QWEN2_MODEL_ID)
        try:
            import tiktoken                                    # noqa: F401,PLC0415
            built[BACKEND_TIKTOKEN_LEGACY] = TokenCounter(
                backend=BACKEND_TIKTOKEN_LEGACY, source=SOURCE_VENDORED,
                model_id=LEGACY_QWEN2_MODEL_ID)
        except ImportError:
            pass

    if len(built) < 2:
        return {"ran": False, "backends": sorted(built),
                "reason": ("only one backend is available on this host, so there is "
                           "nothing to cross-check")}
    names = sorted(built)
    ref = names[0]
    mismatches: list[dict[str, Any]] = []
    for s in samples:
        base = built[ref].ids(s)
        for other in names[1:]:
            got = built[other].ids(s)
            if got != base:
                mismatches.append({"sample": s[:120], "reference": ref,
                                   "reference_len": len(base), "backend": other,
                                   "backend_len": len(got)})
    return {"ran": True, "backends": names, "reference": ref, "samples": len(samples),
            "mismatches": mismatches, "agree": not mismatches}


def verify_against_hf(model_id: str = MODEL_ID,
                      samples: Optional[list[str]] = None) -> dict[str, Any]:
    """Compare this counter against `transformers`, LOCAL FILES ONLY.

    Run it on the GPU host that serves the model — it already has the files, so the
    comparison costs nothing and settles the two things this section cannot settle by
    itself: that the ids match, and that our chat-template rendering is the one
    `apply_chat_template` produces. ``local_files_only=True`` is not optional: a run must
    never be able to reach the network for a tokenizer.
    """
    samples = samples or [
        "The SECC shall respond with ResponseCode = FAILED_SequenceError.",
        "AC_ChargeParameterDiscoveryReq", "complexType:\nMessageHeaderType\nRefer to 8.3.3",
        "[V2G20-1234] The EVCC shall send SessionSetupReq within V2G_SECC_Sequence_Timeout.",
    ]
    try:
        from transformers import AutoTokenizer                 # noqa: PLC0415
        ref = AutoTokenizer.from_pretrained(model_id, local_files_only=True)
    except Exception as exc:                                   # pragma: no cover
        return {"ran": False, "reason": f"official tokenizer unavailable locally: {exc}"}
    try:
        mine = build_token_counter()
    except TokenizerUnavailable as exc:
        return {"ran": False, "reason": str(exc)}
    rows, ok = [], True
    for s in samples:
        a = ref.encode(s, add_special_tokens=False)
        b = mine.ids(s)
        same = list(a) == list(b)
        ok = ok and same
        rows.append({"sample": s[:80], "official": len(a), "mine": len(b),
                     "identical": same})

    # The template half of the check: same rendered string, same request token count.
    template_row: dict[str, Any] = {"checked": False}
    try:
        msgs = [{"role": "system", "content": "S"}, {"role": "user", "content": "U"}]
        official_text = ref.apply_chat_template(msgs, tokenize=False,
                                                add_generation_prompt=True)
        mine_text = mine.render_request("S", "U")
        official_tokens = len(ref.apply_chat_template(msgs, tokenize=True,
                                                      add_generation_prompt=True))
        template_row = {
            "checked": True,
            "rendered_identical": mine_text == official_text,
            "official_request_tokens": official_tokens,
            "my_request_tokens": mine.count_request("S", "U"),
            "my_chat_template_mode": mine.chat_template.mode,
            "my_chat_template_sha256": mine.chat_template.sha256,
        }
        ok = ok and bool(template_row["rendered_identical"]) and (
            template_row["official_request_tokens"] == template_row["my_request_tokens"])
    except Exception as exc:                                   # pragma: no cover
        template_row = {"checked": False, "error": f"{type(exc).__name__}: {exc}"}
        ok = False
    return {"ran": True, "model_id": model_id, "identical": ok, "cases": rows,
            "chat_template": template_row, "identity": mine.identity(),
            "label_if_identical": SOURCE_QWEN3_VERIFIED}


# ============================================================================
#  phase_2.prompting.build_packets
# ============================================================================
# Build a real evidence packet for one unit, per family, from the Pass-1 model.
#
# This is the bridge between the deterministic graph and the prompt layer. It is the only
# place that knows how to find a requirement's same-section neighbours, a field's owning
# table header, or a transition's referenced requirement bodies — so a fixture and a future
# Pass-2 call construct context the same way, from the same code.
#
# Neighbour selection is SEMANTIC, never a fixed character window:
# * previous/next = the adjacent Phase 1 ``source_unit`` **within the same ``section_id``**;
# * parent_section = the parent clause's title;
# * referenced_* = a record the primary evidence explicitly cites (``requirement_refs``,
#   ``CITES`` targets), never one that merely sits nearby.
# ----------------------------------------------------------------------------

# Types the mention scan will look for. Timers were absent in version 1.
CANDIDATE_ELIGIBLE_TYPES = ("message", "timer", "response_code", "state",
                            "complex_type", "field", "transition", "stage")


def _source_units_by_section(p1: Phase1Source) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for tuid, tu in p1.source_units.items():
        out.setdefault(str(tu.get("section_id")), []).append(tuid)
    for k in out:
        out[k].sort()
    return out


class PacketBuilder:
    def __init__(self, p1: Phase1Source, result) -> None:
        self.p1 = p1
        self.result = result
        self.store = result.store
        self.pm = result.protocol
        self.units_by_section = _source_units_by_section(p1)
        self.stage_by_id = {c.stage_id: c for c in result.stages}
        self._unit_of_block: dict[str, str] = {}
        for tuid, tu in p1.source_units.items():
            for bid in (tu.get("block_ids") or []):
                self._unit_of_block.setdefault(str(bid), tuid)
        # Package E §5.3: the ordinary-prose units of each section, in source order, and
        # the blocks that interrupt them. Both are derived from the block stream, so a
        # marker's position is a fact rather than an estimate.
        self.block_order: dict[str, int] = {bid: i for i, bid
                                            in enumerate(p1.blocks)}
        self.prose_units_by_section: dict[str, list[dict[str, Any]]] = {}
        for tuid, tu in p1.source_units.items():
            if tu.get("discourse_role") != "ordinary_prose":
                continue
            self.prose_units_by_section.setdefault(
                str(tu.get("section_id")), []).append(tu)
        for sid, us in self.prose_units_by_section.items():
            us.sort(key=lambda u: self.block_order.get(
                (u.get("block_ids") or [""])[0], 0))
        claimed = {str(b) for tu in p1.source_units.values()
                   if tu.get("discourse_role") == "ordinary_prose"
                   for b in (tu.get("block_ids") or [])}
        self.interrupting_blocks_by_section: dict[str, list[tuple[str, int]]] = {}
        for bid, b in p1.blocks.items():
            if str(bid) in claimed or b.get("is_semantic_evidence") is False:
                continue
            self.interrupting_blocks_by_section.setdefault(
                str(b.get("section_id")), []).append(
                    (str(bid), self.block_order.get(str(bid), 0)))

    # --- shared helpers --------------------------------------------------
    def _section_meta(self, section_id: Optional[str]) -> dict[str, Any]:
        return {"section_id": section_id,
                "section_title": self.p1.section_title(section_id),
                "clause_path": self.p1.clause_path(section_id)}

    def _parent_section_neighbour(self, section_id: Optional[str]
                                  ) -> list[EvidenceItem]:
        sec = self.p1.section_of(section_id)
        parent = sec.get("parent_clause_id")
        if not parent:
            return []
        pid = f"section:{parent}"
        title = self.p1.section_title(pid)
        if not title:
            return []
        return [EvidenceItem(item_id=pid, text=str(title), label="parent_section",
                             kind="section_title", extra={"same_section": True})]

    def _same_section_neighbours(self, section_id: Optional[str],
                                 anchor_block_ids: Iterable[str]) -> list[EvidenceItem]:
        """The previous and next Phase 1 text unit inside the SAME section."""
        ids = self.units_by_section.get(str(section_id)) or []
        anchor = None
        for bid in anchor_block_ids:
            cand = self._unit_of_block.get(str(bid))
            if cand and cand in ids:
                anchor = cand
                break
        if anchor is None:
            return []
        i = ids.index(anchor)
        out: list[EvidenceItem] = []
        for j, label in ((i - 1, "previous_same_section"), (i + 1, "next_same_section")):
            if 0 <= j < len(ids):
                tu = self.p1.source_units[ids[j]]
                out.append(EvidenceItem(
                    item_id=ids[j], text=str(tu.get("text") or ""), label=label,
                    kind="source_unit",
                    extra={"same_section": str(tu.get("section_id")) == str(section_id)}))
        return out

    def _section_intro(self, section_id: Optional[str]) -> list[EvidenceItem]:
        ids = self.units_by_section.get(str(section_id)) or []
        if not ids:
            return []
        tu = self.p1.source_units[ids[0]]
        return [EvidenceItem(item_id=ids[0], text=str(tu.get("text") or "")[:600],
                             label="parent_section", kind="section_intro",
                             extra={"same_section": True})]

    def _referenced_requirements(self, refs: Iterable[str], *, full_body: bool
                                 ) -> list[EvidenceItem]:
        out: list[EvidenceItem] = []
        for token in sorted({str(r) for r in refs}):
            body = self.p1.requirement_body(token)
            if not body:
                continue
            out.append(EvidenceItem(
                item_id=f"requirement:{token}",
                text=body if full_body else body[:400],
                label="referenced_requirement", kind="normative_unit",
                extra={"requirement_id": token, "complete_body": bool(full_body)}))
        return out

    def _fsm_context_for_requirement(self, requirement_id: str) -> list[EvidenceItem]:
        out: list[EvidenceItem] = []
        for e in self.store.edges.values():
            if e.relation != "GOVERNS" or e.src != f"requirement:{requirement_id}":
                continue
            n = self.store.nodes.get(e.dst)
            if n is None or n.canonical_type != "transition":
                continue
            f = n.metadata_facets or {}
            props = (e.lineage or {}).get("properties") or {}
            out.append(EvidenceItem(
                item_id=e.dst,
                text=json.dumps({"mode": f.get("mode"), "fsm_id": f.get("fsm_id"),
                                 "from_state": f.get("from_state_label"),
                                 "to_state": f.get("to_state_label"),
                                 "actor_attributed_by_ref_list": props.get("actor")},
                                sort_keys=True),
                label="sibling_transition", kind="fsm_transition"))
        return sorted(out, key=lambda i: i.item_id)

    # --- complete source records (never sampled, never batched) -----------
    def complete_table(self, table_id: str) -> dict[str, Any]:
        table = self.p1.tables.get(str(table_id))
        if table is None:
            raise PacketError(f"unknown table {table_id!r}; a table packet is never built "
                              f"from the truncated graph node")
        section_id = table.get("section_id")
        return complete_table_document(
            table, clause_path=self.p1.clause_path(section_id),
            section_title=self.p1.section_title(section_id))

    def complete_figure(self, figure_id: str) -> dict[str, Any]:
        figure = self.p1.figures.get(str(figure_id))
        if figure is None:
            raise PacketError(f"unknown figure {figure_id!r}")
        block_ids = list(figure.get("source_block_ids") or [])
        if figure.get("image_block_id"):
            block_ids.append(str(figure["image_block_id"]))
        block_texts = {bid: str((self.p1.blocks.get(bid) or {}).get("text") or "")
                       for bid in block_ids}
        linked_reqs = sorted({e.src.split(":", 1)[1]
                              for e in self.store.edges.values()
                              if e.dst == figure_id and e.src.startswith("requirement:")}
                             | {e.dst.split(":", 1)[1]
                                for e in self.store.edges.values()
                                if e.src == figure_id and e.dst.startswith("requirement:")})
        section_id = figure.get("section_id")
        return complete_figure_document(
            figure, block_texts=block_texts, linked_requirement_ids=linked_reqs,
            linked_block_ids=sorted(set(block_ids)),
            clause_path=self.p1.clause_path(section_id),
            section_title=self.p1.section_title(section_id))

    # --- F1 --------------------------------------------------------------
    def requirement_semantics(self, requirement_id: str) -> EvidencePacket:
        req = self.p1.requirements.get(requirement_id)
        if req is None:
            raise PacketError(f"unknown requirement {requirement_id!r}")
        nid = f"requirement:{requirement_id}"
        node = self.store.nodes[nid]
        # §5.6: the model sees the body WITHOUT its leading `[V2G20-XXXX]` marker; the
        # canonical Phase 1 record keeps it. The id travels as metadata, where nothing
        # can ground in it.
        body, marker_removed = self.p1.requirement_body_for_prompt(requirement_id)
        section_id = req.get("section_id")
        blocks = req.get("segment_block_ids") or []
        pkt = EvidencePacket(
            unit_id=nid, unit_type="requirement", family="requirement_semantics",
            metadata={
                "unit_id": nid, "requirement_id": requirement_id,
                **self._section_meta(section_id),
                "requirement_marker_removed_from_body": marker_removed,
                "requirement_marker_policy": (
                    "the leading `[V2G20-XXXX]` marker is removed from the MODEL-FACING "
                    "body only; Phase 1's `normative_text` keeps it verbatim, and the id "
                    "is here in metadata, where a claim can never ground"),
                "discourse_role": "normative",
                "ownership_status": req.get("ownership_status"),
                "section_source": req.get("section_source"),
                "normative_completeness": req.get("normative_completeness"),
                "source_artifact_id": req.get("source_artifact_id"),
                "source_artifact_kind": req.get("source_artifact_kind"),
                "applicability_cues": {
                    d.dimension: {"value": d.effective_value,
                                  "status": d.resolution_status}
                    for d in node.applicability},
                "modes": (node.metadata_facets or {}).get("modes") or [],
                "fsm_referenced": any(
                    e.relation == "GOVERNS" and e.src == nid
                    for e in self.store.edges.values()),
            },
            primary=[EvidenceItem(item_id=nid, text=body, kind="normative_unit",
                                   extra={"requirement_id": requirement_id,
                                          "leading_marker_removed": bool(marker_removed)})],
        )
        pkt.neighbours = (self._same_section_neighbours(section_id, blocks)
                          + self._parent_section_neighbour(section_id))
        pkt.linked = self._referenced_requirements(
            req.get("reference_occurrence_ids") and [] or
            [t for t in (self.p1.normative_units.get(requirement_id, {})
                         .get("requirement_refs") or [])], full_body=False)
        if not pkt.linked:
            cited = sorted({e.dst.split(":", 1)[1] for e in self.store.edges.values()
                            if e.src == nid and e.relation == "CITES"
                            and e.dst.startswith("requirement:")})
            pkt.linked = self._referenced_requirements(cited, full_body=False)
        pkt.fsm = self._fsm_context_for_requirement(requirement_id)
        intro = self._section_intro(section_id)
        if intro and intro[0].item_id not in {i.item_id for i in pkt.neighbours}:
            pkt.neighbours.extend(intro)
        return pkt

    # --- F2 --------------------------------------------------------------
    def passage_enrichment(self, unit_id: str) -> EvidencePacket:
        node = self.store.nodes.get(unit_id)
        if node is None:
            raise PacketError(f"unknown unit {unit_id!r}")
        f = node.metadata_facets or {}
        section_id = f.get("section_id")
        kind_map = {"source_unit": "prose_block", "block": "prose_block",
                    "figure": "figure", "table": "table"}
        schema = kind_map.get(node.canonical_type, "prose_block")
        if node.canonical_type == "block" and f.get("discourse_role") in ("note",
                                                                          "example"):
            schema = str(f.get("discourse_role"))
        pkt = EvidencePacket(
            unit_id=unit_id, unit_type=node.canonical_type,
            family="passage_enrichment",
            metadata={"unit_id": unit_id, "unit_type": node.canonical_type,
                      **self._section_meta(section_id),
                      "discourse_role": f.get("discourse_role"),
                      "input_schema": schema,
                      "source_artifact_id": f.get("source_artifact_id"),
                      "source_artifact_kind": f.get("source_artifact_kind"),
                      "modes": f.get("modes") or []},
            primary=[EvidenceItem(item_id=unit_id, text=node.source_text or "",
                                   kind=schema)],
        )
        if node.canonical_type == "table":
            # THE COMPLETE TABLE, from Phase 1 directly. The table NODE's `source_text` is
            # capped at 40 rows by `pass1_build._render_table` — that cap is part of the
            # frozen deterministic output and is left alone, but it truncates 8 of the 272
            # tables and must never be what a model sees.
            doc = self.complete_table(unit_id)
            pkt.primary = [structured_item(
                unit_id, doc, kind="table",
                extra={"complete_table": True,
                       "source_row_count": doc["source_row_count"],
                       "included_row_count": doc["completeness"]["included_row_count"]})]
            # Phase 1's narrative summary is a paraphrase: DERIVED CONTEXT, never primary.
            summary = str((self.p1.tables.get(unit_id) or {}).get("summary") or "")
            if summary:
                pkt.derived = [EvidenceItem(
                    item_id=f"{unit_id}#phase1_narrative_summary", text=summary,
                    kind="phase1_narrative_summary")]
            pkt.metadata.update({
                "table_id": unit_id,
                "resolved_header": doc["column_order"],
                "header_resolution_status": doc["header_resolution_status"],
                "source_row_count": doc["source_row_count"],
                "included_row_count": doc["completeness"]["included_row_count"],
                "table_completeness": doc["completeness"],
                "row_delivery": "complete_table_every_row_in_source_order",
            })
        if node.canonical_type == "figure":
            doc = self.complete_figure(unit_id)
            pkt.primary = [structured_item(
                unit_id, doc, kind="figure",
                extra={"complete_figure_record": True,
                       "detailed_description_chars": doc["detailed_description_chars"]})]
            short = str((self.p1.figures.get(unit_id) or {}).get("summary_short") or "")
            if short:
                pkt.derived = [EvidenceItem(
                    item_id=f"{unit_id}#phase1_short_summary", text=short,
                    kind="phase1_narrative_summary")]
            pkt.metadata.update({
                "figure_id": unit_id,
                "detailed_description_present": doc["detailed_description_present"],
                "figure_record_completeness": {
                    "detailed_description_cropped": False,
                    "caption_cropped": False,
                    "replaced_by_short_summary": False,
                    "associated_source_blocks": len(
                        doc["associated_source_text_by_block"]),
                    "linked_requirement_ids": len(doc["linked_requirement_ids"]),
                },
            })
        pkt.neighbours = (self._same_section_neighbours(
            section_id, (f.get("block_ids") or [unit_id]))
            + self._parent_section_neighbour(section_id))
        return pkt


    # --- F2b · section_prose (Package E §5.3) -----------------------------
    def section_prose(self, section_id: str) -> EvidencePacket:
        """The COMPLETE ordinary prose of one section, in source order, as one packet.

        Three things this does that a per-unit call cannot:

        * it reads the section's prose as one discourse, so a "this" whose antecedent is
          two paragraphs back resolves;
        * it puts a compact STRUCTURAL MARKER at the exact position of every requirement,
          table, figure, NOTE or EXAMPLE that interrupted the prose, so the model knows
          the text is discontinuous there instead of silently reading across the gap;
        * it never duplicates the body of an independently enriched record (§5.3). A
          marker is a position, not evidence, and the grounding validator only ever sees
          the prose.
        """
        units = self.prose_units_by_section.get(str(section_id)) or []
        if not units:
            raise PacketError(f"section {section_id!r} has no ordinary prose to enrich")
        markers = self._structural_markers(section_id, units)
        pieces: list[str] = []
        for u in units:
            for m in markers:
                if m["before_source_unit_id"] == u["source_unit_id"]:
                    pieces.append(m["marker"])
            pieces.append(f'[{u["source_unit_id"]}]\n{u["text"]}')
        for m in markers:
            if m["before_source_unit_id"] is None:
                pieces.append(m["marker"])
        body = "\n\n".join(pieces)
        sec = self.p1.section_of(section_id)
        parent_id = f'section:{sec.get("parent_clause_id")}' if sec.get(
            "parent_clause_id") else None
        gp = self.p1.section_of(parent_id) if parent_id else {}
        grandparent_id = (f'section:{gp.get("parent_clause_id")}'
                          if gp.get("parent_clause_id") else None)
        pkt = EvidencePacket(
            unit_id=str(section_id), unit_type="section", family="section_prose",
            metadata={
                "unit_id": str(section_id),
                **self._section_meta(section_id),
                "parent_section_title": self.p1.section_title(parent_id),
                "grandparent_section_title": self.p1.section_title(grandparent_id),
                "discourse_role": "ordinary_prose",
                # Package F: ordinary prose is INFORMATIVE. The validator reads this to
                # decide which modalities an assertion extracted here may carry, so a
                # section-prose assertion can describe what the section says and can never
                # become an obligation.
                "authority_class": authority_class_for("ordinary_prose"),
                "input_schema": "section_prose",
                "source_unit_ids": [u["source_unit_id"] for u in units],
                "source_unit_count": len(units),
                "block_ids": [b for u in units for b in (u.get("block_ids") or [])],
                "structural_markers": markers,
                "structural_marker_note": (
                    "a marker is a POSITION, not evidence: the record it names is "
                    "enriched by its own family against its own complete record, and a "
                    "marker can never be quoted"),
                "modes": sorted({m for u in units
                                 for m in (self._unit_modes(u) or [])}),
            },
            primary=[EvidenceItem(item_id=str(section_id), text=body,
                                  kind="section_prose",
                                  extra={"source_unit_ids":
                                         [u["source_unit_id"] for u in units]})],
        )
        pkt.neighbours = self._parent_section_neighbour(section_id)
        return pkt

    def _unit_modes(self, unit: dict[str, Any]) -> list[str]:
        node = self.store.nodes.get(unit["source_unit_id"])
        return list((getattr(node, "metadata_facets", None) or {}).get("modes") or [])

    def _structural_markers(self, section_id: str,
                            units: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """One compact marker per typed record that INTERRUPTS this section's prose.

        Position is derived from the block stream, not guessed: a marker sits before the
        first prose unit whose earliest block comes after it. Package D measured which
        marker types this corpus actually produces -- requirement_body 145, heading 130,
        caption 41, figure_description 41, note 25, example 6, and `definition` **0**.
        A marker type the corpus never emits is not built.
        """
        first_block = {u["source_unit_id"]: (u.get("block_ids") or [None])[0]
                       for u in units}
        order = self.block_order
        out: list[dict[str, Any]] = []
        lo = min((order.get(b, 0) for b in first_block.values() if b), default=0)
        hi = max((order.get(b, 0) for u in units for b in (u.get("block_ids") or [])),
                 default=0)
        for bid, pos in sorted(self.interrupting_blocks_by_section.get(
                str(section_id), []), key=lambda x: x[1]):
            if not (lo < pos < hi):
                continue
            label = self._marker_label(bid)
            if label is None:
                continue
            nxt = None
            for u in units:
                fb = first_block.get(u["source_unit_id"])
                if fb is not None and order.get(fb, 0) > pos:
                    nxt = u["source_unit_id"]
                    break
            out.append({"marker": label, "block_id": bid, "source_position": pos,
                        "before_source_unit_id": nxt})
        return out

    def _marker_label(self, block_id: str) -> Optional[str]:
        b = self.p1.blocks.get(str(block_id)) or {}
        role = str(b.get("discourse_role") or "")
        defs = list(b.get("requirement_defs") or [])
        if defs:
            return f"<<requirement {' '.join(sorted(defs))}>>"
        if role == "note":
            return "<<note>>"
        if role == "example":
            return "<<example>>"
        if role == "table":
            return "<<table>>"
        if role == "caption":
            return "<<caption>>"
        if str(b.get("block_label")) == "image_description":
            return "<<figure description>>"
        if role == "normative":
            return "<<requirement body continuation>>"
        return None

    # --- F3 --------------------------------------------------------------
    def field_semantics(self, field_node_id: str) -> EvidencePacket:
        node = self.store.nodes.get(field_node_id)
        if node is None or node.canonical_type != "field":
            raise PacketError(f"{field_node_id!r} is not a field node")
        f = node.metadata_facets or {}
        table = self.p1.tables.get(str(f.get("table_id"))) or {}
        pkt = EvidencePacket(
            unit_id=field_node_id, unit_type="field", family="field_semantics",
            metadata={
                "unit_id": field_node_id, "owner_node_id": f.get("owner_node_id"),
                "owner_name": f.get("owner_name"), "field_name": f.get("field_name"),
                "field_name_verbatim": f.get("field_name_verbatim"),
                "field_name_status": f.get("field_name_status"),
                "table_id": f.get("table_id"),
                "table_caption": table.get("caption"),
                "resolved_header": f.get("type_cell") and (table.get("header_keys") or []),
                "header_resolution_status": f.get("header_resolution_status"),
                "header_source": f.get("header_source"),
                "row_index": f.get("row_index"),
                **self._section_meta(f.get("section_id")),
                "parsed_type_cell": f.get("type_cell"),
                "declared_kind": f.get("declared_kind"),
                "type_name": f.get("type_name"),
                "is_enumeration": f.get("is_enumeration"),
                "modes": f.get("modes") or []},
            primary=[EvidenceItem(
                item_id=f"{f.get('source_artifact_id')}#semantics",
                text=node.source_text or "", kind="target_row_semantics",
                extra={"evidence_category": "target_row_semantics",
                       "can_ground_a_claim_about_this_field": True})],
        )
        # The target row's OWN Type cell and its other cells are authoritative evidence
        # about this field, and version 1 shipped them as structured metadata only — so a
        # `references_type` the instruction explicitly invited could not ground and 27 of
        # 30 field packets failed. They travel as separately LABELLED linked evidence now:
        # widening the groundable text into one blob would have let a sibling row ground a
        # claim about the target, which is the error this family exists to avoid.
        type_raw = (f.get("type_cell") or {}).get("raw")
        if type_raw:
            pkt.linked.append(EvidenceItem(
                item_id=f"{f.get('source_artifact_id')}#type",
                text=str(type_raw), label="owning_table", kind="target_row_type",
                extra={"evidence_category": "target_row_type",
                       "can_ground_a_claim_about_this_field": True,
                       "note": "the TARGET row's own Type cell, verbatim"}))
        other = {k: v for k, v in (self._target_row_cells(f) or {}).items()
                 if k not in ("Semantics", "Type") and str(v or "").strip()}
        if other:
            pkt.linked.append(EvidenceItem(
                item_id=f"{f.get('source_artifact_id')}#other_cells",
                text="\n".join(f"{k}: {v}" for k, v in sorted(other.items())),
                label="owning_table", kind="target_row_other_cells",
                extra={"evidence_category": "target_row_other_cells",
                       "can_ground_a_claim_about_this_field": True,
                       "note": "other cells of the TARGET row only"}))
        pkt.metadata["authoritative_evidence_categories"] = {
            "target_row_semantics": "PRIMARY EVIDENCE — the target row's Semantics cell",
            "target_row_type": "LINKED — the target row's own Type cell, verbatim",
            "target_row_other_cells": "LINKED — other cells of the target row",
            "owning_table_caption": ("NEIGHBOURING — caption and resolved header; explains "
                                     "the columns, says nothing about this row"),
            "deterministic_type_metadata": ("METADATA — what Phase 2 already parsed; not "
                                            "quotable and not a claim about this row"),
            "linked_normative_evidence": "LINKED — an explicitly linked requirement/annex",
        }
        pkt.metadata["categories_that_can_ground_a_claim"] = list(
            FIELD_GROUNDABLE_CATEGORIES)
        # The COMPLETE owning table as supporting context, with the target row marked.
        # Pass 1 excluded sibling rows to avoid wrong-ownership errors; that also removed
        # the only thing that gives `value1 | value2` a meaning. The risk is now controlled
        # by NAMING the target row in the record and in the metadata, which is checkable,
        # instead of by withholding the columns.
        table_id = str(f.get("table_id") or "")
        target_row_id = row_id_for(table_id, {"row_index": f.get("row_index")})
        pkt.metadata["target_row_id"] = target_row_id
        pkt.metadata["target_row_index"] = f.get("row_index")
        if table:
            doc = mark_target_row(self.complete_table(table_id), target_row_id)
            pkt.metadata["owning_table_is_complete"] = True
            pkt.metadata["owning_table_completeness"] = doc["completeness"]
            pkt.neighbours = [structured_item(
                table_id, doc, kind="complete_owning_table", label="owning_table",
                extra={"same_section": True, "complete_table": True,
                       "target_row_id": target_row_id,
                       "extract_for_this_row_only": target_row_id})]
        else:
            pkt.metadata["owning_table_is_complete"] = False
        return pkt

    def _target_row_cells(self, facets: dict[str, Any]) -> dict[str, Any]:
        """The TARGET row's own cells — never a sibling's."""
        table = self.p1.tables.get(str(facets.get("table_id"))) or {}
        idx = facets.get("row_index")
        for r in (table.get("rows") or []):
            if r.get("row_index") == idx:
                return dict(r.get("cells_by_header") or {})
        return {}

    # --- F4 --------------------------------------------------------------
    def transition_semantics(self, transition_id: str) -> EvidencePacket:
        node = self.store.nodes.get(transition_id)
        if node is None or node.canonical_type != "transition":
            raise PacketError(f"{transition_id!r} is not a transition node")
        f = node.metadata_facets or {}
        evcc, secc = list(f.get("evcc_refs") or []), list(f.get("secc_refs") or [])
        pkt = EvidencePacket(
            unit_id=transition_id, unit_type="transition",
            family="transition_semantics",
            metadata={
                "unit_id": transition_id, "mode": f.get("mode"),
                "fsm_id": f.get("fsm_id"), "local_id": f.get("local_id"),
                "from_state_label": f.get("from_state_label"),
                "to_state_label": f.get("to_state_label"),
                "is_self_loop": f.get("is_self_loop"),
                "sibling_transition_ids": f.get("sibling_transition_ids") or [],
                "sibling_fanout": f.get("sibling_fanout"),
                "is_entry": bool((self.store.nodes.get(str(f.get("to_state")))
                                  or node).metadata_facets.get("is_entry")),
                "is_exit": bool((self.store.nodes.get(str(f.get("to_state")))
                                 or node).metadata_facets.get("is_exit")),
                "evcc_refs": evcc, "secc_refs": secc,
                "deterministic_branch_kind": f.get("branch_kind"),
                "unresolved_references": [
                    u.get("token") for u in self.result.unresolved
                    if u.get("kind") == "fsm_requirement_reference"
                    and u.get("owner_id") == transition_id],
                "source_artifact_kind": "fsm_json"},
            primary=[EvidenceItem(
                item_id=transition_id,
                text=json.dumps({
                    "mode": f.get("mode"), "fsm_id": f.get("fsm_id"),
                    "transition_local_id": f.get("local_id"),
                    "from_state": f.get("from_state_label"),
                    "to_state": f.get("to_state_label"),
                    "is_self_loop": f.get("is_self_loop"),
                    "note": f.get("note")}, sort_keys=True, indent=1),
                kind="fsm_transition")],
        )
        # COMPLETE bodies, actor-labelled by WHICH reference list named them.
        linked: list[EvidenceItem] = []
        for token, actor in ([(t, "EVCC") for t in evcc] + [(t, "SECC") for t in secc]):
            body = self.p1.requirement_body(token)
            if not body:
                continue
            linked.append(EvidenceItem(
                item_id=f"requirement:{token}", text=body,
                label="referenced_requirement", kind="normative_unit",
                extra={"requirement_id": token,
                        "actor_whose_ref_list_named_it": actor,
                        "complete_body": True,
                        "note": "the ref list attributes governance to this actor; it is "
                                "NOT a sender or receiver field"}))
        pkt.linked = sorted(linked, key=lambda i: i.item_id)
        siblings = [t for t in (f.get("sibling_transition_ids") or [])]
        # The sibling list is the COMPLETE outgoing set from `from_state`, which includes
        # the transition under judgement. It is marked, so the model is never left to work
        # out which row is the one it was asked about.
        pkt.fsm = [EvidenceItem(
            item_id=f"{transition_id}#siblings",
            text=json.dumps({
                "all_outgoing_transitions_from_this_state": [
                    {"transition_id": s,
                     "to_state": (self.store.nodes[s].metadata_facets or {})
                     .get("to_state_label"),
                     "is_this_transition": s == transition_id}
                    for s in siblings if s in self.store.nodes],
                "outgoing_fanout_including_this_transition": len(siblings),
                "this_transition_is_one_of_several_exits": len(siblings) > 1,
                "a_single_outgoing_transition_is_not_a_branch": len(siblings) == 1},
                sort_keys=True, indent=1),
            kind="fsm_sibling_fanout")]
        return pkt

    def parallel_feature_semantics(self, stage_id: str,
                                    feature_index: int = 0) -> EvidencePacket:
        card = self.stage_by_id.get(stage_id)
        if card is None or not card.parallel_features:
            raise PacketError(f"{stage_id!r} has no parallel feature record")
        pf = card.parallel_features[feature_index]
        pkt = EvidencePacket(
            unit_id=pf["feature_id"], unit_type="parallel_feature",
            family="transition_semantics",
            metadata={
                "unit_id": pf["feature_id"], "mode": card.mode, "fsm_id": card.fsm_id,
                "local_id": pf["local_id"],
                "from_state_label": pf["may_start_after"],
                "to_state_label": pf["may_start_after"],
                "is_self_loop": False, "sibling_transition_ids": [],
                "is_entry": False, "is_exit": False,
                "evcc_refs": pf["evcc_refs"], "secc_refs": pf["secc_refs"],
                "record_kind": "optional_parallel_feature",
                "is_transition": False,
                "services": pf["services"],
                "source_artifact_kind": "fsm_json"},
            primary=[EvidenceItem(
                item_id=pf["feature_id"],
                text=json.dumps(pf, sort_keys=True, indent=1),
                kind="fsm_parallel_feature")],
        )
        pkt.linked = self._referenced_requirements(
            list(pf["evcc_refs"]) + list(pf["secc_refs"]), full_body=True)
        for it in pkt.linked:
            it.label = "referenced_requirement"
        pkt.fsm = [EvidenceItem(
            item_id=f"{pf['feature_id']}#topology",
            text=json.dumps({
                "record_kind": "optional_parallel_feature",
                "has_from_or_to_state": False,
                "may_start_after_state": pf["may_start_after"],
                "note": pf.get("note"),
                "is_not_a_sequential_transition": True}, sort_keys=True, indent=1),
            kind="fsm_parallel_feature_topology")]
        return pkt

    # --- F5 --------------------------------------------------------------
    def applicability_cue(self, unit_id: str) -> EvidencePacket:
        node = self.store.nodes.get(unit_id)
        if node is None:
            raise PacketError(f"unknown unit {unit_id!r}")
        f = node.metadata_facets or {}
        # THE INVARIANT: a dimension may only be ASKED ABOUT if this family's response
        # schema can represent an answer to it.
        #
        # `mode` failed that, and the architecture had already decided why. It is declared
        # OPEN in `APPLICABILITY_DIMENSION_DOMAIN` (`"mode": None`, "the authoritative FSM
        # input decides what a mode token is"), so there is no enumerable value list to
        # offer a model; and it is the sole member of `DETERMINISTIC_AUTHORITY_DIMENSIONS`,
        # "a Pass-2 proposal may not overwrite one of these". `APPLICABILITY_DIMENSION_
        # VALUES` is therefore right to exclude it — but the prompt still listed `mode`
        # under `unresolved_dimensions` and then, three lines later, omitted it from
        # `allowed_values_per_dimension` because it has no values to give. The model was
        # asked to resolve a dimension it was given no vocabulary for and whose every
        # possible answer the schema rejects. That is not a model failure.
        #
        # Withheld dimensions are RECORDED, not silently dropped: `withheld_dimensions`
        # says which and why, so the prompt states its own scope honestly and a reader of
        # the packet can see that `mode` was deliberately not asked rather than forgotten.
        askable, withheld = [], []
        for d in node.applicability:
            if d.resolution_status not in ("unknown", "not_applicable"):
                continue
            if d.dimension in DETERMINISTIC_AUTHORITY_DIMENSIONS:
                withheld.append({"dimension": d.dimension,
                                 "reason": "deterministic_authority_never_inferred"})
            elif d.dimension not in APPLICABILITY_DIMENSION_VALUES:
                withheld.append({"dimension": d.dimension,
                                 "reason": "open_domain_no_enumerable_values_to_offer"})
            else:
                askable.append(d.dimension)
        unresolved = askable
        resolved = {d.dimension: d.effective_value for d in node.applicability
                    if d.resolution_status not in ("unknown", "not_applicable")}
        section_id = f.get("section_id")
        pkt = EvidencePacket(
            unit_id=unit_id, unit_type=node.canonical_type, family="applicability_cue",
            metadata={"unit_id": unit_id, "unit_type": node.canonical_type,
                      **self._section_meta(section_id),
                      "unresolved_dimensions": unresolved,
                      "already_resolved_dimensions": resolved,
                      "withheld_dimensions": withheld,
                      "allowed_values_per_dimension": {
                          d: list(v) for d, v in
                          sorted(APPLICABILITY_DIMENSION_VALUES.items())
                          if d in unresolved},
                      "deterministic_sources_already_tried": [
                          "local_text", "section_title", "linked_table", "fsm",
                          "ancestor_title"]},
            primary=[EvidenceItem(item_id=unit_id, text=node.source_text or "",
                                   kind="passage")],
        )
        pkt.neighbours = self._parent_section_neighbour(section_id)
        return pkt

    # --- F6 --------------------------------------------------------------
    def relation_generate(self, unit_id: str) -> EvidencePacket:
        node = self.store.nodes.get(unit_id)
        if node is None:
            raise PacketError(f"unknown unit {unit_id!r}")
        candidates = self._candidates_for(unit_id)
        pkt = EvidencePacket(
            unit_id=unit_id, unit_type=node.canonical_type,
            family="relation_generate",
            metadata={"unit_id": unit_id, "unit_type": node.canonical_type,
                      "src_node_id": unit_id,
                      **self._section_meta((node.metadata_facets or {}).get("section_id")),
                      "candidate_count": len(candidates),
                      "legal_relation_endpoint_types": {
                          n: {"src_types": list(RELATIONS[n].src_types),
                              "dst_types": list(RELATIONS[n].dst_types)}
                          for n in LLM_ELIGIBLE_RELATIONS},
                      "candidate_sources": [
                          "verbatim_mentions_in_the_body",
                          "phase1_requirement_refs", "phase1_clause_reference_targets",
                          "fsm_transitions_that_reference_this_requirement",
                          "fields_of_any_message_the_body_names"]},
            primary=[EvidenceItem(item_id=unit_id, text=node.source_text or "",
                                   kind="normative_unit")],
        )
        pkt.candidates = candidates
        pkt.metadata["candidates_dropped_as_unreachable"] = list(
            getattr(self, "last_dropped_candidates", []))
        # verbatim mentions that resolved to NO canonical entity are preserved explicitly,
        # so an absent correct candidate stays visible as a candidate-construction failure
        pkt.metadata["unresolved_verbatim_mentions"] = self._unresolved_mentions(unit_id)
        if node.canonical_type == "requirement":
            rid = unit_id.split(":", 1)[1]
            pkt.fsm = self._fsm_context_for_requirement(rid)
            cited = sorted({e.dst.split(":", 1)[1] for e in self.store.edges.values()
                            if e.src == unit_id and e.relation == "CITES"
                            and e.dst.startswith("requirement:")})
            pkt.linked = self._referenced_requirements(cited, full_body=False)
        return pkt

    def _candidates_for(self, unit_id: str) -> list[dict[str, Any]]:
        """Candidates from mentions + Phase 1 refs + FSM refs + message fields.

        The measured blocker in the prior round was candidate assembly, not relation
        typing, so this deliberately over-collects and lets the budget trim it.
        """
        out: dict[str, dict[str, Any]] = {}

        def add(nid: str, how_found: str) -> None:
            # The key is `how_this_candidate_was_found`, not `why`. `why` reads as a reason
            # the relation EXISTS, which is exactly the inference the candidate list must
            # not invite: appearing in this list is a routing fact, never evidence.
            n = self.store.nodes.get(nid)
            if n is None or nid == unit_id:
                return
            entry = out.setdefault(nid, {"id": nid, "type": n.canonical_type,
                                         "name": n.name,
                                         "how_this_candidate_was_found": []})
            if how_found not in entry["how_this_candidate_was_found"]:
                entry["how_this_candidate_was_found"].append(how_found)

        for e in self.store.edges.values():
            if e.src == unit_id:
                if e.relation == "MENTIONS":
                    add(e.dst, "verbatim_mention_in_body")
                elif e.relation == "CITES":
                    add(e.dst, "phase1_citation_target")
                elif e.relation == "GOVERNS":
                    add(e.dst, "fsm_governance_target")
                elif e.relation == "BELONGS_TO_STAGE":
                    add(e.dst, "stage_membership")
            elif e.dst == unit_id and e.relation == "MENTIONS":
                add(e.src, "mentioned_by")
        # A verbatim mention scan over the unit's own body. Version 1 restricted the scan
        # to five node types and matched on `n.name`, which missed every timer — timer
        # nodes are named by id, so `V2G_EVCC_Sequence_Performance_Timeout` was quoted in a
        # requirement body, was a canonical node, and never became a candidate. Responders
        # declared the gap 15 times rather than aiming USES_TIMER at a near-miss id, which
        # is the right behaviour and also a measured candidate-assembly defect.
        body = (self.store.nodes[unit_id].source_text or "")
        from .prompts import verify_token
        for nid, n in self.store.nodes.items():
            if n.canonical_type not in CANDIDATE_ELIGIBLE_TYPES:
                continue
            for surface in {n.name, nid.split(":", 1)[1] if ":" in nid else None}:
                if surface and len(str(surface)) >= 4 and verify_token(str(surface), body):
                    add(nid, "verbatim_mention_in_body")
                    break
        # the fields of any message the body names
        for nid in list(out):
            if out[nid]["type"] != "message":
                continue
            for e in self.store.edges.values():
                if e.src == nid and e.relation == "HAS_FIELD":
                    add(e.dst, "field_of_a_message_named_in_the_body")
        # Closed-world validation is NOT relaxed: an entity type that no legal relation
        # accepts as a target is dropped, with the reason recorded. Version 1 offered
        # `response_code:FAILED` as a candidate for a requirement source although no
        # relation permits (requirement, response_code) — an unreachable candidate is an
        # invitation to emit an illegal edge, and a responder said so.
        src_type = self.store.nodes[unit_id].canonical_type
        legal_dst_types = {t for name in LLM_ELIGIBLE_RELATIONS
                           for t in RELATIONS[name].dst_types
                           if src_type in RELATIONS[name].src_types}
        kept, dropped = [], []
        for k in sorted(out):
            c = out[k]
            if c["type"] in legal_dst_types:
                kept.append(c)
            else:
                dropped.append({"id": c["id"], "type": c["type"],
                                "reason": "no_legal_relation_accepts_this_endpoint_pair"})
        self.last_dropped_candidates = dropped
        return kept

    def _unresolved_mentions(self, unit_id: str) -> list[str]:
        """Verbatim entity-shaped tokens in the body that resolve to no canonical node."""
        import re as _re
        body = (self.store.nodes[unit_id].source_text or "")
        known = {n.name for n in self.store.nodes.values() if n.name}
        known |= {k.split(":", 1)[1] for k in self.store.nodes if ":" in k}
        out: set[str] = set()
        for tok in _re.findall(r"\b(?:V2G_[A-Za-z0-9_]+|[A-Za-z][A-Za-z0-9_]*(?:Req|Res))\b",
                               body):
            if tok not in known:
                out.add(tok)
        return sorted(out)

    # --- F7 --------------------------------------------------------------
    def relation_verify(self, src: str, relation: str, dst: str, *,
                        evidence_quote: str, source_passage_id: str) -> EvidencePacket:
        sn, dn = self.store.nodes.get(src), self.store.nodes.get(dst)
        if sn is None or dn is None:
            raise PacketError(f"verification needs two existing endpoints: {src}, {dst}")
        spec = RELATIONS.get(relation)
        passage = self.store.nodes.get(source_passage_id)
        passage_text = (passage.source_text if passage else "") or ""
        # A verification packet whose source passage does not resolve to real text is
        # STRUCTURALLY unverifiable: the verifier is asked whether a quote occurs verbatim
        # in a passage it was never given, and can only answer `insufficient`. That is a
        # FALSE rejection — the edge is refused for a packet-construction reason, not an
        # evidence reason — and at corpus scale it would quietly suppress true edges while
        # looking like healthy verifier strictness.
        #
        # This is not hypothetical. 2,310 of 15,533 edge-evidence occurrences (14.9%) cite
        # a `source_unit_id` that resolves to no node or to a node with empty
        # `source_text`, because FSM-derived edges carry topology as their evidence rather
        # than prose. Two of those relations — GOVERNS and USES_TIMER — are LLM-eligible,
        # so the path is reachable in a real run.
        passage_resolved = bool(passage is not None and passage_text.strip())
        pkt = EvidencePacket(
            unit_id=f"{src}|{relation}|{dst}", unit_type="relation_candidate",
            family="relation_verify",
            metadata={"unit_id": f"{src}|{relation}|{dst}",
                      "src_node_id": src, "src_type": sn.canonical_type,
                      "src_name": sn.name,
                      "dst_node_id": dst, "dst_type": dn.canonical_type,
                      "dst_name": dn.name, "relation": relation,
                      "relation_reads_as": f"{sn.name} {relation} {dn.name}",
                      "legal_endpoint_types": (
                          {"src_types": list(spec.src_types),
                           "dst_types": list(spec.dst_types)} if spec else {}),
                      "source_passage_id": source_passage_id,
                      "source_passage_resolved": passage_resolved,
                      "proposed_evidence_quote": evidence_quote,
                      "generation_reasoning_withheld": True},
            primary=[EvidenceItem(
                item_id=source_passage_id, text=passage_text, kind="source_passage")],
        )
        if not passage_resolved:
            pkt.status = "primary_evidence_empty"
            pkt.metadata["source_passage_unresolved_reason"] = (
                f"source_passage_id={source_passage_id!r} "
                + ("is not a node in the graph" if passage is None
                   else "resolves to a node whose source_text is empty (typically an "
                        "FSM-derived node, whose evidence is topology rather than prose)")
                + ". The verifier cannot confirm a verbatim quote against a passage it "
                  "was not given, so this call is skipped rather than spent on a verdict "
                  "that could only be `insufficient`.")
        return pkt

    # --- F8 --------------------------------------------------------------
    _NARRATIVE_SLOTS = ("summary", "purpose", "normal_path", "error_paths", "guards",
                        "actions", "entry_conditions", "exit_conditions")

    def stage_narrative(self, stage_id: str) -> EvidencePacket:
        card = self.stage_by_id.get(stage_id)
        if card is None:
            raise PacketError(f"unknown stage {stage_id!r}")
        record = card.to_dict()
        for k in self._NARRATIVE_SLOTS:
            record.pop(k, None)
        # The field inventory is REGROUPED by owning message, not shortened. Every id
        # stays in the record, because `referenced_ids` is checked for closure against
        # exactly what was supplied — a summarised record would make a correct narrative
        # look ungrounded.
        grouped = group_field_ids_by_owning_message(list(card.field_ids or []))
        record.pop("field_ids", None)
        record.update(grouped)
        pkt = EvidencePacket(
            unit_id=stage_id, unit_type="stage", family="stage_narrative",
            metadata={"unit_id": stage_id, "record_kind": "stage",
                      "input_schema": "stage_card",
                      "stage_id": stage_id, "mode": card.mode,
                      "fsm_id": card.fsm_id, "state_label": card.state_label,
                      "message_ids": card.message_ids,
                      "actor_roles": card.actor_roles,
                      "governing_requirement_ids": card.governing_requirement_ids,
                      "entry_transition_ids": card.entry_transition_ids,
                      "exit_transition_ids": card.exit_transition_ids,
                      "timer_ids": card.timer_ids,
                      "response_code_ids": card.response_code_ids,
                      "predecessor_stage_ids": card.predecessor_stage_ids,
                      "successor_stage_ids": card.successor_stage_ids,
                      "fields_by_owning_message": grouped["fields_by_owning_message"],
                      "field_id_total": grouped["field_id_total"],
                      "all_field_ids_present": grouped["all_field_ids_present"],
                      "coverage_gaps": card.coverage_gaps,
                      "authority": "derived_model_abstraction",
                      "output_view": "routing_text (never source_text)"},
            primary=[structured_item(stage_id, record, kind="stage_card")],
        )
        return pkt

    def mode_route_narrative(self, route_id: str) -> EvidencePacket:
        """The family's SECOND declared input shape.

        Pass 1 rendered a mode-route record through the stage family and the system prompt
        still said "one stage card", so the model was told its input was something it was
        not. A route has no state label, no messages and no entry/exit transition — it
        has an ordered list of stages and an `order_status` that may say the order is
        breadth-first because the FSM contains cycles. That is a different narrative, and
        it now has its own declared schema and its own required metadata.
        """
        rec = next((r.to_dict() for r in self.result.mode_routes
                    if r.route_id == route_id), None)
        if rec is None:
            raise PacketError(f"unknown mode route {route_id!r}")
        record = {k: v for k, v in rec.items() if k not in self._NARRATIVE_SLOTS}
        pkt = EvidencePacket(
            unit_id=route_id, unit_type="mode_route", family="stage_narrative",
            metadata={"unit_id": route_id, "record_kind": "mode_route",
                      "input_schema": "mode_route_record",
                      "route_id": route_id, "title": rec.get("title"),
                      "mode": rec.get("mode"), "fsm_id": rec.get("fsm_id"),
                      "kind": rec.get("kind"),
                      "stage_ids": rec.get("stage_ids") or [],
                      "entry_stage": rec.get("entry_stage"),
                      "exit_stage": rec.get("exit_stage"),
                      "order_status": rec.get("order_status"),
                      "sequence_order": rec.get("sequence_order") or [],
                      "actors": rec.get("actors") or [],
                      "shared_labels": rec.get("shared_labels") or [],
                      "coverage_gaps": rec.get("coverage_gaps") or [],
                      "authority": "derived_model_abstraction",
                      "output_view": "routing_text (never source_text)"},
            primary=[structured_item(route_id, record, kind="mode_route_record")],
        )
        return pkt


    # =====================================================================
    # PACKAGE F — the source-family semantic enrichment builders
    # =====================================================================
    # Every one of these produces the SAME packet shape as its pre-F counterpart for the
    # same unit: same primary evidence, same neighbour selection, same metadata keys plus
    # the two Package F adds (`authority_class`, `source_unit_id`). That is deliberate.
    # `requirement_assertions` and `requirement_semantics` read the same normative unit,
    # and if their packets differed one could "find" a condition the other could not for a
    # reason that has nothing to do with the decomposition.

    def _source_unit_packet(self, unit_id: str, family: str, *,
                            expected_roles: tuple[str, ...]) -> EvidencePacket:
        """The common body of the three families that close ``EXPLICITLY_UNSUPPORTED``.

        The ROLE CHECK is the point. A note packet built for a definition entry would carry
        the note family's non-normativity warning against definitional material and stamp
        the wrong authority class, and nothing downstream would notice — the text is prose
        either way. Refusing here makes the family/role pairing a checked fact.
        """
        unit = self.p1.source_units.get(unit_id)
        if unit is None:
            raise PacketError(
                f"unknown source unit {unit_id!r}; a Package F source-family packet is "
                f"built from `source_units.jsonl`, never from the graph node's rendered "
                f"text")
        role = str(unit.get("discourse_role") or "")
        if role not in expected_roles:
            raise PacketError(
                f"{family} was asked for {unit_id!r}, whose discourse_role is {role!r}; "
                f"this family handles {list(expected_roles)}. A family carries its role's "
                f"authority rules, so building it for another role would apply the wrong "
                f"ones silently")
        section_id = unit.get("section_id")
        node = self.store.nodes.get(unit_id)
        facets = (getattr(node, "metadata_facets", None) or {}) if node else {}
        pkt = EvidencePacket(
            unit_id=unit_id, unit_type="source_unit", family=family,
            metadata={
                "unit_id": unit_id, "source_unit_id": unit_id,
                **self._section_meta(section_id),
                "discourse_role": role,
                "authority_class": authority_class_for(role),
                "authority_rule": (
                    "every item extracted from this unit inherits this authority class; "
                    "`open_semantics.AUTHORITY_MODALITY_DOMAIN` decides which modalities "
                    "are admissible under it, and the validator enforces that after the "
                    "call"),
                "input_schema": role,
                "block_ids": list(unit.get("block_ids") or []),
                "source_order": unit.get("source_order"),
                "citable": unit.get("citable"),
                "authority_status": unit.get("authority_status"),
                "merge_operation": unit.get("merge_operation"),
                "split_operation": unit.get("split_operation"),
                "part_index": unit.get("part_index"),
                "part_count": unit.get("part_count"),
                "modes": facets.get("modes") or [],
                "deterministic_applicability": {
                    d.dimension: {"value": d.effective_value,
                                  "status": d.resolution_status}
                    for d in (getattr(node, "applicability", None) or [])},
            },
            primary=[EvidenceItem(item_id=unit_id, text=str(unit.get("text") or ""),
                                  kind=role,
                                  extra={"source_unit_id": unit_id,
                                         "discourse_role": role})],
        )
        pkt.neighbours = (self._same_section_neighbours(
            section_id, unit.get("block_ids") or [])
            + self._parent_section_neighbour(section_id))
        return pkt

    # --- F9 ---------------------------------------------------------------
    def definition_semantics(self, unit_id: str) -> EvidencePacket:
        pkt = self._source_unit_packet(unit_id, "definition_semantics",
                                       expected_roles=("definition_entry",))
        unit = self.p1.source_units[unit_id]
        # Phase 1 owns the term, the alias links and the DECLARED structural anomalies.
        # They travel as metadata so the model restates none of them and — for the six
        # entries Phase 1 flags — knows the gap it is looking at is a source defect rather
        # than something to reconstruct.
        section_id = str(unit.get("section_id") or "")
        clause = section_id.split(":", 1)[-1]
        definition = next(
            (d for d in self.p1.definitions.values()
             if str(d.get("clause_id") or d.get("definition_id") or "") in
             (clause, section_id) or str(d.get("section_id") or "") == section_id), {})
        pkt.metadata.update({
            "term_surface": definition.get("term") or self.p1.section_title(section_id),
            "declared_definition_status": {
                "definition_status": definition.get("definition_status"),
                "definiens_status": definition.get("definiens_status"),
                "entry_boundary_status": definition.get("entry_boundary_status"),
                "term_status": definition.get("term_status"),
            },
            "declared_aliases": list(definition.get("aliases") or []),
            "phase1_owns_these_and_they_are_not_findings": [
                "term", "definiens span", "clause number", "alias links",
                "declared OCR anomaly"],
        })
        return pkt

    # --- F10 --------------------------------------------------------------
    def note_semantics(self, unit_id: str) -> EvidencePacket:
        pkt = self._source_unit_packet(unit_id, "note_semantics",
                                       expected_roles=("note", "note_unresolved"))
        unit = self.p1.source_units[unit_id]
        role = str(unit.get("discourse_role"))
        # WHAT THIS NOTE ANNOTATES, from Phase 1's own decision — never from adjacency.
        # Pass 2 established that only 5 of 68 blocks following a NOTE are continuations,
        # so "the requirement above" is wrong 92% of the time. When Phase 1 declared the
        # association unresolved, this stays empty and the prompt says so.
        annotates: list[str] = []
        if role == "note":
            for bid in (unit.get("block_ids") or []):
                blk = self.p1.blocks.get(str(bid)) or {}
                annotates.extend(str(r) for r in (blk.get("requirement_refs") or []))
        pkt.metadata.update({
            "annotates": sorted(set(annotates)),
            "note_association_status": (
                "unresolved" if role == "note_unresolved" else
                ("declared" if annotates else "not_named_in_the_note")),
            "note_association_rule": (
                "Phase 1 Pass 2 assigns a NOTE continuation only on positive per-pair "
                "evidence; an undecidable case becomes `note_unresolved` and belongs to "
                "neither population. Adjacency is NOT an association: 68 corpus blocks "
                "directly follow a NOTE and only 5 are continuations"),
        })
        return pkt

    # --- F11 --------------------------------------------------------------
    def example_semantics(self, unit_id: str) -> EvidencePacket:
        return self._source_unit_packet(unit_id, "example_semantics",
                                        expected_roles=("example",))

    # --- F12 --------------------------------------------------------------
    def requirement_assertions(self, requirement_id: str) -> EvidencePacket:
        """Same packet as `requirement_semantics`, re-labelled and re-stamped.

        Built by DELEGATION rather than by a parallel construction, so the two families
        provably see identical evidence. A copy would drift on the first change to
        neighbour selection, and the drift would present as a difference in what the
        decomposition found.
        """
        pkt = self.requirement_semantics(requirement_id)
        pkt.family = "requirement_assertions"
        pkt.metadata["authority_class"] = authority_class_for("normative")
        pkt.metadata["source_unit_id"] = pkt.unit_id
        pkt.metadata["deterministic_applicability"] = pkt.metadata.get(
            "applicability_cues", {})
        pkt.metadata["packet_shared_with"] = "requirement_semantics"
        pkt.metadata["packet_shared_reason"] = (
            "both families read the SAME normative unit. Identical evidence is what makes "
            "their outputs comparable: a difference in admissible context would let one "
            "family find a condition the other cannot, for a reason unrelated to the "
            "decomposition")
        return pkt

    # --- F13 --------------------------------------------------------------
    def table_semantics(self, table_id: str) -> EvidencePacket:
        doc = self.complete_table(table_id)
        table = self.p1.tables.get(str(table_id)) or {}
        section_id = table.get("section_id")
        row_ids = [str(r.get("row_id")) for r in (doc.get("rows") or [])]
        pkt = EvidencePacket(
            unit_id=str(table_id), unit_type="table", family="table_semantics",
            metadata={
                "unit_id": str(table_id), "table_id": str(table_id),
                "source_unit_id": str(table_id),
                **self._section_meta(section_id),
                "discourse_role": "table",
                "authority_class": authority_class_for("table"),
                "input_schema": "table",
                "resolved_header": doc["column_order"],
                "header_resolution_status": doc["header_resolution_status"],
                "source_row_count": doc["source_row_count"],
                "included_row_count": doc["completeness"]["included_row_count"],
                "table_completeness": doc["completeness"],
                # EVERY row id, so "name the row" is checkable and "do not sample" is
                # measurable: `rows_not_interpreted` plus `row_semantics` must cover this
                # list, and `reconciliation.table_row_coverage` checks that they do.
                "row_ids": row_ids,
                "row_delivery": "complete_table_every_row_in_source_order",
                "modes": ((self.store.nodes.get(str(table_id)) or None)
                          and (self.store.nodes[str(table_id)].metadata_facets or {}
                               ).get("modes")) or [],
            },
            primary=[structured_item(
                str(table_id), doc, kind="table",
                extra={"complete_table": True, "row_ids_count": len(row_ids),
                       "source_row_count": doc["source_row_count"],
                       "included_row_count": doc["completeness"]["included_row_count"]})],
        )
        summary = str(table.get("summary") or "")
        if summary:
            pkt.derived = [EvidenceItem(
                item_id=f"{table_id}#phase1_narrative_summary", text=summary,
                kind="phase1_narrative_summary",
                extra={"authority": "derived_paraphrase_never_citable"})]
        pkt.neighbours = (self._same_section_neighbours(
            section_id, (table.get("block_ids") or [str(table_id)]))
            + self._parent_section_neighbour(section_id))
        return pkt

    # --- F14 --------------------------------------------------------------
    def figure_semantics(self, figure_id: str) -> EvidencePacket:
        doc = self.complete_figure(figure_id)
        figure = self.p1.figures.get(str(figure_id)) or {}
        section_id = figure.get("section_id")
        pkt = EvidencePacket(
            unit_id=str(figure_id), unit_type="figure", family="figure_semantics",
            metadata={
                "unit_id": str(figure_id), "figure_id": str(figure_id),
                "source_unit_id": str(figure_id),
                **self._section_meta(section_id),
                "discourse_role": "figure",
                "authority_class": authority_class_for("caption"),
                "input_schema": "figure",
                "detailed_description_present": doc["detailed_description_present"],
                # THE AUTHORITY SPLIT, declared in the packet rather than assumed by the
                # prompt. The detailed description is PRIMARY as text — a quote must
                # resolve in it or the figure contributes nothing at all — and DERIVED as
                # authority. Those are two different questions, and every extracted item
                # says which part it came from in `evidence_part`.
                "detailed_description_authority": (
                    "derived_model_description_of_the_image_never_iso_source_text"),
                "caption_authority": "iso_source_text",
                "source_prose_authority": "iso_source_text",
                "figure_record_completeness": {
                    "detailed_description_cropped": False,
                    "caption_cropped": False,
                    "replaced_by_short_summary": False,
                    "associated_source_blocks": len(
                        doc["associated_source_text_by_block"]),
                    "linked_requirement_ids": len(doc["linked_requirement_ids"]),
                },
                "linked_requirement_ids": list(doc["linked_requirement_ids"]),
                "modes": ((self.store.nodes.get(str(figure_id)) or None)
                          and (self.store.nodes[str(figure_id)].metadata_facets or {}
                               ).get("modes")) or [],
            },
            primary=[structured_item(
                str(figure_id), doc, kind="figure",
                extra={"complete_figure_record": True,
                       "detailed_description_chars": doc["detailed_description_chars"]})],
        )
        short = str(figure.get("summary_short") or "")
        if short:
            pkt.derived = [EvidenceItem(
                item_id=f"{figure_id}#phase1_short_summary", text=short,
                kind="phase1_narrative_summary",
                extra={"authority": "derived_paraphrase_never_citable"})]
        pkt.neighbours = (self._same_section_neighbours(
            section_id, (figure.get("source_block_ids") or [str(figure_id)]))
            + self._parent_section_neighbour(section_id))
        return pkt

    # --- F15 --------------------------------------------------------------
    def fsm_semantics(self, state_id: str) -> EvidencePacket:
        node = self.store.nodes.get(state_id)
        if node is None or node.canonical_type != "state":
            raise PacketError(f"{state_id!r} is not an FSM state node")
        f = node.metadata_facets or {}
        incoming, outgoing = [], []
        for e in self.store.edges.values():
            if e.relation == "TO_STATE" and e.dst == state_id:
                incoming.append(e.src)
            elif e.relation == "FROM_STATE" and e.dst == state_id:
                outgoing.append(e.src)
        incoming, outgoing = sorted(set(incoming)), sorted(set(outgoing))

        def _t(tid: str) -> dict[str, Any]:
            tn = self.store.nodes.get(tid)
            tf = (tn.metadata_facets or {}) if tn else {}
            return {"transition_id": tid, "from_state_label": tf.get("from_state_label"),
                    "to_state_label": tf.get("to_state_label"),
                    "is_self_loop": tf.get("is_self_loop"),
                    "evcc_refs": list(tf.get("evcc_refs") or []),
                    "secc_refs": list(tf.get("secc_refs") or []),
                    "sibling_fanout": tf.get("sibling_fanout")}

        stage = next((s for s in self.result.stages
                      if getattr(s, "state_id", None) == state_id), None)
        record = {
            "state_id": state_id, "state_label": f.get("state_label"),
            "fsm_id": f.get("fsm_id"), "mode": f.get("mode"),
            "state_local_id": f.get("state_local_id"),
            "is_entry": f.get("is_entry"), "is_exit": f.get("is_exit"),
            "incoming_transitions": [_t(t) for t in incoming],
            "outgoing_transitions": [_t(t) for t in outgoing],
            "authority": "fsm_derived_deterministic_and_fixed",
            "mode_is_not_a_transfer_family": (
                "`mode` names the FSM file this state came from. `transfer_family` is a "
                "separate dimension PROJECTED from the resolved mode, and this family "
                "does not produce it"),
        }
        if stage is not None:
            record["stage_id"] = stage.stage_id
            record["stage_message_ids"] = list(getattr(stage, "message_ids", []) or [])
            record["stage_timer_ids"] = list(getattr(stage, "timer_ids", []) or [])
            record["stage_coverage_gaps"] = list(getattr(stage, "coverage_gaps", []) or [])
        gov = sorted({r for t in incoming + outgoing
                      for r in (_t(t)["evcc_refs"] + _t(t)["secc_refs"])})
        pkt = EvidencePacket(
            unit_id=state_id, unit_type="state", family="fsm_semantics",
            metadata={
                "unit_id": state_id, "state_id": state_id,
                "state_label": f.get("state_label"), "fsm_id": f.get("fsm_id"),
                "mode": f.get("mode"), "source_unit_id": state_id,
                "authority_class": "structural",
                "input_schema": "fsm_state",
                "incoming_transition_ids": incoming,
                "outgoing_transition_ids": outgoing,
                "is_entry": bool(f.get("is_entry")), "is_exit": bool(f.get("is_exit")),
                "governing_requirement_ids": gov,
                "stage_id": getattr(stage, "stage_id", None),
                "topology_is_authoritative": True,
                "modes": [f.get("mode")] if f.get("mode") else [],
            },
            primary=[structured_item(state_id, record, kind="fsm_state")],
        )
        # The COMPLETE referenced requirement bodies. `require_referenced_requirement_bodies`
        # makes an id-only packet a hard PacketError rather than a call that could only
        # abstain: the FSM files contain no guard, action or purpose, so without the bodies
        # there is nothing in the packet to answer from.
        #
        # CONTEXT REDUCTION, NOT FRAGMENTATION (Package F §3.7 / the chunking policy for
        # FSM packets: "context reduction only, topology never fragmented"). A busy state
        # can reference more requirement bodies than fit — `state:AC:Authorization`
        # measured 12,395 rendered tokens against a 9,216 ceiling — and a state packet has
        # no structural seam a splitter can use, because splitting the topology is exactly
        # what this family may not do. So the LINKED bodies are reduced, in a declared
        # order, and every drop is recorded on the packet.
        #
        # The order is not arbitrary: this family's task is the meaning of the branches
        # LEAVING the state, so a requirement referenced by an OUTGOING transition is the
        # evidence the question is about, and one referenced only by an incoming transition
        # is background. Dropping background before evidence is the only ordering that
        # keeps a reduced packet answerable.
        outgoing_refs = {r for t in outgoing
                         for r in (_t(t)["evcc_refs"] + _t(t)["secc_refs"])}
        ordered = sorted(gov, key=lambda r: (r not in outgoing_refs, r))
        bodies = self._referenced_requirements(ordered, full_body=True)
        # Keep the packet's own order stable and interpretable while honouring the
        # priority: sort the built items by the priority of the id they carry.
        priority = {f"requirement:{r}": i for i, r in enumerate(ordered)}
        bodies.sort(key=lambda i: priority.get(i.item_id, len(priority)))
        budget = REGISTRY["fsm_semantics"].budget.linked_max_chars
        kept, used = [], 0
        for item in bodies:
            if used + item.size() > budget and kept:
                pkt.excluded.append({
                    "id": item.item_id, "section": "linked_evidence",
                    "reason": "fsm_context_reduction_linked_budget_exceeded",
                    "detail": ("the referenced requirement bodies exceed this family's "
                               "linked budget. Bodies referenced by an OUTGOING "
                               "transition are kept first because branch meaning is the "
                               "task; this one is referenced only by an incoming "
                               "transition or ranked lower. The topology is UNCHANGED — "
                               "every transition id is still in the metadata — so this is "
                               "context reduction, never fragmentation"),
                    "chars": item.size()})
                continue
            used += item.size()
            kept.append(item)
        pkt.linked = kept
        pkt.metadata["linked_requirement_bodies_included"] = [i.item_id for i in kept]
        pkt.metadata["linked_requirement_bodies_reduced"] = len(bodies) - len(kept)
        pkt.metadata["context_reduction_policy"] = (
            "linked requirement bodies are reduced to fit, outgoing-transition references "
            "first; the FSM topology is never fragmented and every dropped body is "
            "recorded in the packet's `excluded` list")
        pkt.fsm = [EvidenceItem(
            item_id=f"fsm:{f.get('mode')}",
            text=json.dumps({"mode": f.get("mode"), "fsm_id": f.get("fsm_id"),
                             "state_count_in_this_fsm": sum(
                                 1 for n in self.store.nodes.values()
                                 if n.canonical_type == "state"
                                 and (n.metadata_facets or {}).get("mode")
                                 == f.get("mode"))},
                            sort_keys=True),
            kind="fsm_authority")]
        return pkt

    # =====================================================================
    # PACKAGE G / H — packets built from RECORDS rather than from graph nodes
    # =====================================================================

    def canonical_adjudicate(self, mention: dict[str, Any],
                             candidates: list[dict[str, Any]]) -> EvidencePacket:
        """One ambiguous mention, its passage, its ancestry and its SCOPED candidates.

        Unlike every builder above, the unit is not a graph node: it is an unresolved
        mention record produced by `canonicalisation.resolve_mentions`. The packet is built
        from that record so the adjudicator sees exactly what the resolver saw and nothing
        more — §4.3's "no unrelated global inventory".
        """
        surface = str(mention.get("surface") or "")
        source_unit_id = str(mention.get("source_unit_id") or "")
        section_id = mention.get("section_id")
        passage = str(mention.get("evidence_text") or mention.get("quote") or "")
        mention_id = str(mention.get("mention_id") or f"mention:{surface}")
        # The passage belongs to the evidence item the surface was LOCATED in, which is
        # not always the unit whose enrichment produced the mention (Part A §2.1). The
        # probe cites the record it is actually quoting; citing `source_unit_id` told the
        # adjudicator that an FSM state record contained text it does not contain.
        prov = mention.get("provenance") if isinstance(mention.get("provenance"),
                                                       dict) else {}
        passage_record_id = str(prov.get("record_id") or source_unit_id or mention_id)
        ancestors: list[str] = []
        sid = section_id
        for _ in range(3):
            if not sid:
                break
            title = self.p1.section_title(sid)
            if title:
                ancestors.append(str(title))
            parent = (self.p1.section_of(sid) or {}).get("parent_clause_id")
            sid = f"section:{parent}" if parent else None
        pkt = EvidencePacket(
            unit_id=mention_id, unit_type="open_mention", family="canonical_adjudicate",
            metadata={
                "unit_id": mention_id, "mention_surface": surface,
                "mention_kind": mention.get("kind") or "unknown",
                "source_unit_id": source_unit_id,
                "passage_record_id": passage_record_id,
                "passage_evidence_zone": prov.get("zone"),
                "passage_provenance": {
                    "evidence_item_id": prov.get("evidence_item_id"),
                    "record_id": prov.get("record_id"),
                    "zone": prov.get("zone"),
                    "located_via": prov.get("located_via"),
                    "span_start": prov.get("span_start"),
                    "span_end": prov.get("span_end"),
                    "note": ("the passage below is the evidence item the surface was "
                             "located in. It is not necessarily the unit whose enrichment "
                             "produced the mention"),
                } if prov else None,
                "fsm_state_context": mention.get("fsm_state_context") or None,
                **self._section_meta(section_id),
                "ancestor_titles": ancestors,
                "scope_key": mention.get("scope_key"),
                "candidate_ids": [str(c.get("id")) for c in candidates],
                "ambiguity_reason": mention.get("ambiguity_reason"),
                "resolution_stages_already_tried": [
                    "exact_canonical_match", "exact_attested_alias_match",
                    "scoped_candidate_lookup"],
            },
            primary=[EvidenceItem(
                item_id=passage_record_id,
                text=passage, kind="source_passage",
                extra={"surface": surface,
                       "evidence_zone": prov.get("zone") if prov else None})],
            candidates=list(candidates),
        )
        pkt.neighbours = self._parent_section_neighbour(section_id)
        return pkt

    def targeted_reconcile(self, group: dict[str, Any]) -> EvidencePacket:
        """One reconciliation group: the validated items, their evidence, nothing else.

        The SOURCE PASSAGES ARE DELIBERATELY ABSENT. This family runs after grounding
        validation, so anything it extracted afresh would be unvalidated — and with nothing
        new to read, a new claim can only have been invented, which is what makes
        `reconciliation.check_no_new_claim` enforceable rather than advisory.
        """
        group_id = str(group.get("group_id") or "reconcile:unknown")
        items = list(group.get("items") or [])
        record = {
            "group_id": group_id, "subject": group.get("subject"),
            "trigger": group.get("trigger"),
            "deterministic_outcome": group.get("deterministic_outcome"),
            "items": items,
        }
        pkt = EvidencePacket(
            unit_id=group_id, unit_type="reconciliation_group",
            family="targeted_reconcile",
            metadata={
                "unit_id": group_id, "trigger": group.get("trigger"),
                "subject": group.get("subject"),
                "item_ids": [str(i.get("item_id")) for i in items],
                "source_unit_ids": sorted({str(i.get("source_unit_id")) for i in items
                                           if i.get("source_unit_id")}),
                "family_of_each_item": {str(i.get("item_id")): i.get("family")
                                        for i in items},
                "deterministic_outcome": group.get("deterministic_outcome"),
                "no_new_claim_rule": (
                    "every reconciled item must name its antecedent item ids in "
                    "`derived_from`, and its content must be traceable to them; "
                    "`reconciliation.check_no_new_claim` rejects an item that is not"),
            },
            primary=[structured_item(group_id, record, kind="reconciliation_group")],
        )
        return pkt


# ---------------------------------------------------------------------------
# THE shared dispatcher — preflight and the executor both enter here
# ---------------------------------------------------------------------------
# This used to live as `_build_one` inside `phase_2/preflight.py`, which meant the
# readiness gate and any future run were one edit away from constructing different
# packets for the same unit. It is here now so there is exactly one mapping from a
# planned unit to its packet, and `phase_2/preflight.py` imports it.

def build_packet_for(builder: "PacketBuilder", family: str, unit_id: str
                     ) -> EvidencePacket:
    """Build the ordinary, UNSPLIT packet for one planned unit."""
    if family == "transition_semantics":
        if "#parallel_feature:" in unit_id:
            stage_id, _, idx = unit_id.partition("#parallel_feature:")
            return builder.parallel_feature_semantics(stage_id, int(idx))
        return builder.transition_semantics(unit_id)
    if family == "stage_narrative":
        if unit_id.startswith("mode_route:"):
            return builder.mode_route_narrative(unit_id)
        return builder.stage_narrative(unit_id)
    if family == "requirement_semantics":
        return builder.requirement_semantics(unit_id.split(":", 1)[1])
    if family == "passage_enrichment":
        return builder.passage_enrichment(unit_id)
    if family == "section_prose":
        return builder.section_prose(unit_id)
    if family == "field_semantics":
        return builder.field_semantics(unit_id)
    if family == "applicability_cue":
        return builder.applicability_cue(unit_id)
    if family == "relation_generate":
        return builder.relation_generate(unit_id)
    # --- Package F ---------------------------------------------------------
    if family == "definition_semantics":
        return builder.definition_semantics(unit_id)
    if family == "note_semantics":
        return builder.note_semantics(unit_id)
    if family == "example_semantics":
        return builder.example_semantics(unit_id)
    if family == "requirement_assertions":
        return builder.requirement_assertions(unit_id.split(":", 1)[1])
    if family == "table_semantics":
        return builder.table_semantics(unit_id)
    if family == "figure_semantics":
        return builder.figure_semantics(unit_id)
    if family == "fsm_semantics":
        return builder.fsm_semantics(unit_id)
    # `canonical_adjudicate` and `targeted_reconcile` are NOT dispatchable from a unit id.
    # Their input is a RECORD produced by a prior stage — an unresolved mention, a
    # reconciliation group — and there is no way to reconstruct it from an id alone. They
    # are built by their own pipelines calling the builder method directly, and naming the
    # reason here is better than a KeyError whose message says "no packet builder", which
    # reads as an omission.
    if family in ("canonical_adjudicate", "targeted_reconcile"):
        raise KeyError(
            f"{family!r} is record-driven, not unit-driven: its packet is built from a "
            f"record produced by a prior stage (an unresolved mention / a reconciliation "
            f"group), which cannot be reconstructed from a unit id. Call "
            f"PacketBuilder.{family}() with the record.")
    raise KeyError(f"no packet builder for family {family!r}")


def structure_for(builder: "PacketBuilder", family: str, unit_id: str,
                  source_type: str) -> dict[str, Any]:
    """The STRUCTURAL SEAMS a splitter is allowed to use for this unit.

    Handed to `chunking.split_packet` so an oversized unit is cut on the boundaries Phase
    1 already established — complete blocks, ordered normative segments, complete logical
    rows — instead of on characters. Returning nothing is not a failure: it means this
    source type has no structural seam beyond sentences, and the splitter records that.
    """
    p1 = builder.p1
    out: dict[str, Any] = {}
    if family == "section_prose":
        # Package E §5.5: the seams of a whole-section prose packet are its CANONICAL
        # SOURCE UNITS, in source order. That is a Phase 1 boundary, so a split lands
        # where the discourse already breaks; the sentence fallback below it applies only
        # inside a single oversized unit. A structural marker travels with the unit it
        # precedes and is never moved across a seam.
        units = builder.prose_units_by_section.get(str(unit_id)) or []
        markers = {m["before_source_unit_id"]: m["marker"]
                   for m in builder._structural_markers(str(unit_id), units)}
        out["blocks"] = [
            {"block_id": u["source_unit_id"],
             "text": ((markers[u["source_unit_id"]] + "\n\n")
                      if u["source_unit_id"] in markers else "")
                     + f'[{u["source_unit_id"]}]\n{u["text"]}'}
            for u in units]
        return out
    if source_type == "requirement" or family == "requirement_semantics":
        rid = unit_id.split(":", 1)[1] if unit_id.startswith("requirement:") else unit_id
        nu = p1.normative_units.get(rid) or {}
        segs = []
        for bid in (nu.get("segment_block_ids") or
                    (p1.requirements.get(rid) or {}).get("segment_block_ids") or []):
            blk = p1.blocks.get(str(bid)) or {}
            segs.append({"block_id": str(bid), "text": str(blk.get("text") or "")})
        if not segs and nu.get("normative_text"):
            segs = [{"block_id": f"{rid}#body", "text": str(nu["normative_text"])}]
        out["segments"] = [s for s in segs if s["text"]]
        return out
    if source_type == "table":
        try:
            out["table_document"] = builder.complete_table(unit_id)
        except Exception:                                   # noqa: BLE001 - recorded upstream
            pass
        return out
    if source_type == "figure":
        try:
            doc = builder.complete_figure(unit_id)
            out["figure_document"] = doc
            out["description_blocks"] = [
                {"block_id": bid, "text": str(txt or "")}
                for bid, txt in sorted(
                    (doc.get("associated_source_text_by_block") or {}).items())]
        except Exception:                                   # noqa: BLE001
            pass
        return out
    # prose-shaped units: source_unit, note, example, section
    tu = p1.source_units.get(unit_id) or {}
    block_ids = list(tu.get("block_ids") or [])
    if not block_ids:
        node = builder.store.nodes.get(unit_id)
        facets = (getattr(node, "metadata_facets", None) or {}) if node else {}
        block_ids = list(facets.get("block_ids") or [])
    blocks = [{"block_id": str(b), "text": str((p1.blocks.get(str(b)) or {}).get("text")
                                               or "")} for b in block_ids]
    blocks = [b for b in blocks if b["text"]]
    if blocks:
        out["blocks"] = blocks
    return out


def prompt_contract_document() -> dict[str, Any]:
    """The machine-readable declaration of the prompt layer, written to Pass-1 output."""
    from .prompts import DETERMINISTIC_BUILDERS_NO_PROMPT, specialisation_report
    from .schemas import PROMPT_CONTRACT_VERSION
    return {
        # Read from the contract module, never re-typed here. This literal was already
        # stale once: `contracts.PROMPT_CONTRACT_VERSION` moved and the emitted artifact
        # kept declaring the old version, so the output claimed a contract it no longer
        # implemented.
        "prompt_contract_version": PROMPT_CONTRACT_VERSION,
        "no_model_invoked": True,
        "note": "Pass 1 constructs, budgets, renders and validates these prompts. It "
                "never calls a model. A correctly constructed prompt is not evidence of "
                "model quality.",
        "families": {name: fam.describe() for name, fam in sorted(REGISTRY.items())},
        "specialisation": specialisation_report(),
        "deterministic_builders_with_no_prompt":
            list(DETERMINISTIC_BUILDERS_NO_PROMPT),
    }


# ============================================================================
#  phase_2.prompting.chunking
# ============================================================================
# Lossless splitting for source material that does not fit one packet.
#
# THE RULE THIS MODULE EXISTS TO ENFORCE
# --------------------------------------
# Phase 2 may split a source unit. It may never *lose* part of one. Every function here
# returns a :class:`ChunkSet` whose ``completeness`` record proves, by reconstruction, that
# the concatenation of the chunks covers every character (or every row) of the input. A
# caller that ignores the proof still cannot silently drop content, because
# :meth:`ChunkSet.assert_lossless` is called before the chunks are returned.
#
# WHAT SPLITTING IS AND IS NOT FOR
# --------------------------------
# Splitting is a FALLBACK. Package 2 established that tables and figures are sent COMPLETE
# — the user reversed an earlier row-batching instruction for a reason, and 272/272 tables
# and 230/230 figures currently fit. These functions engage only when a unit genuinely
# exceeds the budget, and the preflight report states exactly how many units that is (today:
# a number the report prints, not an assumption this module makes).
#
# Ordering of preference, for every source type:
#
#     1. send the complete unit                      (preferred, and usually what happens)
#     2. split on the unit's own structural seams    (source segments, logical rows)
#     3. split on prose boundaries with overlap      (paragraph, then sentence, then line)
#     4. cell-aware split of a single oversized row  (records a partial-packet disposition)
#
# Arbitrary character slicing is used only inside step 4, and only after every structural
# seam has been tried — and it is always recorded, never silent.
# ----------------------------------------------------------------------------

#: Boundary preferences, strongest seam first. A split point is chosen at the LAST
#: occurrence of the strongest available seam inside the window, so chunks end on a
#: meaningful boundary instead of mid-word.
_SEAMS = ("\n\n", "\n", ". ", "; ", ", ", " ")


class ChunkingError(RuntimeError):
    """Raised when splitting cannot be performed without losing content."""


@dataclass
class Chunk:
    """One ordered piece of a split unit, carrying full provenance.

    ``start``/``end`` are character offsets into the ORIGINAL text, which is what makes
    the losslessness proof possible and what lets a downstream claim be traced back to an
    exact span of the source.
    """
    chunk_id: str
    index: int
    total: int
    text: str
    start: int
    end: int
    provenance: dict[str, Any] = field(default_factory=dict)
    overlap_prefix_chars: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id, "index": self.index, "total": self.total,
            "chars": len(self.text), "start": self.start, "end": self.end,
            "overlap_prefix_chars": self.overlap_prefix_chars,
            **self.provenance,
        }


@dataclass
class ChunkSet:
    unit_id: str
    kind: str
    chunks: list[Chunk]
    completeness: dict[str, Any] = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.chunks)

    @property
    def was_split(self) -> bool:
        return len(self.chunks) > 1

    def assert_lossless(self, original: str) -> None:
        """Reconstruct the original from the chunks. Raise if a character is missing.

        Overlap makes naive concatenation longer than the source, so the check is done on
        the SPANS: sorted, they must tile [0, len(original)) with no hole.
        """
        if not self.chunks:
            raise ChunkingError(f"{self.unit_id}: splitting produced no chunks")
        spans = sorted((c.start, c.end) for c in self.chunks)
        cursor = 0
        for start, end in spans:
            if start > cursor:
                raise ChunkingError(
                    f"{self.unit_id}: characters [{cursor}:{start}] appear in no chunk — "
                    f"splitting dropped source text")
            cursor = max(cursor, end)
        if cursor != len(original):
            raise ChunkingError(
                f"{self.unit_id}: chunks cover {cursor} of {len(original)} characters")
        rebuilt = "".join(c.text[c.overlap_prefix_chars:] for c in self.chunks)
        if rebuilt != original:
            raise ChunkingError(
                f"{self.unit_id}: reconstruction from chunks does not equal the source")

    def to_dict(self) -> dict[str, Any]:
        return {"unit_id": self.unit_id, "kind": self.kind,
                "chunk_count": len(self.chunks), "was_split": self.was_split,
                "completeness": self.completeness,
                "chunks": [c.to_dict() for c in self.chunks]}


def _chunk_id(unit_id: str, index: int, text: str) -> str:
    h = hashlib.sha256(f"{unit_id}\x1f{index}\x1f{text}".encode()).hexdigest()[:12]
    return f"{unit_id}#chunk:{index}:{h}"


def _split_point(text: str, lo: int, hi: int) -> int:
    """Best seam in ``text[lo:hi]``, or ``hi`` when there is none."""
    window = text[lo:hi]
    for seam in _SEAMS:
        at = window.rfind(seam)
        # Require the seam to be past the halfway mark, otherwise a single early newline
        # in a long block would produce a tiny chunk and defeat the budget.
        if at > len(window) // 2:
            return lo + at + len(seam)
    return hi


# ---------------------------------------------------------------------------
# Prose
# ---------------------------------------------------------------------------

def chunk_text(text: str, *, unit_id: str, kind: str, max_chars: int,
               overlap_chars: int, provenance: Optional[dict[str, Any]] = None
               ) -> ChunkSet:
    """Split prose into ordered, overlapping chunks on the strongest available seam.

    A unit that already fits is returned as a SINGLE chunk, unsplit — "do not split
    already bounded text units unnecessarily" is enforced here, not left to callers.
    """
    if max_chars <= 0:
        raise ChunkingError(f"{unit_id}: max_chars must be positive")
    if overlap_chars >= max_chars:
        raise ChunkingError(
            f"{unit_id}: overlap_chars={overlap_chars} must be smaller than "
            f"max_chars={max_chars} or splitting cannot advance")
    prov = dict(provenance or {})

    if len(text) <= max_chars:
        c = Chunk(chunk_id=_chunk_id(unit_id, 0, text), index=0, total=1, text=text,
                  start=0, end=len(text), provenance=prov)
        cs = ChunkSet(unit_id=unit_id, kind=kind, chunks=[c], completeness={
            "source_chars": len(text), "split": False,
            "reason": "unit fits the budget; sent complete"})
        cs.assert_lossless(text)
        return cs

    raw: list[tuple[int, int]] = []
    pos = 0
    while pos < len(text):
        end = min(pos + max_chars, len(text))
        if end < len(text):
            end = _split_point(text, pos, end)
        raw.append((pos, end))
        if end >= len(text):
            break
        pos = end

    chunks: list[Chunk] = []
    for i, (start, end) in enumerate(raw):
        ov = min(overlap_chars, start) if i else 0
        body = text[start - ov:end]
        chunks.append(Chunk(
            chunk_id=_chunk_id(unit_id, i, body), index=i, total=len(raw), text=body,
            start=start, end=end, overlap_prefix_chars=ov,
            provenance={**prov, "is_chunk_of": unit_id}))

    cs = ChunkSet(unit_id=unit_id, kind=kind, chunks=chunks, completeness={
        "source_chars": len(text), "split": True, "chunk_count": len(chunks),
        "max_chars": max_chars, "overlap_chars": overlap_chars,
        "overlap_present": all(c.overlap_prefix_chars > 0 for c in chunks[1:]),
        "reason": "unit exceeds the budget; split on structural seams with overlap"})
    cs.assert_lossless(text)
    return cs


def chunk_section_prose(text: str, *, section_id: str, clause_path: Optional[str],
                        block_ids: Sequence[str], max_chars: int, overlap_chars: int
                        ) -> ChunkSet:
    """Section prose, with the section identity stamped on every chunk.

    Section id, clause path and source block ids travel with each chunk because a claim
    extracted from chunk 3 of 7 must still be citable to its clause.
    """
    return chunk_text(
        text, unit_id=section_id, kind="section_context", max_chars=max_chars,
        overlap_chars=overlap_chars,
        provenance={"section_id": section_id, "clause_path": clause_path,
                    "block_ids": list(block_ids)})


def chunk_figure_description(text: str, *, figure_id: str, caption: str,
                             max_chars: int, overlap_chars: int) -> ChunkSet:
    """Figure detailed descriptions. Figure id AND caption repeat on every chunk."""
    return chunk_text(
        text, unit_id=figure_id, kind="figure_description", max_chars=max_chars,
        overlap_chars=overlap_chars,
        provenance={"figure_id": figure_id, "caption": caption,
                    "caption_repeated_on_every_chunk": True})


def split_normative_unit(segments: Sequence[dict[str, Any]], *, requirement_id: str,
                         max_chars: int) -> ChunkSet:
    """Split an oversized normative unit by its ORDERED SOURCE SEGMENTS.

    Never by character slicing: a requirement body is a sequence of blocks Phase 1 already
    identified, and cutting mid-block would produce a fragment that grounds nothing. Each
    segment carries ``block_id`` and ``text``.

    A single segment larger than ``max_chars`` is kept WHOLE and flagged, because
    splitting it further would break the grounding contract. The packet builder turns that
    flag into a `context_too_large` disposition rather than a truncation.
    """
    texts = [str(s.get("text") or "") for s in segments]
    joined = "".join(texts)
    if not segments:
        raise ChunkingError(f"{requirement_id}: no source segments to split")

    groups: list[list[int]] = []
    current: list[int] = []
    size = 0
    for i, t in enumerate(texts):
        if current and size + len(t) > max_chars:
            groups.append(current)
            current, size = [], 0
        current.append(i)
        size += len(t)
    if current:
        groups.append(current)

    chunks: list[Chunk] = []
    offset = 0
    oversized: list[str] = []
    starts = []
    run = 0
    for t in texts:
        starts.append(run)
        run += len(t)
    for gi, group in enumerate(groups):
        body = "".join(texts[i] for i in group)
        start = starts[group[0]]
        if len(body) > max_chars and len(group) == 1:
            oversized.append(str(segments[group[0]].get("block_id") or group[0]))
        chunks.append(Chunk(
            chunk_id=_chunk_id(requirement_id, gi, body), index=gi, total=len(groups),
            text=body, start=start, end=start + len(body),
            provenance={"requirement_id": requirement_id,
                        "block_ids": [segments[i].get("block_id") for i in group],
                        "segment_indices": list(group),
                        "split_basis": "ordered_source_segments_never_character_slices"}))
        offset = start + len(body)

    cs = ChunkSet(unit_id=requirement_id, kind="normative_unit", chunks=chunks,
                  completeness={
                      "source_chars": len(joined), "segments": len(segments),
                      "split": len(groups) > 1,
                      "segments_covered": sum(len(g) for g in groups),
                      "oversized_segments_kept_whole": oversized,
                      "split_basis": "ordered_source_segments_never_character_slices"})
    cs.assert_lossless(joined)
    if sum(len(g) for g in groups) != len(segments):
        raise ChunkingError(f"{requirement_id}: segment count does not reconcile")
    return cs


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------

@dataclass
class TableRowPacketPlan:
    """One row-group packet for a table that could not be sent whole.

    Caption, resolved header and owner repeat on EVERY group — a row without its header
    is an unlabelled tuple, and a model asked to read `Semantics` from it would guess.
    """
    table_id: str
    group_index: int
    group_total: int
    row_ids: list[str]
    caption: str
    column_order: list[str]
    owner_id: Optional[str]
    owner_kind: Optional[str]
    clause_path: Optional[str]
    partial_rows: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "table_id": self.table_id, "group_index": self.group_index,
            "group_total": self.group_total, "row_ids": list(self.row_ids),
            "row_count": len(self.row_ids), "caption": self.caption,
            "column_order": list(self.column_order), "owner_id": self.owner_id,
            "owner_kind": self.owner_kind, "clause_path": self.clause_path,
            "caption_and_header_repeated": True,
            "partial_rows": list(self.partial_rows),
        }


def plan_table_by_rows(doc: dict[str, Any], *, max_chars: int,
                       owner_id: Optional[str] = None, owner_kind: Optional[str] = None,
                       clause_path: Optional[str] = None) -> dict[str, Any]:
    """Group a table's rows into packets, in source order, losing nothing.

    ``doc`` is the complete-table document produced by
    `prompting/source_documents.py` (``table_id``, ``caption``, ``column_order``,
    ``rows``). Rows are emitted in source order, every row exactly once, and the plan
    reconciles the row count against the source before returning.
    """
    table_id = str(doc.get("table_id") or doc.get("unit_id") or "table:?")
    rows = list(doc.get("rows") or [])
    caption = str(doc.get("caption") or "")
    column_order = [str(c) for c in (doc.get("column_order") or [])]
    if not rows:
        raise ChunkingError(f"{table_id}: no rows to plan")

    # The header block repeats with every group, so it is charged against every group's
    # budget rather than counted once.
    header_cost = len(caption) + len(json.dumps(column_order, ensure_ascii=False)) + 200
    body_budget = max(max_chars - header_cost, 256)

    groups: list[list[int]] = []
    current: list[int] = []
    size = 0
    partial: list[dict[str, Any]] = []
    for i, row in enumerate(rows):
        cost = len(json.dumps(row, ensure_ascii=False))
        if cost > body_budget:
            # One logical row alone exceeds the budget. It becomes its own group and is
            # marked partial; the cell-aware split happens at render time so that the
            # disposition is recorded on the packet, never applied silently.
            if current:
                groups.append(current)
                current, size = [], 0
            groups.append([i])
            partial.append({
                "row_id": row.get("row_id"), "row_chars": cost,
                "body_budget": body_budget,
                "disposition": "accepted_partial_requires_cell_aware_split",
                "note": ("this row alone exceeds the row-context budget; it is split "
                         "cell-aware with table_id, row_id, caption, header, owner and "
                         "cell labels repeated on every part — never truncated silently")})
            continue
        if current and size + cost > body_budget:
            groups.append(current)
            current, size = [], 0
        current.append(i)
        size += cost
    if current:
        groups.append(current)

    plans = [
        TableRowPacketPlan(
            table_id=table_id, group_index=gi, group_total=len(groups),
            row_ids=[str(rows[i].get("row_id") or f"{table_id}:row:{i}") for i in group],
            caption=caption, column_order=column_order, owner_id=owner_id,
            owner_kind=owner_kind, clause_path=clause_path,
            partial_rows=[p for p in partial
                          if p["row_id"] in {rows[i].get("row_id") for i in group}])
        for gi, group in enumerate(groups)
    ]

    planned_rows = [rid for p in plans for rid in p.row_ids]
    source_rows = [str(r.get("row_id") or f"{table_id}:row:{i}")
                   for i, r in enumerate(rows)]
    if planned_rows != source_rows:
        missing = sorted(set(source_rows) - set(planned_rows))
        extra = sorted(set(planned_rows) - set(source_rows))
        raise ChunkingError(
            f"{table_id}: row planning does not reconcile — missing={missing[:5]} "
            f"extra={extra[:5]}; rows are never sampled, batched away or reordered")

    return {
        "table_id": table_id,
        "source_row_count": len(rows),
        "planned_row_count": len(planned_rows),
        "group_count": len(plans),
        "rows_lost": 0,
        "rows_duplicated": 0,
        "row_order_preserved": True,
        "partial_rows": partial,
        "groups": [p.to_dict() for p in plans],
        "policy": ("complete table first; rows only when the whole table does not fit; "
                   "never sampled, never first-N, never summarised"),
    }


def split_row_cell_aware(row: dict[str, Any], *, table_id: str, caption: str,
                         column_order: Sequence[str], max_chars: int,
                         owner_id: Optional[str] = None,
                         owner_kind: Optional[str] = None) -> ChunkSet:
    """Split ONE oversized logical row, cell by cell, repeating full identity.

    Every part carries table id, row id, caption, resolved header, owning message/type and
    the cell label it contains, so a `Semantics` constraint extracted from part 2 is still
    attributable to its exact cell. A single cell too large for the budget is split with
    overlap and the part is marked ``cell_split``.
    """
    row_id = str(row.get("row_id") or f"{table_id}:row:?")
    cells = row.get("cells_by_header")
    if not isinstance(cells, dict):
        order = list(column_order)
        raw = list(row.get("cells") or [])
        cells = {order[i] if i < len(order) else f"col{i}": raw[i]
                 for i in range(len(raw))}

    identity = {"table_id": table_id, "row_id": row_id, "caption": caption,
                "column_order": list(column_order), "owner_id": owner_id,
                "owner_kind": owner_kind,
                "identity_repeated_on_every_part": True}

    serial = json.dumps(cells, ensure_ascii=False, sort_keys=True)
    parts: list[Chunk] = []
    cursor = 0
    idx = 0
    for label in list(column_order) + [k for k in cells if k not in column_order]:
        if label not in cells:
            continue
        value = "" if cells[label] is None else str(cells[label])
        piece = json.dumps({label: value}, ensure_ascii=False)
        if len(piece) <= max_chars:
            parts.append(Chunk(
                chunk_id=_chunk_id(row_id, idx, piece), index=idx, total=0, text=piece,
                start=cursor, end=cursor + len(piece),
                provenance={**identity, "cell_label": label, "cell_split": False}))
            cursor += len(piece)
            idx += 1
            continue
        sub = chunk_text(value, unit_id=f"{row_id}#{label}", kind="table_cell",
                         max_chars=max_chars, overlap_chars=min(200, max_chars // 4),
                         provenance={**identity, "cell_label": label})
        for c in sub.chunks:
            body = json.dumps({label: c.text}, ensure_ascii=False)
            parts.append(Chunk(
                chunk_id=_chunk_id(row_id, idx, body), index=idx, total=0, text=body,
                start=cursor, end=cursor + len(body),
                provenance={**identity, "cell_label": label, "cell_split": True,
                            "cell_part": c.index, "cell_parts": c.total}))
            cursor += len(body)
            idx += 1

    for c in parts:
        c.total = len(parts)
    covered = sorted({c.provenance["cell_label"] for c in parts})
    missing = sorted(set(cells) - set(covered))
    if missing:
        raise ChunkingError(
            f"{row_id}: cell-aware split omitted cells {missing}; Type and Semantics "
            f"cells are never dropped")
    return ChunkSet(unit_id=row_id, kind="table_row_cell_aware", chunks=parts,
                    completeness={
                        "row_id": row_id, "cells": len(cells),
                        "cells_covered": len(covered), "parts": len(parts),
                        "source_chars": len(serial),
                        "disposition": "accepted_partial",
                        "truncated": False,
                        "note": ("cell-aware split; no Type or Semantics cell is "
                                 "truncated without this recorded disposition")})


# ---------------------------------------------------------------------------
# Overlap reconciliation
# ---------------------------------------------------------------------------

def dedupe_overlap_claims(claims: Iterable[dict[str, Any]], *,
                          identity_keys: Sequence[str] = ("field", "value", "quote"),
                          ) -> dict[str, Any]:
    """Reconcile claims extracted from OVERLAPPING chunks of the same unit.

    Overlap exists so a fact straddling a boundary is seen whole by at least one chunk.
    The cost is that facts inside the overlap are extracted twice. Two claims are the same
    claim when their identity tuple matches; the survivor keeps the LOWEST chunk index
    (the first chunk that could see it) and records every chunk that produced it, so the
    duplication is visible rather than erased.
    """
    merged: dict[tuple, dict[str, Any]] = {}
    duplicates = 0
    for claim in claims:
        key = tuple(str(claim.get(k, "")) for k in identity_keys)
        seen = merged.get(key)
        if seen is None:
            merged[key] = {**claim,
                           "supporting_chunk_ids": [claim.get("chunk_id")],
                           "extracted_from_chunk_count": 1}
            continue
        duplicates += 1
        seen["supporting_chunk_ids"].append(claim.get("chunk_id"))
        seen["extracted_from_chunk_count"] += 1
        if (claim.get("chunk_index") is not None
                and seen.get("chunk_index") is not None
                and claim["chunk_index"] < seen["chunk_index"]):
            seen["chunk_index"] = claim["chunk_index"]
            seen["chunk_id"] = claim.get("chunk_id")
    out = [merged[k] for k in sorted(merged)]
    return {"claims": out, "unique_claims": len(out),
            "duplicate_claims_reconciled": duplicates,
            "identity_keys": list(identity_keys),
            "policy": "overlap duplicates are merged, never counted twice, never dropped "
                      "without a record"}


# ===========================================================================
# PACKET-LEVEL SPLITTING — the layer the executor and the preflight both use
# ===========================================================================
# Everything above this line splits TEXT and ROWS and has done so correctly since
# Package 2; it was never connected to anything that makes a call. What was missing is
# the layer that decides, from the FINAL RENDERED REQUEST, whether a split is needed at
# all, dispatches to the right splitter for the source type, and hands the executor a
# list of ordered part packets with stable identity. That layer is here, in the same
# module, deliberately: a second chunking implementation living next to this one is
# exactly the failure mode that made the utilities dead code in the first place.
#
# WHOLE-UNIT-FIRST is enforced structurally. `split_packet` renders the ordinary packet
# and returns it unsplit unless the measured request exceeds the ceiling. An overlap
# setting existing in the configuration never causes a split.


#: Bumped whenever a split decision or a part identity could change. It is part of every
#: part id, so a policy change cannot silently reuse a cached part from the old policy.
CHUNKING_POLICY_VERSION = "p2-chunk-1"

#: The source-type-specific policy. A source type absent from this table gets
#: `context_reduction_only`, which never fragments the primary record.
SPLIT_POLICY_BY_SOURCE_TYPE: dict[str, str] = {
    "source_unit":        "prose_blocks_then_sentences",
    "note":             "prose_blocks_then_sentences",
    "example":          "prose_blocks_then_sentences",
    "section":          "prose_blocks_then_sentences",
    "requirement":      "normative_segments_then_clauses",
    "table":            "logical_rows_then_cells",
    "table_row":        "logical_rows_then_cells",
    "figure":           "figure_description_blocks_then_sentences",
    "field":            "context_reduction_only",
    "transition":       "fsm_context_reduction_only",
    "parallel_feature": "fsm_context_reduction_only",
    "state":            "fsm_context_reduction_only",
    "stage":            "fsm_context_reduction_only",
    "mode_route":       "fsm_context_reduction_only",
    "relation_candidate": "context_reduction_only",
}

BLOCKED_OVERSIZED_INPUT = "blocked_oversized_input"

#: Sentence terminators used when a single Phase 1 block is itself oversized. Applied
#: only after block boundaries have been exhausted.
_SENTENCE_END = (". ", ".\n", "? ", "! ", ";\n")


#: A split that still does not fit is halved and retried. Four attempts take the budget
#: to 1/8, which is well past the point where the rendering overhead — not the evidence —
#: is what does not fit; continuing past that is a loop, not a strategy.
_MAX_SPLIT_ATTEMPTS = 4
_MIN_PRIMARY_BUDGET_CHARS = 256


def _primary_budget_chars(packet: Any, measured: dict[str, Any]) -> int:
    """How many characters of PRIMARY evidence fit once the overhead is paid.

    Derived from the measurement that was just taken, so it uses this family's real
    instruction size and this packet's real character-per-token density rather than a
    calibration constant that is wrong for table-heavy text.
    """
    ceiling = int(measured.get("ceiling") or 0)
    tokens = max(1, int(measured.get("tokens") or 1))
    chars = int(measured.get("chars") or 0)
    primary_chars = len(packet.primary_text() or "")
    if not ceiling or not chars:
        return max(_MIN_PRIMARY_BUDGET_CHARS, primary_chars // 2)
    chars_per_token = chars / tokens
    overhead_chars = max(0, chars - primary_chars)
    room = ceiling * chars_per_token - overhead_chars
    # 0.85 leaves headroom for the part-specific metadata (part_index, part_count,
    # repeated caption / header / figure id) that the whole packet did not carry.
    return max(_MIN_PRIMARY_BUDGET_CHARS, int(room * 0.85))


def _overhead_exceeds_ceiling(packet: Any, measured: dict[str, Any]) -> Optional[str]:
    """Is the request over budget because of the EVIDENCE, or because of the frame?

    The frame — system instruction, family instruction, output schema, controlled
    vocabularies, metadata — repeats on every part and is 240-404 tokens of system prompt
    alone before the rest of the rendering. When it does not leave room for a minimum
    evidence budget, splitting is not the answer and pretending otherwise produces N
    identically-oversized parts.
    """
    ceiling = int(measured.get("ceiling") or 0)
    tokens = max(1, int(measured.get("tokens") or 1))
    chars = int(measured.get("chars") or 0)
    primary_chars = len(packet.primary_text() or "")
    if not ceiling or not chars:
        return None
    chars_per_token = chars / tokens
    overhead_chars = max(0, chars - primary_chars)
    if overhead_chars + _MIN_PRIMARY_BUDGET_CHARS > ceiling * chars_per_token:
        return (f"the rendering overhead alone (~{int(overhead_chars)} chars, "
                f"~{int(overhead_chars / chars_per_token)} tokens) leaves less than the "
                f"{_MIN_PRIMARY_BUDGET_CHARS}-character minimum evidence budget under a "
                f"{ceiling}-token ceiling; splitting the primary record cannot make this "
                f"request fit and no part is generated")
    return None


def part_packet_id(unit_id: str, part_index: int, part_count: int, *,
                   policy: str, policy_version: str = CHUNKING_POLICY_VERSION) -> str:
    """Deterministic, stable under resume, and independent of iteration order.

    It is derived from the ORIGINAL source-unit id plus the ordinal, never from the part
    text: a part id that changed when a whitespace character changed would break resume
    for a run that had already completed that part.
    """
    h = hashlib.sha256(
        f"{unit_id}\x1f{part_index}\x1f{part_count}\x1f{policy}\x1f{policy_version}"
        .encode()).hexdigest()[:12]
    return f"{unit_id}#part:{part_index}of{part_count}:{h}"


@dataclass
class PacketPart:
    """One executable part of a source unit, with the full §6.10 metadata."""
    part_id: str
    part_index: int
    part_count: int
    packet: Any                      # EvidencePacket; typed loosely to avoid a cycle
    source_unit_id: str
    source_type: str
    policy: str
    chunking_reason: str
    chunking_policy_version: str = CHUNKING_POLICY_VERSION
    section_id: Optional[str] = None
    parent_section_id: Optional[str] = None
    clause_path: Optional[str] = None
    source_spans: list[dict[str, Any]] = field(default_factory=list)
    block_ids: list[str] = field(default_factory=list)
    cell_ids: list[str] = field(default_factory=list)
    overlap_spans: list[dict[str, Any]] = field(default_factory=list)
    omitted_optional_context: list[dict[str, Any]] = field(default_factory=list)
    size_tokens: int = 0
    size_chars: int = 0
    status: str = "ok"

    def to_dict(self) -> dict[str, Any]:
        return {
            "part_id": self.part_id, "part_index": self.part_index,
            "part_count": self.part_count, "source_unit_id": self.source_unit_id,
            "source_type": self.source_type, "policy": self.policy,
            "chunking_reason": self.chunking_reason,
            "chunking_policy_version": self.chunking_policy_version,
            "section_id": self.section_id,
            "parent_section_id": self.parent_section_id,
            "clause_path": self.clause_path,
            "source_spans": list(self.source_spans),
            "block_ids": list(self.block_ids), "cell_ids": list(self.cell_ids),
            "overlap_spans": list(self.overlap_spans),
            "omitted_optional_context": list(self.omitted_optional_context),
            "size_tokens": self.size_tokens, "size_chars": self.size_chars,
            "status": self.status,
        }


@dataclass
class SplitResult:
    unit_id: str
    family: str
    source_type: str
    policy: str
    parts: list[PacketPart]
    was_split: bool
    reason: str
    blocked: list[dict[str, Any]] = field(default_factory=list)
    measurements: dict[str, Any] = field(default_factory=dict)

    @property
    def is_blocked(self) -> bool:
        return bool(self.blocked) and not self.parts

    def to_dict(self) -> dict[str, Any]:
        return {
            "unit_id": self.unit_id, "family": self.family,
            "source_type": self.source_type, "policy": self.policy,
            "was_split": self.was_split, "reason": self.reason,
            "part_count": len(self.parts),
            "parts": [p.to_dict() for p in self.parts],
            "blocked": list(self.blocked),
            "measurements": dict(self.measurements),
            "chunking_policy_version": CHUNKING_POLICY_VERSION,
            "silent_truncation": False,
        }


# ---------------------------------------------------------------------------
# Deterministic optional-context reduction (tried BEFORE any primary split)
# ---------------------------------------------------------------------------

def shed_optional_context(packet: Any, family: Any) -> tuple[Any, list[dict[str, Any]]]:
    """Remove OPTIONAL context only, in the family's declared drop order.

    Never touches primary evidence, and never removes a neighbour the family declares
    protected — for a field row that is the owning table's header, and for a transition
    the referenced requirement body. Splitting the primary record to make room for
    droppable context would be the wrong trade every time, so this runs first.
    """
    pol = getattr(family, "context", None)
    protected = set(getattr(pol, "protected_neighbour_labels", ()) or ())
    reduced = _copy.deepcopy(packet)
    omitted: list[dict[str, Any]] = []
    for step in (getattr(pol, "drop_order", ()) or
                 ("excess_candidate_descriptions", "low_priority_derived_context",
                  "distant_neighbour_context")):
        if step == "distant_neighbour_context":
            keep = []
            for it in reduced.neighbours:
                if it.label in protected:
                    keep.append(it)
                else:
                    omitted.append({"id": it.item_id, "section": "neighbours",
                                    "label": it.label,
                                    "reason": "optional_context_removed_before_splitting"})
            reduced.neighbours = keep
        elif step == "low_priority_derived_context":
            for it in reduced.derived:
                omitted.append({"id": it.item_id, "section": "derived",
                                "reason": "optional_context_removed_before_splitting"})
            reduced.derived = []
        elif step == "excess_candidate_descriptions":
            for c in reduced.candidates[1:]:
                omitted.append({"id": str(c.get("id")), "section": "candidates",
                                "reason": "optional_context_removed_before_splitting"})
            reduced.candidates = reduced.candidates[:1]
    return reduced, omitted


def _fsm_shed(packet: Any) -> tuple[Any, list[dict[str, Any]]]:
    """FSM reduction: neighbouring transitions go first, linked evidence second.

    Source state, target state, direction and FSM identity live in the primary item and
    the metadata and are never touched, which is what §6.9 means by "do not fragment
    topology".
    """
    reduced = _copy.deepcopy(packet)
    omitted: list[dict[str, Any]] = []
    for it in reduced.neighbours:
        if it.label == "sibling_transition" or it.kind == "fsm_transition":
            omitted.append({"id": it.item_id, "section": "neighbours",
                            "reason": "optional_neighbouring_transition_removed"})
    reduced.neighbours = [i for i in reduced.neighbours
                          if not (i.label == "sibling_transition"
                                  or i.kind == "fsm_transition")]
    return reduced, omitted


# ---------------------------------------------------------------------------
# Structural splitters (block-first, sentence-second — never arbitrary offsets)
# ---------------------------------------------------------------------------

def split_on_blocks(blocks: Sequence[dict[str, Any]], *, unit_id: str, max_chars: int
                    ) -> ChunkSet:
    """Group COMPLETE Phase 1 blocks in source order. A block is never cut here.

    Each block is ``{"block_id": ..., "text": ...}``. This is step 1 of §6.5: a prose unit
    is split on the boundaries Phase 1 already established before any prose heuristic is
    considered, because a claim extracted from half a block cites a span that does not
    exist as a source record.
    """
    if not blocks:
        raise ChunkingError(f"{unit_id}: no blocks to split")
    texts = [str(b.get("text") or "") for b in blocks]
    joined = "".join(texts)
    starts, run = [], 0
    for t in texts:
        starts.append(run)
        run += len(t)

    groups: list[list[int]] = []
    current: list[int] = []
    size = 0
    for i, t in enumerate(texts):
        if current and size + len(t) > max_chars:
            groups.append(current)
            current, size = [], 0
        current.append(i)
        size += len(t)
    if current:
        groups.append(current)

    chunks: list[Chunk] = []
    oversize_blocks: list[str] = []
    for gi, group in enumerate(groups):
        body = "".join(texts[i] for i in group)
        start = starts[group[0]]
        if len(body) > max_chars and len(group) == 1:
            oversize_blocks.append(str(blocks[group[0]].get("block_id") or group[0]))
        chunks.append(Chunk(
            chunk_id=_chunk_id(unit_id, gi, body), index=gi, total=len(groups),
            text=body, start=start, end=start + len(body),
            provenance={"unit_id": unit_id,
                        "block_ids": [blocks[i].get("block_id") for i in group],
                        "split_basis": "complete_phase1_blocks"}))
    cs = ChunkSet(unit_id=unit_id, kind="prose_blocks", chunks=chunks, completeness={
        "source_chars": len(joined), "blocks": len(blocks),
        "blocks_covered": sum(len(g) for g in groups),
        "split": len(groups) > 1,
        "oversized_blocks_needing_sentence_split": oversize_blocks,
        "split_basis": "complete_phase1_blocks"})
    cs.assert_lossless(joined)
    if sum(len(g) for g in groups) != len(blocks):
        raise ChunkingError(f"{unit_id}: block count does not reconcile")
    return cs


def split_on_sentences(text: str, *, unit_id: str, max_chars: int) -> ChunkSet:
    """Step 2 of §6.5, used only when ONE block is itself oversized.

    Splits on complete sentence terminators. If a single sentence still exceeds the
    budget the chunk is emitted whole and flagged; the caller turns that into an explicit
    oversized disposition rather than cutting mid-sentence.
    """
    if not text:
        raise ChunkingError(f"{unit_id}: no text to split")
    bounds: list[int] = []
    i = 0
    while i < len(text):
        nxt = min((p for p in (text.find(s, i) for s in _SENTENCE_END) if p >= 0),
                  default=-1)
        if nxt < 0:
            break
        end = nxt + 1
        while end < len(text) and text[end] in " \n\t":
            end += 1
        bounds.append(end)
        i = end
    if not bounds or bounds[-1] != len(text):
        bounds.append(len(text))

    groups: list[tuple[int, int]] = []
    start = 0
    last = 0
    for b in bounds:
        if b - start > max_chars and last > start:
            groups.append((start, last))
            start = last
        last = b
    groups.append((start, len(text)))

    chunks: list[Chunk] = []
    unsplittable: list[int] = []
    for gi, (s, e) in enumerate(groups):
        body = text[s:e]
        if len(body) > max_chars:
            unsplittable.append(gi)
        chunks.append(Chunk(
            chunk_id=_chunk_id(unit_id, gi, body), index=gi, total=len(groups),
            text=body, start=s, end=e,
            provenance={"unit_id": unit_id,
                        "split_basis": "complete_sentence_boundaries"}))
    cs = ChunkSet(unit_id=unit_id, kind="prose_sentences", chunks=chunks, completeness={
        "source_chars": len(text), "split": len(groups) > 1,
        "sentence_boundaries": len(bounds),
        "parts_still_oversized": unsplittable,
        "split_basis": "complete_sentence_boundaries"})
    cs.assert_lossless(text)
    return cs


def split_prose_structurally(text: str, *, unit_id: str, max_chars: int,
                             blocks: Optional[Sequence[dict[str, Any]]] = None
                             ) -> ChunkSet:
    """Blocks first, sentences second, and an explicit fallback only if neither exists.

    The fallback is `chunk_text`, which splits on the strongest structural seam it can
    find. It is reported by name (`emergency_seam_fallback`) so a run can never claim a
    structural split when it made a seam split.
    """
    if blocks:
        cs = split_on_blocks(blocks, unit_id=unit_id, max_chars=max_chars)
        big = cs.completeness.get("oversized_blocks_needing_sentence_split") or []
        if not big:
            return cs
        # One (or more) block is itself oversized: re-split THAT text on sentences.
        expanded: list[Chunk] = []
        idx = 0
        for c in cs.chunks:
            if len(c.text) <= max_chars:
                expanded.append(Chunk(chunk_id=_chunk_id(unit_id, idx, c.text),
                                      index=idx, total=0, text=c.text,
                                      start=c.start, end=c.end,
                                      provenance=dict(c.provenance)))
                idx += 1
                continue
            sub = split_on_sentences(c.text, unit_id=f"{unit_id}#b{c.index}",
                                     max_chars=max_chars)
            for sc in sub.chunks:
                expanded.append(Chunk(
                    chunk_id=_chunk_id(unit_id, idx, sc.text), index=idx, total=0,
                    text=sc.text, start=c.start + sc.start, end=c.start + sc.end,
                    provenance={**c.provenance,
                                "split_basis": "complete_phase1_blocks_then_sentences"}))
                idx += 1
        for c in expanded:
            c.total = len(expanded)
        out = ChunkSet(unit_id=unit_id, kind="prose_blocks", chunks=expanded,
                       completeness={**cs.completeness,
                                     "split": len(expanded) > 1,
                                     "split_basis":
                                         "complete_phase1_blocks_then_sentences"})
        out.assert_lossless("".join(str(b.get("text") or "") for b in blocks))
        return out

    cs = split_on_sentences(text, unit_id=unit_id, max_chars=max_chars)
    if not (cs.completeness.get("parts_still_oversized") or []):
        return cs
    fb = chunk_text(text, unit_id=unit_id, kind="prose_seam_fallback",
                    max_chars=max_chars, overlap_chars=min(200, max_chars // 8),
                    provenance={"split_basis": "emergency_seam_fallback",
                                "emergency_fallback_used": True})
    fb.completeness["emergency_fallback_used"] = True
    fb.completeness["split_basis"] = "emergency_seam_fallback"
    return fb


# ---------------------------------------------------------------------------
# The ONE packet-splitting entry point (preflight and executor both call this)
# ---------------------------------------------------------------------------

def default_measure(family: Any, *, token_counter: Any = None,
                    token_ceiling: Optional[int] = None):
    """A ``measure`` callable that renders the packet exactly as the run will.

    The size decision is made on the COMPLETE rendered request — system instruction,
    family instruction, output schema, primary evidence, same-section context, section
    and parent metadata, clause path, linked evidence and the chat-template overhead the
    counter adds — not on the raw source unit. Anything less understates every packet by
    the whole rendering overhead, which for a small unit is most of the prompt.
    """
    from .prompts import render

    def measure(pkt: Any) -> dict[str, Any]:
        probe = _copy.deepcopy(pkt)
        r = render(family, probe, token_counter=token_counter,
                   token_ceiling=token_ceiling)
        chars = len(r.system) + len(r.user)
        if token_counter is not None:
            tokens = int(token_counter.count_request(r.system, r.user))
            ceiling = int(token_ceiling if token_ceiling is not None
                          else r.measurements.get("input_token_allowance") or 0)
            return {"tokens": tokens, "chars": chars, "ceiling": ceiling,
                    "over": bool(ceiling and tokens > ceiling),
                    "gate": "tokens", "packet_status": r.packet_status}
        return {"tokens": int(r.measurements.get("estimated_input_tokens") or 0),
                "chars": chars,
                "ceiling": int(family.budget.rendered_input_max_chars),
                "over": bool(r.measurements.get("over_rendered_input_budget")),
                "gate": "chars", "packet_status": r.packet_status}
    return measure


def _mk_part(packet: Any, *, index: int, count: int, unit_id: str, source_type: str,
             policy: str, reason: str, meta_extra: dict[str, Any]) -> Any:
    part = _copy.deepcopy(packet)
    pid = part_packet_id(unit_id, index, count, policy=policy)
    part.metadata = dict(part.metadata)
    if count > 1:
        # Split-part metadata is stamped ONLY on a packet that is genuinely one part of
        # several. Stamping `part_index: 0, part_count: 1` on every whole unit would
        # change all 10,869 rendered prompts — and therefore every prompt digest, every
        # committed snapshot and the frozen prompt-contract version — to tell the model
        # something it can already see: that this is the whole record. The part identity
        # still exists for a whole unit; it travels in the run's own accounting
        # (`PacketPart` / `part_meta`), out of band, where it belongs.
        part.metadata.update({
            "source_unit_id": unit_id,
            "packet_part_id": pid,
            "part_index": index,
            "part_count": count,
            "chunking_reason": reason,
            "chunking_policy_version": CHUNKING_POLICY_VERSION,
            "chunking_policy": policy,
            "overlap_is_context_only": True,
        })
    part.metadata.update(meta_extra)
    return part, pid


def _strip_overlapping_neighbours(part: Any, overlap_text: str
                                  ) -> list[dict[str, Any]]:
    """§6.5.11 — the same span may not appear as neighbour context AND as chunk overlap.

    A neighbour whose text is already carried inside this part's overlap prefix is
    removed and recorded. Left in, the model would see the same sentence twice under two
    different authorities: once quotable (overlap rides on primary evidence) and once
    not (neighbour context). That is exactly the confusion the grounding contract exists
    to prevent.
    """
    if not overlap_text.strip():
        return []
    dropped: list[dict[str, Any]] = []
    keep = []
    norm = " ".join(overlap_text.split())
    for it in part.neighbours:
        t = " ".join((it.text or "").split())
        if t and (t in norm or norm in t):
            dropped.append({"id": it.item_id, "section": "neighbours",
                            "reason": "span_already_present_as_chunk_overlap"})
            continue
        keep.append(it)
    part.neighbours = keep
    return dropped


def split_packet(family: Any, packet: Any, *, measure, source_type: str,
                 structure: Optional[dict[str, Any]] = None,
                 max_chars_hint: Optional[int] = None) -> SplitResult:
    """Whole unit first; split only a genuinely oversized RENDERED request.

    Flow (§6.2), and it is the only flow — preflight and the executor both enter here:

        construct the normal unsplit packet
        -> render the actual full prompt and measure it
        -> within budget: keep the unit whole, ONE part, was_split = False
        -> oversized: remove optional context deterministically and re-measure
        -> still oversized: dispatch to the source-type splitter
        -> render and measure each generated part
        -> a part that still does not fit is BLOCKED, never truncated

    ``structure`` is the caller's structural hint — ``blocks`` for prose, ``segments``
    for a normative unit, the complete table/figure document for those — supplied by the
    same builder the packet came from. Without it a prose unit falls back to sentence
    boundaries, which is recorded, not silent.
    """
    unit_id = str(packet.unit_id)
    policy = SPLIT_POLICY_BY_SOURCE_TYPE.get(str(source_type), "context_reduction_only")
    structure = dict(structure or {})

    whole = measure(packet)
    if not whole["over"]:
        part, pid = _mk_part(packet, index=0, count=1, unit_id=unit_id,
                             source_type=source_type, policy=policy,
                             reason="fits_whole_no_split_required", meta_extra={})
        return SplitResult(
            unit_id=unit_id, family=family.name, source_type=source_type, policy=policy,
            was_split=False, reason="unit fits the configured ceiling; sent whole",
            parts=[PacketPart(
                part_id=pid, part_index=0, part_count=1, packet=part,
                source_unit_id=unit_id, source_type=source_type, policy=policy,
                chunking_reason="fits_whole_no_split_required",
                section_id=packet.metadata.get("section_id"),
                parent_section_id=packet.metadata.get("parent_section_id"),
                clause_path=packet.metadata.get("clause_path"),
                block_ids=[str(b) for b in (packet.metadata.get("block_ids") or [])],
                size_tokens=whole["tokens"], size_chars=whole["chars"])],
            measurements={"whole": whole})

    # --- optional context first, in the family's own drop order ------------
    shed_fn = _fsm_shed if policy == "fsm_context_reduction_only" else shed_optional_context
    reduced, omitted = (shed_fn(packet) if policy == "fsm_context_reduction_only"
                        else shed_optional_context(packet, family))
    if policy == "fsm_context_reduction_only":
        more, extra = shed_optional_context(reduced, family)
        reduced, omitted = more, omitted + extra
    after_shed = measure(reduced)
    if not after_shed["over"]:
        part, pid = _mk_part(reduced, index=0, count=1, unit_id=unit_id,
                             source_type=source_type, policy=policy,
                             reason="optional_context_removed_primary_kept_whole",
                             meta_extra={})
        return SplitResult(
            unit_id=unit_id, family=family.name, source_type=source_type, policy=policy,
            was_split=False,
            reason=("primary record kept whole; optional context removed until the "
                    "rendered request fit"),
            parts=[PacketPart(
                part_id=pid, part_index=0, part_count=1, packet=part,
                source_unit_id=unit_id, source_type=source_type, policy=policy,
                chunking_reason="optional_context_removed_primary_kept_whole",
                section_id=packet.metadata.get("section_id"),
                clause_path=packet.metadata.get("clause_path"),
                omitted_optional_context=omitted,
                size_tokens=after_shed["tokens"], size_chars=after_shed["chars"])],
            measurements={"whole": whole, "after_context_reduction": after_shed})

    if policy in ("context_reduction_only", "fsm_context_reduction_only"):
        return _blocked(unit_id, family, source_type, policy, after_shed,
                        "primary record cannot be reduced further without losing "
                        "topology or identity; splitting it is not permitted for this "
                        "source type", {"whole": whole, "after_context_reduction": after_shed})

    # --- source-type-specific splitting of the primary record --------------
    # The budget passed to a splitter is a PRIMARY-TEXT budget, but the ceiling applies
    # to the whole rendered request. A fixed fraction of the packet size is the wrong
    # number: the rendering overhead (system instruction, family instruction, output
    # schema, metadata, vocabularies) is 240-404 tokens per family before a single
    # character of evidence, and it repeats on EVERY part. The budget is therefore
    # derived from the measured overhead, and halved and retried if a generated part
    # still does not fit — bounded, so it always terminates.
    # If the rendering overhead ALONE is already over the ceiling, no split can fit and
    # generating parts would only produce a pile of doomed packets. Say so instead.
    overhead_only = _overhead_exceeds_ceiling(reduced, after_shed)
    if overhead_only is not None:
        return _blocked(unit_id, family, source_type, policy, after_shed, overhead_only,
                        {"whole": whole, "after_context_reduction": after_shed})
    budget_chars = int(max_chars_hint or _primary_budget_chars(reduced, after_shed))
    ok_parts: list[PacketPart] = []
    blocked: list[dict[str, Any]] = []
    attempts: list[dict[str, Any]] = []
    parts: list[PacketPart] = []
    for attempt in range(_MAX_SPLIT_ATTEMPTS):
        try:
            parts = _split_primary(family, reduced, unit_id=unit_id, policy=policy,
                                   source_type=source_type, structure=structure,
                                   budget_chars=budget_chars, omitted=omitted)
        except ChunkingError as exc:
            return _blocked(unit_id, family, source_type, policy, after_shed,
                            f"splitter could not produce a valid part: {exc}",
                            {"whole": whole, "after_context_reduction": after_shed,
                             "attempts": attempts})
        if not parts:
            return _blocked(unit_id, family, source_type, policy, after_shed,
                            "splitter produced no parts",
                            {"whole": whole, "after_context_reduction": after_shed,
                             "attempts": attempts})
        ok_parts, blocked = [], []
        for p in parts:
            m = measure(p.packet)
            p.size_tokens, p.size_chars = m["tokens"], m["chars"]
            if m["over"]:
                p.status = BLOCKED_OVERSIZED_INPUT
                blocked.append({
                    "source_unit_id": unit_id, "part_id": p.part_id,
                    "part_index": p.part_index, "part_count": p.part_count,
                    "family": family.name, "source_type": source_type,
                    "attempted_policy": policy,
                    "chunking_policy_version": CHUNKING_POLICY_VERSION,
                    "configured_limit_tokens": m.get("ceiling"),
                    "measured_tokens": m["tokens"], "measured_chars": m["chars"],
                    "status": BLOCKED_OVERSIZED_INPUT,
                    "truncated": False,
                    "reason": ("the generated part still exceeds the configured input "
                               "ceiling; it is blocked and counted, never truncated and "
                               "never omitted from the accounting")})
                continue
            ok_parts.append(p)
        attempts.append({"attempt": attempt, "primary_budget_chars": budget_chars,
                         "generated": len(parts), "fitting": len(ok_parts),
                         "blocked": len(blocked)})
        if not blocked:
            break
        nxt = max(_MIN_PRIMARY_BUDGET_CHARS, budget_chars // 2)
        if nxt == budget_chars:
            break
        budget_chars = nxt

    return SplitResult(
        unit_id=unit_id, family=family.name, source_type=source_type, policy=policy,
        parts=ok_parts, was_split=len(ok_parts) > 1 or bool(blocked),
        reason=("rendered request exceeded the configured ceiling; split on the source "
                f"type's own structural seams ({policy})"),
        blocked=blocked,
        measurements={"whole": whole, "after_context_reduction": after_shed,
                      "generated_parts": len(parts), "executable_parts": len(ok_parts),
                      "blocked_parts": len(blocked), "budget_attempts": attempts,
                      "final_primary_budget_chars": budget_chars})


def _blocked(unit_id, family, source_type, policy, m, why, measurements) -> SplitResult:
    return SplitResult(
        unit_id=unit_id, family=family.name, source_type=source_type, policy=policy,
        parts=[], was_split=False, reason=why,
        blocked=[{"source_unit_id": unit_id, "family": family.name,
                  "source_type": source_type, "attempted_policy": policy,
                  "chunking_policy_version": CHUNKING_POLICY_VERSION,
                  "configured_limit_tokens": m.get("ceiling"),
                  "measured_tokens": m.get("tokens"), "measured_chars": m.get("chars"),
                  "status": BLOCKED_OVERSIZED_INPUT, "truncated": False,
                  "reason": why}],
        measurements=measurements)


def _split_primary(family, packet, *, unit_id, policy, source_type, structure,
                   budget_chars, omitted) -> list[PacketPart]:
    """Dispatch to the splitter this source type is allowed to use. Never generic."""
    from .prompts import EvidenceItem, structured_item

    sec = packet.metadata.get("section_id")
    parent = packet.metadata.get("parent_clause_id") or packet.metadata.get(
        "parent_section_id")
    clause = packet.metadata.get("clause_path")
    base_kind = packet.primary[0].kind if packet.primary else None
    out: list[PacketPart] = []

    if policy == "normative_segments_then_clauses":
        segments = list(structure.get("segments") or [])
        if not segments:
            raise ChunkingError(
                f"{unit_id}: a requirement is split only by its authoritative normative "
                f"segments or complete clauses, and none were supplied; generic prose "
                f"splitting may not redefine a requirement boundary")
        cs = split_normative_unit(segments, requirement_id=unit_id,
                                  max_chars=budget_chars)
        total = len(cs.chunks)
        for c in cs.chunks:
            part, pid = _mk_part(
                packet, index=c.index, count=total, unit_id=unit_id,
                source_type=source_type, policy=policy,
                reason="requirement_split_by_ordered_normative_segments",
                meta_extra={"requirement_id": packet.metadata.get("requirement_id"),
                            "defining_occurrence_id":
                                packet.metadata.get("source_artifact_id"),
                            "segment_block_ids": c.provenance.get("block_ids"),
                            "segment_indices": c.provenance.get("segment_indices")})
            part.primary = [EvidenceItem(
                item_id=f"{unit_id}#seg{c.index}", text=c.text, kind=base_kind,
                extra={"requirement_id": packet.metadata.get("requirement_id"),
                       "part_index": c.index, "part_count": total})]
            out.append(PacketPart(
                part_id=pid, part_index=c.index, part_count=total, packet=part,
                source_unit_id=unit_id, source_type=source_type, policy=policy,
                chunking_reason="requirement_split_by_ordered_normative_segments",
                section_id=sec, parent_section_id=parent, clause_path=clause,
                block_ids=[str(b) for b in (c.provenance.get("block_ids") or [])],
                source_spans=[{"start": c.start, "end": c.end}],
                omitted_optional_context=list(omitted)))
        return out

    if policy == "logical_rows_then_cells":
        doc = structure.get("table_document") or (
            packet.primary[0].record if packet.primary else None)
        if not isinstance(doc, dict) or not doc.get("rows"):
            raise ChunkingError(f"{unit_id}: no complete table document to split by row")
        plan = plan_table_by_rows(doc, max_chars=budget_chars,
                                 owner_id=packet.metadata.get("owner_node_id"),
                                 owner_kind=packet.metadata.get("owner_name"),
                                 clause_path=clause)
        rows_by_id = {str(r.get("row_id")): r for r in doc["rows"]}
        total = plan["group_count"]
        for g in plan["groups"]:
            gi = g["group_index"]
            record = {k: v for k, v in doc.items() if k != "rows"}
            record["rows"] = [rows_by_id[r] for r in g["row_ids"] if r in rows_by_id]
            record["part_index"], record["part_count"] = gi, total
            record["caption_and_header_repeated_on_every_part"] = True
            part, pid = _mk_part(
                packet, index=gi, count=total, unit_id=unit_id,
                source_type=source_type, policy=policy,
                reason="table_split_by_complete_logical_rows",
                meta_extra={"table_id": doc.get("table_id"),
                            "resolved_header": doc.get("column_order"),
                            "row_ids": g["row_ids"],
                            "owner_node_id": packet.metadata.get("owner_node_id"),
                            "owner_name": packet.metadata.get("owner_name")})
            part.primary = [structured_item(
                f"{unit_id}#rows{gi}", record, kind=base_kind or "table",
                extra={"part_index": gi, "part_count": total,
                       "row_ids": g["row_ids"], "complete_logical_rows": True})]
            out.append(PacketPart(
                part_id=pid, part_index=gi, part_count=total, packet=part,
                source_unit_id=unit_id, source_type=source_type, policy=policy,
                chunking_reason="table_split_by_complete_logical_rows",
                section_id=sec, parent_section_id=parent, clause_path=clause,
                cell_ids=list(g["row_ids"]), omitted_optional_context=list(omitted)))
        return out

    if policy == "figure_description_blocks_then_sentences":
        doc = structure.get("figure_document") or (
            packet.primary[0].record if packet.primary else None)
        if not isinstance(doc, dict):
            raise ChunkingError(f"{unit_id}: no complete figure document to split")
        desc = str(doc.get("detailed_description") or "")
        if not desc:
            raise ChunkingError(f"{unit_id}: figure has no description to split")
        cs = split_prose_structurally(desc, unit_id=unit_id, max_chars=budget_chars,
                                      blocks=structure.get("description_blocks"))
        total = len(cs.chunks)
        for c in cs.chunks:
            record = dict(doc)
            record["detailed_description"] = c.text
            record["part_index"], record["part_count"] = c.index, total
            record["figure_id"] = doc.get("figure_id")
            record["caption"] = doc.get("caption")
            record["caption_and_figure_id_repeated_on_every_part"] = True
            record["derived_evidence"] = doc.get("derived_evidence", True)
            part, pid = _mk_part(
                packet, index=c.index, count=total, unit_id=unit_id,
                source_type=source_type, policy=policy,
                reason="figure_description_split_on_blocks_or_sentences",
                meta_extra={"figure_id": doc.get("figure_id"),
                            "caption": doc.get("caption"),
                            "page": doc.get("page"),
                            "image_block_id": doc.get("image_block_id")})
            part.primary = [structured_item(
                f"{unit_id}#desc{c.index}", record, kind=base_kind or "figure",
                extra={"part_index": c.index, "part_count": total,
                       "derived_evidence": True})]
            dropped = _strip_overlapping_neighbours(
                part, c.text[:c.overlap_prefix_chars] if c.overlap_prefix_chars else "")
            out.append(PacketPart(
                part_id=pid, part_index=c.index, part_count=total, packet=part,
                source_unit_id=unit_id, source_type=source_type, policy=policy,
                chunking_reason="figure_description_split_on_blocks_or_sentences",
                section_id=sec, parent_section_id=parent, clause_path=clause,
                source_spans=[{"start": c.start, "end": c.end}],
                overlap_spans=([{"start": c.start, "chars": c.overlap_prefix_chars}]
                               if c.overlap_prefix_chars else []),
                omitted_optional_context=list(omitted) + dropped))
        return out

    # prose_blocks_then_sentences
    text = packet.primary_text()
    blocks = structure.get("blocks")
    cs = split_prose_structurally(text, unit_id=unit_id, max_chars=budget_chars,
                                  blocks=blocks)
    total = len(cs.chunks)
    for c in cs.chunks:
        part, pid = _mk_part(
            packet, index=c.index, count=total, unit_id=unit_id,
            source_type=source_type, policy=policy,
            reason="prose_split_on_complete_blocks_or_sentences",
            meta_extra={"block_ids": c.provenance.get("block_ids") or [],
                        "split_basis": c.provenance.get("split_basis")})
        part.primary = [EvidenceItem(
            item_id=f"{unit_id}#part{c.index}", text=c.text, kind=base_kind,
            extra={"part_index": c.index, "part_count": total,
                   "block_ids": c.provenance.get("block_ids") or []})]
        dropped = _strip_overlapping_neighbours(
            part, c.text[:c.overlap_prefix_chars] if c.overlap_prefix_chars else "")
        out.append(PacketPart(
            part_id=pid, part_index=c.index, part_count=total, packet=part,
            source_unit_id=unit_id, source_type=source_type, policy=policy,
            chunking_reason="prose_split_on_complete_blocks_or_sentences",
            section_id=sec, parent_section_id=parent, clause_path=clause,
            block_ids=[str(b) for b in (c.provenance.get("block_ids") or [])],
            source_spans=[{"start": c.start, "end": c.end}],
            overlap_spans=([{"start": c.start, "chars": c.overlap_prefix_chars}]
                           if c.overlap_prefix_chars else []),
            omitted_optional_context=list(omitted) + dropped))
    return out


# ---------------------------------------------------------------------------
# Part-level reconciliation (§6.11 / §11) — merge compatible, quarantine conflicting
# ---------------------------------------------------------------------------
# `dedupe_overlap_claims` above answers "is this the same claim seen twice?" and is left
# exactly as it was. It cannot answer "do these two parts of one unit DISAGREE?", because
# a differing value produces a different identity tuple and both claims survive as two
# accepted facts. That is the defect this function closes: a subject seen with two
# incompatible values is a conflict, and a conflict is never published as a settled value.

def _norm(v: Any) -> str:
    if isinstance(v, (list, tuple)):
        return json.dumps([_norm(x) for x in v], sort_keys=True)
    if isinstance(v, dict):
        return json.dumps({k: _norm(x) for k, x in sorted(v.items())}, sort_keys=True)
    if v is None:
        return ""
    return " ".join(str(v).split()).casefold()


def reconcile_part_claims(claims: Iterable[dict[str, Any]], *,
                          subject_keys: Sequence[str] = ("unit_id", "field"),
                          value_keys: Sequence[str] = ("value",),
                          support_keys: Sequence[str] = (
                              "part_id", "call_id", "packet_id", "chunk_id",
                              "source_occurrence_id"),
                          ) -> dict[str, Any]:
    """Reconcile the claims made by the several parts of ONE source unit.

    Compatible claims (same subject, same value) merge into a single canonical claim that
    keeps every part id, call id, source occurrence and evidence record — the duplication
    is preserved as support, never erased and never counted twice.

    Contradictory claims (same subject, incompatible value) keep BOTH records, keep their
    evidence, are cross-linked to each other, are quarantined, and the subject is excluded
    from the authoritative accepted output. Neither first-write-wins nor last-write-wins.
    """
    by_subject: dict[tuple, dict[str, dict[str, Any]]] = {}
    order: list[tuple] = []
    for claim in claims:
        subj = tuple(_norm(claim.get(k)) for k in subject_keys)
        val = tuple(_norm(claim.get(k)) for k in value_keys)
        if subj not in by_subject:
            by_subject[subj] = {}
            order.append(subj)
        bucket = by_subject[subj]
        vkey = json.dumps(val)
        seen = bucket.get(vkey)
        if seen is None:
            merged = dict(claim)
            merged["support"] = [{k: claim.get(k) for k in support_keys
                                  if claim.get(k) is not None}]
            merged["evidence"] = ([claim["evidence"]]
                                  if isinstance(claim.get("evidence"), dict)
                                  else list(claim.get("evidence") or []))
            merged["supporting_call_ids"] = ([claim["call_id"]]
                                             if claim.get("call_id") else [])
            merged["supporting_part_ids"] = ([claim["part_id"]]
                                             if claim.get("part_id") else [])
            merged["merged_from"] = 1
            bucket[vkey] = merged
            continue
        seen["support"].append({k: claim.get(k) for k in support_keys
                                if claim.get(k) is not None})
        if isinstance(claim.get("evidence"), dict):
            seen["evidence"].append(claim["evidence"])
        else:
            seen["evidence"].extend(list(claim.get("evidence") or []))
        for key, src in (("supporting_call_ids", "call_id"),
                         ("supporting_part_ids", "part_id")):
            v = claim.get(src)
            if v and v not in seen[key]:
                seen[key].append(v)
        seen["merged_from"] += 1

    accepted: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    merged_count = 0
    for subj in order:
        variants = [by_subject[subj][k] for k in sorted(by_subject[subj])]
        if len(variants) == 1:
            c = variants[0]
            merged_count += c["merged_from"] - 1
            c["reconciliation"] = ("compatible_part_claims_merged"
                                   if c["merged_from"] > 1 else "single_part_claim")
            c["conflict"] = False
            accepted.append(c)
            continue
        group_id = "conflict:" + hashlib.sha256(
            json.dumps([list(subj), sorted(json.dumps(v.get("value")) if
                                           "value" in v else "" for v in variants)],
                       sort_keys=True).encode()).hexdigest()[:16]
        ids = [v.get("part_id") or v.get("call_id") for v in variants]
        for v in variants:
            v["reconciliation"] = "conflicting_part_claims_quarantined"
            v["conflict"] = True
            v["conflict_group_id"] = group_id
            v["conflicts_with"] = [i for i in ids
                                   if i != (v.get("part_id") or v.get("call_id"))]
            v["excluded_from_accepted"] = True
            v["reason"] = ("parts of the same source unit asserted incompatible values "
                           "for one subject; both records and both evidence sets are "
                           "retained and cross-linked, and the subject is excluded from "
                           "the authoritative accepted output until resolved")
            conflicts.append(v)

    return {
        "accepted": accepted,
        "conflicts": conflicts,
        "subjects": len(order),
        "accepted_claims": len(accepted),
        "conflicting_claims": len(conflicts),
        "conflicting_subjects": sum(1 for s in order if len(by_subject[s]) > 1),
        "compatible_claims_merged": merged_count,
        "subject_keys": list(subject_keys),
        "value_keys": list(value_keys),
        "policy": ("compatible claims merge and keep all support; contradictory claims "
                   "are retained, cross-linked and quarantined, never resolved by write "
                   "order"),
    }


def merge_edge_support(edges: Iterable[dict[str, Any]], *,
                       identity_keys: Sequence[str] = ("src", "relation", "dst"),
                       ) -> dict[str, Any]:
    """One logical edge, one published fact, every support record preserved.

    Repeating the same (src, relation, dst) as several graph facts would make a relation
    look better attested than it is, and would double-count it in any traversal metric.
    """
    merged: dict[tuple, dict[str, Any]] = {}
    duplicates = 0
    for e in edges:
        key = tuple(_norm(e.get(k)) for k in identity_keys)
        seen = merged.get(key)
        record = ({"call_id": e.get("call_id"), "part_id": e.get("part_id"),
                   "evidence": e.get("evidence")} if e.get("call_id") else None)
        if seen is None:
            row = dict(e)
            row["support"] = _support_records(e)
            row["support_status"] = _support_status(e)
            if record:
                row["support"].append(record)
            row["support_count"] = len(row["support"])
            merged[key] = row
            continue
        duplicates += 1
        if record:
            seen["support"].append(record)
        seen["support"].extend(_support_records(e))
        seen["support_status"] = seen.get("support_status") or _support_status(e)
        seen["support_count"] = len(seen["support"])
    out = [merged[k] for k in sorted(merged)]
    return {"edges": out, "unique_edges": len(out),
            "duplicate_edges_merged": duplicates,
            "identity_keys": list(identity_keys),
            "policy": "identical logical edges merge; every support record is kept; "
                      "the model's categorical support value is kept as support_status "
                      "and is never expanded into a sequence"}


#: The family schema types `support` as a STRING enum ("explicit" | "implicit") — it is
#: the model's judgement of HOW the edge is attested, not a collection of support records.
#: `list("explicit")` is a legal Python expression that turns it into eight one-character
#: strings, and that is exactly what happened: every one of the 254 edges in the Qwen run
#: carried `support_count == 9` (8 characters + 1 real record) and the model's categorical
#: value was destroyed. A string is never a sequence of support records here.
def _support_records(e: dict[str, Any]) -> list[dict[str, Any]]:
    v = e.get("support")
    if isinstance(v, list):
        return [x for x in v if isinstance(x, dict)]
    return []


def _support_status(e: dict[str, Any]) -> Optional[str]:
    v = e.get("support")
    if isinstance(v, str) and v.strip():
        return v.strip()
    return e.get("support_status") if isinstance(e.get("support_status"), str) else None


# ============================================================================
#  phase_2.p2core.work_plan
# ============================================================================
# The complete, deterministic enumeration of the calls a full Phase 2 run will make.
#
# WHY THIS EXISTS
# ---------------
# Before this module there was no answer to "how many calls will the full corpus take, and
# of what?". Package 3 planned 277 calls from a stratified *sample* selected in the test
# tree (`tests/phase2/experiment_select.py`); nothing enumerated the corpus. A run whose
# size is unknown in advance cannot be reconciled afterwards — and the accounting invariant
#
#     planned calls = terminal dispositions = responses + terminal transport failures
#
# is only meaningful if ``planned`` is computed BEFORE the run, from the inputs, rather
# than counted from whatever records came back. `pass2_dispositions.summarise` derives
# ``planned = len(records)``, which closes trivially even if calls were lost. This module
# supplies the independent number that makes that check bite.
#
# DETERMINISM
# -----------
# The plan is a pure function of (Phase 1 artifacts, FSM artifacts, enabled families). Unit
# ids are emitted in sorted order within each family and families in registry order, so two
# planners on two machines produce the same ordered list. That ordering is also the
# execution order, which is what makes a resumed run reproducible.
#
# ONE HONEST EXCEPTION: `relation_verify`
# ---------------------------------------
# Verification calls are one-per-proposal, and proposals do not exist until
# `relation_generate` has run. They therefore cannot be *planned* from the inputs. They are
# reported separately as a PROJECTION with its measured basis (Package 3: 79 proposals from
# 24 generation calls), never summed into ``planned_total`` as if they were known. A number
# that is a forecast is labelled as one.
# ----------------------------------------------------------------------------

#: Measured in the Package 3 experiment: 79 accepted relation proposals arose from 24
#: `relation_generate` calls. Used ONLY to project verification volume, never to plan it.
PROPOSALS_PER_GENERATION_CALL = 79 / 24


@dataclass(frozen=True)
class PlannedUnit:
    """One intended call, before any packet is built."""
    family: str
    unit_id: str
    source_type: str
    mode: str = "unscoped"
    context_variant: str = "current"

    def key(self) -> tuple[str, str, str]:
        return (self.family, self.unit_id, self.context_variant)

    def to_dict(self) -> dict[str, Any]:
        return {"family": self.family, "unit_id": self.unit_id,
                "source_type": self.source_type, "mode": self.mode,
                "context_variant": self.context_variant}


def _modes_of(node: Any) -> list[str]:
    facets = getattr(node, "metadata_facets", None) or {}
    modes = facets.get("modes") or []
    return sorted({str(m) for m in modes}) or ["unscoped"]


def _primary_mode(node: Any) -> str:
    modes = _modes_of(node)
    return modes[0] if len(modes) == 1 else ("multi" if len(modes) > 1 else "unscoped")


def _nodes_of_type(result: Any, canonical_type: str) -> list[tuple[str, Any]]:
    return sorted(
        ((nid, n) for nid, n in result.store.nodes.items()
         if getattr(n, "canonical_type", None) == canonical_type),
        key=lambda kv: kv[0])


def _has_body(node: Any) -> bool:
    return bool((getattr(node, "source_text", "") or "").strip())


# ---------------------------------------------------------------------------
# Per-family enumeration
# ---------------------------------------------------------------------------

def _plan_requirement_semantics(result, p1) -> list[PlannedUnit]:
    defined = p1.defined_requirement_ids
    out = []
    for nid, node in _nodes_of_type(result, "requirement"):
        rid = nid.split(":", 1)[1]
        # Reference-only requirements have no body to extract from. They are EXCLUDED with
        # a reason rather than silently absent — see `excluded` in the manifest.
        if rid not in defined or not _has_body(node):
            continue
        out.append(PlannedUnit("requirement_semantics", nid, "requirement",
                               _primary_mode(node)))
    return out


def _plan_passage_enrichment(result, p1) -> list[PlannedUnit]:
    """Tables and figures only. Package E moved PROSE to `section_prose`.

    A table and a figure are single complete records with no section-level grouping to
    do; a prose unit is a fragment of a discourse that runs across the whole clause, and
    calling once per fragment is what let a call be asked what "this" refers to while the
    antecedent sat in a different call.
    """
    out = []
    for ctype, stype in (("table", "table"), ("figure", "figure")):
        for nid, node in _nodes_of_type(result, ctype):
            out.append(PlannedUnit("passage_enrichment", nid, stype, _primary_mode(node)))
    # NO BLOCK IS ENUMERATED. Before Package D a `text_unit` covered ordinary prose but
    # not NOTE/EXAMPLE, so those two roles had to be planned at block level to be
    # extracted at all. The canonical source-unit layer carries every role, so a block
    # plan would now enumerate the SAME text twice — once as the block and once as the
    # source unit that contains it. The source unit wins because it is the unit with the
    # discourse boundary; the block layer stays lossless provenance.
    return out


def _plan_field_semantics(result, p1) -> list[PlannedUnit]:
    return [PlannedUnit("field_semantics", nid, "field", _primary_mode(node))
            for nid, node in _nodes_of_type(result, "field")]


def _plan_transition_semantics(result, p1) -> list[PlannedUnit]:
    out = [PlannedUnit("transition_semantics", nid, "transition", _primary_mode(node))
           for nid, node in _nodes_of_type(result, "transition")]
    # The two `optional_parallel_feature` records (AC "33", DC "41") have no from/to and
    # are carried on their stage, not as transition nodes. They are planned explicitly so
    # they cannot be forgotten — the Package 3 driver had no dispatcher entry for them.
    for stage in sorted(getattr(result, "stages", []), key=lambda s: s.stage_id):
        for i, _feature in enumerate(getattr(stage, "parallel_features", []) or []):
            out.append(PlannedUnit("transition_semantics",
                                   f"{stage.stage_id}#parallel_feature:{i}",
                                   "parallel_feature", getattr(stage, "mode", "unscoped")))
    return out


def _plan_applicability_cue(result, p1) -> list[PlannedUnit]:
    """LAST RESORT ONLY.

    This family runs on a unit only when the deterministic resolver left a dimension
    ``unknown``. Enumerating every unit would spend six figures of calls to re-derive what
    Phase 1 already resolved, and would let the weakest source overwrite stronger ones.
    """
    out = []
    settled = _deterministically_settled_scope(result, p1)
    for ctype in ("requirement", "table", "figure", "section", "source_unit"):
        for nid, node in _nodes_of_type(result, ctype):
            unresolved = [d.dimension for d in (getattr(node, "applicability", None) or [])
                          if getattr(d, "resolution_status", None) == "unknown"]
            # A unit whose scope the STRUCTURE already settles is not a gap. Measured on
            # the completed 9,231-call run: 2,312 of the 2,378 `applicability_cue` calls
            # were planned for units that are deterministically `common` — no mode token
            # in their identifier, caption, own section title or ANY ancestor title, and
            # no ownership edge — and every one of them correctly abstained, then counted
            # as a missing required field. The model was being asked to find in prose a
            # fact the prose does not contain and the graph already knows.
            # See `scope_inheritance` for the measurement.
            if nid in settled:
                continue
            if unresolved and _has_body(node):
                out.append(PlannedUnit("applicability_cue", nid, ctype,
                                       _primary_mode(node)))
    return out


def _deterministically_settled_scope(result, p1) -> set:
    """Unit ids whose `mode` scope the deterministic structure already answers.

    `common` and `conflict` are ANSWERS, not gaps, and neither can be improved by asking a
    model to read the unit's own prose — which is why this consults
    `is_deterministically_settled` rather than only `resolution_status == "unknown"`.
    """
    from .scope_inheritance import (SectionIndex, build_adjacency,       # noqa: PLC0415
                                    is_positively_resolved, resolve_unit_scope)
    from .contracts import SourceVocabulary                              # noqa: PLC0415
    vocabulary = getattr(result, "vocabulary", None)
    if vocabulary is None:
        docs = getattr(result, "fsm_docs", None) or {}
        vocabulary = SourceVocabulary.from_fsm_docs(docs) if docs else SourceVocabulary()
    if not getattr(vocabulary, "mode_tokens", ()):
        # No FSM input means no authority to name a mode, and therefore none to declare a
        # unit common either. Plan every call, exactly as before.
        return set()
    sections = SectionIndex.from_phase1_rows(_phase1_section_rows(p1))
    adjacency = build_adjacency(result.store)
    settled = set()
    for ctype in ("requirement", "table", "figure", "section", "source_unit"):
        for nid, _node in _nodes_of_type(result, ctype):
            res = resolve_unit_scope(nid, store=result.store, sections=sections,
                                     vocabulary=vocabulary,
                                     all_modes=vocabulary.mode_tokens,
                                     adjacency=adjacency)
            # ONLY A POSITIVELY RESOLVED SCOPE RETIRES A CALL — `resolved` (a specific
            # scope the structure proves) or `common` (universality the structure proves).
            #
            # `unknown` does NOT. An unscoped unit is exactly the case the last-resort
            # family exists for: Package C deliberately removed `local_text` from
            # `build_candidates`, so the unit's own prose has never been read by the
            # deterministic pass, and that prose is the only evidence left. Retiring the
            # call would mean rebranding "we did not look" as "there is nothing there" —
            # which is the same error as calling absence of scope `common`.
            #
            # `conflict` does not retire one either: a contradiction between two
            # equal-strength structural routes is precisely where a reading of the local
            # text could break the tie.
            if is_positively_resolved(res):
                settled.add(nid)
    return settled


def _phase1_section_rows(p1):
    """Phase 1's section records, whichever accessor this Phase 1 object exposes."""
    for attr in ("sections", "section_rows"):
        rows = getattr(p1, attr, None)
        if isinstance(rows, dict):
            return list(rows.values())
        if isinstance(rows, list):
            return rows
    return []


def _plan_relation_generate(result, p1) -> list[PlannedUnit]:
    """Only units that actually have candidate endpoints.

    A relation packet with an empty candidate list asks the model to invent endpoints,
    which is the one thing the family forbids. Such a unit is excluded with a reason.
    """
    out = []
    pass  # merged: same file
    builder = PacketBuilder(p1, result)
    for ctype in ("requirement", "transition"):
        for nid, node in _nodes_of_type(result, ctype):
            if not _has_body(node):
                continue
            try:
                cands = builder._candidates_for(nid)
            except Exception:
                cands = []
            if cands:
                out.append(PlannedUnit("relation_generate", nid, ctype,
                                       _primary_mode(node)))
    return out


def _plan_stage_narrative(result, p1) -> list[PlannedUnit]:
    out = [PlannedUnit("stage_narrative", s.stage_id, "stage", getattr(s, "mode", "unscoped"))
           for s in sorted(getattr(result, "stages", []), key=lambda s: s.stage_id)]
    out += [PlannedUnit("stage_narrative", p.route_id, "mode_route",
                        getattr(p, "mode", "unscoped"))
            for p in sorted(getattr(result, "mode_routes", []), key=lambda p: p.route_id)]
    return out


def _plan_section_prose(result, p1) -> list[PlannedUnit]:
    """One call per SECTION that has ordinary prose (Package E §5.3).

    Measured on this corpus: 338 packets, complete rendered request p50 1,442 tokens,
    p90 1,892, max 7,113 against a 9,216-token ceiling. Nothing splits.
    """
    by_section: dict[str, list[str]] = {}
    for uid, u in getattr(p1, "source_units", {}).items():
        if u.get("discourse_role") != "ordinary_prose":
            continue
        by_section.setdefault(str(u.get("section_id")), []).append(uid)
    out = []
    for sid in sorted(by_section):
        node = result.store.nodes.get(sid)
        out.append(PlannedUnit("section_prose", sid, "section",
                               _primary_mode(node) if node else "unscoped"))
    return out


# ---------------------------------------------------------------------------
# Package F planners
# ---------------------------------------------------------------------------

def _plan_source_unit_family(result, p1, family: str, roles: tuple[str, ...]
                             ) -> list[PlannedUnit]:
    """One call per canonical source unit of the given discourse role(s).

    This is what closes ``EXPLICITLY_UNSUPPORTED``. Package E left 636 note /
    definition-entry / example source units with no family: `passage_enrichment` stopped
    planning them when Package D replaced the text-unit layer, and `section_prose` covers
    ordinary prose only. They were DECLARED rather than silently absent, which is the right
    way to leave a gap — and this is the edit that closes it.

    The roles come from ``families_fgh.SOURCE_ROLE_FAMILY`` rather than being repeated
    here, so a role added to that map is scheduled AND accounted in one place. A role in
    the corpus that maps to no family would otherwise be invisible in exactly the way this
    function exists to prevent.
    """
    out = []
    for uid in sorted(p1.source_units):
        unit = p1.source_units[uid]
        if str(unit.get("discourse_role")) not in roles:
            continue
        if not str(unit.get("text") or "").strip():
            continue
        node = result.store.nodes.get(uid)
        out.append(PlannedUnit(family, uid, "source_unit",
                               _primary_mode(node) if node else "unscoped"))
    return out


def _roles_for(family: str) -> tuple[str, ...]:
    from .prompts import SOURCE_ROLE_FAMILY
    return tuple(sorted(r for r, f in SOURCE_ROLE_FAMILY.items() if f == family))


def _plan_definition_semantics(result, p1) -> list[PlannedUnit]:
    return _plan_source_unit_family(result, p1, "definition_semantics",
                                    _roles_for("definition_semantics"))


def _plan_note_semantics(result, p1) -> list[PlannedUnit]:
    return _plan_source_unit_family(result, p1, "note_semantics",
                                    _roles_for("note_semantics"))


def _plan_example_semantics(result, p1) -> list[PlannedUnit]:
    return _plan_source_unit_family(result, p1, "example_semantics",
                                    _roles_for("example_semantics"))


def _plan_requirement_assertions(result, p1) -> list[PlannedUnit]:
    """Exactly the population `requirement_semantics` plans, by construction.

    Derived from the other planner rather than re-implemented: the two families read the
    same unit, and a divergence in the two enumerations would present as "the
    decomposition missed some requirements" when the truth is that it was never asked.
    """
    return [PlannedUnit("requirement_assertions", u.unit_id, u.source_type, u.mode)
            for u in _plan_requirement_semantics(result, p1)]


def _plan_table_semantics(result, p1) -> list[PlannedUnit]:
    return [PlannedUnit("table_semantics", nid, "table", _primary_mode(node))
            for nid, node in _nodes_of_type(result, "table")]


def _plan_figure_semantics(result, p1) -> list[PlannedUnit]:
    return [PlannedUnit("figure_semantics", nid, "figure", _primary_mode(node))
            for nid, node in _nodes_of_type(result, "figure")]


def _plan_fsm_semantics(result, p1) -> list[PlannedUnit]:
    """One call per FSM STATE that has at least one referenced requirement body.

    A state whose transitions reference no requirement is excluded, not attempted: the
    family declares `require_referenced_requirement_bodies`, so an id-only packet is a hard
    `PacketError` rather than a call that could only abstain. Planning it would guarantee
    a blocked disposition, and a blocked call is indistinguishable in the accounting from
    one that failed for a reason worth investigating.
    """
    refs_by_state: dict[str, set[str]] = {}
    for e in result.store.edges.values():
        if e.relation not in ("FROM_STATE", "TO_STATE"):
            continue
        tn = result.store.nodes.get(e.src)
        if tn is None or tn.canonical_type != "transition":
            continue
        tf = tn.metadata_facets or {}
        refs_by_state.setdefault(e.dst, set()).update(
            str(r) for r in (list(tf.get("evcc_refs") or [])
                             + list(tf.get("secc_refs") or [])))
    out = []
    for nid, node in _nodes_of_type(result, "state"):
        refs = {r for r in refs_by_state.get(nid, set()) if p1.requirement_body(r)}
        if not refs:
            continue
        out.append(PlannedUnit("fsm_semantics", nid, "state", _primary_mode(node)))
    return out


_PLANNERS = {
    "applicability_cue": _plan_applicability_cue,
    "section_prose": _plan_section_prose,
    "field_semantics": _plan_field_semantics,
    "passage_enrichment": _plan_passage_enrichment,
    "relation_generate": _plan_relation_generate,
    "requirement_semantics": _plan_requirement_semantics,
    "stage_narrative": _plan_stage_narrative,
    "transition_semantics": _plan_transition_semantics,
    # --- Package F ---
    "definition_semantics": _plan_definition_semantics,
    "note_semantics": _plan_note_semantics,
    "example_semantics": _plan_example_semantics,
    "requirement_assertions": _plan_requirement_assertions,
    "table_semantics": _plan_table_semantics,
    "figure_semantics": _plan_figure_semantics,
    "fsm_semantics": _plan_fsm_semantics,
    # relation_verify is intentionally absent — see the module docstring.
    # canonical_adjudicate (G) and targeted_reconcile (H) are equally absent and for the
    # same reason, one stage later: their inputs are unresolved mentions and reconciliation
    # groups, neither of which exists until Package F's calls have returned. Both are
    # reported as PROJECTIONS with a measured basis, never summed into `planned_total`.
}


# ---------------------------------------------------------------------------
# Whole-run plan
# ---------------------------------------------------------------------------

@dataclass
class WorkPlan:
    units: list[PlannedUnit] = field(default_factory=list)
    excluded: dict[str, dict[str, Any]] = field(default_factory=dict)
    projections: dict[str, Any] = field(default_factory=dict)
    families_planned: tuple[str, ...] = ()
    #: The `--families` selection this plan was built under, or () when unfiltered.
    #: Empty and "all fifteen named explicitly" are deliberately NOT the same thing:
    #: a run that named families is a shaped run whatever it named, and publication
    #: must not depend on how the selection happened to be typed.
    families_selected: tuple[str, ...] = ()
    #: planned_total of the SAME corpus with no selection, so a filtered preflight can
    #: report what fraction of the corpus it covers without a second build.
    full_corpus_total: int = 0
    full_corpus_by_family: dict[str, int] = field(default_factory=dict)

    @property
    def is_filtered(self) -> bool:
        return bool(self.families_selected)

    @property
    def planned_total(self) -> int:
        return len(self.units)

    def by(self, attr: str) -> dict[str, int]:
        counts: dict[str, int] = {}
        for u in self.units:
            counts[getattr(u, attr)] = counts.get(getattr(u, attr), 0) + 1
        return dict(sorted(counts.items()))

    def duplicate_keys(self) -> list[tuple[str, str, str]]:
        seen, dupes = set(), []
        for u in self.units:
            if u.key() in seen:
                dupes.append(u.key())
            seen.add(u.key())
        return dupes

    def to_manifest(self, *, cfg: Phase2Config, lineage: dict[str, Any]
                    ) -> dict[str, Any]:
        return {
            "manifest_kind": "phase2_dry_run_call_manifest",
            "planned_total": self.planned_total,
            "by_prompt_family": self.by("family"),
            "by_source_type": self.by("source_type"),
            "by_mode": self.by("mode"),
            "by_context_variant": self.by("context_variant"),
            "families_planned": list(self.families_planned),
            "families_selected": list(self.families_selected),
            "is_family_filtered": self.is_filtered,
            "full_corpus_total": self.full_corpus_total or self.planned_total,
            "full_corpus_by_family": (self.full_corpus_by_family
                                      or self.by("family")),
            "families_enabled": list(cfg.enabled_families),
            "families_disabled": {f: cfg.disabled_family_reasons.get(f, "")
                                  for f in ALL_FAMILIES
                                  if f not in cfg.enabled_families},
            "excluded_units": self.excluded,
            "relation_verification": self.projections.get("relation_verify", {}),
            "expected_total_calls_including_projection": (
                self.planned_total
                + int(self.projections.get("relation_verify", {})
                      .get("projected_calls", 0))),
            "duplicate_planned_keys": [list(k) for k in self.duplicate_keys()],
            "ordering": ("families in registry order, unit ids sorted within a family; "
                         "this is also the execution order"),
            "accounting_invariant": (
                "planned calls = terminal dispositions = responses + terminal transport "
                "failures. `planned_total` here is computed from the INPUTS before the "
                "run, so it is independent of how many records come back."),
            "lineage": lineage,
        }


#: The families a `--families` selection may name: exactly those with a planner, DERIVED
#: from `_PLANNERS` rather than retyped. `relation_verify`, `canonical_adjudicate` and
#: `targeted_reconcile` are absent because they have no planner — their inputs do not
#: exist until generation has returned, which is why they are reported as projections and
#: never summed into `planned_total`. Selecting one would name a plan that cannot exist.
SELECTABLE_FAMILIES = tuple(sorted(_PLANNERS))


class FamilySelectionError(ValueError):
    """A `--families` value naming something that is not a selectable family."""


def parse_family_selection(value) -> Optional[frozenset]:
    """Normalise a `--families` value to a validated set, or None meaning "all".

    Accepts a comma-separated string, a list of strings (repeated arguments), or a list
    of comma-separated strings.
    """
    if value is None:
        return None
    parts: list[str] = []
    for chunk in ([value] if isinstance(value, str) else list(value)):
        parts.extend(p.strip() for p in str(chunk).split(","))
    names = [p for p in parts if p]
    if not names:
        return None
    unknown = sorted({n for n in names if n not in _PLANNERS})
    if unknown:
        raise FamilySelectionError(
            "unknown prompt family: " + ", ".join(repr(u) for u in unknown)
            + "\n\nvalid families are:\n  " + "\n  ".join(SELECTABLE_FAMILIES)
            + "\n\n(relation_verify, canonical_adjudicate and targeted_reconcile are "
              "not selectable: they are record-driven and have no planner.)")
    return frozenset(names)


def build_work_plan(result, p1, cfg: Phase2Config,
                    families: Optional[frozenset] = None) -> WorkPlan:
    """Enumerate the units to call, honouring config enablement AND an optional selection.

    The selection is applied HERE, at plan construction, and not after packets are built.
    Filtering later would enumerate, pack, render and measure every excluded family's
    units before discarding them — so a filtered preflight would report the unfiltered
    corpus, and a filtered run would pay for the families it was told to skip.

    `full_corpus_*` is computed from the same planners in the same pass, so a filtered
    plan can still say what fraction of the corpus it covers without a second build.
    """
    plan = WorkPlan()
    enabled = tuple(f for f in ALL_FAMILIES if f in cfg.enabled_families)
    selection = frozenset(families) if families else None
    planned_families = []
    for family in enabled:
        planner = _PLANNERS.get(family)
        if planner is None:
            continue
        units = planner(result, p1)
        plan.full_corpus_by_family[family] = len(units)
        plan.full_corpus_total += len(units)
        if selection is not None and family not in selection:
            continue
        plan.units.extend(units)
        planned_families.append(family)
    plan.families_planned = tuple(planned_families)
    plan.families_selected = tuple(sorted(selection)) if selection is not None else ()

    # -- exclusions, always with a reason ---------------------------------
    defined = p1.defined_requirement_ids
    ref_only = sorted(nid for nid, n in _nodes_of_type(result, "requirement")
                      if nid.split(":", 1)[1] not in defined)
    plan.excluded["requirement_semantics"] = {
        "count": len(ref_only),
        "reason": ("reference-only requirement ids: cited by the corpus but never "
                   "defined in it, so there is no body to extract from"),
        "sample_ids": ref_only[:10],
    }
    covered_blocks = [nid for nid, _n in _nodes_of_type(result, "block")]
    plan.excluded["passage_enrichment"] = {
        "count": len(covered_blocks),
        "reason": ("every block is covered by the canonical source unit that contains it "
                   "or by the typed record that owns it (normative unit, table, section, "
                   "figure caption/description); enumerating blocks as well would extract "
                   "the same text twice"),
        "sample_ids": sorted(covered_blocks)[:10],
    }

    # -- projection, clearly labelled -------------------------------------
    gen = sum(1 for u in plan.units if u.family == "relation_generate")
    if "relation_verify" in cfg.enabled_families:
        plan.projections["relation_verify"] = {
            "is_a_projection_not_a_plan": True,
            "generation_calls": gen,
            "proposals_per_generation_call": round(PROPOSALS_PER_GENERATION_CALL, 3),
            "projected_calls": int(round(gen * PROPOSALS_PER_GENERATION_CALL)),
            "basis": ("measured in the frozen Package 3 experiment: 79 proposals from 24 "
                      "relation_generate calls"),
            "note": ("one verification call per proposal, in a FRESH request that sees "
                     "neither the generation reasoning nor any other verdict; the true "
                     "count is known only after generation completes"),
        }
    else:
        plan.projections["relation_verify"] = {
            "is_a_projection_not_a_plan": True, "projected_calls": 0,
            "reason": cfg.disabled_family_reasons.get(
                "relation_verify", "family not enabled")}
    return plan


def write_manifest(path: Path, manifest: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")


# ---------------------------------------------------------------------------
# Source-unit accounting: every eligible unit gets exactly ONE disposition
# ---------------------------------------------------------------------------
# The call plan answers "how many calls?". It does not answer "what happened to every
# source unit?" — and a unit that is simply absent from the plan is indistinguishable
# from one that was lost. This closes that: every node in the deterministic graph is
# assigned one disposition and the total is checked against the node count.

SOURCE_DISPOSITIONS = (
    "PLANNED_LLM_CALL",
    "DETERMINISTIC_ONLY",
    "EXPLICITLY_UNSUPPORTED",
    "UNRESOLVED_INPUT",
    "DUPLICATE_SUPPRESSED",
    "BLOCKED_INVALID_SOURCE",
    "BLOCKED_OVERSIZED_INPUT",
)

#: Node types whose semantics are fully established by Phase 1 and the deterministic
#: Pass-1 build. No prompt family targets them, and that is a decision, not an omission:
#: an LLM asked to re-derive a message name or a timer id could only agree or be wrong.
#:
#: PACKAGE F REMOVED `state` FROM THIS LIST. A state's IDENTITY is still deterministic and
#: still never touched — but its semantic ROLE, the meaning of the branches leaving it and
#: the stage it belongs to are in none of the FSM files, and `fsm_semantics` recovers them
#: from the referenced requirement bodies. A state with no referenced requirement remains
#: unplanned and lands in `EXPLICITLY_UNSUPPORTED` with that reason, which is the honest
#: label: there is nothing in the packet such a call could answer from.
#:
#: `datatype` and `enumeration` are here for the same reason and were MISSING: Package C
#: mints them from the already-parsed `Type` column with a declared `owner_status`, so
#: their content is a column value, not an interpretation. They were falling into
#: `EXPLICITLY_UNSUPPORTED` — 101 nodes labelled "no family supports this" when the truth
#: is "this needs no family", which are opposite findings.
DETERMINISTIC_ONLY_TYPES = (
    "abbreviation", "actor_role", "complex_type", "datatype", "definition",
    "enumeration", "fsm", "message", "response_code", "section", "timer",
)

#: Content that IS sent to the model, inside a larger unit. A table row travels inside
#: its complete table document; a canonical prose source unit travels inside the
#: whole-section `section_prose` packet of its section; every block travels inside the
#: source unit or the typed record that owns it. Enumerating them separately would
#: extract the same source text twice.
DUPLICATE_SUPPRESSED_TYPES = ("table_row",)


def source_unit_accounting(result: Any, p1: Any, plan: "WorkPlan") -> dict[str, Any]:
    """One disposition per source unit, and the equation that must close."""
    planned_ids = {u.unit_id for u in plan.units}
    defined = p1.defined_requirement_ids
    per_unit: dict[str, str] = {}
    reasons: dict[str, list[str]] = {}

    for nid, node in result.store.nodes.items():
        ctype = getattr(node, "canonical_type", None)
        if nid in planned_ids:
            d = "PLANNED_LLM_CALL"
        elif ctype in DETERMINISTIC_ONLY_TYPES:
            d = "DETERMINISTIC_ONLY"
        elif ctype in DUPLICATE_SUPPRESSED_TYPES:
            d = "DUPLICATE_SUPPRESSED"
        elif ctype == "block":
            # Every block is covered by the canonical source unit that contains it or by
            # the typed record that owns it. Phase 1's `source_unit_coverage_complete`
            # gate is what makes that a checked fact rather than an assumption here.
            d = "DUPLICATE_SUPPRESSED"
        elif ctype == "source_unit":
            # An ordinary-prose unit travels inside its section's `section_prose` packet,
            # so it is DUPLICATE_SUPPRESSED rather than unplanned.
            #
            # PACKAGE F CLOSED THE REST. Before F, a note / definition-entry / example unit
            # was `EXPLICITLY_UNSUPPORTED`: `passage_enrichment` stopped planning source
            # units when Package D replaced the text-unit layer, and no family had taken
            # them over. They now have `note_semantics`, `definition_semantics` and
            # `example_semantics`, so they reach the `nid in planned_ids` branch above and
            # never arrive here.
            #
            # Reaching this branch with a role that HAS a family therefore means the unit
            # was not planned — an empty body, or a disabled family — and the two are
            # distinguished rather than merged, because "we chose not to run this family"
            # and "this unit has no text" are different facts.
            from .prompts import SOURCE_ROLE_FAMILY
            role = str((getattr(node, "metadata_facets", None) or {}).get(
                "discourse_role") or "")
            has_text = bool(str(getattr(node, "source_text", "") or "").strip())
            if role == "ordinary_prose":
                d = "DUPLICATE_SUPPRESSED"
            elif role in SOURCE_ROLE_FAMILY and not has_text:
                d = "UNRESOLVED_INPUT"
            else:
                d = "EXPLICITLY_UNSUPPORTED"
        elif ctype == "requirement":
            rid = nid.split(":", 1)[1]
            body = (getattr(node, "source_text", "") or "").strip()
            d = "UNRESOLVED_INPUT" if (rid not in defined or not body) \
                else "BLOCKED_INVALID_SOURCE"
        else:
            d = "EXPLICITLY_UNSUPPORTED"
        per_unit[nid] = d
        reasons.setdefault(d, []).append(nid)

    by_disposition = {d: 0 for d in SOURCE_DISPOSITIONS}
    for d in per_unit.values():
        by_disposition[d] += 1
    by_type: dict[str, dict[str, int]] = {}
    for nid, d in per_unit.items():
        t = str(getattr(result.store.nodes[nid], "canonical_type", "unknown"))
        by_type.setdefault(t, {})[d] = by_type.setdefault(t, {}).get(d, 0) + 1

    total = len(per_unit)
    return {
        "accounting_kind": "phase2_source_unit_accounting",
        "eligible_source_units": total,
        "by_disposition": by_disposition,
        "by_node_type": {k: dict(sorted(v.items())) for k, v in sorted(by_type.items())},
        "sum_of_dispositions": sum(by_disposition.values()),
        "equation_closes": sum(by_disposition.values()) == total,
        "equation": ("all eligible source units = planned + deterministic-only + "
                     "explicitly unsupported + unresolved + duplicate-suppressed + "
                     "invalid-source-blocked + oversized-input-blocked"),
        "sample_ids": {d: sorted(v)[:5] for d, v in sorted(reasons.items())},
        "note": ("`PLANNED_LLM_CALL` counts DISTINCT units; a unit planned by more than "
                 "one family still appears once here, which is why this total is not "
                 "the call count. The call count is `planned_total` in the call "
                 "manifest."),
        "distinct_planned_units": len(planned_ids),
        "planned_calls": plan.planned_total,
        # The two `optional_parallel_feature` records (AC "33", DC "41") are planned
        # units that are NOT graph nodes: they have no from/to state and are carried on
        # their stage. They are named here rather than left as a two-unit gap between
        # `distinct_planned_units` and `PLANNED_LLM_CALL`.
        "planned_units_not_backed_by_a_node": sorted(
            planned_ids - set(result.store.nodes)),
    }
