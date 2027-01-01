#!/usr/bin/env bash
set -euo pipefail
: "${RUNNER_TEMP:?scratch}"
OUT="${1:?fresh output folder}"; mkdir "$OUT"; OUT="$(cd "$OUT";pwd)"
cd "$(mktemp -d "$RUNNER_TEMP/stock-cosy.XXXXXX")"
REV=8555549e882236e6541748b1042d95693caa82ba
MATCHA=dd9105b34bf2be2230f4aa1e4769fb586a3c824e
HF=fbb71de2afe387ed854eebd80b9f3d078c6b9869
mkdir src model
curl -fsSL --retry 3 "https://codeload.github.com/QwenAudio/CosyVoice/tar.gz/$REV" -o src.tgz
tar -xzf src.tgz -C src --strip-components=1; mkdir -p src/third_party/Matcha-TTS
curl -fsSL --retry 3 "https://codeload.github.com/shivammehta25/Matcha-TTS/tar.gz/$MATCHA" -o matcha.tgz
tar -xzf matcha.tgz -C src/third_party/Matcha-TTS --strip-components=1
for f in cosyvoice.yaml llm.pt flow.pt hift.pt spk2info.pt; do curl -fsSL --retry 3 "https://huggingface.co/FunAudioLLM/CosyVoice-300M-SFT/resolve/$HF/$f" -o "model/$f"; done
(cd model && sha256sum -c - <<'HASHES'
5475b9b2f788f3ddd3798898041197e076d20cb2ea783ef9638e6eed36ba16db  cosyvoice.yaml
d198ce56636e1eb1c9d0cb0d6e3529de8fdfd3fd45075c346296b0d6dcfc54ea  llm.pt
21eae78c105b5e1c6c337b04f667843377651b4bcfb2d43247ed3ad7fd0a3470  flow.pt
91e679b6ca1eff71187ffb4f3ab0444935594cdcc20a9bd12afad111ef8d6012  hift.pt
e3b1d62ca87cdcb25a9003fa0c8f2cba5c94f55b0d5f80f0b63ef8c22d919cfc  spk2info.pt
HASHES
)
# No web server/training/reference speech/paid backend. CPU PyTorch wheels use the official index.
PY=$(find /opt/hostedtoolcache/Python -path '*/3.11.*/x64/bin/python3.11' | sort -V | tail -1)
test -x "$PY"; "$PY" -m venv env; source env/bin/activate
export PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1
pip install 'pip==24.3.1' 'setuptools==70.3.0' 'wheel==0.45.1'
pip install --index-url https://download.pytorch.org/whl/cpu torch==2.6.0 torchaudio==2.6.0
pip install numpy==1.26.4 scipy==1.13.1 conformer==0.3.2 diffusers==0.29.0 huggingface_hub==0.25.2 transformers==4.40.1  hyperpyyaml==1.2.2 'ruamel.yaml==0.18.6' hydra-core==1.3.2 lightning==2.2.4 pytorch-lightning==2.2.4 torchmetrics==1.4.0.post0  gdown==5.1.0 wget==3.2 rich==13.7.1 einops==0.8.0 soundfile==0.12.1 tiktoken==0.7.0 numba==0.60.0 more-itertools==10.5.0 tqdm==4.67.1  matplotlib==3.8.4 librosa==0.10.2.post1
pip install --no-deps --no-build-isolation openai-whisper==20231117
pip freeze > "$OUT/dependencies.txt"
BASE=d1c9c67d1fea17729c4fd6e0143929a6aa4e228a; URL="https://raw.githubusercontent.com/tempforAI/ProjectArchitectureTutorial2/$BASE/videos/ch02-05-soa-esb/ch02-05-soa-esb"
curl -fsSL --retry 3 "$URL.mp4" -o src.mp4; curl -fsSL --retry 3 "$URL.srt" -o src.srt
ffmpeg -v error -nostdin -i src.mp4 -t 41.327 -vn -ar 24000 -ac 1 -c:a pcm_s16le "$OUT/A-published.wav"
export PYTHONPATH="$PWD/src:$PWD/src/third_party/Matcha-TTS" HF_HUB_OFFLINE=1 OMP_NUM_THREADS=3 OPENBLAS_NUM_THREADS=1
python - "$OUT" <<'PY'
from pathlib import Path
import io,sys,time,wave,hashlib,json,re,random
import torch,numpy as np,soundfile as sf
from hyperpyyaml import load_hyperpyyaml
from whisper.tokenizer import get_tokenizer
from cosyvoice.cli.model import CosyVoiceModel
from cosyvoice.utils.class_utils import get_model_type
out=Path(sys.argv[1]);m=Path('model')
lines=Path('src.srt').read_text().strip().split('\n\n')
b=[x.splitlines() for x in lines[:11]];assert len(b)==11 and b[-1][1].endswith('00:00:41,327')
s=''.join(''.join(x[2:]) for x in b)
t=s.replace('时候。','时候，').replace('电饭煲。','电饭煲，').replace('先别答应。','先别答应，').replace('知道要问什么。','知道要问什么，').replace('程序。要是','程序：要是')
assert re.sub(r'[^\w]','',t)==re.sub(r'[^\w]','',s)
(out/'transcript.txt').write_text(t)
y=(m/'cosyvoice.yaml').read_text(); h,sep,_=y.partition('# processor functions'); assert sep and 'hift:' in h and 'num_languages: 100' in y
# Exact upstream model architectures and weights, without importing training datasets or initialising the reference-voice encoders.
cfg=load_hyperpyyaml(io.StringIO(h)); assert cfg['sample_rate']==22050
vc=CosyVoiceModel(cfg['llm'],cfg['flow'],cfg['hift'],False)
for mod,fn in [(vc.llm,'llm.pt'),(vc.flow,'flow.pt'),(vc.hift,'hift.pt')]:
 state=torch.load(m/fn,map_location='cpu',weights_only=True)
 if fn=='hift.pt':state={k.replace('generator.',''):v for k,v in state.items()}
 mod.load_state_dict(state,strict=True);mod.eval();del state
tok=get_tokenizer(multilingual=True,num_languages=100,language='en',task='transcribe')
from cosyvoice.utils.frontend_utils import split_paragraph
groups=split_paragraph(t,lambda x:tok.encode(x,allowed_special='all'),'zh',token_max_n=80,token_min_n=60,merge_len=20,comma_split=False)
assert ''.join(groups)==t and 2<=len(groups)<=4
voices=torch.load(m/'spk2info.pt',weights_only=True,map_location='cpu');assert '中文女' in voices
emb=voices['中文女']['embedding']
assert emb.shape==(1,192) and torch.isfinite(emb).all()
random.seed(20270101);np.random.seed(20270101);torch.manual_seed(20270101)
start=time.monotonic()
pieces=[];group_rows=[]
with torch.inference_mode():
 for i,g in enumerate(groups):
  vec=torch.tensor([tok.encode(g,allowed_special='all')],dtype=torch.int32); tick=time.monotonic()
  res=list(vc.tts(text=vec,text_len=torch.tensor([vec.shape[1]],dtype=torch.int32),llm_embedding=emb,flow_embedding=emb,stream=False,speed=1.0))
  assert len(res)==1
  piece=res[0]['tts_speech'].detach().cpu().numpy().reshape(-1)
  assert np.all(np.isfinite(piece)) and np.sqrt(np.mean(piece**2))>.005 and 2<len(piece)/22050<75
  f=out/('group-%02d.wav'%i);sf.write(f,piece,22050,subtype='PCM_16')
  group_rows.append({'i':i,'text':g,'n_samples':len(piece),'actual_seconds':len(piece)/22050,'elapsed_seconds':time.monotonic()-tick,'begin_native_sample':sum(len(q) for q in pieces),'end_native_sample':sum(len(q) for q in pieces)+len(piece),'sha256':hashlib.sha256(f.read_bytes()).hexdigest()});pieces.append(piece)
elapsed=time.monotonic()-start
arr=np.concatenate(pieces)
(out/'groups.json').write_text(json.dumps(group_rows,ensure_ascii=False,indent=2));print(group_rows,flush=True)
assert np.all(np.isfinite(arr)) and np.sqrt(np.mean(arr**2))>.005
seconds=len(arr)/22050
assert 12<seconds<120
sf.write(out/'C-cosy-stock.wav',arr,22050,subtype='PCM_16')
p=out/'C-cosy-stock.wav'
d={'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'size':p.stat().st_size,'seconds':seconds,'elapsed_seconds':elapsed,'rtf':elapsed/seconds,'speaker':'中文女','model':'FunAudioLLM/CosyVoice-300M-SFT','model_revision':'fbb71de2afe387ed854eebd80b9f3d078c6b9869','synthesis_calls':len(groups),'human_listened':False,'ref_audio_used':False,'artificial_gaps':0,'speed':1.0}
print(json.dumps(d,ensure_ascii=False));(out/'profile.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
PY
ffmpeg -hide_banner -nostats -i "$OUT/C-cosy-stock.wav" -af silencedetect=noise=-38dB:d=0.16 -f null - 2> "$OUT/C-silences.log"
