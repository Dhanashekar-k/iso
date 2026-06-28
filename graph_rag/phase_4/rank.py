#!/usr/bin/env python3
"""Phase 4 - Stage 4.2: budgeted ranking of the expansion bundle.

Deterministic depth-capped expansion (Stage 4.1) plateaus and, if you crank the
depth to chase coverage, the bundle explodes (measured: depth-3 all-layers ->
median 274 / max 780 nodes). The fix is NOT more depth - it is a ranked budget:
keep the N nodes most relevant to the seeds, drop the rest.

We rank with **personalized PageRank** on the induced subgraph of the reached
nodes, restarting at the seeds. Edges are weighted by layer so dependency/sequence
proximity counts more than reference/structure scaffolding. Seeds are always kept.

Local NetworkX - no GDS, no server. At this graph size it is instant.
"""
from __future__ import annotations

from typing import Any, Optional

# Layer weights for the random walk. Dependency/sequence carry protocol meaning;
# reference is weaker; structure is scaffolding. (Structure edges only appear here
# if expansion included them; by default it does not.)
LAYER_WEIGHTS = {"dependency": 1.0, "sequence": 1.0, "reference": 0.35, "structure": 0.1}

# Edge types whose targets are governing requirements / preconditions / governed
# protocol elements - the high-value nodes we must not let the budget drop.
DEPENDENCY_VIA = {"DEPENDS_ON", "REQUIRES_PRECONDITION", "CONSTRAINS",
                  "GOVERNS_TRANSITION", "GOVERNS_FIELD", "GOVERNS_MESSAGE",
                  "GOVERNS_TIMER", "TRIGGERS", "HAS_MESSAGE", "HAS_RESPONSE"}


def _ppr_python(H, alpha: float, pers: Optional[dict], weight: str,
                max_iter: int = 200, tol: float = 1e-9) -> dict[str, float]:
    """Pure-Python personalized PageRank (power iteration). Fallback for when
    scipy is unavailable. Fine for graphs of this size (a few hundred nodes)."""
    nodes = list(H.nodes())
    n = len(nodes)
    if n == 0:
        return {}
    out_w = {u: sum(d.get(weight, 1.0) for _, _, d in H.out_edges(u, data=True)) for u in nodes}
    if pers and sum(pers.values()) > 0:
        s = sum(pers.values())
        p = {u: pers.get(u, 0.0) / s for u in nodes}
    else:
        p = {u: 1.0 / n for u in nodes}
    x = {u: p[u] for u in nodes}
    dangling = [u for u in nodes if out_w[u] == 0.0]
    for _ in range(max_iter):
        xlast = x
        x = {u: 0.0 for u in nodes}
        dsum = sum(xlast[u] for u in dangling)
        for u in nodes:
            if out_w[u] > 0.0:
                xu = alpha * xlast[u]
                for _, v, d in H.out_edges(u, data=True):
                    x[v] += xu * d.get(weight, 1.0) / out_w[u]
        for u in nodes:
            x[u] += alpha * dsum * p[u] + (1.0 - alpha) * p[u]
        if sum(abs(x[u] - xlast[u]) for u in nodes) < tol * n:
            break
    return x


def rank_and_trim(G, visited: dict[str, dict[str, Any]], seed_ids: list[str], *,
                  max_nodes: int = 60, layer_weights: Optional[dict[str, float]] = None,
                  damping: float = 0.85, msg_quota: int = 8) -> list[tuple[str, float]]:
    """Rank the reached nodes by personalized PageRank and trim to `max_nodes`.

    Returns [(node_id, score)] ordered best-first. Seeds are guaranteed to be in
    the result (score-boosted to the top) even if PageRank would rank them low.
    """
    import networkx as nx

    lw = layer_weights or LAYER_WEIGHTS
    nodes = set(visited)
    seeds_in = [s for s in seed_ids if s in nodes]

    # induced weighted subgraph over the reached nodes (collapse parallel edges,
    # summing layer weights so a pair linked by several meaningful edges ranks up)
    H = nx.DiGraph()
    H.add_nodes_from(nodes)
    for u, v, d in G.subgraph(nodes).edges(data=True):
        w = lw.get(d.get("layer"), 0.2)
        if H.has_edge(u, v):
            H[u][v]["weight"] += w
        else:
            H.add_edge(u, v, weight=w)

    if H.number_of_nodes() == 0:
        return []

    # personalization: restart at the seeds (uniform over seeds); fall back to
    # uniform over all nodes if no seed survived into the subgraph
    if seeds_in:
        pers = {n: (1.0 if n in set(seeds_in) else 0.0) for n in H.nodes()}
    else:
        pers = None

    try:
        pr = nx.pagerank(H, alpha=damping, personalization=pers, weight="weight")
    except nx.PowerIterationFailedConvergence:
        pr = nx.pagerank(H, alpha=damping, personalization=pers, weight="weight",
                         max_iter=500, tol=1e-4)
    except (ModuleNotFoundError, ImportError):
        # networkx routes pagerank through scipy; if scipy is absent, use a
        # self-contained power-iteration implementation (graph is tiny).
        pr = _ppr_python(H, damping, pers, "weight")

    seed_set = set(seeds_in)
    pr_order = [n for n, _ in sorted(pr.items(), key=lambda kv: -kv[1])]

    # Quota-based selection so the budget cannot crowd out the nodes the answer
    # actually needs. Priority, in order:
    #   1. seeds (always)
    #   2. message nodes (scarce, high-value for message_recall) up to msg_quota
    #   3. dependency-reached nodes (governing reqs / preconditions: the WHOLE
    #      point of the graph) - these were being dropped by pure top-N PageRank
    #   4. fill remaining budget by PageRank score
    kept: list[str] = []
    seen: set[str] = set()

    def take(n: str) -> None:
        if n in pr and n not in seen:
            seen.add(n); kept.append(n)

    for n in seeds_in:
        take(n)

    msg_added = 0
    for n in pr_order:
        if len(kept) >= max_nodes or msg_added >= msg_quota:
            break
        if G.nodes.get(n, {}).get("node_type") == "message" and n not in seen:
            take(n); msg_added += 1

    for n in pr_order:
        if len(kept) >= max_nodes:
            break
        if visited.get(n, {}).get("via") in DEPENDENCY_VIA and n not in seen:
            take(n)

    for n in pr_order:
        if len(kept) >= max_nodes:
            break
        take(n)

    return [(n, pr.get(n, 0.0)) for n in kept]
