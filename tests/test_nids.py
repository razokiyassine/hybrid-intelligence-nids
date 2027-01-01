import ipaddress
import pytest
from aegis.nids_sensor import map_flow, FEATURES


def test_eve_mapping():
    event={"event_type":"flow","flow_id":1,"src_ip":"192.168.10.2","dest_ip":"192.168.10.10","proto":"TCP","dest_port":8080,
           "flow":{"start":"2026-12-28T23:00:00.000000+0000","end":"2026-12-28T23:00:00.125000+0000","bytes_toserver":120,"bytes_toclient":500,"pkts_toserver":2,"pkts_toclient":3}}
    net=ipaddress.ip_network("192.168.10.0/24")
    assert list(map_flow(event,net))==FEATURES
    assert map_flow(event,net)["FLOW_DURATION_MILLISECONDS"]==125
    del event["flow"]["bytes_toclient"]
    with pytest.raises(ValueError,match="missing_field"): map_flow(event,net)
    event["dest_ip"]="192.168.128.174"
    with pytest.raises(ValueError,match="outside_lab_scope"): map_flow(event,net)
