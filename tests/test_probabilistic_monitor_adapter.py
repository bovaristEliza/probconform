import tempfile
import unittest
from pathlib import Path

from probabilistic_monitor_adapter import (
    adapt_decl_file,
    adapt_trace_labels,
    normalize_activity_label,
    parse_decl_constraint,
)


class ProbabilisticMonitorAdapterTest(unittest.TestCase):
    def test_normalize_activity_label_keeps_hierarchy_separator(self):
        self.assertEqual(
            normalize_activity_label("Payment application - Application - calculate"),
            "payment_application__application__calculate",
        )

    def test_adapt_trace_labels_matches_per_event_normalization(self):
        # Repeated labels (as in BPI logs) must yield exactly the same result as
        # normalizing every event independently; the per-label cache only removes
        # redundant work, it must not change the output.
        traces = [
            [
                ("Payment application - Application - calculate", "t0", 1.0),
                ("Payment application - Application - finish editing", "t1", 0.5),
                ("Payment application - Application - calculate", "t2", 1.0),
            ],
            [
                ("Payment application - Application - calculate", "t3", 1.0),
            ],
        ]
        expected = [
            [
                (normalize_activity_label(event), timestamp, probability)
                for event, timestamp, probability in trace
            ]
            for trace in traces
        ]
        self.assertEqual(adapt_trace_labels(traces), expected)

    def test_parse_decl_constraint_with_probability(self):
        self.assertEqual(
            parse_decl_constraint(
                "Response[Payment application - Application - calculate, "
                "Payment application - Application - finish editing] | | |;0.9998",
                normalize_labels=True,
            ),
            (
                "Response",
                [
                    "payment_application__application__calculate",
                    "payment_application__application__finish_editing",
                ],
                0.9998,
            ),
        )

    def test_parse_decl_constraint_joins_spaced_and_hyphenated_templates(self):
        # Declare Miner and RuM write multi-word templates with spaces or hyphens;
        # these used to fail the regex and were silently counted as skipped.
        self.assertEqual(
            parse_decl_constraint("Alternate Response[a_submitted, w_completeren_aanvraag] | | |;0.5963"),
            ("AlternateResponse", ["a_submitted", "w_completeren_aanvraag"], 0.5963),
        )
        self.assertEqual(
            parse_decl_constraint("Co-Existence[a, b] | | |;0.5"),
            ("CoExistence", ["a", "b"], 0.5),
        )
        self.assertEqual(
            parse_decl_constraint("Not Chain Succession[a, b] | | |"),
            ("NotChainSuccession", ["a", "b"], 1.0),
        )

    def test_adapt_decl_file_writes_probconform_constraints(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            input_file = Path(temp_dir) / "scenario.decl"
            output_file = Path(temp_dir) / "scenario_probconform.txt"
            input_file.write_text(
                "Existence[Payment application - Application - calculate] | |;1.0\n",
                encoding="utf-8",
            )

            report = adapt_decl_file(input_file, output_file, normalize_labels=True)

            self.assertEqual(report["converted"], 1)
            self.assertEqual(
                output_file.read_text(encoding="utf-8").strip(),
                "Existence(payment_application__application__calculate) : 1.0",
            )


if __name__ == "__main__":
    unittest.main()
