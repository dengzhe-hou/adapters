# CodeAssay → Harbor Adapter

## Overview

This adapter converts the extended version of [CodeAssay](https://github.com/Code-Assay/CodeAssay) into Harbor tasks. In each task the agent gets a short description and public tests and writes one Python module, which is graded on hidden tests.

- **Tasks:** 386, which is every task of upstream release 3.2.0 (tag `extension-2026`, commit [`9daf254`](https://github.com/Code-Assay/CodeAssay/tree/9daf254942962995886a4dff1979045b0e070724)). 185 of them come from the conference version and 201 from the extension. No task is excluded.
- **Task type:** write a self-contained Python module. The tasks fall into ten categories of 31 to 41 tasks, from algorithms and text processing to concurrency, databases and testing.
- **Grading:** the upstream hidden test file of the task, run with the upstream command. The reward is 1 if every hidden test passes and 0 otherwise. The mean reward is the hidden-test pass rate, which is the main metric of CodeAssay. It is the share of tasks whose program passes every hidden test.
- **Bench-pool:** `bp-004081` on the [Harbor bench-pool board](https://harbor-index.github.io/bench-pool/#/board).
- **License:** MIT (upstream).

The adapter makes these changes for Harbor. The details are under [Adapter Features](#adapter-features) and [Notes & Caveats](#notes--caveats).

- The agent works in `/app` and writes the program to `/app/src/solution.py`. Upstream takes the program from a chat reply.
- The whole public test file is in the workspace, and the agent can run it as often as it wants. The upstream prompt contains only the first 80 lines of the file, and the upstream agent makes at most one repair.
- Grading runs in a separate container and uses only the program.
- A program that ends the test process before pytest has reported its result is graded 0, whatever the exit code is.

## What is CodeAssay?

CodeAssay ([Siddeeq et al., 2026](https://arxiv.org/abs/2608.03535), PROFES 2026), formerly named VibeBench, is a benchmark for Python code written by large language models. A model gets the description and the public tests of a task and may repair its program once if a public test fails. The program is then graded on hidden tests that the model has not seen. The main metric is the share of tasks whose program passes every hidden test. Upstream also reports code properties of the programs that pass, which this adapter does not compute. Upstream runs every model with two prompts, a standard one and one that also asks for secure code. This adapter uses the standard prompt.

The paper describes the conference version with 185 tasks, where seven proprietary models pass 77.3% to 98.9% of the tasks under the standard prompt. The extended version adds 201 new tasks and the results of 26 models with five repetitions each. According to the grades in release 3.2.0, these models pass 25.4% to 94.6% of the 386 tasks under the standard prompt (mean 64.0%). The mean is 86.3% on the 185 earlier tasks and 43.5% on the 201 new ones. The article on the extended version is not published yet.

## Adapter Features

- **Pinned upstream.** The adapter clones the release tag and stops if the commit is not `9daf254942962995886a4dff1979045b0e070724`. The same check applies to an existing checkout passed with `--codeassay-dir`. The task files are copied byte for byte.
- **Upstream prompt text.** `instruction.md` contains the upstream prompt with the changes listed under [Notes & Caveats](#notes--caveats). The title and the description of the task are read with the regular expressions of the upstream agent instead of a YAML parser, because 85 of the 386 `task.yaml` files are not valid YAML.
- **Upstream workspace.** `/app` holds what the upstream driver puts into the workspace of a run: `task.yaml` (title and description), `tests_public/` and a stub `src/solution.py`.
- **Separate verifier.** The tasks set `[verifier] environment_mode = "separate"` and `artifacts = ["/app/src/solution.py"]`. The hidden tests and the grader are never in the container of the agent. The verifier receives the program and Harbor's default `/logs/artifacts` directory, which the grader does not read.
- **No network.** The hidden tests and the reference solutions are public, so the agent and the verifier run with `network_mode = "no-network"`. The API host of a model is allowed at run time with `--allow-agent-host`.
- **Upstream grading.** `tests/grade.py` uses the file layout, the pytest command and the 180-second limit of the upstream function `run_suite`. As in the upstream grading container, pytest runs as the user `nobody` with a minimal environment, and every process of that user is stopped afterwards.
- **No score if the grading breaks.** `tests/test.sh` first removes old reward files. If the grader itself fails, it writes no reward and exits with an error, so Harbor reports an error and not a 0. An agent that writes nothing leaves the stub in place, and the stub gets 0. If the agent deletes the file, or Harbor cannot copy it out of the agent container, the stub in the verifier image is graded, which also gives 0. In that case `artifacts/manifest.json` of the trial lists the file with the status `failed`.
- **Pinned environment.** Python 3.12.7 and pytest 8.4.2 are the versions of the original runs. The base image is pinned by digest, and the other packages have the versions of the upstream grading container.
- **Parity agent.** Upstream uses its own agent, which makes one attempt and at most one repair after a failed public test. `codeassay_agent.py` is a port of it (`codeassay-agent`). It sends the upstream prompts and request settings and does not read `instruction.md`. The model is called from the machine that runs Harbor, so the container needs no network and never gets the API key. If the provider returns an error, the trial ends with `ApiError`, and `--max-retries` starts it again from scratch, as the upstream driver does.

## Generated Task Structure

```
codeassay/
├── task018/                              # upstream task ID
│   ├── task.toml                         # separate verifier, artifact = /app/src/solution.py
│   ├── instruction.md                    # upstream prompt, adapted to a workspace
│   ├── environment/
│   │   ├── Dockerfile
│   │   └── workspace/                    # copied to /app
│   │       ├── task.yaml                 # title and description
│   │       ├── src/solution.py           # stub, replaced by the agent
│   │       └── tests_public/test_solution.py
│   ├── solution/
│   │   ├── solve.sh
│   │   └── solution.py                   # upstream reference solution
│   └── tests/
│       ├── test.sh                       # entry point of the verifier
│       ├── grade.py                      # runs the hidden tests, writes the reward
│       └── tests_hidden/test_solution.py
└── ...
```

Adapter code:

```
src/codeassay/
├── README.md
├── adapter_metadata.json
├── parity_experiment.json
├── parity_codeassay.yaml
├── pyproject.toml
├── run_codeassay.yaml
├── uv.lock
└── src/codeassay/
    ├── __init__.py
    ├── adapter.py
    ├── codeassay_agent.py
    ├── main.py
    └── task-template/
        ├── task.toml
        ├── instruction.md
        ├── environment/Dockerfile
        ├── solution/solve.sh
        └── tests/{test.sh,grade.py}
```

## Run Evaluation / Harness

From the registry, once the dataset is published:

```bash
harbor run -d code-assay/codeassay -a claude-code -m anthropic/claude-haiku-5-5 --allow-agent-host api.anthropic.com
```

With local tasks, generated as described in the next section, from the root of the repository:

```bash
# Oracle, expected to pass every task
harbor run -c src/codeassay/run_codeassay.yaml

# An agent on all tasks, or on one task
harbor run -p datasets/codeassay -a claude-code -m anthropic/claude-haiku-5-5 --allow-agent-host api.anthropic.com
harbor trial start -p datasets/codeassay/task018 -a claude-code -m anthropic/claude-haiku-5-5 --allow-agent-host api.anthropic.com
```

The port of the upstream agent, on one task and with the planned parity settings:

```bash
export OPENROUTER_API_KEY=...
PYTHONPATH=src/codeassay/src harbor run -c src/codeassay/parity_codeassay.yaml -p datasets/codeassay -i "*task018"
```

## Usage: Create Task Directories

```bash
cd src/codeassay
uv sync
uv run codeassay --output-dir ../../datasets/codeassay                             # all 386 tasks
uv run codeassay --output-dir ../../datasets/codeassay --overwrite                 # replace existing task directories
uv run codeassay --output-dir /tmp/codeassay --task-ids task018 task256            # selected tasks
uv run codeassay --output-dir /tmp/codeassay --limit 5                             # the first five tasks
uv run codeassay --output-dir /tmp/codeassay --codeassay-dir /path/to/CodeAssay    # use an existing checkout
```

Without `--codeassay-dir`, the adapter clones upstream into a temporary directory. Generating all 386 tasks takes a few seconds.

## Comparison with Original Benchmark (Parity)

**Oracle.** The oracle agent passes all 386 tasks with Harbor 0.31.0 (mean reward 1.000, no exceptions), and the `nop` agent gets 0 on all of them. Both runs used Apptainer on a Slurm cluster, because Docker is not available there. All tasks shared one prebuilt image with the base image and the packages of `environment/Dockerfile`. The workspace of each task was copied to `/app`, and the solutions and the hidden tests ran without network access. The script for this setup is not part of the adapter. Ten tasks, one from each category, also pass with images built from their Dockerfile with Podman. A full run with Docker has not been done yet.

**Grader check on stored programs.** The upstream repository contains the 2,590 final programs of the conference study (seven models, two prompts, 185 tasks) and their hidden-test grades. `tests/test.sh` of the generated tasks gives every one of them the same grade as upstream, 2,383 passes and 207 failures. 160 of the 207 failing programs pass the public tests, so only the hidden tests show that they are wrong. The programs for the 201 new tasks are only in the release archive and were not graded again.

**Parity runs.** No parity run has been made yet. The table shows the planned configuration, which has to be agreed with the Harbor team first.

| Agent | Model | Metric | Runs | Dataset Size | Original (mean ± SEM) | Harbor (mean ± SEM) |
|-------|-------|--------|------|--------------|-----------------------|---------------------|
| codeassay-agent@3.2.0 | deepseek/deepseek-v4-flash-0731 | hidden-test pass rate (%) | 5 (planned) | 386 (100%) | pending | pending |

The commands below run the oracle on all tasks with Docker. The commands for both sides of the parity runs will be added with the results.

```bash
cd src/codeassay && uv run codeassay --output-dir ../../datasets/codeassay && cd ../..
harbor run -c src/codeassay/run_codeassay.yaml
```

Links: [original benchmark](https://github.com/Code-Assay/CodeAssay/tree/9daf254942962995886a4dff1979045b0e070724)

## Notes & Caveats

- **Prompt changes.** The instruction keeps the wording of the upstream prompt except for these points. The path is `/app/src/solution.py`. "Only output code" is left out, because the agent writes a file. The excerpt of the public tests is replaced by the path of the full file and the command that runs it. A last sentence says that only `/app/src/solution.py` is collected.
- **No limit on repairs.** The upstream agent makes at most one repair after a failed public test. A standard agent such as Claude Code can test and change its program as often as it wants within the time limit of 30 minutes, so its score is not directly comparable with the upstream scores.
- **Descriptions with YAML syntax.** Upstream inserts the raw text of the `description` field into its prompt, so 294 of the 386 descriptions keep quotation marks, escapes or a block indicator such as `>-`. The instruction shows the same text as the original prompt.
- **Early exit of a program.** Upstream counts exit code 0 of pytest as a pass. A program that calls `os._exit(0)` on import produces this code without running a test. The grader therefore also requires the closing line of pytest to report passed tests only. The records of the upstream container grading show this line for all 47,392 programs that ended with exit code 0, so the rule changes none of these grades.
- **One process for tests and program.** The hidden tests import the program into the pytest process, as they do upstream. The program cannot write the reward file, but code written to manipulate pytest from inside that process could still pass. The upstream tests work directly with the objects of the module, so the program cannot run in a process of its own unless the tests are changed.
- **Grading platform.** The published upstream grades were produced on the macOS computer of the authors. For the extended study, upstream later graded all 76,130 distinct final programs again in a Linux container with the Python and package versions used here. 51 of them got a different grade, and the pass rate of a model under one prompt changed by at most 0.31 percentage points.
- **Third-party packages.** The image contains PyYAML, toml, numpy and requests, as the upstream grading container does. The prompt asks for the standard library only, but the description of one task (`task10`) asks for PyYAML.
- **Timing.** Some hidden tests measure time or run threads. A hidden test of `task292`, for example, has to finish within 2 seconds. Do not run many more trials at once than the machine has CPUs.
- **Difficulty field.** Upstream does not rate the difficulty of its tasks, so `task.toml` says `medium` for all of them.

## Installation / Prerequisites

- Docker on a Linux host, or another Harbor environment that supports a separate verifier and can switch to `no-network` after the container has started. Docker Desktop on a Mac cannot do this (see [Troubleshooting](#troubleshooting)).
- [uv](https://docs.astral.sh/uv/), git, and Python 3.13 or later for the adapter.
- The Harbor CLI (`uv tool install harbor`). The runs reported here used Harbor 0.31.0.
- Network access while the tasks are generated and while the images are built.

## Troubleshooting

- **The agent cannot reach its model.** With `--allow-agent-host`, the agent reaches only the hosts named there, so name the host it really calls. If `ANTHROPIC_BASE_URL` points to a gateway, this is the host of the gateway and not `api.anthropic.com`. Without the option, Harbor 0.31.0 tries to allow the right host on its own, based on the API key and the base URL.
- **`network_mode='no-network' is not supported` or `cannot change network policy after start`.** The chosen environment cannot enforce the network policy of the tasks. This also happens with Docker if the kernel lacks `CONFIG_NFT_FIB_INET`, as with Docker Desktop on a Mac. Use Docker on a Linux host or one of the providers listed in the [Harbor documentation](https://docs.harborframework.com/tasks/network-policies). To try the tasks on such a machine anyway, delete the two `network_mode` lines from the generated `task.toml` files. The agent can then find the hidden tests and the reference solutions on the internet, so the scores of such a run are not valid results.
- **`... is at commit ..., expected 9daf254...`.** The checkout passed with `--codeassay-dir` is not at the pinned commit. Run `git checkout extension-2026` in it.
- **A trial ends with `RewardFileNotFoundError`.** The grading itself failed, so no reward was written. The reason is in `verifier/test-stdout.txt` of the trial. Run the trial again.

## Citation

```bibtex
@misc{siddeeq2026codeassay,
  title         = {CodeAssay: A Multi-Metric Benchmark with Audited Ground Truth for LLM Code Generation},
  author        = {Shahbaz Siddeeq and Muhammad Waseem and Umar Subhan Malhi and Pekka Abrahamsson},
  year          = {2026},
  eprint        = {2608.03535},
  archivePrefix = {arXiv},
  primaryClass  = {cs.SE},
  doi           = {10.1007/978-3-032-45954-1_28},
  url           = {https://arxiv.org/abs/2608.03535}
}
```

The paper covers the conference version. The release with all 386 tasks is archived on Zenodo:

```bibtex
@misc{siddeeq2026codeassayrelease,
  title     = {Protocol Choices and Repeated Runs in a Code Generation Benchmark: An Extended Study of CodeAssay},
  author    = {Shahbaz Siddeeq and Muhammad Waseem and Umar Subhan Malhi and Jussi Rasku and Mika Saari and Kai-Kristian Kemell and Pekka Abrahamsson},
  year      = {2026},
  version   = {3.2.0},
  publisher = {Zenodo},
  doi       = {10.5281/zenodo.25376463}
}
```

## Authors & Contributions

- **Adapter:** Dengzhe Hou (Tohoku University).
- **Benchmark:** Shahbaz Siddeeq, Muhammad Waseem, Umar Subhan Malhi, Jussi Rasku, Mika Saari, Kai-Kristian Kemell and Pekka Abrahamsson. All tasks, tests and reference solutions come from the upstream repository.
