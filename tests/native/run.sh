#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="${TMPDIR:-/tmp}/akita-courier-native-tests"
mkdir -p "$OUT"

CXX="${CXX:-g++}"
CXXFLAGS=(-std=c++17 -Wall -Wextra -Werror=return-type -I "$ROOT/tests/native/stubs" -I "$ROOT/src")

echo "Building ZModemEngine regression tests..."
"$CXX" "${CXXFLAGS[@]}" -o "$OUT/engine_reg" \
    "$ROOT/tests/native/ZModemEngineRegression.cpp" \
    "$ROOT/src/utility/ZModemEngine.cpp"
"$OUT/engine_reg"

echo "Building Akita Courier transport regression tests..."
"$CXX" "${CXXFLAGS[@]}" -o "$OUT/transport_reg" \
    "$ROOT/tests/native/AkitaCourierTransportRegression.cpp" \
    "$ROOT/src/AkitaCourier.cpp" \
    "$ROOT/src/utility/ZModemEngine.cpp"
"$OUT/transport_reg"

echo "Building ZmodemModule command tests..."
"$CXX" "${CXXFLAGS[@]}" -o "$OUT/module_reg" \
    "$ROOT/tests/native/ZmodemModuleRegression.cpp" \
    "$ROOT/src/modules/ZmodemModule.cpp" \
    "$ROOT/src/AkitaCourier.cpp" \
    "$ROOT/src/utility/ZModemEngine.cpp"
"$OUT/module_reg"

echo "All native tests passed."
