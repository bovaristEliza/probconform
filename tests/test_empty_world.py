"""Empty possible worlds: a trace whose uncertain events are all absent.

NegDis drops empty traces, so their verdict comes from compliance.empty_trace_satisfaction.
Before the fix, an empty world was aggregated as fully compliant, which is wrong as soon
as the model contains a constraint the empty trace violates (e.g. Existence).
"""

import math
import tempfile
import unittest
from pathlib import Path

from compliance import check_trace_compliance, empty_trace_satisfaction
from world_generator import generate_worlds

TEMPLATES = str(Path(__file__).resolve().parents[1] / "templates.txt")


def compliance(worlds, constraints_text):
    with tempfile.TemporaryDirectory() as temp_dir:
        constraints_file = Path(temp_dir) / "constraints.txt"
        constraints_file.write_text(constraints_text, encoding="utf-8")
        return check_trace_compliance(
            worlds,
            pos_logs="unused.xes",
            constraints_file=str(constraints_file),
            templates=TEMPLATES,
            modified_log_file=str(Path(temp_dir) / "modified_log.xes"),
        )


class EmptyTraceSatisfactionTest(unittest.TestCase):
    def test_verdicts_follow_the_template_regexes(self):
        constraints = {
            "Existence(a)": 0.9, "Init(a)": 0.9, "End(a)": 0.9, "Exactly1(a)": 0.9,
            "Choice(a,b)": 0.9, "Absence(a)": 0.9, "Absence2(a)": 0.9,
            "Response(a,b)": 0.9, "Precedence(a,b)": 0.9, "ChainResponse(a,b)": 0.9,
        }
        sat = empty_trace_satisfaction(constraints, TEMPLATES)
        for violated in ("Existence(a)", "Init(a)", "End(a)", "Exactly1(a)", "Choice(a,b)"):
            self.assertFalse(sat[violated], violated)
        for satisfied in ("Absence(a)", "Absence2(a)", "Response(a,b)", "Precedence(a,b)", "ChainResponse(a,b)"):
            self.assertTrue(sat[satisfied], satisfied)

    def test_unknown_template_is_an_error(self):
        with self.assertRaises(ValueError):
            empty_trace_satisfaction({"NoSuchTemplate(a)": 0.5}, TEMPLATES)


class EmptyWorldComplianceTest(unittest.TestCase):
    def test_empty_world_violates_existence(self):
        # one uncertain event a with p = 0.5: worlds [a] (0.5) and [] (0.5)
        worlds = generate_worlds([("a", 1, 0.5)])
        result = compliance(worlds, "Existence(a) : 0.9\n")
        self.assertTrue(math.isclose(result, 0.5 * 1.0 + 0.5 * (1 - 0.9), rel_tol=1e-12))

    def test_empty_world_satisfies_absence(self):
        worlds = generate_worlds([("a", 1, 0.5)])
        result = compliance(worlds, "Absence(a) : 0.9\n")
        self.assertTrue(math.isclose(result, 0.5 * (1 - 0.9) + 0.5 * 1.0, rel_tol=1e-12))

    def test_only_the_empty_world(self):
        # nothing left for NegDis to check
        result = compliance([([], 1.0)], "Existence(a) : 0.9\nResponse(a,b) : 0.8\n")
        self.assertTrue(math.isclose(result, 1 - 0.9, rel_tol=1e-12))

    def test_non_empty_worlds_unchanged_when_an_empty_world_is_present(self):
        # trace: b certain, a uncertain (0.7), c uncertain (0.4); all worlds non-empty
        trace = [("a", 1, 0.7), ("b", 2, 1.0), ("c", 3, 0.4)]
        model = "Existence(a) : 0.9\nResponse(a,c) : 0.8\n"
        with_b = compliance(generate_worlds(trace), model)
        # same trace without the certain b: adds the empty world, but b is irrelevant to the
        # model, so every world keeps its verdict and the score must not change
        without_b = compliance(generate_worlds([("a", 1, 0.7), ("c", 3, 0.4)]), model)
        self.assertTrue(math.isclose(with_b, without_b, rel_tol=1e-12))
        expected = (0.7 * 0.4 * 1.0            # a c  : both satisfied
                    + 0.7 * 0.6 * (1 - 0.8)    # a    : Response(a,c) violated
                    + 0.3 * 0.4 * (1 - 0.9)    # c    : Existence(a) violated
                    + 0.3 * 0.6 * (1 - 0.9))   # [] / b : Existence(a) violated
        self.assertTrue(math.isclose(with_b, expected, rel_tol=1e-12))


if __name__ == "__main__":
    unittest.main()
