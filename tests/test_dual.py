from aegis.dual_sensor import decisions, ORDER


def test_dual_decisions_preserve_two_thresholds():
    cuts = {"rf": 0.32, "stack_hybrid": 0.18}
    assert ORDER == ["rf", "gb", "mlp", "ae"]
    assert decisions(.32, .18, cuts) == (True, True, "both")
    assert decisions(.4, .1, cuts) == (True, False, "rf_only")
    assert decisions(.1, .2, cuts) == (False, True, "hybrid_only")
    assert decisions(.1, .1, cuts) == (False, False, "neither")
