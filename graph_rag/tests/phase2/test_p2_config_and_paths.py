"""Configuration loading, path resolution and HTTP-transport wiring.

Cheap and offline. These exist because the two defects they pin were both invisible
until something actually ran: a path that silently resolved against the shell's working
directory, and an endpoint marshalled through environment-variable names the reader did
not read.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from phase2.config import (CONFIG_NAMES, LLMConfig, Phase2Config,
                                          PathsConfig, find_config, load_config)

REPO = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# Path resolution: one policy, no dependence on the shell
# ---------------------------------------------------------------------------

def test_config_paths_resolve_against_the_config_file_not_the_cwd(tmp_path,
                                                                  monkeypatch):
    (tmp_path / "phase1_output").mkdir()
    (tmp_path / "msd").mkdir()
    (tmp_path / "config.yaml").write_text(
        "phase2:\n"
        "  phase1_root: phase1_output\n"
        "  fsm_dir: msd\n"
        "  output_root: phase2_output\n"
        "  run_root: run_here\n", encoding="utf-8")
    elsewhere = tmp_path / "somewhere" / "deep"
    elsewhere.mkdir(parents=True)
    monkeypatch.chdir(elsewhere)                 # a completely unrelated cwd

    cfg = load_config(tmp_path / "config.yaml")
    r = cfg.resolved_paths()
    assert r["phase1_root"] == tmp_path / "phase1_output"
    assert r["fsm_root"] == tmp_path / "msd"
    assert r["run_root"] == tmp_path / "run_here"
    # …and emphatically NOT relative to where the shell happened to be
    assert elsewhere not in r["run_root"].parents


def test_absolute_config_paths_are_left_alone(tmp_path):
    (tmp_path / "config.yaml").write_text(
        f"phase2:\n  phase1_root: {tmp_path / 'abs_p1'}\n", encoding="utf-8")
    cfg = load_config(tmp_path / "config.yaml")
    assert cfg.resolved_paths()["phase1_root"] == tmp_path / "abs_p1"


def test_the_repository_config_supplies_every_path_and_they_exist():
    cfg = load_config(REPO / "config.yaml")
    r = cfg.resolved_paths()
    assert r["phase1_root"] == REPO / "phase1_output"
    assert r["phase2_root"] == REPO / "phase2_output" / "deterministic"
    assert r["run_root"] == REPO / "phase2_output" / "full_run"
    assert r["fsm_root"].resolve() == (REPO / "inputs" / "message_sequence_diagram")
    for key in ("phase1_root", "fsm_root"):
        assert r[key].exists(), key
    for key in ("phase1_root", "fsm_root", "phase2_root"):
        assert cfg.sources[f"paths.{key}"].endswith("config.yaml"), key


def test_config_is_discovered_without_an_explicit_argument(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)                  # nothing to find in the cwd
    found = find_config()                        # falls back to the repo root
    assert found is not None and found.name in CONFIG_NAMES
    assert found == REPO / "config.yaml"


def test_explicit_missing_config_is_an_error_not_a_silent_default(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_config(tmp_path / "nope.yaml")


def test_defaults_only_load_is_available_for_tests():
    cfg = load_config(False)                     # False = "no file", not "discover"
    assert cfg.config_dir is None
    assert cfg.paths.phase1_root == "phase1_output"


# ---------------------------------------------------------------------------
# Entry points need no path arguments
# ---------------------------------------------------------------------------

def test_both_entry_points_default_every_path_and_transport_to_none():
    """An argparse default of `None` is what lets config.yaml supply the value; a
    string default would silently win over the configured one."""
    from phase2 import pipeline
    for name in ("_parser_preflight", "_parser_pass2"):
        actions = {a.dest: a for a in getattr(pipeline, name)()._actions}
        for dest in ("config", "phase1_root", "fsm_root", "phase2_root"):
            assert actions[dest].default is None, (name, dest)
    run_actions = {a.dest: a for a in pipeline._parser_pass2()._actions}
    assert run_actions["run_root"].default is None
    assert run_actions["transport"].default is None


def test_transport_is_configurable_and_validated():
    cfg = load_config(False)
    assert cfg.llm.transport == "http"
    cfg.llm.transport = "carrier_pigeon"
    assert any("transport" in e for e in cfg.validate())


# ---------------------------------------------------------------------------
# HTTP transport wiring — the defect this file exists for
# ---------------------------------------------------------------------------

def test_http_transport_receives_the_configured_endpoint_and_model():
    """`build_transport` used to marshal these into env-var names
    (`LLM_ENDPOINT_URL`, `LLM_MODEL`) that `EndpointConfig.from_env` does not read
    (`ISO_LLM_ENDPOINT`, `ISO_LLM_MODEL`), so the endpoint came out empty and the model
    fell back to a different model entirely."""
    from phase2.enrichment import build_transport
    llm = LLMConfig(endpoint="http://gpu-host:8000/v1",
                    model="Qwen/Qwen2.5-72B-Instruct", timeout_seconds=180,
                    max_output_tokens=2048)
    client = build_transport("http", endpoint=llm.endpoint, model=llm.model, llm=llm)
    assert client.config.endpoint_url == "http://gpu-host:8000/v1"
    assert client.config.model == "Qwen/Qwen2.5-72B-Instruct"
    assert client.config.max_tokens == 2048
    assert client.config.timeout_s == 180.0
    assert client.config.chat_completions_url() == \
        "http://gpu-host:8000/v1/chat/completions"


def test_http_request_sends_temperature_top_p_and_seed():
    """config.yaml says these must be sent explicitly because Qwen2.5's repository
    defaults are temperature 0.7 / top_p 0.8. They were configured and never sent."""
    from phase2.enrichment import LLMRequest
    from phase2.enrichment import build_transport
    llm = LLMConfig(endpoint="http://gpu-host:8000/v1", model="m",
                    temperature=0.0, top_p=1.0, seed=0, max_output_tokens=2048)
    client = build_transport("http", llm=llm)
    body = client._payload(LLMRequest(unit_id="u", cache_key="k", system_prompt="s",
                                      user_prompt="u", output_schema_version="v",
                                      kind="generation"))
    assert body["temperature"] == 0.0
    assert body["top_p"] == 1.0
    assert body["seed"] == 0
    assert body["max_tokens"] == 2048
    assert body["model"] == "m"


def test_http_transport_refuses_to_build_without_an_endpoint():
    from phase2.enrichment import build_transport
    with pytest.raises(ValueError, match="endpoint"):
        build_transport("http", llm=LLMConfig(endpoint="", model="m"))


def test_cli_endpoint_overrides_the_configured_one():
    from phase2.enrichment import build_transport
    llm = LLMConfig(endpoint="http://from-config:8000/v1", model="m")
    client = build_transport("http", endpoint="http://from-cli:9000/v1", llm=llm)
    assert client.config.endpoint_url == "http://from-cli:9000/v1"


# ---------------------------------------------------------------------------
# Concurrency actually reaches the transport
# ---------------------------------------------------------------------------

def test_configured_concurrency_sizes_the_clients_own_thread_pool():
    """`asyncio.to_thread` uses the interpreter's DEFAULT executor, capped at
    `min(32, cpu_count + 4)`. On a 28+ core host that is exactly 32, so a run configured
    for 50 issued 32 at a time and the extra permits bought nothing. The semaphore says
    how many calls MAY be in flight; the pool decides how many CAN be."""
    from phase2.enrichment import build_transport
    for want in (8, 32, 50, 64):
        client = build_transport(
            "http", llm=LLMConfig(endpoint="http://h:8000/v1", model="m",
                                  concurrency=want))
        assert client.config.max_in_flight == want
        assert client._pool(want)._max_workers == want, want


def test_the_pool_is_not_the_interpreter_default():
    import asyncio
    from phase2.enrichment import build_transport
    client = build_transport("http", llm=LLMConfig(endpoint="http://h:8000/v1",
                                                   model="m", concurrency=50))
    pool = client._pool(50)
    assert pool is not None
    # the default executor would be min(32, cpu_count+4); ours is exactly what was asked
    assert pool._max_workers == 50
    assert pool._thread_name_prefix == "phase2-llm"
