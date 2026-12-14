#!/usr/bin/env bash
set -euo pipefail
src="$(cd "$(dirname "$0")" && pwd)"
out="${1:?build directory}"
mkdir -p "$out"
cd "$out"
cp "${XH_HELPERS:-.}/Update-windows-amd64" Update.exe
compile(){
  x86_64-w64-mingw32-g++-posix -std=c++17 -Wall -O2 -s -municode -mwindows -static -DUNICODE -D_UNICODE -I. -I"${XH_INCLUDE:-/usr/include}" "$@" -lcomdlg32 -lgdiplus -ldwmapi -lshlwapi -lshell32 -lole32 -luuid -lcomctl32 -lgdi32 -luser32 -ladvapi32
}
rc(){ x86_64-w64-mingw32-windres -I "$src" "$src/$1.rc" "$1.o"; }
python3 "$src/assets.py" .
rc pet
compile "$src/pet.cpp" pet.o -o Xiaohei.exe
rc common
compile "$src/setup.cpp" -DUNINSTALL common.o -o Remove.exe
rc setup
compile "$src/setup.cpp" setup.o -o Xiaohei-Windows-x64.exe
