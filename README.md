# CellProof

An offline commissioning studio for a ticketed conveyor, inspection nest and sorting robot. Follow a workpiece through sampled I/O, compiled Structured Text and physical deposits. Recover a small counterexample, inspect a controller-only patch, then rerun the original job and independent challenges.

**An interrupted cycle counts one good piece twice.** Pause the robot at 1,000 ms while it carries piece 2. The controller clears its receipt cursor. At 1,070 ms the same receipt credits piece 1 again. The proposed edit preserves the cursor. The two runs have identical plant events and input tapes.

| Run | Physical good / reject | PLC good / reject | Final return |
| --- | ---: | ---: | ---: |
| Original | 2 / 1 | 3 / 1 | 2,062 ms |
| [Patch](evidence/incidents/restart/controller.patch) | 2 / 1 | 2 / 1 | 2,062 ms |

## Reproduce

Use macOS or Linux with Python 3.10+, Git, Make, C and C++17 compilers, Bison and Flex. The initial build fetches pinned upstream source into the ignored `.work` directory. No Python packages, PLC, fieldbus hardware or ROS installation are required for this path.

```sh
git clone https://github.com/nazeeh111/CellProof.git
cd CellProof
make replay
make test
make verify
```

A successful replay prints an expected original failure and a repair pass. Both run through an isolated TCP stack. Verification checks the entire recorded input tape, the exact diff, a smaller failing scenario and a separate suite. Reproduction outputs go to `out/`. The archived evidence is never overwritten by these commands.

```sh
make find
python3 -m checks.verify --incidents out/incidents --wire
python3 -m cellproof replay --project vision
python3 -m cellproof run controllers/Cell.st examples/interruption.json
```

The last command runs only the faulty project and intentionally exits with status 1. Use the same command with `evidence/incidents/restart/proposed.st` to run the proposed repair. Only run trusted local source. Native compilation is not a sandbox.

- [Seven seeded controller incidents](evidence/incidents) include full traces, interventions, reduced inputs, standalone ST and unified diffs.
- [Independent checks](checks) reconstruct the deposit order, scan permissions, counts, throughput and transfer preconditions. [Raw decisions](evidence/verification) include failed requirements on the original.
- [The model and protocol](docs/model.md) explain the assumptions and evidence boundaries.

## Boundaries

This is simulated functional testing. There is no physical output path, learned operational controller, hardware-in-the-loop evidence or safety certification. The system proposes edits for human review. It does not deploy them. The finite edit grammar targets the supplied family of function blocks. A passing replay establishes behavior only for the checked model and inputs.

Original code and models use the [MIT license](LICENSE). The build retrieves [MATIEC](https://github.com/beremiz/matiec) and [lwIP](https://github.com/lwip-tcpip/lwip) separately. Their upstream compiler, runtime and stack licenses apply. No third-party compiler or runtime binary is distributed here.
