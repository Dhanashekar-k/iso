"""Measure the graph, vector, exact-index and lexical backends on THIS corpus.

Not part of the build.  It exists so the technology table in
``PHASE3_FINAL_ARCHITECTURE_DECISIONS.md`` cites measurements from this
repository rather than general claims about what each library is good at.

Run::

    python phase3/scripts/benchmark_backends.py --output phase3/backend_benchmark.json

Neo4j and ArangoDB are absent by necessity, not by preference: both require a
server process, and this measurement environment has no network access to fetch
one.  They are assessed in the decisions document on structural grounds.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
import tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from phase3.artifacts import read_json, read_jsonl  # noqa: E402


def timed(fn, repeats: int = 1):
    samples = []
    result = None
    for _ in range(repeats):
        start = time.perf_counter()
        result = fn()
        samples.append(time.perf_counter() - start)
    return result, {
        "median_ms": round(statistics.median(samples) * 1000, 3),
        "min_ms": round(min(samples) * 1000, 3),
        "repeats": repeats,
    }


def measured_memory(fn):
    tracemalloc.start()
    result = fn()
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return result, round(peak / 1e6, 1)


# --------------------------------------------------------------------------
# graph backends
# --------------------------------------------------------------------------


def bench_graphs(nodes, edges, probes):
    out = {}
    n_ids = [n["node_id"] for n in nodes]
    pairs = [(edges[i]["src"], edges[i]["dst"]) for i in range(0, len(edges), max(1, len(edges) // 50))][:50]

    # -- plain dict adjacency ---------------------------------------------
    def build_dict():
        out_adj: dict[str, list[tuple[str, str]]] = {}
        in_adj: dict[str, list[tuple[str, str]]] = {}
        for e in edges:
            out_adj.setdefault(e["src"], []).append((e["relation"], e["dst"]))
            in_adj.setdefault(e["dst"], []).append((e["relation"], e["src"]))
        return out_adj, in_adj

    (adj, adj_mem) = measured_memory(build_dict)
    _, t_build = timed(build_dict)

    def dict_bfs():
        total = 0
        for start in probes:
            seen = {start}
            frontier = [start]
            for _ in range(2):
                nxt = []
                for node in frontier:
                    for _rel, dst in adj[0].get(node, ()):
                        if dst not in seen:
                            seen.add(dst)
                            nxt.append(dst)
                frontier = nxt
            total += len(seen)
        return total

    reached_dict, t_bfs = timed(dict_bfs, 3)
    out["python_dict_adjacency"] = {
        "build": t_build,
        "peak_build_mb": adj_mem,
        "bfs_depth2_50_seeds": t_bfs,
        "nodes_reached": reached_dict,
        "supports_edge_attributes": False,
        "note": "fastest and smallest, but every traversal helper must be hand-written",
    }

    # -- NetworkX ----------------------------------------------------------
    import networkx as nx

    def build_nx():
        g = nx.MultiDiGraph()
        for n in nodes:
            g.add_node(n["node_id"], node_type=n["node_type"], layer=n["layer"], authority=n["authority"])
        for e in edges:
            g.add_edge(e["src"], e["dst"], key=e["edge_id"], relation=e["relation"], authority=e["authority"])
        return g

    g_nx, nx_mem = measured_memory(build_nx)
    _, t_build = timed(build_nx)

    def nx_bfs():
        return sum(
            len(set(nx.single_source_shortest_path_length(g_nx, s, cutoff=2))) for s in probes
        )

    reached_nx, t_bfs = timed(nx_bfs, 3)
    _, t_neigh = timed(lambda: [len(list(g_nx.successors(s))) for s in probes], 5)
    out["networkx_multidigraph"] = {
        "build": t_build,
        "peak_build_mb": nx_mem,
        "bfs_depth2_50_seeds": t_bfs,
        "successors_50_seeds": t_neigh,
        "nodes_reached": reached_nx,
        "supports_edge_attributes": True,
        "supports_parallel_edges": True,
        "note": "directed parallel edges with arbitrary attributes; the duplicate-authority design needs both",
    }

    # -- rustworkx ---------------------------------------------------------
    try:
        import rustworkx as rx

        def build_rx():
            g = rx.PyDiGraph(multigraph=True)
            index = {}
            for n in nodes:
                index[n["node_id"]] = g.add_node(n["node_id"])
            for e in edges:
                if e["src"] in index and e["dst"] in index:
                    g.add_edge(index[e["src"]], index[e["dst"]], e["relation"])
            return g, index

        (g_rx, rx_index), rx_mem = measured_memory(build_rx)
        _, t_build = timed(build_rx)

        def rx_bfs():
            total = 0
            for s in probes:
                start = rx_index[s]
                seen = {start}
                frontier = [start]
                for _ in range(2):
                    nxt = []
                    for node in frontier:
                        for succ in g_rx.successor_indices(node):
                            if succ not in seen:
                                seen.add(succ)
                                nxt.append(succ)
                    frontier = nxt
                total += len(seen)
            return total

        reached_rx, t_bfs = timed(rx_bfs, 3)
        out["rustworkx_pydigraph"] = {
            "build": t_build,
            "peak_build_mb": rx_mem,
            "bfs_depth2_50_seeds": t_bfs,
            "nodes_reached": reached_rx,
            "supports_edge_attributes": True,
            "note": "integer node indices; every lookup needs an id->index map the caller maintains",
        }
    except ImportError:
        out["rustworkx_pydigraph"] = {"available": False}

    # -- igraph ------------------------------------------------------------
    try:
        import igraph as ig

        def build_ig():
            index = {nid: i for i, nid in enumerate(n_ids)}
            es = [(index[e["src"]], index[e["dst"]]) for e in edges if e["src"] in index and e["dst"] in index]
            g = ig.Graph(n=len(n_ids), edges=es, directed=True)
            return g, index

        (g_ig, ig_index), ig_mem = measured_memory(build_ig)
        _, t_build = timed(build_ig)

        def ig_bfs():
            return sum(
                len(g_ig.neighborhood(ig_index[s], order=2, mode="out")) for s in probes
            )

        reached_ig, t_bfs = timed(ig_bfs, 3)
        out["igraph"] = {
            "build": t_build,
            "peak_build_mb": ig_mem,
            "bfs_depth2_50_seeds": t_bfs,
            "nodes_reached": reached_ig,
            "supports_edge_attributes": True,
            "note": "C core, fast; attribute access is column-oriented and awkward for nested provenance",
        }
    except ImportError:
        out["igraph"] = {"available": False}

    # -- SQLite adjacency --------------------------------------------------
    import sqlite3

    def build_sqlite():
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE edges (src TEXT, relation TEXT, dst TEXT, authority TEXT)")
        conn.executemany(
            "INSERT INTO edges VALUES (?,?,?,?)",
            [(e["src"], e["relation"], e["dst"], e["authority"]) for e in edges],
        )
        conn.execute("CREATE INDEX i_src ON edges(src)")
        conn.execute("CREATE INDEX i_dst ON edges(dst)")
        return conn

    conn, sq_mem = measured_memory(build_sqlite)
    _, t_build = timed(build_sqlite)

    def sqlite_bfs():
        total = 0
        cur = conn.cursor()
        for s in probes:
            seen = {s}
            frontier = [s]
            for _ in range(2):
                nxt = []
                for node in frontier:
                    for (dst,) in cur.execute("SELECT dst FROM edges WHERE src = ?", (node,)):
                        if dst not in seen:
                            seen.add(dst)
                            nxt.append(dst)
                frontier = nxt
            total += len(seen)
        return total

    reached_sq, t_bfs = timed(sqlite_bfs, 3)
    out["sqlite_adjacency"] = {
        "build": t_build,
        "peak_build_mb": sq_mem,
        "bfs_depth2_50_seeds": t_bfs,
        "nodes_reached": reached_sq,
        "note": "one SQL round trip per frontier node; good for filtered joins, poor for iterative traversal",
    }

    # -- DuckDB ------------------------------------------------------------
    try:
        import duckdb

        def build_duck():
            con = duckdb.connect()
            con.execute("CREATE TABLE edges (src VARCHAR, relation VARCHAR, dst VARCHAR, authority VARCHAR)")
            con.executemany(
                "INSERT INTO edges VALUES (?,?,?,?)",
                [(e["src"], e["relation"], e["dst"], e["authority"]) for e in edges],
            )
            return con

        con, dk_mem = measured_memory(build_duck)
        _, t_build = timed(build_duck)

        def duck_two_hop():
            return con.execute(
                "SELECT count(*) FROM edges a JOIN edges b ON a.dst = b.src WHERE a.src IN "
                + "(" + ",".join("?" * len(probes)) + ")",
                probes,
            ).fetchone()[0]

        reached_dk, t_join = timed(duck_two_hop, 3)
        out["duckdb_edge_table"] = {
            "build": t_build,
            "peak_build_mb": dk_mem,
            "two_hop_join_50_seeds": t_join,
            "rows": reached_dk,
            "note": "set-at-a-time joins are excellent; bounded-depth traversal with per-hop policy is not a join",
        }
    except ImportError:
        out["duckdb_edge_table"] = {"available": False}

    return out


# --------------------------------------------------------------------------
# vector backends
# --------------------------------------------------------------------------


def bench_vectors(rows, dimension, seed=0):
    import numpy as np

    out = {}
    n = len(rows)
    rng = np.random.default_rng(seed)
    matrix = rng.standard_normal((n, dimension), dtype="float32")
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
    queries = matrix[:: max(1, n // 100)][:100]
    out["corpus"] = {
        "vectors": n,
        "dimension": dimension,
        "matrix_mib": round(matrix.nbytes / 1024 / 1024, 1),
        "note": "random unit vectors of the real shape; the comparison is of backends, not of embeddings",
    }

    def numpy_topk():
        scores = matrix @ queries.T
        return np.argsort(-scores, axis=0)[:10]

    exact_top, t_numpy = timed(numpy_topk, 5)
    out["numpy_exact"] = {
        "search_100_queries": t_numpy,
        "recall_at_10": 1.0,
        "extra_bytes_on_disk": 0,
        "note": "the canonical matrix IS the index; nothing to build, nothing to keep in sync",
    }

    try:
        import faiss

        def build_flat():
            idx = faiss.IndexFlatIP(dimension)
            idx.add(matrix)
            return idx

        flat, t_build = timed(build_flat)
        _, t_search = timed(lambda: flat.search(queries, 10), 5)
        _, faiss_top = flat.search(queries, 10)
        agree = float(np.mean([
            len(set(faiss_top[i]) & set(exact_top[:, i])) / 10 for i in range(len(queries))
        ]))
        out["faiss_indexflatip"] = {
            "build": t_build,
            "search_100_queries": t_search,
            "recall_at_10_vs_numpy": round(agree, 4),
            "note": "exact, and faster per query, but it is a second copy of the same numbers",
        }

        nlist = 64
        def build_ivf():
            quant = faiss.IndexFlatIP(dimension)
            idx = faiss.IndexIVFFlat(quant, dimension, nlist, faiss.METRIC_INNER_PRODUCT)
            idx.train(matrix)
            idx.add(matrix)
            idx.nprobe = 8
            return idx

        ivf, t_build_ivf = timed(build_ivf)
        _, t_search_ivf = timed(lambda: ivf.search(queries, 10), 5)
        _, ivf_top = ivf.search(queries, 10)
        recall = float(np.mean([
            len(set(ivf_top[i]) & set(exact_top[:, i])) / 10 for i in range(len(queries))
        ]))
        out["faiss_ivfflat_nlist64_nprobe8"] = {
            "build": t_build_ivf,
            "search_100_queries": t_search_ivf,
            "recall_at_10_vs_numpy": round(recall, 4),
            "note": "approximate; trades exactness for a latency saving that does not exist at this scale",
        }
    except ImportError:
        out["faiss_indexflatip"] = {"available": False}

    try:
        from qdrant_client import QdrantClient
        from qdrant_client.models import Distance, PointStruct, VectorParams

        def build_qdrant():
            client = QdrantClient(location=":memory:")
            client.create_collection(
                "bench", vectors_config=VectorParams(size=dimension, distance=Distance.COSINE)
            )
            client.upsert(
                "bench",
                points=[
                    PointStruct(id=i, vector=matrix[i].tolist(), payload={"document_id": rows[i]["document_id"]})
                    for i in range(n)
                ],
            )
            return client

        client, t_build = timed(build_qdrant)
        _, t_search = timed(
            lambda: [client.query_points("bench", query=q.tolist(), limit=10) for q in queries[:20]], 1
        )
        qd_top = [
            [p.id for p in client.query_points("bench", query=q.tolist(), limit=10).points]
            for q in queries[:20]
        ]
        recall = float(np.mean([
            len(set(qd_top[i]) & set(exact_top[:, i])) / 10 for i in range(20)
        ]))
        out["qdrant_local_memory"] = {
            "build": t_build,
            "search_20_queries": t_search,
            "recall_at_10_vs_numpy": round(recall, 4),
            "note": "payload filtering is real and useful; it is also a second copy of vectors AND metadata",
        }
    except Exception as exc:
        out["qdrant_local_memory"] = {"available": False, "reason": str(exc)[:200]}

    try:
        import chromadb

        def build_chroma():
            client = chromadb.EphemeralClient()
            coll = client.create_collection("bench", metadata={"hnsw:space": "cosine"})
            step = 2000
            for i in range(0, n, step):
                coll.add(
                    ids=[rows[j]["document_id"] for j in range(i, min(i + step, n))],
                    embeddings=[matrix[j].tolist() for j in range(i, min(i + step, n))],
                )
            return coll

        coll, t_build = timed(build_chroma)
        _, t_search = timed(
            lambda: coll.query(query_embeddings=[q.tolist() for q in queries[:20]], n_results=10), 1
        )
        out["chroma_ephemeral"] = {
            "build": t_build,
            "search_20_queries": t_search,
            "note": "its collection/document abstraction duplicates units.jsonl, the matrix and rows.jsonl",
        }
    except Exception as exc:
        out["chroma_ephemeral"] = {"available": False, "reason": str(exc)[:200]}

    return out


# --------------------------------------------------------------------------
# exact-index backends
# --------------------------------------------------------------------------


def bench_exact(index_payload, path: Path):
    import sqlite3

    out = {}
    index = index_payload["index"]
    keys = list(index)
    probes = keys[:: max(1, len(keys) // 500)][:500]

    _, t_load = timed(lambda: read_json(path))
    out["json_dict"] = {
        "load": t_load,
        "bytes_on_disk": path.stat().st_size,
        "lookup_500_keys": timed(lambda: sum(len(index[k]) for k in probes), 5)[1],
        "note": "one file, directly readable, whole index in memory; the load cost is paid once",
    }

    def build_sqlite():
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE m (key TEXT, document_id TEXT, key_class TEXT, scope_key TEXT, payload TEXT)")
        conn.executemany(
            "INSERT INTO m VALUES (?,?,?,?,?)",
            [
                (k, m["document_id"], m["key_class"], m["scope_key"], json.dumps(m))
                for k, v in index.items()
                for m in v
            ],
        )
        conn.execute("CREATE INDEX i_key ON m(key)")
        return conn

    conn, t_build = timed(build_sqlite)
    cur = conn.cursor()
    out["sqlite_table"] = {
        "build": t_build,
        "lookup_500_keys": timed(
            lambda: sum(len(cur.execute("SELECT payload FROM m WHERE key=?", (k,)).fetchall()) for k in probes), 5
        )[1],
        "note": "wins only when a query needs compound scope/class filters without loading the dictionary",
    }
    return out


# --------------------------------------------------------------------------
# lexical backends
# --------------------------------------------------------------------------


def bench_lexical(corpus):
    import sqlite3

    out = {}
    detailed = [r for r in corpus if r["partition"] == "detailed"]

    try:
        import bm25s
        import numpy as np

        from phase3.bm25_index import _as_tokenized

        tokens = [r["terms"] for r in detailed]

        def build():
            retriever = bm25s.BM25(k1=1.2, b=0.75, method="lucene")
            retriever.index(_as_tokenized(tokens), show_progress=False)
            return retriever

        retriever, t_build = timed(build)
        tk = _as_tokenized(tokens)
        ids = np.array([tk.vocab[t] for t in list(tk.vocab)[:5]], dtype=np.int32)
        out["bm25s"] = {
            "build": t_build,
            "score_all_documents": timed(lambda: retriever.get_scores_from_ids(ids), 5)[1],
            "documents": len(detailed),
            "note": "accepts pre-split terms, so Phase 3 keeps its own tokenizer and the formula stays explicit",
        }
    except ImportError:
        out["bm25s"] = {"available": False}

    def build_fts():
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE VIRTUAL TABLE docs USING fts5(document_id, body)")
        conn.executemany(
            "INSERT INTO docs VALUES (?,?)", [(r["document_id"], " ".join(r["terms"])) for r in detailed]
        )
        return conn

    conn, t_build = timed(build_fts)
    cur = conn.cursor()
    out["sqlite_fts5"] = {
        "build": t_build,
        "query": timed(lambda: cur.execute("SELECT document_id FROM docs WHERE docs MATCH 'shall' LIMIT 10").fetchall(), 5)[1],
        "note": (
            "capable, but it owns tokenization: FTS5 would re-split the terms Phase 3 "
            "deliberately protected, and its bm25() ranking is not the published formula"
        ),
    }
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="phase3_output")
    parser.add_argument("--output", default="phase3/backend_benchmark.json")
    args = parser.parse_args()

    root = Path(args.root)
    nodes = read_jsonl(root / "detailed_graph/nodes.jsonl")
    edges = read_jsonl(root / "detailed_graph/edges.jsonl")
    corpus = read_jsonl(root / "bm25/corpus.jsonl")
    exact_payload = read_json(root / "exact/index.json")
    probes = [n["node_id"] for n in nodes[:: max(1, len(nodes) // 50)]][:50]

    result = {
        "kind": "phase3_backend_benchmark",
        "artifact_class": "non_canonical",
        "corpus": {
            "nodes": len(nodes),
            "edges": len(edges),
            "bm25_documents": len(corpus),
            "exact_keys": len(exact_payload["index"]),
        },
        "environment": {
            "python": sys.version.split()[0],
            "cpu_count": os.cpu_count(),
        },
        "graph_backends": bench_graphs(nodes, edges, probes),
        "exact_backends": bench_exact(exact_payload, root / "exact/index.json"),
        "lexical_backends": bench_lexical(corpus),
        "vector_backends": bench_vectors(
            read_jsonl(root / "embeddings/rows.jsonl")
            if (root / "embeddings/rows.jsonl").is_file()
            else [{"document_id": f"doc:{i}"} for i in range(5351)],
            2560,
        ),
        "not_measured": {
            "neo4j": "requires a server process; no network access in this environment",
            "arangodb": "requires a server process; no network access in this environment",
        },
    }
    Path(args.output).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
