# Audit the grader

From the source checkout, in an isolated Python 3.11+ environment with the project’s dependencies available, run the following commands. The last intentionally fails with status 2.

```sh
python -m pip install -e ".[dev]"
python -m pytest -v
python -m inspect_audit.cli examples/clean.eval
python -m inspect_audit.cli examples/broken.eval
```

The first log is the negative control. The second combines a dropped errored sample with two unparseable grades. Inspect SCO002, SCO004 and DEN003. A failure is evidence about what is recorded. It cannot tell you the answer the grader should have given.

The fixture builder derives mutations from the bundled two-sample clean log. The subset test explicitly records a planned size of five with a limit of two. No mock model invocation is required to run the tests. `tests/live_mock_example.py` preserves the separate integration helper for a five-sample task. Running live mock generation, including `examples/build_examples.py`, can trigger a tokenizer download and is outside the offline procedure. The offline checks do not test the provider, original three-sample generator or production logging fidelity.

Record the commit, Inspect version, Python version, input hashes, finding IDs and exit statuses. Inspect individual checks marked NOT_CHECKED. A clean overall verdict can coexist with missing evidence.
