# ns3-agentic

[![CI](https://github.com/Praso28/ns3-agentic/actions/workflows/ci.yml/badge.svg)](https://github.com/Praso28/ns3-agentic/actions/workflows/ci.yml)

An autonomous agent that watches network telemetry from an ns-3 simulation, detects faults, takes a corrective action, checks that the action worked, and writes a plain-language explanation of each incident.

**Demo:** https://praso28.github.io/ns3-agentic/ replays a recorded run of the built-in simulation engine in the dashboard. It is not live ns-3; run it locally for that.

![Dashboard replaying a simulation run](docs/dashboard.png)

```
metrics -> detect -> diagnose -> decide -> act -> verify -> explain
```

Decisions are deterministic and rule-based. The LLM (Ollama, optional) only writes explanations; it never changes a decision or triggers an action.

## Faults handled

| Fault | Meaning | Action | Mode |
|---|---|---|---|
| F1 | Node failure (throughput collapses, node down) | `restart_node` | ACT |
| F2 | Congestion (latency spike plus throughput drop) | `reduce_load` | ACT |
| F3 | Link degradation (packet loss plus jitter) | none | ADVISE |

An incident opens only when confidence is at least 0.55, the anomaly has persisted for at least 25% of the recent window, and no other incident is in its cooldown. After each action the verifier compares a post-action window to the pre-action window and marks the incident `RESOLVED`, retries it, or `ESCALATE`s after two failed retries.

## Quick start (simulation, no ns-3 needed)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
OLLAMA_ENABLED=0 python run.py --engine simulation --scenario scenarios/combo.json
uvicorn src.dashboard.server:app --host 127.0.0.1 --port 8080   # then open http://127.0.0.1:8080
```

Scenarios live in `scenarios/` (`f1_failure`, `f2_congestion`, `f3_network`, `combo`). Each run writes `reports/live_metrics.jsonl`, `reports/audit.jsonl` and `reports/final_report.json`; the dashboard streams the first and summarizes the last.

To rebuild the static demo site locally: `python scripts/build_demo_site.py --out site`.

## Real ns-3 mode

```bash
./scripts/deploy_ns3.sh            # clones and builds ns-3 into tools/ns-3-dev (needs sudo for apt)
make run-real                      # syncs assets/ns3/ai5g-metrics.cc into ns-3 and runs the agent
make run-real-faulttest            # same, with the ns-3 app's built-in faults enabled
make evaluate-real                 # repeated runs, writes reports/evaluation_summary.{json,md}
make help                          # every target and override
```

Real mode contract:

- The ns-3 program prints one JSON metric record per line to stdout (an optional `METRIC ` prefix is allowed).
- Each record includes `timestamp`, `latency`, `throughput`, `packet_loss`, `jitter`.
- For control actions, ns-3 watches the `control_channel` JSONL file, where the agent writes `restart_node` and `reduce_load` commands.

Scenario keys: `ns3.command` (launch command), `ns3.workdir` (ns-3 checkout; relative paths are resolved from the repo root), `ns3.control_channel`.

## Repository layout

- `src/simulation/` simulation engine and the ns-3 process runner
- `src/collector/` bridge and parser that normalize raw metrics
- `src/agent/` observer, diagnoser, confidence, planner, executor, verifier
- `src/llm/` explanation-only layer (Ollama with deterministic fallback)
- `src/dashboard/` FastAPI + WebSocket dashboard
- `assets/ns3/ai5g-metrics.cc` the ns-3 application that emits metrics and obeys control commands
- `scripts/` ns-3 setup, repeated evaluation, demo-site build

## KPI And Anomaly Formulas

Real mode metrics are now derived from ns-3 flow statistics (not static equations).

Per 1-second interval (`delta` between current and previous FlowMonitor snapshots):

- `throughput_mbps = (delta_rx_bytes * 8) / 1e6`
- `packet_loss = max(delta_tx_packets - delta_rx_packets, 0) / max(delta_tx_packets, 1)`
- `latency_ms = (delta_delay_sum / max(delta_rx_packets, 1)) * 1000`
- `jitter_ms = (delta_jitter_sum / max(delta_rx_packets - 1, 1)) * 1000`

Adaptive anomaly detection in the observer uses rolling-window formulas:

- `latency_threshold = max(latency_floor, mean_latency + k_lat * std_latency, offset + k_jit * mean_jitter)`
- `throughput_threshold = max(throughput_floor, min(mean_throughput * drop_ratio, mean_throughput - k_thr * std_throughput))`
- `loss_threshold = max(loss_floor, mean_loss + k_loss * std_loss)`
- `jitter_threshold = max(jitter_floor, mean_jitter + k_jit_std * std_jitter)`

Signals are then converted into weighted severity using positive z-scores, and persistence is computed from anomaly frequency over the sliding window.
Only healthy (non-anomalous) samples are added to the rolling baseline, so a sustained fault keeps being detected instead of becoming the new "normal" after a few seconds.

## Ollama-Backed Final Report

The explainer calls Ollama for incident text and the final run report when available.
If Ollama is offline/unreachable, the pipeline automatically falls back to deterministic local text.

Default endpoint/model:

- `OLLAMA_HOST=http://127.0.0.1:11434`
- `OLLAMA_MODEL=llama3.1:8b`

Run with explicit model selection:

```bash
OLLAMA_ENABLED=1 OLLAMA_MODEL=llama3.1:8b python run.py --engine real --scenario scenarios/ns3_real_template.json
```

Disable Ollama and force local fallback:

```bash
OLLAMA_ENABLED=0 python run.py --engine real --scenario scenarios/ns3_real_template.json
```

If you see Ollama error `model requires more system memory ... than is available`, select a smaller model:

```bash
ollama pull qwen2.5:1.5b
OLLAMA_MODEL=qwen2.5:1.5b python run.py --engine real --scenario scenarios/ns3_real_template.json
```

## Validation workflow (real ns-3)

Use this sequence for reproducible reporting:

```bash
make test
make run-real-faulttest DURATION=120 REALTIME=0
make evaluate-real DURATION=120 REALTIME=0
```

To compare run-to-run variability, vary seed start:

```bash
make evaluate-real DURATION=120 REALTIME=0 SEED=21
```

Generated artifacts:

- `reports/final_report.json` - latest single-run result
- `reports/evaluation_summary.json` - aggregate metrics across repeated runs
- `reports/evaluation_summary.md` - markdown summary suitable for report appendices

Reproducibility note:

- Using the same seed yields deterministic replay-friendly behavior.
- `evaluate-real` increments seed each run (`SEED`, `SEED+1`, ...).

Status labels used in evaluation summary:

- `GOOD`: average resolution ratio >= 0.80
- `FAIR`: average resolution ratio >= 0.50 and < 0.80
- `NEEDS_TUNING`: average resolution ratio < 0.50
- `INCONCLUSIVE`: no incidents triggered across successful runs
## Known limitations

- In the simulation engine, link degradation (F3) raises latency and lowers throughput enough that the diagnoser often labels it F2. The agent then applies `reduce_load`, the verifier sees no recovery, and the incident is escalated; the demo shows this honestly.
- The simulation engine is a stand-in for local testing and the demo. Detection thresholds were tuned for the real ns-3 app.

## Development

```bash
python -m pytest -q
```

CI runs the tests on Python 3.10 and 3.12, runs every simulation scenario, and builds the demo site. The `Demo site` workflow publishes it to GitHub Pages on every push to `main`.

Related: [FaultDetection](https://github.com/Praso28/FaultDetection) applies the same detect, act, verify loop to a free5GC 5G core.

## License

Apache 2.0, see [LICENSE](LICENSE).
