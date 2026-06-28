"""Phase 4: Deterministic NuSMV code generation from Phase 3 IR.

Reads per-mode IR JSON files produced by Phase 3, computes the union
of all states / response codes / timers across modes, and emits a
single unified NuSMV (.smv) model file with:

- MODULE main  — mode variable (frozen), turn-based synchronization
- MODULE EVCC  — state machine, tracking flags, abstract timers
- MODULE SECC  — nondeterministic response-code selection
- FAIRNESS     — one constraint per self-loop state
- CTLSPEC      — safety + liveness properties from Phase 3
"""
