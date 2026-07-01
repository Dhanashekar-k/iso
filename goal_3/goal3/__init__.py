"""Goal 3 — agentic, evidence-grounded textual candidate-attack generation for
ISO 15118-20.

Pipeline (this stage stops at TEXTUAL analysis; no NuSMV):

    Planner -> [outer loop over modes] -> [inner loop:
        Retriever (Graph RAG self-reflection)
        -> Generator (Dolev-Yao-style candidate hypothesis)
        -> Evaluator (verdict + revised candidate queries)
        -> Retriever again if more evidence is needed]
    -> final textual candidate-attack analysis per (mode, candidate).

The Retriever and the CVE threat-pattern tool are EXISTING subsystems that this
package ADAPTS (it does not reimplement them):
    - graph_rag/                Goal 1 evidence retriever
    - cve_threat_model/         CVE ID/text -> textual threat-pattern abstraction
"""

__all__ = []
__version__ = "0.1.0"
