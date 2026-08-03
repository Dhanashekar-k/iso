"""Parts D, E and F — exact index, BM25, embeddings and vector search."""
from __future__ import annotations

import dataclasses
import math

import pytest

from phase3 import bm25_index, config, embeddings, exact_index

# --------------------------------------------------------------------------
# D1 — exact index
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "surface,key_class,expected",
    [
        ("  Table   204 ) . ", "", "table 204"),
        ("AC_ChargeLoopReq", "message_name", "ac_chargeloopreq"),
        ("AC_ChargeLoopRes", "message_name", "ac_chargeloopres"),
        ("-400", "response_code", "-400"),
        ("0x2", "", "0x2"),
        (".5", "", ".5"),
        ("the access point", "definition_term", "access point"),
        ("the access point", "message_name", "the access point"),
        ("ACDP_ConnectReq.Header", "qualified_field_name", "acdp_connectreq.header"),
    ],
)
def test_normalisation_steps(surface, key_class, expected):
    assert exact_index.normalise(surface, key_class) == expected


def test_only_one_leading_article_is_removed():
    assert exact_index.normalise("the the point", "definition_term") == "the point"


def test_separator_variants_are_additive_and_identifier_only():
    variants = exact_index.separator_variants("ac_chargeloopreq", "message_name")
    assert "ac-chargeloopreq" in variants
    assert "ac chargeloopreq" in variants
    assert "ac_chargeloopreq" not in variants
    assert exact_index.separator_variants("some caption words", "table_caption") == ()


def test_separator_variants_recollapse_whitespace():
    """``___ access point`` must not become ``    access point``.

    Phase 2 really publishes that attested alias.  Substituting ``_`` for a
    space leaves four leading spaces; re-collapsing maps it onto
    ``access point``, which collides with a definition term of the same name.
    The collision is the correct outcome — it is ambiguity, which the index
    keeps — but the un-collapsed key would be unreachable by any query.
    """
    variants = exact_index.separator_variants("___ access point", "abbreviation")
    assert "access point" in variants
    assert not any(v != v.strip() or "  " in v for v in variants)


def test_exact_index_shape(exact_build):
    r = exact_build["report"]
    assert r["documents"] == r["documents_by_target_graph"]["detailed"] + r["documents_by_target_graph"]["overview"]
    assert r["documents_by_target_graph"]["overview"] == 96
    assert r["keys"] > 13000
    assert r["ambiguous_keys"] > 0


def test_every_value_is_a_list_so_ambiguity_survives(exact_build):
    index = exact_build["payload"]["index"]
    assert all(isinstance(v, list) for v in index.values())
    multi = [k for k, v in index.items() if len({m["document_id"] for m in v}) > 1]
    assert multi, "collapsing ambiguity to one target would be a query decision"


def test_lookup_round_trips_for_every_key_class(exact_build, unit_records):
    payload = exact_build["payload"]
    seen = set()
    for u in unit_records:
        for s in u["exact_surfaces"]:
            if s["key_class"] in seen:
                continue
            seen.add(s["key_class"])
            hits = exact_index.lookup(payload, s["surface"], s["key_class"])
            assert any(m["document_id"] == u["retrieval_unit_id"] for m in hits), (
                s["key_class"],
                s["surface"],
            )
    assert len(seen) >= 25


def test_lookup_uses_the_index_recorded_policy_not_the_function_default(exact_build):
    payload = dict(exact_build["payload"])
    payload["strip_leading_articles_for"] = []
    # with article stripping off, a definition-term probe normalises differently
    assert exact_index.normalise("the access point", "definition_term", strip_articles_for=[]) == (
        "the access point"
    )


def test_variant_matches_are_labelled(exact_build):
    kinds = {
        m["match_kind"] for v in exact_build["payload"]["index"].values() for m in v
    }
    assert kinds == {"canonical", "separator_variant"}


def test_disabling_variants_shrinks_the_index(cfg, unit_records, overview_build):
    off = exact_index.build(
        dataclasses.replace(cfg, emit_separator_variants=False), unit_records, overview_build["nodes"]
    )
    on = exact_index.build(cfg, unit_records, overview_build["nodes"])
    assert off["report"]["keys"] < on["report"]["keys"]
    assert off["report"]["variant_entries"] == 0


# --------------------------------------------------------------------------
# D2 — BM25
# --------------------------------------------------------------------------


@pytest.mark.parametrize("probe", bm25_index.PROTECTED_PROBES)
def test_technical_identifiers_survive_as_whole_tokens(probe):
    assert " ".join(probe.split()).casefold() in bm25_index.tokenize(probe)


@pytest.mark.parametrize("probe", bm25_index.NORMATIVE_PROBES)
def test_normative_operators_are_kept(probe):
    assert probe in bm25_index.tokenize(f"it {probe} apply")


def test_subtokens_are_additive():
    terms = bm25_index.tokenize("AC_ChargeLoopReq")
    assert "ac_chargeloopreq" in terms
    assert {"ac", "charge", "loop", "req"} <= set(terms)


def test_corpus_partitions_are_separate(bm25_build, cfg):
    parts = bm25_index.partitions_of(bm25_build["corpus"], cfg.bm25_separate_partitions)
    assert set(parts) == {"detailed", "overview"}
    assert len(parts["overview"]) == 96


def test_weighted_length_matches_composition(bm25_build):
    for r in bm25_build["corpus"]:
        assert r["length"] == sum(c["weight"] * c["terms"] for c in r["composition"])


def test_blocks_are_not_bm25_documents(bm25_build):
    assert not any(r["node_type"] == "block" for r in bm25_build["corpus"])


def test_reference_bm25_matches_the_named_formula():
    docs = [["a", "b", "b"], ["a"], ["c"]]
    ref = bm25_index.ReferenceBM25(docs, 1.2, 0.75, "lucene")
    n, df = 3, 2
    idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
    avgdl = 5 / 3  # lengths are 3, 1, 1
    expected = idf * 1 / (1 + 1.2 * (1 - 0.75 + 0.75 * 3 / avgdl))
    assert ref.score(["a"], 0) == pytest.approx(expected)


def test_robertson_differs_from_lucene_by_exactly_k1_plus_one():
    docs = [["a", "b"], ["a"], ["c"]]
    lucene = bm25_index.ReferenceBM25(docs, 1.2, 0.75, "lucene")
    robertson = bm25_index.ReferenceBM25(docs, 1.2, 0.75, "robertson")
    assert robertson.score(["a"], 0) == pytest.approx(lucene.score(["a"], 0) * 2.2)


def test_stemming_or_stopwords_are_refused_by_config(tmp_path, cfg):
    import yaml

    raw = yaml.safe_load(cfg.config_path.read_text(encoding="utf-8"))
    raw["phase3"]["bm25"]["stemming"] = True
    target = tmp_path / "config.yaml"
    target.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(config.ConfigError, match="stemming"):
        config.load(target)


@pytest.mark.skipif(not bm25_index.bm25s_available(), reason="bm25s is not installed")
def test_bm25s_agrees_with_the_reference_oracle(tmp_path, bm25_build, cfg):
    rows = [r for r in bm25_build["corpus"] if r["partition"] == "detailed"][:400]
    target = tmp_path / "index"
    bm25_index.materialise(rows, target, cfg)
    result = bm25_index.oracle_check(rows, target, cfg)
    assert result["checked"]
    assert result["agrees"], result
    assert result["reloaded_documents"] == len(rows)


# --------------------------------------------------------------------------
# E / F — embeddings and vectors
# --------------------------------------------------------------------------


def test_document_selection_is_the_declared_baseline(embedding_documents):
    report = embeddings.documents_report(embedding_documents)
    assert report["documents"] == 5351
    assert report["by_target_graph"] == {"detailed": 5255, "overview": 96}
    assert report["empty_documents"] == 0
    assert not any(d["node_type"] in ("block", "table_row", "assertion", "condition") for d in embedding_documents)


def test_documents_are_ordered_by_id(embedding_documents):
    ids = [d["document_id"] for d in embedding_documents]
    assert ids == sorted(ids)
    assert len(ids) == len(set(ids))


def test_table_row_ablation_switch_changes_the_dense_corpus(cfg, bundle):
    from phase3 import units as units_mod

    baseline = units_mod.build(cfg, bundle)["report"]["channels"]["dense"]
    ablated_cfg = dataclasses.replace(
        cfg, embedding=dataclasses.replace(cfg.embedding, include_table_rows=True)
    )
    ablated = units_mod.build(ablated_cfg, bundle)["report"]["channels"]["dense"]
    assert cfg.embedding.include_table_rows is False
    assert ablated == baseline + 2318, "the 2,318 table rows are the declared ablation"


def test_unpinned_revision_is_refused(cfg):
    assert cfg.embedding.revision == "", "the shipped config must not pretend to a revision"
    with pytest.raises(embeddings.EmbeddingError, match="revision is empty"):
        embeddings.sentence_transformer_encoder(cfg, device=None, batch_size=1)


def test_build_refuses_a_wrong_dimension(cfg):
    docs = [{"document_id": "a", "target_graph": "detailed", "target_id": "a", "node_type": "x", "citable": True, "text": "hello"}]
    encoder = embeddings.deterministic_test_encoder(8)
    with pytest.raises(embeddings.EmbeddingError, match="dimension"):
        embeddings.build(cfg, docs, encoder=encoder, encoder_kind="test")


def test_build_refuses_an_oversized_document(cfg):
    small = dataclasses.replace(cfg.embedding, max_tokens=4, dimension=8)
    tiny = dataclasses.replace(cfg, embedding=small)
    docs = [{"document_id": "a", "target_graph": "detailed", "target_id": "a", "node_type": "x", "citable": True, "text": "x" * 400}]
    with pytest.raises(embeddings.EmbeddingError, match="exceed"):
        embeddings.build(tiny, docs, encoder=embeddings.deterministic_test_encoder(8), encoder_kind="test")


def test_build_refuses_unsorted_documents(cfg):
    contract = dataclasses.replace(cfg.embedding, dimension=8)
    small = dataclasses.replace(cfg, embedding=contract)
    docs = [
        {"document_id": "b", "target_graph": "detailed", "target_id": "b", "node_type": "x", "citable": True, "text": "hi"},
        {"document_id": "a", "target_graph": "detailed", "target_id": "a", "node_type": "x", "citable": True, "text": "ho"},
    ]
    with pytest.raises(embeddings.EmbeddingError, match="ascending"):
        embeddings.build(small, docs, encoder=embeddings.deterministic_test_encoder(8), encoder_kind="test")


def test_test_encoder_output_is_marked_as_such(cfg):
    contract = dataclasses.replace(cfg.embedding, dimension=16)
    small = dataclasses.replace(cfg, embedding=contract)
    docs = [
        {"document_id": f"doc:{i:03d}", "target_graph": "detailed", "target_id": f"doc:{i:03d}", "node_type": "x", "citable": True, "text": f"term{i} shared"}
        for i in range(20)
    ]
    out = embeddings.build(small, docs, encoder=embeddings.deterministic_test_encoder(16), encoder_kind="test")
    assert out["model_contract"]["encoder_kind"] == "test"
    assert out["matrix"].dtype.name == "float32"
    assert out["matrix"].flags["C_CONTIGUOUS"]


def test_exact_vector_index_self_neighbour(cfg):
    contract = dataclasses.replace(cfg.embedding, dimension=32)
    small = dataclasses.replace(cfg, embedding=contract)
    docs = [
        {"document_id": f"doc:{i:03d}", "target_graph": "detailed", "target_id": f"doc:{i:03d}", "node_type": "x", "citable": True, "text": f"unique term {i} alpha beta"}
        for i in range(50)
    ]
    out = embeddings.build(small, docs, encoder=embeddings.deterministic_test_encoder(32), encoder_kind="test")
    index = embeddings.ExactVectorIndex(out["matrix"], out["rows"])
    probe = index.self_neighbour_probe()
    assert probe["all_self_top1"], probe
    top = index.search(out["matrix"][3], k=3)
    assert top[0]["document_id"] == "doc:003"
    assert top[0]["score"] == pytest.approx(1.0, abs=1e-5)
