# Dispatch optimization research instructions

This is a CPU adaptation of [Karpathy’s autoresearch](https://github.com/karpathy/autoresearch) experiment pattern. The research target is the cost of recomputing a decision after a delivery. The upstream GPT trainer, GPU dependencies and model weights are not used.

## One bounded research session

1. Start on a clean experiment branch. Read the [incident contract](../OPERATIONS.md), [reference](../dispatch/engine.py) and [evaluator](evaluate.py). Record the starting commit and machine. Run the original evaluator once. Set a maximum of five proposed changes for the session.
2. Write one hypothesis. Edit **only research/candidate.py**. Keep the constructor and variant switches compatible. Do not modify the oracle, workloads, timings, dependencies, SQL, schema, permissions, tests or existing result files. Do not read workloads from disk, recognize fixtures, cache across sites or invoke a network. The candidate is executable Python. Run only reviewed code in an isolated, credential-free environment.
3. Run `python -m unittest -v` and `python -m research.evaluate --seconds 5 > trial.json`. Stop on a failed test, crash, timeout or disagreement. Record the first counterexample. Reject any change that passes by suppressing evidence.
4. For a candidate to replace the current research incumbent, compare the same workload and configuration in both revisions on the same machine. Require at least 5% lower median update-batch time, no worse p95 than the incumbent and exact equality after each update. Repeat promising trials three times. Report any reversal. Keep rejected attempts in the experiment log, never in the serving path.
5. Report hypothesis, code revision, candidate hash, median, p95, pass count, decision and reason. Return only your experiment edits to the last accepted version before another attempt. Stop at the session limit. Ask a reviewer to run an unseen production-shaped trace before considering promotion.

## Measurement boundaries

The built-in runner compares four predefined variants automatically. A coding agent following this file can propose additional code changes. No autonomous code generator runs inside the dashboard.

Every eligible variant gets the same wall-clock budget and finishes its last complete replay. Warm-up and the initial decision are outside the reported latency. The median is the sum of the 78 apply-and-decide times per pass, summarized across passes. The tail metric is the median of per-pass nearest-rank p95 values. The workload favors warehouse scans, repeat deliveries and late messages. Rare corrections still rebuild the graph. Track worst-case latency and memory on correction-heavy workloads before promotion.

The built-in selection gate compares median improvement against the best qualifying variant so far and p95 against the unoptimized reference. The confirmation trace changes the seed and doubles rack count. Both seeds are public. This checks equivalence to the reference, not whether the reference captures every real-world business rule.
