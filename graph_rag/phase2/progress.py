"""Live progress for the LLM stage.

TWO DIFFERENT READERS, TWO DIFFERENT FORMATS
--------------------------------------------
A run of ~9,243 calls is started under `nohup` and watched from a second shell. A
carriage-return progress bar is right for the first case and garbage in the second: a
log file ends up with one enormous line and no history, which is exactly when you need
history. So the reporter checks whether the stream is a terminal:

    TTY      -> one line, rewritten in place, updated at most twice a second
    not TTY  -> a new line every `line_every` calls, or every `line_seconds`

Both carry the same numbers. `tqdm` is used when it is installed AND the stream is a
terminal; otherwise this renders its own bar, because the pipeline's only third-party
dependency is PyYAML and a progress bar is not a reason to add another.

WHY IT SHOWS DISPOSITIONS AND NOT JUST A COUNT
----------------------------------------------
The failure this is meant to catch is systematic, not gradual: a model that emits
reasoning before its JSON, a context window smaller than the packets, a served model
name that does not match. All three produce a bar that advances perfectly normally while
every single call fails. So the live line carries the disposition mix, and the reporter
prints a loud warning the first time the failure rate over the last 50 calls exceeds a
threshold — with the diagnosis attached, at call ~50 rather than at hour six.

THE ETA IS FROM A ROLLING WINDOW
--------------------------------
Not from the mean since start. Throughput changes when the server warms up, when the
family mix changes (a 62-row table is not a one-line NOTE), and when other jobs land on
the node. A mean over six hours hides all of that.
"""
from __future__ import annotations

import collections
import os
import sys
import time
from typing import Any, Optional

#: Dispositions that mean the call did what it was supposed to do.
_OK = ("accepted", "accepted_partial", "abstained", "abstention_no_content_to_publish",
       "verified", "rejected_by_verifier",
       # `expected_abstention` IS a correct outcome and belongs here. It was absent, and
       # in the completed 9,231-call run that single omission produced a false alarm at
       # call 50: the plan is ordered by family, `applicability_cue` runs first, and it
       # abstains BY DESIGN — `abstention_is_expected_by_default=True`, because it is a
       # last-resort family reached only where the deterministic resolver was already
       # silent. 2,329 of its 2,378 calls abstained, correctly. The banner said the run
       # "looks systematic ... Consider stopping now" about the one family whose whole
       # contract is to abstain.
       "expected_abstention")

#: Dispositions that indicate a broken DEPLOYMENT rather than a quiet corpus. These are
#: the only ones that may raise the systemic banner. `semantic_rejection` is deliberately
#: NOT here: it means the model answered and the validator refused, which is the pipeline
#: working, and `table_semantics` alone contributed 139 legitimate ones.
_SYSTEMIC = ("parsing_failure", "schema_failure", "transport_failure",
             "context_too_large", "blocked_oversized_input", "unknown")

#: How many calls a family must contribute to the window before its failure rate is
#: judged. Requiring a family to fill the WHOLE window would defeat the per-family split:
#: two families interleaved never fill it, so a family failing every single call would be
#: silently diluted by a healthy neighbour. Requiring nothing would fire on the first
#: three calls of a family that has barely started.
_MIN_FAMILY_SAMPLE = 20
#: Dispositions that mean something is wrong with the DEPLOYMENT, not the corpus.
_DIAGNOSE = {
    "parsing_failure":
        "the model is not returning bare JSON. If you are serving a *-Thinking-* "
        "model, serve the Instruct variant: validate_output calls json.loads on the "
        "message with no <think> stripping.",
    "transport_failure":
        "requests are not completing. Check the endpoint is up, that "
        "phase2.llm.model matches /v1/models, and that phase2.llm.timeout_seconds is "
        "long enough for this model under load.",
    "context_too_large":
        "packets exceed the served context. --max-model-len must cover input PLUS "
        "output: 9,216 + 4,096 needs 16,384.",
    "parsing_failure":
        "no JSON could be read from the responses. If you are serving a *-Thinking-* "
        "model, serve the Instruct variant. Otherwise check `finish_reason` in "
        "attempts.jsonl: `length` means the output budget is too small for this family.",
    "schema_failure":
        "answers are not matching the family contract. If they cluster in one family, "
        "check phase2.llm.max_output_tokens — a truncated answer arrives as a schema "
        "failure and hides its own cause.",
}


def _fmt_hms(seconds: float) -> str:
    if seconds != seconds or seconds in (float("inf"), float("-inf")) or seconds < 0:
        return "--:--:--"
    s = int(seconds)
    return f"{s // 3600:d}:{(s % 3600) // 60:02d}:{s % 60:02d}"


class Progress:
    """Call `.update(record)` once per completed call; `.close()` at the end.

    Thread safety: `execute` runs its coroutines on ONE event loop thread, so
    `on_record` is never re-entered concurrently and no lock is needed here.
    """

    def __init__(self, total: int, *, label: str = "calls", resumed: int = 0,
                 overall_total: Optional[int] = None, stream=None,
                 window: int = 50, line_every: int = 25, line_seconds: float = 60.0,
                 warn_at: float = 0.9, enabled: bool = True) -> None:
        self.total = max(0, int(total))
        self.label = label
        self.resumed = int(resumed)
        self.overall_total = overall_total
        self.stream = stream or sys.stderr
        self.window = window
        self.line_every = max(1, line_every)
        self.line_seconds = line_seconds
        self.warn_at = warn_at
        # Deliberately enabled even when there is nothing to issue. A resumed run with
        # `to_run == []` printing NOTHING is the wrong signal: it is indistinguishable
        # from a run that failed to start, and it is exactly the moment you want to be
        # told "9,231 already answered, 0 to issue".
        self.enabled = enabled

        self.n = 0
        self.by_disposition: collections.Counter = collections.Counter()
        self._recent: collections.deque = collections.deque(maxlen=window)
        self._times: collections.deque = collections.deque(maxlen=window)
        self._t0 = time.monotonic()
        self._last_emit = 0.0
        self._last_line_n = 0
        self._warned: set[str] = set()
        self._tty = bool(getattr(self.stream, "isatty", lambda: False)())
        self._bar = None
        self._closed = False

        if not self.enabled:
            return
        if self.total and self._tty \
                and os.environ.get("PHASE2_NO_TQDM") not in ("1", "true"):
            try:
                from tqdm import tqdm            # noqa: PLC0415 - optional
                self._bar = tqdm(total=self.total, unit="call", dynamic_ncols=True,
                                 file=self.stream, desc=label, smoothing=0.0)
            except ImportError:
                self._bar = None
        head = (f"{self.total:,} {label} to issue" if self.total
                else f"{label}: nothing to issue")
        if self.resumed:
            head += f"   ({self.resumed:,} already answered, reused)"
        if self.overall_total:
            head += f"   [{self.overall_total:,} planned in total]"
        print(head, file=self.stream, flush=True)

    # ------------------------------------------------------------------ rate
    def _rate(self) -> float:
        """Calls per second over the rolling window, or since start if too few."""
        if len(self._times) >= 2:
            span = self._times[-1] - self._times[0]
            if span > 0:
                return (len(self._times) - 1) / span
        elapsed = time.monotonic() - self._t0
        return (self.n / elapsed) if elapsed > 0 else 0.0

    def _eta(self) -> float:
        r = self._rate()
        return ((self.total - self.n) / r) if r > 0 else float("inf")

    def _summary(self) -> str:
        ok = sum(v for k, v in self.by_disposition.items() if k in _OK)
        bad = self.n - ok
        parts = [f"ok {ok:,}"]
        if bad:
            top = [f"{k} {v:,}" for k, v in self.by_disposition.most_common()
                   if k not in _OK][:3]
            parts.append("bad " + str(bad) + " (" + ", ".join(top) + ")")
        r = self._rate()
        parts.append(f"{r * 60:.0f}/min" if r else "--/min")
        parts.append(f"eta {_fmt_hms(self._eta())}")
        return "  ".join(parts)

    # ---------------------------------------------------------------- update
    def update(self, record: Any) -> None:
        if not self.enabled or self._closed or not self.total:
            return
        disp = getattr(record, "disposition", None) or "unknown"
        self.n += 1
        self.by_disposition[disp] += 1
        now = time.monotonic()
        self._times.append(now)
        self._recent.append((getattr(record, "family", None) or "unknown", disp))
        self._check_systematic_failure()

        if self._bar is not None:
            self._bar.update(1)
            self._bar.set_postfix_str(self._summary(), refresh=False)
            return
        if self._tty:
            if now - self._last_emit < 0.5 and self.n < self.total:
                return
            self._last_emit = now
            self._write_tty_line()
        else:
            if (self.n - self._last_line_n) < self.line_every \
                    and (now - self._last_emit) < self.line_seconds \
                    and self.n < self.total:
                return
            self._last_emit = now
            self._last_line_n = self.n
            self._write_log_line()

    def _write_tty_line(self) -> None:
        frac = self.n / self.total if self.total else 1.0
        width = 28
        filled = int(width * frac)
        bar = "#" * filled + "." * (width - filled)
        pct = 100 * frac
        self.stream.write(
            f"\r  [{bar}] {self.n:,}/{self.total:,} {pct:5.1f}%  {self._summary()}   ")
        self.stream.flush()

    def _write_log_line(self) -> None:
        pct = 100 * self.n / self.total if self.total else 100.0
        elapsed = _fmt_hms(time.monotonic() - self._t0)
        print(f"  {self.n:,}/{self.total:,} ({pct:5.1f}%)  elapsed {elapsed}  "
              f"{self._summary()}", file=self.stream, flush=True)

    # ------------------------------------------------- systematic failure
    def _check_systematic_failure(self) -> None:
        """Say it at call 50, not at hour six — but only about a real deployment fault.

        FAMILY-AWARE, and the two changes are inseparable.

        1. Only `_SYSTEMIC` dispositions can raise it. The old test was `d not in _OK`,
           which made every disposition guilty until listed innocent, and
           `expected_abstention` was not listed.
        2. The window is judged PER FAMILY. The plan is ordered by family, so the first 50
           calls are 50 calls of ONE family; a rate computed across the window is a rate
           for whichever family happens to be running, presented as a rate for the run.
           A cluster is only meaningful against the family that produced it, and the
           banner now names that family and its exact reason counts.

        Reproduced by `test_fifty_legitimate_abstentions_do_not_warn`, which replays the
        real first-50 shape.
        """
        if len(self._recent) < self._recent.maxlen:
            return
        by_family: dict = {}
        for fam, disp in self._recent:
            by_family.setdefault(fam, []).append(disp)
        for fam in sorted(by_family):
            window = by_family[fam]
            # A handful of calls from a family that has only just started is not a
            # cluster; require a real sample from THAT family before judging it.
            if len(window) < min(_MIN_FAMILY_SAMPLE, self._recent.maxlen):
                continue
            bad = [d for d in window if d in _SYSTEMIC]
            if not bad or len(bad) / len(window) < self.warn_at:
                continue
            counts = collections.Counter(bad)
            worst = counts.most_common(1)[0][0]
            key = f"{fam}:{worst}"
            if key in self._warned:
                continue
            self._warned.add(key)
            hint = _DIAGNOSE.get(worst, "")
            reasons = ", ".join(f"{d}={n}" for d, n in sorted(counts.items()))
            sep = "!" * 76
            print(f"\n{sep}\n"
                  f"!! FAMILY `{fam}`: {len(bad)} of its last {len(window)} calls "
                  f"failed.\n"
                  f"!! exact reasons: {reasons}\n"
                  f"!! These are DEPLOYMENT failures, not quiet evidence — the rest of "
                  f"this\n"
                  f"!! family will most likely fail the same way. Consider stopping "
                  f"now.\n"
                  + (f"!!\n!! {hint}\n" if hint else "")
                  + f"{sep}\n", file=self.stream, flush=True)

    # ----------------------------------------------------------------- close
    def close(self) -> None:
        if not self.enabled or self._closed:
            return
        self._closed = True
        if not self.total:
            return
        if self._bar is not None:
            self._bar.close()
        elif self._tty:
            self.stream.write("\n")
            self.stream.flush()
        elapsed = time.monotonic() - self._t0
        print(f"  {self.label}: {self.n:,} issued in {_fmt_hms(elapsed)} "
              f"({self.n / elapsed * 60:.0f}/min)" if elapsed > 0 else
              f"  {self.label}: {self.n:,} issued", file=self.stream, flush=True)
        for k, v in self.by_disposition.most_common():
            print(f"     {k:34s} {v:,}", file=self.stream, flush=True)

    # ------------------------------------------------------- wrapping helper
    def wrap(self, fn):
        """Return a callback that updates this reporter and then calls `fn`.

        The executor already uses `on_record` to append to records.jsonl. Progress is
        additive, so it wraps rather than replaces — dropping the existing callback
        would stop the run being resumable, which is a much worse trade than no bar.
        """
        def _cb(rec):
            try:
                self.update(rec)
            except Exception:                                       # noqa: BLE001
                pass          # a progress bar may never take a run down
            if fn is not None:
                fn(rec)
        return _cb


# ---------------------------------------------------------------------------
# Out-of-band monitor: read a run's records.jsonl from another shell
# ---------------------------------------------------------------------------

def report_run(run_root, planned_total: Optional[int] = None, stream=None,
               families: Optional[frozenset] = None,
               planned_by_family: Optional[dict] = None) -> int:
    """Where is the run up to, and did a restart repeat work?

    Reads `records.jsonl` live and is safe to run while the run is going: the file is
    append-only and each line is flushed. Counts DISTINCT call_ids, because a repeated
    call_id means either the resume did not reuse or two processes are writing — and a
    line count would hide both.
    """
    import json
    from pathlib import Path

    stream = stream or sys.stdout
    root = Path(run_root)
    rec = root / "records.jsonl"
    if not rec.is_file():
        print(f"no {rec} — the run has not started, or the run root is wrong.",
              file=stream)
        return 1

    lines = partial = 0
    by_call: dict[str, dict] = {}
    dupes: collections.Counter = collections.Counter()
    for raw in rec.open(encoding="utf-8"):
        raw = raw.strip()
        if not raw:
            continue
        lines += 1
        try:
            r = json.loads(raw)
        except json.JSONDecodeError:
            partial += 1          # the last line of a live file may be half-written
            continue
        cid = r.get("call_id")
        if not cid:
            continue
        if cid in by_call:
            dupes[cid] += 1
        by_call[cid] = r

    if families:
        by_call = {k: v for k, v in by_call.items() if v.get("family") in families}
        planned_by_family = {k: v for k, v in (planned_by_family or {}).items()
                             if k in families}
        planned_total = sum(planned_by_family.values()) or None

    done = len(by_call)
    print(f"run root            : {root.resolve()}", file=stream)
    if families:
        print(f"family selection    : {', '.join(sorted(families))}", file=stream)
    print(f"records.jsonl lines : {lines:,}", file=stream)
    line = f"DISTINCT calls done : {done:,}"
    if planned_total:
        line += f"  of {planned_total:,} planned  ({100 * done / planned_total:.1f}%)"
    print(line, file=stream)
    if partial:
        print(f"partial/unparsable  : {partial}   (expected: the last line of a live "
              f"file can be half-written)", file=stream)

    repeated = sum(dupes.values())
    if repeated:
        print(f"\nREPEATED calls      : {repeated:,} recorded more than once "
              f"({len(dupes):,} distinct)", file=stream)
        print("  -> either the restart did not reuse, or two processes are writing to "
              "this run root.", file=stream)

    counts = collections.Counter(r.get("disposition") for r in by_call.values())
    ok = sum(v for k, v in counts.items() if k in _OK)
    print(f"\nby disposition      : {ok:,} ok / {done - ok:,} not", file=stream)
    for k, v in counts.most_common():
        mark = "   " if k in _OK else " ! "
        print(f"  {mark}{str(k):34s} {v:,}", file=stream)

    # Per family, against the plan — which is the question a sequential-model run asks:
    # "which families are still outstanding, and can I stop this model yet?"
    fam = collections.Counter(r.get("family") for r in by_call.values())
    ok_fam = collections.Counter(r.get("family") for r in by_call.values()
                                 if r.get("disposition") in _OK)
    print("\nby family           :", file=stream)
    keys = sorted(set(fam) | set(planned_by_family or {}))
    complete = []
    for k in keys:
        planned = (planned_by_family or {}).get(k)
        line = f"     {str(k):26s} {fam.get(k, 0):>6,} done"
        if planned:
            pct = 100.0 * fam.get(k, 0) / planned
            line += f" / {planned:>6,} planned  ({pct:5.1f}%)  ok {ok_fam.get(k, 0):>6,}"
            if fam.get(k, 0) >= planned:
                complete.append(k)
        print(line, file=stream)
    if planned_by_family:
        outstanding = [k for k in planned_by_family if k not in complete]
        print(f"\ncomplete families   : {len(complete)} of {len(planned_by_family)}",
              file=stream)
        if outstanding:
            print(f"outstanding         : {', '.join(sorted(outstanding))}", file=stream)
        else:
            print("outstanding         : none — every selected family has a record for "
                  "every planned call", file=stream)
    return 0
