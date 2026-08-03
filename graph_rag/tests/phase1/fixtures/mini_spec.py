"""Builders for tiny synthetic specs, so fragment-merging and gate behaviour can be
tested end-to-end through the real Phase 1 builder without the full corpus."""
from __future__ import annotations

BOILERPLATE = (
    "Copied with the permission of ANSI on behalf of ISO in connection with USDOT.\n"
    "\n"
    "Copying not permitted. ©ISO. All rights reserved.\n"
)


def table_html(rows: list[list[str]], *, caption_attr: str | None = None) -> str:
    attr = f' caption="{caption_attr}"' if caption_attr else ""
    body = "".join(
        "<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows
    )
    return f"<table{attr}>{body}</table>"


HEADER3 = ["Element name", "Type", "Semantics"]


def rows3(prefix: str, n: int = 2) -> list[list[str]]:
    return [[f"{prefix}{i}", f"simpleType:{prefix}{i}Type",
             f"Semantics of {prefix}{i}."] for i in range(1, n + 1)]


def spec(*parts: str) -> str:
    """Join document parts with blank lines, mimicking the stitched markdown."""
    return "\n\n".join(p.strip("\n") for p in parts) + "\n"


def clause(cid: str, title: str) -> str:
    return f"## {cid} {title}"


def caption(num: int | str, title: str) -> str:
    return f"Table {num} — {title}"


# --- named merge scenarios -------------------------------------------------

def two_numbered_tables_adjacent() -> str:
    """Table 131 then an explicitly captioned Table 132, separated only by OCR
    boilerplate. MUST NOT merge - this is the audited Table 131/132 failure."""
    return spec(
        clause("8.3.5.3.37", "Dynamic_SMDTControlMode"),
        caption(131, "Semantics and type definition for Dynamic_SMDTControlMode"),
        table_html([HEADER3, *rows3("Dyn")]),
        clause("8.3.5.3.38", "Scheduled_SMDTControlMode"),
        "The elements of this message are used according to Table 132.",
        caption(132, "Semantics and type definition for Scheduled_SMDTControlMode"),
        BOILERPLATE,
        table_html([HEADER3, *rows3("Sched")]),
    )


def continuation_fragment() -> str:
    """One captioned table whose rows continue in an adjacent captionless fragment
    with the same repeated header. MUST merge."""
    return spec(
        clause("8.3.5.3.40", "ContinuedType"),
        caption(140, "Semantics and type definition for ContinuedType"),
        table_html([HEADER3, *rows3("Cont", 2)]),
        table_html([HEADER3, *rows3("More", 2)]),
    )


def fragment_after_heading() -> str:
    """A captionless fragment on the far side of a section heading. MUST NOT merge."""
    return spec(
        clause("8.1", "First"),
        caption(200, "First table"),
        table_html([HEADER3, *rows3("A")]),
        clause("8.2", "Second"),
        table_html([HEADER3, *rows3("B")]),
    )


def fragment_incompatible_header() -> str:
    """An adjacent captionless fragment with a different column count. MUST NOT merge."""
    return spec(
        clause("8.1", "First"),
        caption(210, "First table"),
        table_html([HEADER3, *rows3("A")]),
        table_html([["Only", "Two"], ["x", "y"], ["p", "q"]]),
    )


def fragment_non_adjacent() -> str:
    """A captionless fragment separated from the open table by several prose blocks.
    MUST NOT merge."""
    filler = "\n\n".join(f"Unrelated normative paragraph number {i}." for i in range(1, 7))
    return spec(
        clause("8.1", "First"),
        caption(220, "First table"),
        table_html([HEADER3, *rows3("A")]),
        filler,
        table_html([HEADER3, *rows3("B")]),
    )


def same_caption_text_different_number() -> str:
    """Identical caption wording but a different table number and clause.
    MUST NOT merge."""
    return spec(
        clause("8.1", "First"),
        caption(230, "Semantics and type definition"),
        table_html([HEADER3, *rows3("A")]),
        clause("8.2", "Second"),
        caption(231, "Semantics and type definition"),
        table_html([HEADER3, *rows3("B")]),
    )


def cipher_suite_spec() -> str:
    """The Table 6 shape: every row short and label-like."""
    return spec(
        clause("7.7.3.4", "TLS cipher suites"),
        caption(6, "Supported cipher suites"),
        table_html([["Cipher suite", "RFC"],
                    ["TLS_AES_256_GCM_SHA384", "IETF RFC 5116"],
                    ["TLS_CHACHA20_POLY1305_SHA256", "IETF RFC 8439"]]),
    )
