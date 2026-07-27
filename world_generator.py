import math
from collections import defaultdict


def generate_worlds(trace):
    """Generate deterministic trace worlds from independent event probabilities."""
    worlds = [([], 1.0)]

    for event, position, probability in trace:
        next_worlds = []

        if probability >= 1.0:
            for world, world_probability in worlds:
                next_worlds.append((world + [(event, position)], world_probability))
        elif probability <= 0.0:
            next_worlds = worlds
        else:
            missing_probability = 1.0 - probability
            for world, world_probability in worlds:
                next_worlds.append(
                    (world + [(event, position)], world_probability * probability)
                )
                next_worlds.append((world, world_probability * missing_probability))

        worlds = next_worlds

    return worlds


def normalize_worlds(worlds):
    normalized = defaultdict(float)
    for trace, probability in worlds:
        normalized[tuple(trace)] += probability
    return dict(normalized)


def compare_worlds(expected_worlds, actual_worlds, rel_tol=1e-12, abs_tol=1e-12):
    expected = normalize_worlds(expected_worlds)
    actual = normalize_worlds(actual_worlds)

    if expected.keys() != actual.keys():
        missing = expected.keys() - actual.keys()
        extra = actual.keys() - expected.keys()
        return False, f"world keys differ: missing={len(missing)}, extra={len(extra)}"

    for trace, expected_probability in expected.items():
        actual_probability = actual[trace]
        if not math.isclose(
            expected_probability,
            actual_probability,
            rel_tol=rel_tol,
            abs_tol=abs_tol,
        ):
            return (
                False,
                "probability differs for "
                f"{trace}: expected={expected_probability}, actual={actual_probability}",
            )

    return True, ""
