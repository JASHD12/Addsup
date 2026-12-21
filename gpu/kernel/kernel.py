# Kaggle kernel entry point (T007). Pushed by .github/workflows/gpu-start.yml.
# It clones this repository at one commit, installs it, runs one script from gpu/run.py and
# leaves its output in /kaggle/working for gpu-collect.yml. The two placeholders below are
# filled in by the workflow; nothing else in this file changes per run.
import json
import os
import subprocess
import sys

REPO = "__REPO__"
COMMIT = "__COMMIT__"
TASK = "__TASK__"
ARGS = json.loads("__ARGS__")

WORK = "/kaggle/working"
SRC = "/kaggle/tmp/addsup"


def sh(cmd: str) -> None:
    print("+", cmd, flush=True)
    subprocess.run(cmd, shell=True, check=True)


os.makedirs("/kaggle/tmp", exist_ok=True)
sh(f"git clone --filter=blob:none https://github.com/{REPO}.git {SRC}")
sh(f"cd {SRC} && git checkout {COMMIT}")
sh(f"cd {SRC} && {sys.executable} -m pip install -q -e .")
cmd = [sys.executable, f"{SRC}/gpu/run.py", TASK, "--out", WORK, "--commit", COMMIT]
cmd += [str(a) for a in ARGS]
print("+", " ".join(cmd), flush=True)
result = subprocess.run(cmd, check=False)
with open(f"{WORK}/exit_code.txt", "w") as fh:
    fh.write(str(result.returncode))
