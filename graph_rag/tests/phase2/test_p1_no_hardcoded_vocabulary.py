"""Package C §3.2 / §8.2.11 — Pass 1 owns no hardcoded ISO semantic vocabulary.

The rule this file enforces is narrow and mechanical, because a vague version of it is
worthless:

    A Pass-1 module may not contain a STRING LITERAL that is an ISO domain term.

"String literal" means an `ast.Constant` that is not a docstring — comments and
docstrings are where the removed vocabulary is *documented*, and documenting it is the
opposite of relying on it. `ast` is used rather than `grep` precisely so the explanatory
prose in `source_vocabulary.py` (which necessarily names `conductive`, `EVCC`, `BPT` …)
does not have to be written in code-review shorthand to keep the check green.

What counts as an ISO domain term is itself a list, and a list is what this file is
about — so it is written down once, here, in the TEST, where its only power is to fail a
build. It has no effect on any output.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from tests.merged_source import parse_region

REPO = Path(__file__).resolve().parents[2]

#: Every Pass-1 module. If a module joins the deterministic path it belongs here.
# (merged file, region). The merge put several of these modules in one file, and one of
# those files — `contracts.py` — is where the closed ISO vocabularies are legitimately
# DECLARED. Scanning the whole file would either fail on a correct declaration or have to
# be weakened, so this gate addresses the REGION. The property is unchanged.
PASS1_MODULES = (
    ("phase2/structural.py", "phase_2.p2core.pass1_build"),
    ("phase2/structural.py", "phase_2.p2core.protocol_model"),
    ("phase2/structural.py", "phase_2.p2core.applicability_pass1"),
    ("phase2/structural.py", "phase_2.p2core.applicability_resolve"),
    ("phase2/contracts.py", "phase_2.p2core.source_vocabulary"),
    ("phase2/structural.py", "phase_2.p2core.fsm_contract"),
    ("phase2/validation.py", "phase_2.p2core.pass1_validate"),
)

#: ISO domain terms. Grouped by the §3.2 bullet they belong to, so a failure names the
#: rule that was broken and not just the word.
FORBIDDEN_TERMS: dict[str, tuple[str, ...]] = {
    "actor names": ("EVCC", "SECC", "EVSE", "EV"),
    "mode / applicability values": ("AC", "DC", "WPT", "ACDP", "BPT",
                                    "CONDUCTIVE", "WIRELESS", "UNIDIRECTIONAL"),
    "mode keywords": ("conductive", "wireless", "bidirectional", "discharging",
                      "reverse power", "unidirectional", "dynamic control mode",
                      "scheduled control mode"),
    "message names": ("SessionSetupReq", "AuthorizationReq", "ServiceDiscoveryReq",
                      "supportedAppProtocolReq"),
    "certificate / security concepts": ("PnC", "EIM", "certificate_validation",
                                        "TLS", "OEMProvisioningCertificate"),
    "process names": ("charging_process", "authorization_process",
                      "certificate_installation"),
}

#: Values that are Pass-2 CONTRACT vocabulary, not extraction vocabulary: they name a
#: dimension or a status, and removing them would not make the pass less hardcoded, only
#: less typed. `DYNAMIC`/`SCHEDULED` appear only inside `DEFERRED_DIMENSIONS` reasons.
ALLOWED_EXACT = {
    "transfer_family", "connection", "directionality", "control", "service_variant",
}


def _literals(path: Path, region=None) -> list[tuple[int, str]]:
    """Every non-docstring string constant in the module, with its line number."""
    tree = (parse_region(path, region) if region else
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path)))
    docstrings: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)):
            body = getattr(node, "body", None) or []
            if body and isinstance(body[0], ast.Expr) and \
                    isinstance(body[0].value, ast.Constant) and \
                    isinstance(body[0].value.value, str):
                docstrings.add(id(body[0].value))
    out: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                and id(node) not in docstrings:
            out.append((getattr(node, "lineno", 0), node.value))
    return out


def _hits(value: str) -> list[tuple[str, str]]:
    """(rule, term) for every forbidden term appearing as a WHOLE TOKEN in `value`."""
    if value in ALLOWED_EXACT:
        return []
    found: list[tuple[str, str]] = []
    for rule, terms in FORBIDDEN_TERMS.items():
        for term in terms:
            pattern = rf"(?<![A-Za-z0-9_]){re.escape(term)}(?![A-Za-z0-9_])"
            if re.search(pattern, value):
                found.append((rule, term))
    return found


@pytest.mark.parametrize(
    "relpath,region", PASS1_MODULES,
    ids=[f"{r.split('/')[-1]}::{m.rsplit('.', 1)[-1]}" for r, m in PASS1_MODULES])
def test_pass1_module_contains_no_iso_domain_literal(relpath, region):
    path = REPO / relpath
    assert path.is_file(), relpath
    offences = [(line, rule, term, value[:120])
                for line, value in _literals(path, region)
                for rule, term in _hits(value)]
    assert not offences, (
        f"{relpath} contains hardcoded ISO vocabulary in executable string literals "
        f"(§3.2). Derive it from the source instead:\n" +
        "\n".join(f"  line {ln}: [{rule}] {term!r} in {val!r}"
                  for ln, rule, term, val in offences))


def test_the_check_can_actually_fail():
    """A guard whose detector cannot fire is the vacuous-gate bug in test form."""
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as fh:
        fh.write('"""A docstring naming EVCC and conductive must NOT trip this."""\n'
                 'GOOD = "transfer_family"\n'
                 'BAD = "EVCC"\n')
        tmp = Path(fh.name)
    try:
        offences = [(ln, r, t) for ln, v in _literals(tmp) for r, t in _hits(v)]
        assert [(r, t) for _ln, r, t in offences] == [("actor names", "EVCC")], offences
    finally:
        tmp.unlink()


def test_the_vocabulary_actually_used_comes_from_the_fsm_files():
    """The positive half: what Pass 1 matched on equals what the FSM files say."""
    import json
    report = REPO / "phase2_output" / "deterministic" / "phase2_validation_report.json"
    if not report.is_file():
        pytest.skip("no installed phase2_output/")
    rep = json.loads(report.read_text(encoding="utf-8"))
    gate = next((g for g in rep["gates"]
                 if g["gate"] == "applicability_vocabulary_is_source_derived"), None)
    assert gate is not None, "the source-derived-vocabulary gate is missing"
    assert gate["passed"], gate
    obs = gate["observed"]
    assert obs["mode_tokens"] == obs["fsm_report_modes"]
    assert obs["actor_names"] == sorted(set(obs["legend"].values()))
