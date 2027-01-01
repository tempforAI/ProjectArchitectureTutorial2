#!/usr/bin/env bash
# CPU-only Mandarin A/B. Run in a disposable Ubuntu GitHub hosted runner, never production.
# Writes all downloads to RUNNER_TEMP, no token, no git write, no credentials.
set -euo pipefail
: "${RUNNER_TEMP:?use runner scratch only}"
OUT="${1:?pass fresh artifact output directory}"
CASE="${2:-opening}"; VOICE="${3:-serena}"; export CASE VOICE
[[ "$VOICE" == serena || "$VOICE" == uncle_fu ]]
mkdir "$OUT"; OUT="$(cd "$OUT"; pwd)"; cd "$(mktemp -d "$RUNNER_TEMP/qwen2.XXXXXX")"
REV=f7e9ad57e01b2fb6a3f55785d683e09a19cc0153
GGML=9b044a1dabb929ba14444fab3fdff5ddebe067ee
HF=b7ee2e8c7459c3bea99da23e3d178125a7d1713c
M=qwen-talker-1.7b-customvoice-Q4_K_M.gguf
C=qwen-tokenizer-12hz-Q8_0.gguf
curl --fail --silent --show-error --retry 3 -L "https://codeload.github.com/ServeurpersoCom/qwentts.cpp/tar.gz/$REV" -o src.tar.gz
mkdir src; tar -xzf src.tar.gz -C src --strip-components=1
curl --fail --silent --show-error --retry 3 -L "https://codeload.github.com/ServeurpersoCom/ggml/tar.gz/$GGML" -o ggml.tar.gz
mkdir -p src/ggml; tar -xzf ggml.tar.gz -C src/ggml --strip-components=1
cmake -S src -B b -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=ON -DGGML_BUILD_TESTS=OFF -DGGML_BUILD_EXAMPLES=OFF -DGGML_BLAS=OFF
cmake --build b --config Release --target qwen-tts -j 4
for f in "$M" "$C"; do curl --fail --silent --show-error --retry 3 -L "https://huggingface.co/Serveurperso/Qwen3-TTS-GGUF/resolve/$HF/$f" -o "$f"; done
echo "cc328834a631bc08bf9f43e62fa23f8a1383d9b429864ce6690cfb172077fc4a  $M" | sha256sum -c -
echo "1883beeed99348fc35e23dd225e9082f93f6f8c109330a33d935baa8acdbfd94  $C" | sha256sum -c -
BASE=d1c9c67d1fea17729c4fd6e0143929a6aa4e228a
URL="https://raw.githubusercontent.com/tempforAI/ProjectArchitectureTutorial2/$BASE/videos/ch02-05-soa-esb/ch02-05-soa-esb"
curl -fsSL --retry 3 "$URL.mp4" -o baseline.mp4
curl -fsSL --retry 3 "$URL.srt" -o baseline.srt
python3 - <<'PY'
import re,pathlib,os
s=pathlib.Path('baseline.srt').read_text(encoding='utf-8')
a=[x.splitlines() for x in s.strip().split('\n\n')]
if os.environ['CASE']=='opening':
 b=a[:11];assert len(b)==11 and b[-1][1].endswith('00:00:41,327')
else:
 assert os.environ['CASE']=='mixed'; b=a[11:21]; assert len(b)==10 and b[0][1].startswith('00:00:41,817') and b[-1][1].endswith('00:01:26,054')
t=''.join(''.join(x[2:]) for x in b)
r=t.replace('时候。','时候，').replace('电饭煲。','电饭煲，').replace('先别答应。','先别答应，').replace('知道要问什么。','知道要问什么，').replace('程序。要是','程序：要是')
assert re.sub(r'[^\w]','',r)==re.sub(r'[^\w]','',t)
r=r.replace('小票。看清','小票，看清').replace('程序。要是','程序：要是')
assert re.sub(r'[^\w]','',r)==re.sub(r'[^\w]','',t)
pathlib.Path('speech.txt').write_text(r,encoding='utf-8')
PY
cp speech.txt "$OUT/transcript.txt"
if [[ "$CASE" == opening ]]; then START=0; LENGTH=41.327; else START=41.817; LENGTH=44.237; fi
ffmpeg -hide_banner -loglevel error -nostdin -ss "$START" -i baseline.mp4 -t "$LENGTH" -vn -ar 24000 -ac 1 -c:a pcm_s16le "$OUT/A-published.wav"
T0=$SECONDS
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1
b/qwen-tts --model "$M" --codec "$C" --device CPU --speaker "$VOICE" --lang Chinese --seed 20270101 --max-new 1100 --instruct '请用正常口语语速，像同事面对面清楚解释事情。语气平实，意思连着讲，不朗诵，不故意拉长，不频繁停顿，逗号轻停，句号自然结束。只读正文，不加语气词。' -o "$OUT/B-continuous.wav" < speech.txt 2> "$OUT/engine.log"
END=$SECONDS
printf '%s\n' "$((END - T0))" > "$OUT/compute_seconds.txt"
ffmpeg -hide_banner -v error -i "$OUT/B-continuous.wav" -f null -
ffmpeg -hide_banner -nostats -i "$OUT/B-continuous.wav" -af silencedetect=noise=-38dB:d=0.16 -f null - 2> "$OUT/B-silences.log"
ffmpeg -hide_banner -nostats -i "$OUT/A-published.wav" -af silencedetect=noise=-38dB:d=0.16 -f null - 2> "$OUT/A-silences.log"
python3 - "$OUT" <<'PY'
import os,sys,json,wave,hashlib,re,statistics,pathlib
p=pathlib.Path(sys.argv[1]); d={}
for flag,w in [('A','A-published.wav'),('B','B-continuous.wav')]:
 with wave.open(str(p/w),'rb') as f:
  assert f.getframerate()==24000 and f.getnchannels()==1 and f.getsampwidth()==2
  seconds=f.getnframes()/f.getframerate()
 assert 18<seconds<87
 v=[float(x) for x in re.findall(r'silence_duration: ([\d.]+)',(p/(flag+'-silences.log')).read_text())]
 d[flag]=dict(filename=w,seconds=seconds,sha256=hashlib.sha256((p/w).read_bytes()).hexdigest(),silences_ge_160ms=v,speech_rate_han_per_second=sum('\u4e00'<=c<='\u9fff' for c in (p/'transcript.txt').read_text())/seconds)
d['A']['old_stitched_units']=11 if os.environ['CASE']=='opening' else 10
d['B'].update(synthesis_calls=1,synthetic_silence_insertions=0,elapsed_seconds=int((p/'compute_seconds.txt').read_text()),speaker=os.environ['VOICE'],seed=20270101,ref_voice=False)
d['B']['rtf']=d['B']['elapsed_seconds']/d['B']['seconds']
d['human_listener_verified']=False
(p/'profile.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(d,ensure_ascii=False))
PY
