"""Synthetic HTML table fixtures for Phase 1 row-classification unit tests.

Each fixture is one physical ``<table>`` fragment in the same shape the OCR source
produces: ``<td>``-only unless the case is explicitly about ``<th>``. Keeping these
tiny and self-contained is deliberate - parser behaviour must be testable without
the 568-page corpus.
"""
from __future__ import annotations


def _tbl(rows: list[list[str]], *, th_rows: int = 0, attrs: str = "") -> str:
    """Render ``rows`` as an HTML table; the first ``th_rows`` rows use ``<th>``."""
    out = [f"<table{(' ' + attrs) if attrs else ''}>"]
    for i, row in enumerate(rows):
        tag = "th" if i < th_rows else "td"
        cells = "".join(f"<{tag}>{c}</{tag}>" for c in row)
        out.append(f"<tr>{cells}</tr>")
    out.append("</table>")
    return "".join(out)


# 1. the ordinary case: one header row, several data rows
SIMPLE = _tbl([
    ["Element name", "Type", "Semantics"],
    ["ResponseCode", "simpleType:responseCodeType", "Acknowledgement status of the message."],
    ["ServiceID", "simpleType:serviceIDType", "Identifies an offered service."],
])

# 2. a genuine two-level header carried by a colspan group cell
TWO_LEVEL_COLSPAN = (
    "<table>"
    '<tr><td>ResponseCode</td><td colspan="2">V2G application layer messages</td></tr>'
    "<tr><td>ResponseCode</td><td>AC_ChargeParameterDiscoveryRes</td><td>AC_ChargeLoopRes</td></tr>"
    "<tr><td>OK</td><td>x</td><td>x</td></tr>"
    "<tr><td>FAILED</td><td></td><td>x</td></tr>"
    "</table>"
)

# 3. a genuine two-level header carried by a rowspan stub column
TWO_LEVEL_ROWSPAN = (
    "<table>"
    '<tr><td rowspan="2">Parameter name</td><td>Implementation</td><td>Implementation</td></tr>'
    "<tr><td>EVCC</td><td>SECC</td></tr>"
    "<tr><td>V2G_EVCC_CommunicationSetup_Timer</td><td>x</td><td></td></tr>"
    "<tr><td>V2G_SECC_CommunicationSetup_Timer</td><td></td><td>x</td></tr>"
    "</table>"
)

# 4. header band with a blank label -> deterministic col_<i> key
BLANK_HEADER_CELLS = _tbl([
    ["Parameter", "", "Unit"],
    ["V2G_SECC_Sequence_Timeout", "60", "s"],
    ["V2G_EVCC_Msg_Timeout", "10", "s"],
])

# 5. duplicate header labels -> deterministic '#2' disambiguation
DUPLICATE_HEADER_NAMES = _tbl([
    ["Value", "Value", "Meaning"],
    ["0", "1", "Reserved"],
    ["2", "3", "Defined"],
])

# 6. header narrower than the data rows -> 'partial' mapping, no fabrication
HEADER_WIDTH_MISMATCH = (
    "<table>"
    "<tr><td>Name</td><td>Type</td></tr>"
    "<tr><td>SessionID</td><td>sessionIDType</td><td>an extra unlabelled column</td></tr>"
    "<tr><td>TimeStamp</td><td>long</td><td>another extra cell</td></tr>"
    "</table>"
)

# 7. a single row: header-vs-data is genuinely undecidable
ONE_ROW = _tbl([["Byte No.", "1", "2", "3"]])

# 8. explicit <th> covering every row: a justified header-only table
HEADER_ONLY_TH = _tbl([["Column A", "Column B"], ["Column C", "Column D"]], th_rows=2)

# 9. a <tr> carrying no parsable cell alongside real rows
MALFORMED_ROW = (
    "<table>"
    "<tr><td>Cipher suite</td><td>RFC</td></tr>"
    "<tr></tr>"
    "<tr><td>TLS_AES_256_GCM_SHA384</td><td>IETF RFC 5116</td></tr>"
    "</table>"
)

# 10. the first row is a sentence, not a label -> no header may be inferred
AMBIGUOUS_FIRST_ROW = (
    "<table>"
    '<tr><td colspan="2">SessionID in the request message.</td></tr>'
    "<tr><td>[V2G20-463]</td><td>The message shall contain the ResponseCode OK_OldSessionJoined.</td></tr>"
    "<tr><td>[V2G20-464]</td><td>The message shall contain the ResponseCode FAILED_ServiceIDInvalid.</td></tr>"
    "</table>"
)

# 11. every row is short and label-like: the exact shape that used to lose ALL rows
#     (Table 6 - Supported cipher suites)
ALL_ROWS_LABEL_LIKE = _tbl([
    ["Cipher suite", "RFC"],
    ["TLS_AES_256_GCM_SHA384", "IETF RFC 5116"],
    ["TLS_CHACHA20_POLY1305_SHA256", "IETF RFC 8439"],
])

# 12. a row containing an empty cell set (all cells blank) -> 'ignored'
BLANK_DATA_ROW = _tbl([
    ["Name", "Value"],
    ["", ""],
    ["V2G_SECC_Sequence_Timeout", "60"],
])

# 13. a data row whose first cell repeats the header (mid-table repeated header)
REPEATED_HEADER_ROW = _tbl([
    ["Element name", "Type"],
    ["SessionID", "sessionIDType"],
    ["Element name", "Type"],
    ["TimeStamp", "long"],
])
