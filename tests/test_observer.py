"""Tests for src/agent/observer.py — baseline learning and anomaly persistence."""
from src.agent.observer import Observer


def _sample(latency=20.0, throughput=120.0, loss=0.01, jitter=2.0, ts=0):
	return {
		"timestamp": ts,
		"latency_ms": latency,
		"throughput_mbps": throughput,
		"packet_loss": loss,
		"jitter": jitter,
		"node_id": "node-1",
		"node_up": True,
	}


def _healthy(i):
	# Small deterministic wobble so the baseline has a non-zero spread.
	wobble = (i % 5 - 2) * 0.5
	return _sample(latency=20.0 + wobble, throughput=120.0 - wobble, jitter=2.0 + wobble / 10, ts=i)


def test_warmup_never_flags_anomaly():
	observer = Observer()
	for i in range(6):
		assert observer.observe(_healthy(i))["anomaly"] is False


def test_healthy_traffic_is_not_anomalous():
	observer = Observer()
	results = [observer.observe(_healthy(i)) for i in range(60)]
	assert not any(r["anomaly"] for r in results)


def test_sustained_fault_stays_anomalous():
	"""A 25 s congestion must not be absorbed into the baseline after a few samples."""
	observer = Observer()
	for i in range(30):
		observer.observe(_healthy(i))
	faulty = [observer.observe(_sample(latency=55.0, throughput=50.0, loss=0.07, jitter=9.0, ts=30 + i)) for i in range(25)]
	assert all(r["anomaly"] for r in faulty)
	# Persistence must reach the planner's act threshold (0.25) during the fault.
	assert faulty[-1]["persistence"] >= 0.25


def test_recovery_returns_to_normal():
	observer = Observer()
	for i in range(30):
		observer.observe(_healthy(i))
	for i in range(10):
		observer.observe(_sample(latency=55.0, throughput=50.0, loss=0.07, jitter=9.0, ts=30 + i))
	assert observer.observe(_healthy(40))["anomaly"] is False
