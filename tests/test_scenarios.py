from lab.scenarios.cancel_queued import CLIENTS, dropped_cost


def test_dropped_cost_counts_requests_that_ran_for_gone_clients():
    note = dropped_cost(19, {"acquired": 20.0, "rejected": 0, "cancelled": 0})
    assert "19 ran the model for a gone client" in note


def test_dropped_cost_is_zero_when_dropped_requests_are_cancelled():
    grew = {"acquired": float(CLIENTS - 19), "rejected": 0, "cancelled": 19.0}
    assert "0 ran the model" in dropped_cost(19, grew)


def test_dropped_cost_without_queue_metrics():
    grew = {"acquired": None, "rejected": None, "cancelled": None}
    assert "no queue wait metrics" in dropped_cost(19, grew)
