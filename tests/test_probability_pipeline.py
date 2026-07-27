import json
import math
import tempfile
import unittest
from pathlib import Path

from compliance import check_trace_compliance, parse_constraints
from log_parser import create_log_xes
from negdis import tools
from world_generator import generate_worlds, normalize_worlds


def write_constraints_without_probabilities(constraints_file, output_file):
    with open(constraints_file, "r", encoding="utf-8") as infile:
        with open(output_file, "w", encoding="utf-8") as outfile:
            for line in infile:
                if ":" in line:
                    constraint, _probability = line.split(":", maxsplit=1)
                    outfile.write(f"{constraint.strip()}\n")


def brute_force_negdis_compliance(traces, constraints_file, templates, temp_dir):
    constraints_dict = parse_constraints(constraints_file)
    negdis_constraints_file = Path(temp_dir) / "constraints_without_probabilities.txt"
    log_file = Path(temp_dir) / "all_worlds.xes"

    write_constraints_without_probabilities(constraints_file, negdis_constraints_file)
    create_log_xes([(trace, 1.0) for trace, _probability in traces], log_file)

    result = tools.Negdis().check(log_file, negdis_constraints_file, templates)
    negdis_results = json.loads(result.stdout)

    total = 0.0
    for (trace, probability), negdis_result in zip(traces, negdis_results):
        sat_map = negdis_result["sat"]
        final_probability = 1.0
        for constraint, constraint_probability in constraints_dict.items():
            if not sat_map.get(constraint, False):
                final_probability *= 1 - constraint_probability
        total += probability * final_probability

    return total


class ProbabilityPipelineTest(unittest.TestCase):
    def test_world_generation_exact_probabilities(self):
        trace = [
            ("a", 1, 0.5),
            ("b", 2, 0.25),
            ("c", 3, 1.0),
            ("d", 4, 0.0),
        ]

        worlds = normalize_worlds(generate_worlds(trace))

        expected = {
            (("a", 1), ("b", 2), ("c", 3)): 0.125,
            (("a", 1), ("c", 3)): 0.375,
            (("b", 2), ("c", 3)): 0.125,
            (("c", 3),): 0.375,
        }
        self.assertEqual(worlds.keys(), expected.keys())
        for world, expected_probability in expected.items():
            self.assertTrue(math.isclose(worlds[world], expected_probability, rel_tol=1e-12))

    def test_world_generation_probability_mass_sums_to_one(self):
        trace = [
            ("a", 1, 0.1),
            ("b", 2, 0.2),
            ("c", 3, 0.3),
            ("d", 4, 0.4),
            ("e", 5, 0.5),
        ]

        total_probability = sum(probability for _trace, probability in generate_worlds(trace))

        self.assertTrue(math.isclose(total_probability, 1.0, rel_tol=1e-12))

    def test_optimized_compliance_matches_brute_force_negdis(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            constraints_file = Path(temp_dir) / "constraints.txt"
            constraints_file.write_text(
                "\n".join(
                    [
                        "Existence(a) : 0.8",
                        "Response(a,b) : 0.4",
                        "Absence2(c) : 0.6",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            traces = [
                ([("a", 1), ("b", 2)], 0.20),
                ([("a", 1), ("c", 2), ("c", 3)], 0.30),
                ([("b", 1)], 0.25),
                ([("b", 1)], 0.25),
            ]

            optimized = check_trace_compliance(
                traces,
                pos_logs="unused.xes",
                constraints_file=constraints_file,
                templates="templates.txt",
                modified_log_file=str(Path(temp_dir) / "optimized_modified_log.xes"),
            )
            brute_force = brute_force_negdis_compliance(
                traces,
                constraints_file,
                "templates.txt",
                temp_dir,
            )

        self.assertTrue(math.isclose(optimized, brute_force, rel_tol=1e-12))


if __name__ == "__main__":
    unittest.main()
