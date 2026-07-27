# Two uncertain events example

This experiment encodes the probabilistic trace

`<e, e, 0.3::g, 0.5::f>`

and the probabilistic Declare constraints:

- `0.9::Existence(g)`
- `0.8::Response(e,f)`
- `0.6::Init(e)`

Run it from the repository root with:

```bash
python main.py \
  examples/two_uncertain_events/trace.xes \
  examples/two_uncertain_events/constraints.txt \
  --output_dir output/two_uncertain_events_example \
  --stats_output output/two_uncertain_events_example/statistics.txt
```

The analytically expected average compliance is `0.222`.
