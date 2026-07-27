import math
import tempfile
import unittest
from pathlib import Path

from compliance import can_use_negdis_text_format, check_trace_compliance


class NegdisTextComplianceTest(unittest.TestCase):
    def test_text_format_is_used_only_for_non_empty_parseable_traces(self):
        self.assertTrue(
            can_use_negdis_text_format(
                [
                    ([("a", 1), ("b", 2)], 1.0),
                    ([("c", 1)], 1.0),
                ]
            )
        )
        self.assertFalse(can_use_negdis_text_format([([], 1.0)]))
        self.assertTrue(can_use_negdis_text_format([([("activity with space", 1)], 1.0)]))

    def test_check_trace_compliance_keeps_negdis_semantics_with_text_log(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            constraints_file = Path(temp_dir) / "constraints.txt"
            constraints_file.write_text("Existence(a) : 0.75\n", encoding="utf-8")

            traces = [
                ([("a", 1), ("b", 2)], 0.4),
                ([("b", 1)], 0.6),
            ]

            result = check_trace_compliance(
                traces,
                pos_logs="unused.xes",
                constraints_file=constraints_file,
                templates="templates.txt",
                modified_log_file=str(Path(temp_dir) / "modified_log.xes"),
            )

        expected = 0.4 + 0.6 * (1 - 0.75)
        self.assertTrue(math.isclose(result, expected, rel_tol=1e-12))


if __name__ == "__main__":
    unittest.main()
