# BPI Challenge experiments

Scripts and models for the real-log experiments of the paper:

1. the comparison with ProbabilisticMonitor on BPI Challenge 2012, 2017 and 2019,
   with certain traces and incremental FUL/VIOL models of 1 to 9 constraints;
2. the runtime of ProbConform on the BPI Challenge 2018 sub-logs as the number
   `n` of uncertain events per trace grows.

The event logs are not included. Download them from 4TU.ResearchData:

| Log | DOI |
|---|---|
| BPI Challenge 2012 | [10.4121/uuid:3926db30-f712-4394-aebc-75976070e91f](https://doi.org/10.4121/uuid:3926db30-f712-4394-aebc-75976070e91f) |
| BPI Challenge 2017 | [10.4121/uuid:5f3067df-f10b-45da-b98b-86ae4c7a310b](https://doi.org/10.4121/uuid:5f3067df-f10b-45da-b98b-86ae4c7a310b) |
| BPI Challenge 2019 | [10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1](https://doi.org/10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1) |

The BPI Challenge 2018 sub-logs (2016 and 2017) and their FUL/VIOL models are
the ones of Alman et al. (2022), distributed with
[ProbabilisticMonitor](https://bitbucket.org/fmmaggi/probabilisticmonitor/):
`BPI_2018/0_event_logs/BPI Challenge 2018 - year {2016,2017}.xes.gz` and
`BPI_2018/2_EMD_performance/{ful,viol}_scenario_{1..9}.decl`.

All commands below run from the repository root.

## Contents

```text
experiments/bpic/
├── prepare_log.py          Filter a BPIC log and split it into discovery/checked halves
├── inject_uncertainty.py   Make events of a log uncertain (synthetic probabilities)
└── models/<log>/           FUL/VIOL models used in the paper, sizes 1..9, + threshold.json
```

## 1. Comparison on BPI Challenge 2012, 2017 and 2019

### Prepare the logs

`prepare_log.py` keeps only `complete` lifecycle events, orders the events of
each trace by timestamp, and splits the cases by start time into an earlier half
(`discovery.xes`, used to mine the models) and a later half (`conformance.xes`,
the log that is checked).

```bash
python -I experiments/bpic/prepare_log.py financial_log.xes.gz --out_dir data/bpic/bpi2012
python -I experiments/bpic/prepare_log.py "BPI Challenge 2017.xes.gz" --out_dir data/bpic/bpi2017
python -I experiments/bpic/prepare_log.py BPI_Challenge_2019.xes --out_dir data/bpic/bpi2019
```

`stats.json` in each output folder describes both halves.

### Models

The models used in the paper are in `models/<log>/`. They were discovered with
the Declare Miner and Declare Analyzer of [RuM](https://rulemining.org/) (source of
8 November 2023, the date of release 0.7.2), with the settings of Alman et al.
(2022, Sect. 8.1):

- Declare Miner on `discovery.xes`: templates Existence, Absence, Existence2,
  Absence2, Response, Responded Existence and Precedence; all reductions; vacuity
  detection; RuM's activity filter at 10% (constraints on activities below 10%
  activity support are left out).
- Minimum support: 90% as in Alman et al., lowered in steps of 10 points until at
  least 9 of the discovered constraints are violated in `conformance.xes`.
  `threshold.json` records the thresholds tried; 80% was used for all three logs.
- Declare Analyzer on `conformance.xes` gives the fulfilments and violations of
  each discovered constraint.

The FUL model of size `k` contains the `k` constraints with the most fulfilments in
the checked half, the VIOL model of size `k` the `k` constraints with the most
violations (ties: higher support first, then template and activity names). Each
constraint is annotated with its support on the discovery half.

### Run ProbConform

One run per log, family and model size:

```bash
python main.py data/bpic/bpi2012/conformance.xes \
  experiments/bpic/models/bpi2012/viol_scenario_9.decl \
  --probabilistic_monitor_adapter \
  --normalize_activity_labels \
  --xes_activity_key concept:name \
  --batch_compliance \
  --quiet_variants \
  --output_dir output/bpic/bpi2012/viol_scenario_9 \
  --stats_output output/bpic/bpi2012/viol_scenario_9.txt
```

ProbabilisticMonitor reads the same `conformance.xes` and the same `.decl` files;
see its repository for how to run it. In the paper it ran with a 10 GB Java heap.

## 2. Uncertain events on BPI Challenge 2018

`inject_uncertainty.py` makes `n` events per trace uncertain, each with a
probability drawn from U[0.6, 0.95] with a fixed seed. In the paper the uncertain
events are chosen among the events whose activity occurs in the model being
checked (`--scope model`), once per variant (`--placement variant`), and at least
one event of each trace stays certain. The models are fixed at 9 constraints and
`n = 2, 4, ..., 12`.

```bash
python -I experiments/bpic/inject_uncertainty.py \
  --log "BPI Challenge 2018 - year 2016.xes" \
  --model ful_scenario_9.decl \
  --n 4 --placement variant --scope model \
  --out output/bpi2018_events/y2016_ful9_n04.xes

python main.py output/bpi2018_events/y2016_ful9_n04.xes ful_scenario_9.decl \
  --probabilistic_monitor_adapter \
  --normalize_activity_labels \
  --xes_activity_key concept:name \
  --batch_compliance \
  --quiet_variants \
  --output_dir output/bpi2018_events/y2016_ful9_n04 \
  --stats_output output/bpi2018_events/y2016_ful9_n04.txt
```

The injector writes a manifest (`<out>.json`) with its parameters, the checksums of
the input and output logs, and the predicted number of possible worlds with and
without variant grouping. Setting `PROBCONFORM_WORLD_STATS=1` makes `main.py` print
the number of possible worlds generated and of distinct activity sequences checked.

Memory grows with the number of possible worlds: with `n = 12` the runs of the paper
generated about 35 million worlds and used up to 213 GB of memory.
