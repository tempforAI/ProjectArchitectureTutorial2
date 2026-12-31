#!/usr/bin/env python3
"""Publish only a complete measured 42-lesson bundle, on one new non-main branch."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import tempfile

from batch_render import IDS, checked_qa, digest, public_names, require, source_identity

REPOSITORY="tempforAI/ProjectArchitectureTutorial2"

def git(*args,env=None,check=True):
    result=subprocess.run(["git","--no-optional-locks",*args],env=env,stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,check=False)
    if check and result.returncode:
        # Never print credential-bearing arguments or environment.
        raise RuntimeError("Git operation failed with status "+str(result.returncode)+": "+result.stderr[-2000:])
    return result

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--bundle",type=Path,required=True);args=ap.parse_args()
    root=Path.cwd().resolve(strict=True);bundle=args.bundle.resolve(strict=True)
    require(bundle.is_dir() and not bundle.is_relative_to(root/".git"),"invalid publication bundle")
    source=source_identity();branch="release/spoken-v2-"+source[:10]
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")==REPOSITORY,"wrong publication repository")
    require(os.environ.get("GITHUB_REF")=="refs/heads/work/spoken-edition","wrong publication source branch")
    require(bool(os.environ.get("PUBLISH_TOKEN")),"missing job-scoped write credential")
    require(git("remote","get-url","origin").stdout.strip().rstrip("/").removesuffix(".git")==f"https://github.com/{REPOSITORY}","unexpected remote URL")
    require(not git("diff","--name-only","HEAD").stdout.strip() and not git("diff","--cached","--name-only").stdout.strip(),"tracked source changed before publication")
    overview=json.loads((bundle/"videos/index.json").read_text(encoding="utf-8"))
    require(overview.get("render_source")==source and overview.get("lessons")==42
            and overview.get("all_measured_checks_passed") is True and overview.get("human_listening_verified") is False
            and [x.get("id") for x in overview.get("items",[])]==IDS,"incomplete or wrong-source publication")
    counts={"regenerated":42,"reused":0}
    if overview.get("incremental_visual_repair") is True:
        counts=overview.get("delivery_counts",{})
        require(set(counts)=={"regenerated","reused"} and all(isinstance(v,int) and not isinstance(v,bool) and v>=0 for v in counts.values())
                and sum(counts.values())==42,"invalid repair delivery counts")
        baseline=overview.get("baseline",{})
        require(baseline.get("render_source")=="b410b9ce02c8c9cbe4a1c61708f10bbbdff89605"
                and re.fullmatch("[0-9a-f]{40}",baseline.get("release_commit","")),"invalid repair baseline")
        observed_counts={"regenerated":0,"reused":0}
        for item in overview["items"]:
            kind=item.get("delivery_classification")
            require(kind in observed_counts,"unknown delivery classification")
            observed_counts[kind]+=1
            origin=source if kind=="regenerated" else baseline["render_source"]
            require(item.get("media_render_source")==origin and item.get("qa_measurement_source")==origin
                    and item.get("baseline_release")==baseline["release_commit"],"invalid per-film provenance")
        require(observed_counts==counts and overview.get("new_measured_qa_films")==counts["regenerated"]
                and overview.get("baseline_measured_qa_preserved_films")==counts["reused"],"repair totals differ")
    allowed={"README.md","videos/index.json"}|{f"chapters/{lid}.md" for lid in IDS}|{
        f"videos/{lid}/{name}" for lid in IDS for name in public_names(lid)}
    observed=set()
    for path in bundle.rglob("*"):
        require(not path.is_symlink(),"publication bundle contains a symlink")
        if path.is_file():
            relative=path.relative_to(bundle).as_posix()
            require(relative in allowed and ".." not in PurePosixPath(relative).parts,"unexpected publication path")
            observed.add(relative)
    require(observed==allowed,"publication bundle missing files")
    for item in overview["items"]:
        lid=item["id"];folder=bundle/"videos"/lid
        qa=checked_qa(folder/(lid+".qa.json"),lid,float(item["original_seconds"]))
        require(set(item["files"])==set(public_names(lid)),lid+" wrong output inventory")
        for name in public_names(lid):
            require(digest(folder/name)==item["files"][name]["sha256"]
                    and (folder/name).stat().st_size==item["files"][name]["bytes"],lid+" changed publication file")
        require(item["files"][lid+".mp4"]["sha256"]==qa["inputs"]["video"]["sha256"],lid+" not original checked video")
    env=os.environ.copy();env["GIT_TERMINAL_PROMPT"]="0"
    with tempfile.TemporaryDirectory(prefix="arch-v2-publish-") as temporary:
        helper=Path(temporary)/"askpass.sh"
        helper.write_text("#!/bin/sh\ncase \"$1\" in\n  *Username*) printf '%s\\n' x-access-token ;;\n  *Password*) printf '%s\\n' \"$PUBLISH_TOKEN\" ;;\n  *) exit 1 ;;\nesac\n",encoding="utf-8")
        helper.chmod(stat.S_IRUSR|stat.S_IWUSR|stat.S_IXUSR);env["GIT_ASKPASS"]=str(helper)
        # Creation only: never fetch/merge or reuse a previous release branch.
        prior=git("-c","credential.helper=","ls-remote","--exit-code","--heads","origin","refs/heads/"+branch,env=env,check=False)
        require(prior.returncode==2 and not prior.stdout.strip(),"release branch already exists or cannot be checked")
        git("switch","-c",branch)
        for relative in sorted(allowed):
            path=root/relative
            # Refuse to replace generated material that was already in the reviewed source.
            if relative!="README.md":
                require(not path.exists(),"source already contains a proposed generated path")
            require(not path.is_symlink(),"generated destination is a symlink")
            path.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(bundle/relative,path)
        git("add","--",*sorted(allowed))
        staged=set(git("diff","--cached","--name-only").stdout.splitlines())
        require(staged==allowed,"staged publication differs from complete expected paths")
        git("-c","core.hooksPath=/dev/null","-c","user.name=github-actions[bot]",
            "-c","user.email=41898282+github-actions[bot]@users.noreply.github.com",
            "commit","-m","Publish 42 verified spoken architecture deliveries from "+source[:10])
        target=git("rev-parse","HEAD").stdout.strip()
        require(git("show","-s","--format=%P",target).stdout.strip()==source,"publication parent changed")
        # An ordinary push, with no force option; a pre-existing branch is refused above.
        # A concurrent incompatible ref change is rejected by Git; do not auto-retry.
        git("-c","credential.helper=","push","--porcelain","origin","HEAD:refs/heads/"+branch,env=env)
        actual=git("-c","credential.helper=","ls-remote","--heads","origin","refs/heads/"+branch,env=env).stdout.split()
        require(actual and actual[0]==target,"cannot confirm exact published commit")
    url=f"https://github.com/{REPOSITORY}/tree/{branch}"
    print(json.dumps({"source":source,"published_commit":target,"branch":branch,"url":url,"lessons":42,"main_changed":False,
                      "new_encoded_films":counts["regenerated"],"reused_baseline_films":counts["reused"]},separators=(",",":")))
    summary=os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary,"a",encoding="utf-8") as out:
            out.write("## Published the complete spoken edition\n\n42 / 42 verified deliveries, not a human-listening certificate.\n\n"
                      f'New encoded films: {counts["regenerated"]}; exact baseline films reused: {counts["reused"]}.\n\n'
                      f"[Open the course]({url})\n\nSource: {source}\n\nPublished: {target}\n\nMain was not updated.\n")

if __name__=="__main__":main()
