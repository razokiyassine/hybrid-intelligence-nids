import pandas as pd
from aegis.context_features import aggregate, rule_alert, split_windows


def test_context_features_group_by_pair_and_time():
    rows = [dict(src="a",dst="b",start_ms=9000+i*100,end_ms=9001+i*100,
                 src_port=40000+i,dst_port=18000+i,in_pkts=1,out_pkts=1) for i in range(12)]
    x=aggregate(pd.DataFrame(rows))
    assert int(x.distinct_dst_ports.max()) == 12
    assert rule_alert(x).any()
    y=aggregate(pd.DataFrame([{**r,"dst_port":18082} for r in rows]))
    assert not rule_alert(y).any()


def test_context_split_excludes_crossing_windows():
    w=pd.DataFrame({"window_ms":[0,5000,10000,15000,20000],
                    "window_end_ms":[10000,15000,20000,25000,30000],
                    "max_end_ms":[9999,15001,19000,21000,28000]})
    parts=split_windows(w,12000,24000)
    assert list(parts["train"].window_ms)==[0]
    assert parts["validation"].empty
    assert parts["test"].empty
