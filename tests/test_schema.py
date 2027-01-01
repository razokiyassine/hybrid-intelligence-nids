import unittest

from aegis.schema import FEATURES, IDENTIFIERS, LABELS, REQUIRED_FEATURES, TIMESTAMPS, canonical_family, normalize_header, select_features


class SchemaTests(unittest.TestCase):
    def test_feature_contract_excludes_identifiers_and_answers(self):
        columns = list(dict.fromkeys([*IDENTIFIERS, *TIMESTAMPS, *LABELS, *FEATURES, "ID", "DNS_QUERY_ID"]))
        selected = select_features(columns)
        self.assertTrue(set(REQUIRED_FEATURES).issubset(selected))
        self.assertTrue(set(("IPV4_SRC_ADDR", "IPV4_DST_ADDR", "L4_SRC_PORT", "DNS_QUERY_ID", "ID", *LABELS, *TIMESTAMPS)).isdisjoint(selected))

    def test_missing_timestamp_is_rejected(self):
        columns = list(dict.fromkeys([*IDENTIFIERS, *LABELS, *FEATURES]))
        with self.assertRaises(ValueError):
            select_features(columns)

    def test_normalize_labels(self):
        self.assertEqual(canonical_family(" Normal "), "benign")
        self.assertEqual(canonical_family("Worms"), "worms")
        self.assertEqual(normalize_header(" Label "), "LABEL")
        with self.assertRaises(ValueError):
            canonical_family("nan")


if __name__ == "__main__":
    unittest.main()
