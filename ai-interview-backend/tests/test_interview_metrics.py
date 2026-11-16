from app.services.common.interview_metrics import InterviewMetrics


def test_interview_metrics_counts_and_summarizes_timings():
    metrics = InterviewMetrics(max_samples=3)
    metrics.increment("fallback_total")
    metrics.increment("fallback_total", 2)
    metrics.observe("node_ms:test", 10)
    metrics.observe("node_ms:test", 20)
    metrics.observe("node_ms:test", 30)

    snapshot = metrics.snapshot()

    assert snapshot["counters"]["fallback_total"] == 3
    assert snapshot["timings"]["node_ms:test"]["count"] == 3
    assert snapshot["timings"]["node_ms:test"]["p95_ms"] == 30.0


def test_interview_metrics_caps_timing_samples_and_resets():
    metrics = InterviewMetrics(max_samples=2)
    metrics.observe("node_ms:test", 10)
    metrics.observe("node_ms:test", 20)
    metrics.observe("node_ms:test", 30)

    assert metrics.snapshot()["timings"]["node_ms:test"]["count"] == 2
    metrics.reset()
    assert metrics.snapshot() == {"counters": {}, "timings": {}}
