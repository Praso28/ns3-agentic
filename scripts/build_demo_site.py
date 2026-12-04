"""Build the static demo site published to GitHub Pages.

Runs the agent pipeline in simulation mode (no ns-3, no Ollama), then copies the
dashboard plus the recorded run into ``site/`` so the dashboard can replay it in a
browser without a backend. Every number on the demo page comes from this run.

Usage (from the repository root):
    python scripts/build_demo_site.py --scenario scenarios/combo.json --out site
"""
import argparse
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
	sys.path.insert(0, str(ROOT))

# The explainer reads OLLAMA_ENABLED at import time, so set it before importing run.py.
os.environ["OLLAMA_ENABLED"] = "0"

from run import run_system  # noqa: E402
from src.utils.config import ENGINE_SIMULATION, FINAL_REPORT_PATH, LIVE_METRICS_PATH  # noqa: E402

REPLAY_SNIPPET = (
	"<script>window.AI5G_REPLAY = {"
	'metricsUrl: "data/live_metrics.jsonl", summaryUrl: "data/final_report.json", intervalMs: 150'
	"};</script>\n</head>"
)


def build(scenario: str, out_dir: Path) -> dict:
	os.chdir(ROOT)
	summary = run_system(scenario_path=scenario, engine=ENGINE_SIMULATION)

	if out_dir.exists():
		shutil.rmtree(out_dir)
	(out_dir / "data").mkdir(parents=True)

	index = (ROOT / "src/dashboard/static/index.html").read_text(encoding="utf-8")
	if "</head>" not in index:
		raise SystemExit("dashboard index.html has no </head>; cannot inject replay config")
	(out_dir / "index.html").write_text(index.replace("</head>", REPLAY_SNIPPET, 1), encoding="utf-8")
	shutil.copy(ROOT / LIVE_METRICS_PATH, out_dir / "data/live_metrics.jsonl")
	shutil.copy(ROOT / FINAL_REPORT_PATH, out_dir / "data/final_report.json")
	(out_dir / ".nojekyll").touch()
	return summary


if __name__ == "__main__":
	parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
	parser.add_argument("--scenario", default="scenarios/combo.json")
	parser.add_argument("--out", default="site")
	args = parser.parse_args()
	result = build(args.scenario, (ROOT / args.out).resolve())
	print("Demo site built:", result)
