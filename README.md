# ProbConform

A framework for handling both uncertain event logs and uncertain Declare specifications and computing the probability of compliance, based on the Distribution Semantics [Sato, 1995] of Probabilistic Logic Programming.

ProbConform computes probabilistic compliance between uncertain event logs and
probabilistic Declare specifications. It generates the possible worlds induced
by the probabilistic events in each trace, evaluates each distinct activity
sequence with NegDis, and aggregates the results using both traces and constraint
probabilities. Traces' variant grouping and reuse of the compliance of identical worlds avoid repeated
compliance checks without altering the underlying probability.

Developed by Michela Vespa at AI@UNIFE, University of Ferrara.

## Features

- Probabilistic events in XES event logs
- Probabilistic Declare constraints
- Variant grouping for repeated traces
- Reuse of compliance checks for identical activity sequences
- Batched or per-variant NegDis compliance verification
- Python world-generation backend
- Adapter for ProbabilisticMonitor-style `.decl` specifications
- Detailed timing and execution statistics

## Requirements

- Python 3.9 or newer
- Linux, macOS, or Windows

NegDis executables for Linux, macOS, and Windows are bundled with the
repository.

## Installation

Clone the repository and create an isolated environment:

```bash
git clone https://github.com/bovaristEliza/probconform.git
cd probconform

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows, activate the environment with:

```powershell
.venv\Scripts\activate
```

## Quick start

Run the included two-uncertain-events example from the repository root:

```bash
python main.py \
  examples/two_uncertain_events/trace.xes \
  examples/two_uncertain_events/constraints.txt \
  --output_dir output/two_uncertain_events \
  --stats_output output/two_uncertain_events/statistics.txt
```

The expected average compliance is:

```text
0.222000
```

## Usage

```bash
python main.py LOG_FILE CONSTRAINTS_FILE [OPTIONS]
```

Useful options include:

```text
--batch_compliance
    Evaluate all generated variant worlds in one NegDis invocation.

--quiet_variants
    Suppress per-variant terminal output.

--max_traces N
    Process only the first N traces for smoke testing.

--no_variant_grouping
    Process every input trace independently. Intended for ablation experiments.

--world_generator python
    Use the optimized Python world generator. This is the default.

```

Display all options with:

```bash
python main.py --help
```

## ProbabilisticMonitor adapter

[ProbabilisticMonitor](https://bitbucket.org/fmmaggi/probabilisticmonitor/) is the
reference prototype for **ProbDeclare**, the probabilistic extension of Declare in
which each constraint is annotated with a probability read as a required frequency
over the log. Given a log and a set of probabilistic constraints, it enumerates the
consistent *constraint scenarios* and computes an Earth Mover's Distance (EMD)
conformance value between the log and the model. It was introduced in:

> A. Alman, F. M. Maggi, M. Montali, R. Peñaloza. *Probabilistic declarative
> process mining.* Information Systems 109 (2022) 102033.
> [doi:10.1016/j.is.2022.102033](https://doi.org/10.1016/j.is.2022.102033)

ProbabilisticMonitor-style `.decl` files can be converted automatically:

```bash
python main.py LOG_FILE SCENARIO.decl \
  --probabilistic_monitor_adapter \
  --normalize_activity_labels \
  --xes_activity_key Activity \
  --batch_compliance \
  --quiet_variants
```

Use these adapter flags only with ProbabilisticMonitor-style inputs.

## Tests

Run the test suite from the repository root:

```bash
python -m unittest discover -s tests -v
```

The suite checks five things: that world-generation assigns the right
probabilities to each possible world, that the optimized compliance
matches a brute-force reference enumerating all specifications, that an empty
possible world is scored against the model, that traces and constraints are
correctly encoded for NegDis, and that ProbabilisticMonitor `.decl` files are
correctly adapted.

## Repository structure

```text
.
├── main.py                         Main command-line entry point
├── compliance.py                   Probabilistic compliance aggregation
├── world_generator.py              Possible-world generation
├── log_parser.py                    XES parsing and serialization
├── trace_utils.py                   Trace and constraint utilities
├── probabilistic_monitor_adapter.py ProbabilisticMonitor conversion
├── prolog_interface.py              Optional Prolog reference backend
├── tstamp.pl                        PITA world-generation program
├── templates.txt                    Declare template definitions
├── negdis/                          Bundled NegDis integration
├── examples/                        Small reproducible examples
├── experiments/                     Experiment runner scripts
│   └── bpic/                        BPI Challenge experiments and models
├── tests/                           Unit and integration tests
└── legacy/                          Preserved historical entry points
```

`legacy/main_enhanced_stats.py` is preserved for reference but is not part of
the maintained execution path.

## Datasets
The logs and DECLARE process models used in this work are available on Zenodo:

**Logs and Process Models for Probabilistic Declarative Process Mining**
DOI: [10.5281/zenodo.17457442](https://doi.org/10.5281/zenodo.17457442)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.17457442.svg)](https://doi.org/10.5281/zenodo.17457442)

Logs are provided in XES format and may include probabilistic events; models encode
probabilistic DECLARE constraints. Each `Nprob` directory contains logs of 10, 100,
1000, 10000, and 120000 traces with N events labelled with a probability.

The BPI Challenge logs of the real-log experiments are public on
4TU.ResearchData; the Declare models discovered from them are in
`experiments/bpic/models/`. See [experiments/bpic/README.md](experiments/bpic/README.md)
for the sources and how to run the experiments.

## References

- Sato, T. (1995). A Statistical Learning Method for Logic Programs
  with Distribution Semantics. In *Proceedings of the 12th
  International Conference on Logic Programming (ICLP)*, pp. 715–729.
  MIT Press.

## Third-party software

ProbConform includes a modified copy of
[NegDis](https://github.com/stessaris/negdis-experiments), developed by Sergio
Tessaris and distributed under the MIT License.

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and
[THIRD_PARTY_LICENSES/NEGDIS_LICENSE](THIRD_PARTY_LICENSES/NEGDIS_LICENSE).

## License

ProbConform is distributed under the MIT License. See [LICENSE](LICENSE).
