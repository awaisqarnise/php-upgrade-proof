"""Reproduce the public DokuWiki upgrade and a deliberately planted fault.

Requires local Docker, preloaded images, Python 3.9+. Only --download accesses
the internet; all app containers use network=none. Use a new scratch directory.
"""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / "examples/http/dokuwiki-workflow.json"
ASSETS = {
    "old.tgz": ("https://download.dokuwiki.org/src/dokuwiki/dokuwiki-2018-04-22c.tgz",
                "78ff97be5714e47d0ddd3531cffb44565c4152c97b2342fe9a0ac2d577bdf8db"),
    "new.zip": ("https://github.com/dokuwiki/dokuwiki/releases/download/release-2025-05-14b/dokuwiki-2025-05-14b.zip",
                "adf356395fc3329754bd3682650ba1ae4b2d3f6bdbbf8bdebaecb38c6047d46f"),
}
OLD_IMAGE = "php@sha256:6ce95208609dc66df163ab936c970b3b34cd901b85c747102c5999f08ade9143"
NEW_IMAGE = "php@sha256:150f2510d8d74a01a9dffa2fcaf1ec59050b9b8d6cf5c29ffa32b668f4fa0f01"
PAGE = """====== Upgrade proof page 004217 ======

A fictional community guide: preserve the reference ID 004217.

  * Alpha
  * Beta
"""
CONFIG = """<?php
$conf['title'] = 'Fictional PHP proof pilot';
$conf['useacl'] = 0;
$conf['updatecheck'] = 0;
$conf['disableactions'] = 'register';
"""


def call(*args, **kw):
    return subprocess.run(args, check=True, timeout=kw.pop("timeout", 60), **kw)


def checked_archive(path, download):
    url, expected = ASSETS[path.name]
    if not path.exists() and download:
        with urllib.request.urlopen(url, timeout=60) as r:
            data = r.read(20 * 1024 * 1024 + 1)
        if len(data) > 20 * 1024 * 1024 or hashlib.sha256(data).hexdigest() != expected:
            raise RuntimeError("Archive checksum/size mismatch")
        path.write_bytes(data)
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise RuntimeError("Missing or invalid archive: " + str(path))


def safe_target(base, name):
    target = (base / name).resolve()
    if not target.is_relative_to(base.resolve()):
        raise RuntimeError("Archive contains path outside extraction root")
    return target


def unpack(archive, dest):
    # Copy only regular files and directories; reject links/device entries.
    dest.mkdir()
    if archive.suffix == ".tgz":
        with tarfile.open(archive) as tar:
            for item in tar:
                target = safe_target(dest, item.name)
                if item.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                elif item.isfile():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with tar.extractfile(item) as source, target.open("wb") as out:
                        shutil.copyfileobj(source, out)
                else:
                    raise RuntimeError("Nonregular tar member")
    else:
        with zipfile.ZipFile(archive) as z:
            for item in z.infolist():
                target = safe_target(dest, item.filename)
                if (item.external_attr >> 16) & 0o170000 == 0o120000:
                    raise RuntimeError("Symlink ZIP member")
                if item.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(item) as source, target.open("wb") as out:
                        shutil.copyfileobj(source, out)


def healthy_fixture(tree):
    (tree / "data/pages/proofpilot.txt").write_text(PAGE, encoding="utf-8")
    (tree / "conf/local.php").write_text(CONFIG, encoding="utf-8")


def trial(tree, image, platform, baseline, action, version, expect, label):
    name = "php-proof-dokuwiki-" + uuid.uuid4().hex
    import os
    if any(c in str(tree) for c in (",", '"', "\r", "\n")):
        raise RuntimeError("Unsupported Docker mount path")
    cmd = ["docker","run","-d","--name",name,"--pull","never","--platform",platform,
           "--network","none","--read-only","--cap-drop","ALL","--security-opt","no-new-privileges",
           "--pids-limit","64","--memory","384m","--cpus","0.5","--user",f"{os.getuid()}:{os.getgid()}",
           "--tmpfs","/tmp:rw,nosuid,nodev,size=64m,mode=1777",
           "--mount",f"type=bind,src={tree},dst=/app","-w","/app",image,
           "php","-S","127.0.0.1:8080"]
    try:
        call(*cmd, stdout=subprocess.DEVNULL)
        for _ in range(25):
            probe = subprocess.run(["docker","exec",name,"curl","--disable","--noproxy","*","-s",
                                    "--max-time","2","-o","/dev/null",
                                    "http://127.0.0.1:8080/doku.php?id=proofpilot"],
                                   stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5)
            if probe.returncode == 0:
                break
            time.sleep(1)
        else:
            raise RuntimeError("Local app did not start")
        result = subprocess.run([sys.executable,"-B",str(ROOT/"php_upgrade_proof.py"),action,
                                 "--workflow",str(WORKFLOW),"--baseline",str(baseline),
                                 "--container",name,"--port","8080","--expect-version",version],timeout=90)
        print(f"{label}: exit {result.returncode} (expected {expect})",flush=True)
        if result.returncode != expect:
            raise RuntimeError("Unexpected verifier outcome")
    finally:
        subprocess.run(["docker","rm","-f",name],stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL,timeout=30)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work", type=Path, required=True, help="scratch dir with checked archives, but no extracted trees")
    p.add_argument("--download",action="store_true",help="explicitly download missing public archives")
    p.add_argument("--old-image", default=OLD_IMAGE)
    p.add_argument("--new-image", default=NEW_IMAGE)
    p.add_argument("--new-platform",choices=["linux/amd64","linux/arm64"],default="linux/arm64")
    a=p.parse_args()
    # Refuse remote Docker contexts before starting any workload.
    import os
    if os.environ.get("DOCKER_HOST") or os.environ.get("DOCKER_CONTEXT"):
        raise RuntimeError("Unset Docker endpoint overrides; use a local context.")
    endpoint=call("docker","context","inspect","--format","{{.Endpoints.docker.Host}}",
                  capture_output=True,text=True).stdout.strip()
    if not endpoint.startswith(("unix://","npipe://")):
        raise RuntimeError("Local Docker context required")
    work=a.work.resolve()
    work.mkdir(parents=True,exist_ok=True)
    for name in ASSETS:
        checked_archive(work/name,a.download)
    for name, dest in (("old.tgz","old"),("new.zip","new")):
        unpack(work/name,work/dest)
    old=work/"old/dokuwiki-2018-04-22c"
    new=work/"new/dokuwiki-2025-05-14b"
    for tree in (old,new):
        healthy_fixture(tree)
    baseline=work/"baseline.json"
    trial(old,a.old_image,"linux/amd64",baseline,"http-capture","5.6.40",0,"Legacy")
    trial(new,a.new_image,a.new_platform,baseline,"http-check","8.4.28",0,"Upgraded")
    mutant=work/"planted-control"
    shutil.copytree(new,mutant)
    export=mutant/"inc/Action/Export.php"
    source=export.read_text()
    before="$output = rawWiki($ID, $REV);"
    if source.count(before)!=1:
        raise RuntimeError("Expected exact mutation point")
    export.write_text(source.replace(before,"$output = str_replace('004217', '4217', rawWiki($ID, $REV));"))
    trial(mutant,a.new_image,a.new_platform,baseline,"http-check","8.4.28",1,"Planted fault")
    print("All three expected outcomes verified.")


if __name__ == "__main__":
    main()
