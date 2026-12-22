#!/usr/bin/env bash
# Reuse the V2 CMake build without modifying its sources, objects or binary.
set -euo pipefail
cd "$(dirname "$0")/.."
engine/.linux/bin/python - <<'PY'
from pathlib import Path
import hashlib
import shlex
import subprocess
import tempfile

engine = Path("engine").resolve()
source = engine / "ViZDoom-1.3.3/src/vizdoom/src"
build = engine / "build/src/vizdoom/src"
target = build / "CMakeFiles/vizdoom.dir"
binary = engine / "bin/vizdoom-v3"
files = ("p_interaction.cpp", "viz_game.cpp", "g_shared/a_weapons.cpp", "p_mobj.cpp")
if not (target / "link.txt").exists():
    raise SystemExit("Build V2 first with bash tools/build-engine.sh (CMake Unix Makefiles).")
cmd = shlex.split((target / "link.txt").read_text())
config = dict(row.split(" = ", 1) for row in (target / "flags.make").read_text().splitlines()
              if row.startswith("CXX_"))
flags = [x for key in ("CXX_DEFINES", "CXX_INCLUDES", "CXX_FLAGS")
         for x in shlex.split(config[key])]

with tempfile.TemporaryDirectory(dir=engine / "build") as tmp:
    stage = Path(tmp)
    flags.append(f"-ffile-prefix-map={stage}=mindtrace-v3")
    for name in files:
        cpp = stage / name
        cpp.parent.mkdir(exist_ok=True)
        cpp.write_bytes((source / name).read_bytes().replace(b"\r\n", b"\n"))
    subprocess.run(["patch", "--batch", "--fuzz=0", "-p1"],
                   input=(engine / "mindtrace-credit.patch").read_bytes(),
                   cwd=stage, check=True)
    for name in files:
        obj = str(stage / (name + ".o"))
        cmd[cmd.index("CMakeFiles/vizdoom.dir/" + name + ".o")] = obj
        subprocess.run([cmd[0], *flags, "-o", obj, "-c", str(stage / name)],
                       cwd=build, check=True)
    output = stage / "vizdoom-v3"
    cmd[cmd.index("-o") + 1] = str(output)
    subprocess.run(cmd, cwd=build, check=True)
    output.chmod(0o755)
    output.replace(binary)
print(hashlib.sha256(binary.read_bytes()).hexdigest(), binary)
PY
