"""Fetch only the same pinned actual recognition models for zero-TTS replay.
No voice worker, weights, compilation or alternative generation.
"""
import argparse,json,tarfile
from pathlib import Path
import natural_voice_provider as provider
def prepare(root,model_dir):
    cfg=json.loads((root/"course/preferred-erp-voice.json").read_text());provider.validate_lock(cfg)
    destination=Path(model_dir);provider.require(not destination.exists() and not destination.is_symlink(),"fresh recognition model path required")
    destination.mkdir(parents=True);align=destination/"aligner";align.mkdir()
    for obj in provider.ALIGNER["files"]:
        provider.pull("https://huggingface.co/"+provider.ALIGNER["id"]+"/resolve/"+provider.ALIGNER["revision"]+"/"+obj["file"],align/obj["file"],obj["bytes"],obj["bytes"],obj["sha256"])
    archive=destination/(provider.ASR_NAME+".tar.bz2")
    provider.pull("https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"+archive.name,archive,provider.ASR_BYTES,provider.ASR_BYTES,provider.ASR_SHA)
    with tarfile.open(archive) as handle:
        entries=[m for m in handle.getmembers() if m.name in (provider.ASR_NAME+"/tokens.txt",provider.ASR_NAME+"/model.int8.onnx")]
        provider.require(len(entries)==2 and all(m.isfile() for m in entries),"independent ASR archive files")
        handle.extractall(destination,members=entries,filter="data")
    archive.unlink()
    print(json.dumps({"replay_exact_prior_audio_only":True,"new_model_synthesis_calls":0,"fixed_aligner_and_independent_asr_hash_verified":True}),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--destination",type=Path,required=True);a=p.parse_args();prepare(Path.cwd(),a.destination)
