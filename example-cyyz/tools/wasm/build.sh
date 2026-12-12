#!/bin/sh
# Builds tojw.wasm with the MSFS 2024 SDK's own clang/wasm-ld.
set -e
# usage: sh build.sh [release]   (default: development build with the log and command file always on)
DEV="-DTOJW_DEV=1"; [ "$1" = "release" ] && DEV=""
cd "$(dirname "$0")"
W="C:/MSFS 2024 SDK/WASM"; S="C:/MSFS 2024 SDK"
"$W/llvm/bin/clang-cl.exe" --driver-mode=g++ --target=wasm32-unknown-wasi --sysroot="$W/wasi-sysroot" -O2 -std=c++17 \
  -mthread-model single -fno-exceptions -fms-extensions -fvisibility=hidden -ffunction-sections -fdata-sections \
  -fno-stack-protector -mbulk-memory $DEV -D_MSFS_WASM=1 -D__wasi__ -D_LIBCPP_HAS_NO_THREADS -D_WINDLL -D_MBCS \
  -Wno-ignored-attributes -Wno-deprecated-declarations \
  -I "$W/include" -I "$S/SimConnect SDK/include" -c tojw.cpp -o tojw.o
"$W/llvm/bin/wasm-ld.exe" --no-entry --allow-undefined --export-dynamic --export=malloc --export=free \
  --export=__wasm_call_ctors --export-table --gc-sections -O3 --lto-O3 --strip-debug \
  -L "$W/wasi-sysroot/lib/wasm32-wasi" tojw.o -lc "$W/wasi-sysroot/lib/wasm32-wasi/libclang_rt.builtins-wasm32.a" \
  -o tojw.wasm
echo built tojw.wasm
