#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
root="$PWD"
src="$root/engine/ViZDoom-1.3.3"
deps="$root/engine/deps/usr"
lib="$deps/lib/x86_64-linux-gnu"
if [[ ! -d "$src" ]]; then
    tar -xzf engine/src_good.tgz -C engine
    patch -d "$src" -p1 < engine/mindtrace-events.patch
elif ! grep -q 'MindTrace observation side channel' "$src/src/vizdoom/src/viz_game.cpp"; then
    patch -d "$src" -p1 < engine/mindtrace-events.patch
fi
engine/.linux/bin/python -m tools.distinct_spawns
cmake -S "$src" -B engine/build -DBUILD_ENGINE=ON -DBUILD_PYTHON=OFF \
    -DNO_FMOD=ON -DNO_OPENAL=ON -DCMAKE_BUILD_TYPE=Release \
    -DSDL2_INCLUDE_DIR="$deps/include/SDL2" -DSDL2_LIBRARY="$lib/libSDL2-2.0.so.0" \
    -DCMAKE_CXX_FLAGS="-I$deps/include/x86_64-linux-gnu" \
    -DCMAKE_EXE_LINKER_FLAGS="-Wl,--disable-new-dtags,-rpath,$lib:$lib/pulseaudio"
cmake --build engine/build --target vizdoom --parallel 6
install -D engine/build/bin/vizdoom engine/bin/vizdoom-v2
engine/.linux/bin/python -c 'from pathlib import Path; import shutil,vizdoom; shutil.copyfile(Path(vizdoom.__file__).with_name("vizdoom.pk3"), "engine/bin/vizdoom.pk3")'

