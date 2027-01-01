#!/usr/bin/env bash
# Deterministic CPU runner build of the candidate paragraph voice worker.
# No external TTS service, voice cloning, token or additional account.
set -euo pipefail
: "${RUNNER_TEMP:?run model build in isolated runner scratch}"
ROOT="$(cd "$(dirname "$0")/.."; pwd)"
DEST="${1:?fresh worker/model root}"; mkdir "$DEST"; DEST="$(cd "$DEST";pwd)"
cd "$DEST"
MODE="${2:-qwen}"
[[ "$MODE" == qwen || "$MODE" == align-only ]]
if [[ "$MODE" == qwen ]]; then
REV=f7e9ad57e01b2fb6a3f55785d683e09a19cc0153
GGML=9b044a1dabb929ba14444fab3fdff5ddebe067ee
HF=b7ee2e8c7459c3bea99da23e3d178125a7d1713c
M=qwen-talker-1.7b-customvoice-Q4_K_M.gguf
C=qwen-tokenizer-12hz-Q8_0.gguf
curl --fail --silent --show-error --retry 3 -L "https://codeload.github.com/ServeurpersoCom/qwentts.cpp/tar.gz/$REV" -o src.tar.gz
mkdir src; tar -xzf src.tar.gz -C src --strip-components=1
curl --fail --silent --show-error --retry 3 -L "https://codeload.github.com/ServeurpersoCom/ggml/tar.gz/$GGML" -o ggml.tar.gz
mkdir -p src/ggml; tar -xzf ggml.tar.gz -C src/ggml --strip-components=1
cp "$ROOT/tools/natural_worker.cpp" src/tools/natural_worker.cpp
cat >> src/CMakeLists.txt <<'CMAKE'
add_executable(natural-voice tools/natural_worker.cpp)
target_link_libraries(natural-voice PRIVATE qwen-core)
link_ggml_backends(natural-voice)
CMAKE
cmake -S src -B build -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=ON -DGGML_BUILD_TESTS=OFF -DGGML_BUILD_EXAMPLES=OFF -DGGML_BLAS=OFF
cmake --build build --config Release --target natural-voice -j 4
for f in "$M" "$C"; do curl --fail --silent --show-error --retry 3 -L "https://huggingface.co/Serveurperso/Qwen3-TTS-GGUF/resolve/$HF/$f" -o "$f"; done
echo "cc328834a631bc08bf9f43e62fa23f8a1383d9b429864ce6690cfb172077fc4a  $M" | sha256sum -c -
echo "1883beeed99348fc35e23dd225e9082f93f6f8c109330a33d935baa8acdbfd94  $C" | sha256sum -c -
rm src.tar.gz ggml.tar.gz
fi
ALIGN=sherpa-onnx-paraformer-zh-2023-09-14
curl --fail --silent --show-error --retry 3 -L "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/$ALIGN.tar.bz2" -o "$ALIGN.tar.bz2"
echo "9c49fd9c6fb63de8e18c1054cf3d100f804741b7e608e187923cd8ff09fa9f03  $ALIGN.tar.bz2" | sha256sum -c -
python3 - "$ALIGN" <<'PY'
from pathlib import Path,PurePosixPath
import sys,tarfile
name=sys.argv[1]
with tarfile.open(name+".tar.bz2") as t:
    entries=t.getmembers()
    assert sum(m.size for m in entries)<1500000000
    for m in entries:
        p=PurePosixPath(m.name)
        assert p.parts and p.parts[0]==name and not p.is_absolute() and ".." not in p.parts and (m.isdir() or m.isfile())
    t.extractall(".",members=entries,filter="data")
assert (Path(name)/"model.int8.onnx").is_file() and (Path(name)/"tokens.txt").is_file()
PY
rm "$ALIGN.tar.bz2"
