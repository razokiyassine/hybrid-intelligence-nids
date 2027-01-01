from aegis.red_audit import train_q, plan


def test_red_coverage_planner_is_bounded():
    q, history = train_q(4, seed=1, episodes=100)
    assert q.shape == (16,4)
    assert len(history) == 100
    actions, covered = plan(q,4,1,"q_learning")
    assert len(actions) == 4
    assert all(0 <= a < 4 for a in actions)
    assert 1 <= covered <= 4
    assert plan(q,4,1,"greedy_coverage")[1] == 4
