#!/usr/bin/env python3
"""Grade the program /app/src/solution.py on the hidden tests of a CodeAssay task.

Staging, command and time limit are those of ``run_suite`` in ``scripts/ext/r3_run.py`` of CodeAssay:
the program as ``src/solution.py``, the test files of the suite in ``tests/``, a ``conftest.py`` that
puts the directory on ``sys.path``, and ``python -m pytest -q --disable-warnings -p no:cacheprovider
tests`` with a limit of 180 seconds. As in the grading container of CodeAssay
(``container/grade/worker.py``), pytest runs as the user ``nobody`` in a new directory with an
environment that holds only PATH, HOME, TMPDIR, PYTHONHASHSEED=0 and PYTHONDONTWRITEBYTECODE=1, and
every process of ``nobody`` is stopped afterwards.

The reward is 1 if pytest exits with code 0 and its closing line reports passed tests only, and 0
otherwise. CodeAssay checks only the exit code; the closing line is checked as well because a program
can end the process with code 0 before any test has run. A missing program is graded 0. In Harbor this
is the grade of the stub in the image if no program was collected.

An exception in this script means that the grading broke, not that the program failed. It is not
caught: no reward is written and the script exits with an error.
"""

import os
import pwd
import re
import shutil
import signal
import stat
import subprocess
import sys

import pytest

PROGRAM = "/app/src/solution.py"
SUITE = "/tests/tests_hidden"
WORK = "/tmp/grade"
LOGS = "/logs/verifier"
LIMIT = 180
PATH = "/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin"
NOBODY = pwd.getpwnam("nobody")
# The closing line of a pytest run in which every test passed, e.g. "7 passed in 0.01s".
ALL_PASSED = re.compile(r"^\d+ passed(, \d+ warnings?)? in \d+\.\d+s", re.MULTILINE)


def kill_leftovers() -> None:
    """Stop every process of nobody. kill(-1) as nobody reaches all of them in one call, so none can fork away."""
    os.setresuid(NOBODY.pw_uid, NOBODY.pw_uid, 0)
    try:
        os.kill(-1, signal.SIGKILL)
    except ProcessLookupError:
        pass
    finally:
        os.setresuid(0, 0, 0)


def stage() -> None:
    shutil.rmtree(WORK, ignore_errors=True)
    for sub in ("src", "tests", "home", "tmp"):
        os.makedirs(os.path.join(WORK, sub))
    shutil.copy(PROGRAM, os.path.join(WORK, "src", "solution.py"))
    for name in sorted(os.listdir(SUITE)):
        if name.endswith(".py"):
            shutil.copy(os.path.join(SUITE, name), os.path.join(WORK, "tests", name))
    with open(os.path.join(WORK, "conftest.py"), "w", encoding="utf-8") as fh:
        fh.write("import os, sys\nsys.path.insert(0, os.path.dirname(__file__))\n")
    for folder, _, files in os.walk(WORK):
        for path in (folder, *(os.path.join(folder, name) for name in files)):
            os.chown(path, NOBODY.pw_uid, NOBODY.pw_gid)


def grade() -> bool:
    if not os.path.isfile(PROGRAM):
        print(f"{PROGRAM} is not a file")
        return False
    stage()
    env = {
        "PATH": PATH,
        "PYTHONHASHSEED": "0",
        "HOME": os.path.join(WORK, "home"),
        "TMPDIR": os.path.join(WORK, "tmp"),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    try:
        p = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "--disable-warnings", "-p", "no:cacheprovider", "tests"],
            check=False,
            cwd=WORK,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=LIMIT,
            env=env,
            user=NOBODY.pw_uid,
            group=NOBODY.pw_gid,
            extra_groups=[],
            start_new_session=True,
        )
    except subprocess.TimeoutExpired:
        print(f"time limit of {LIMIT} s reached")
        return False
    finally:
        kill_leftovers()
    print(p.stdout, end="")
    print(p.stderr, end="", file=sys.stderr)
    print(f"pytest exit code: {p.returncode}")
    return p.returncode == 0 and ALL_PASSED.search(p.stdout) is not None


def main() -> None:
    print(f"Python {sys.version.split()[0]}, pytest {pytest.__version__}")
    # The program under test runs as nobody. It must not be able to write a reward, so the log
    # directory is closed to other users until all of its processes have been stopped.
    mode = stat.S_IMODE(os.stat(LOGS).st_mode)
    os.chmod(LOGS, 0o700)
    try:
        reward = int(grade())
    finally:
        os.chmod(LOGS, mode)
    with open(os.path.join(LOGS, "reward.txt"), "w", encoding="utf-8") as fh:
        fh.write(f"{reward}\n")
    print(f"reward: {reward}")


if __name__ == "__main__":
    main()
