import numpy as np
import pandas as pd
from aegis.robustness import valid_rows, quantized, DURATION, NIDS_FEATURES


def test_domain_checks_and_fixed_precision():
    valid = [6, 18082, 435, 559, 5, 5, 12.408]
    frame = pd.DataFrame([valid,valid,valid,valid,valid],columns=NIDS_FEATURES)
    frame.loc[1,"L4_DST_PORT"]=-1
    frame.loc[2,"IN_PKTS"]=2.5
    frame.loc[3,"PROTOCOL"]=256
    frame.loc[4,DURATION]=np.nan
    assert valid_rows(frame).tolist()==[True,False,False,False,False]
    good=frame.iloc[:1].copy()
    rounded=quantized(good,10)
    assert rounded[DURATION].iloc[0]==10
    assert good[DURATION].iloc[0]==12.408
    assert rounded.drop(columns=DURATION).equals(good.drop(columns=DURATION))
    assert valid_rows(rounded).all()
