"""Public NF3 feature contract; identifiers and labels are never model inputs."""

from __future__ import annotations

FEATURES = (
    "L4_DST_PORT", "PROTOCOL", "L7_PROTO", "IN_BYTES", "OUT_BYTES", "IN_PKTS",
    "OUT_PKTS", "FLOW_DURATION_MILLISECONDS", "TCP_FLAGS", "CLIENT_TCP_FLAGS",
    "SERVER_TCP_FLAGS", "DURATION_IN", "DURATION_OUT", "MIN_TTL", "MAX_TTL",
    "LONGEST_FLOW_PKT", "SHORTEST_FLOW_PKT", "MIN_IP_PKT_LEN", "MAX_IP_PKT_LEN",
    "SRC_TO_DST_SECOND_BYTES", "DST_TO_SRC_SECOND_BYTES", "RETRANSMITTED_IN_BYTES",
    "RETRANSMITTED_IN_PKTS", "RETRANSMITTED_OUT_BYTES", "RETRANSMITTED_OUT_PKTS",
    "SRC_TO_DST_AVG_THROUGHPUT", "DST_TO_SRC_AVG_THROUGHPUT",
    "NUM_PKTS_UP_TO_128_BYTES", "NUM_PKTS_128_TO_256_BYTES", "NUM_PKTS_256_TO_512_BYTES",
    "NUM_PKTS_512_TO_1024_BYTES", "NUM_PKTS_1024_TO_1514_BYTES", "TCP_WIN_MAX_IN",
    "TCP_WIN_MAX_OUT", "ICMP_TYPE", "ICMP_IPV4_TYPE", "DNS_QUERY_TYPE",
    "DNS_TTL_ANSWER", "FTP_COMMAND_RET_CODE", "SRC_TO_DST_IAT_MIN", "SRC_TO_DST_IAT_MAX",
    "SRC_TO_DST_IAT_AVG", "SRC_TO_DST_IAT_STDDEV", "DST_TO_SRC_IAT_MIN",
    "DST_TO_SRC_IAT_MAX", "DST_TO_SRC_IAT_AVG", "DST_TO_SRC_IAT_STDDEV",
)
IDENTIFIERS = ("IPV4_SRC_ADDR", "IPV4_DST_ADDR", "L4_SRC_PORT", "L4_DST_PORT", "PROTOCOL")
TIMESTAMPS = ("FLOW_START_MILLISECONDS", "FLOW_END_MILLISECONDS")
LABELS = ("LABEL", "ATTACK")
REQUIRED_FEATURES = ("IN_BYTES", "OUT_BYTES", "IN_PKTS", "OUT_PKTS", "FLOW_DURATION_MILLISECONDS")


def normalize_header(value: str) -> str:
    return value.strip().lstrip("\ufeff").upper().replace(" ", "_")


def select_features(headers: list[str]) -> list[str]:
    present = set(headers)
    missing = [c for c in (*IDENTIFIERS, *TIMESTAMPS, *LABELS, *REQUIRED_FEATURES) if c not in present]
    if missing:
        raise ValueError(f"Colonnes NF3 obligatoires absentes : {', '.join(dict.fromkeys(missing))}")
    return [f for f in FEATURES if f in present]


def canonical_family(value: str) -> str:
    value = value.strip().casefold()
    if value in {"benign", "normal"}:
        return "benign"
    if not value or value in {"nan", "none", "null"}:
        raise ValueError("Famille d'attaque vide ou invalide")
    return value
