"""Build a local Windows x64 candidate from pinned distribution records."""
import csv
import hashlib
import importlib.metadata as metadata
import io
import os
from pathlib import Path
import subprocess
import sys
from urllib.request import urlopen
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
RUNTIME = BUILD / "runtime.zip"
PY_URL = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip"
PY_HASH = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"


def embed(target):
    cache = BUILD / "python.zip"
    if not cache.exists():
        with urlopen(PY_URL, timeout=90) as response:
            cache.write_bytes(response.read())
    if hashlib.sha256(cache.read_bytes()).hexdigest() != PY_HASH:
        raise ValueError("CPython archive checksum mismatch")
    with ZipFile(cache) as runtime:
        for name in runtime.namelist():
            if name == "python312._pth":
                target.writestr("runtime/" + name, "python312.zip\n.\npackages\n../app\n")
            else:
                target.writestr("runtime/" + name, runtime.read(name))


def dependencies(target):
    site = (Path(sys.prefix) / "Lib/site-packages").resolve()
    output = io.StringIO()
    rows = csv.writer(output, delimiter="\t", lineterminator="\n")
    rows.writerow(["package", "version", "metadata_license", "upstream", "notices"])
    included = set()
    for line in (ROOT / "requirements-win64.lock").read_text().splitlines():
        name, version = line.split("==")
        dist = metadata.distribution(name)
        if dist.version != version or not dist.files:
            raise ValueError(f"Install the locked version of {name}")
        notices = []
        for entry in dist.files:
            rel = entry.as_posix()
            if (".." in entry.parts or "__pycache__" in entry.parts or
                    entry.name in ("direct_url.json", "RECORD", "INSTALLER", "REQUESTED")
                    or entry.suffix in (".pyc", ".pyo", ".pdb") or rel in included):
                continue
            src = Path(dist.locate_file(entry)).resolve()
            if not src.is_relative_to(site) or not src.is_file():
                raise ValueError(f"Unexpected package path {rel}")
            included.add(rel)
            target.write(src, "runtime/packages/" + rel)
            if entry.name.lower().startswith(("license", "licence", "copying", "notice", "thirdparty")):
                notices.append(rel)
        info = dist.metadata
        license_name = info.get("License-Expression") or info.get("License") or next(
            (c.split(" :: ")[-1] for c in info.get_all("Classifier", []) if c.startswith("License ::")), "Review")
        if name == "clr_loader" and version == "0.3.1":
            license_name = "MIT (licenses/LICENSE)"
        if name in {"tokenizers", "ctranslate2"} and not notices:
            notices.append("notices/" + ("CTranslate2" if name == "ctranslate2" else name) + "-LICENSE.txt")
        rows.writerow([name, version, license_name.splitlines()[0],
                       f"https://pypi.org/project/{name}/{version}/", "; ".join(notices) or "Review upstream"])
    target.writestr("DEPENDENCIES.tsv", output.getvalue())
    (BUILD / "DEPENDENCIES.tsv").write_bytes(output.getvalue().encode("utf8"))


def main():
    if sys.version_info[:2] != (3, 12) or os.name != "nt" or sys.maxsize < 2**32 or sys.prefix == sys.base_prefix:
        raise SystemExit("Use a clean Python 3.12 x64 Windows virtual environment.")
    subprocess.run([sys.executable, "-m", "pip", "check"], check=True)
    BUILD.mkdir(exist_ok=True)
    tmp = RUNTIME.with_suffix(".tmp")
    with ZipFile(tmp, "w", ZIP_DEFLATED, compresslevel=4) as target:
        embed(target)
        dependencies(target)
    tmp.replace(RUNTIME)


if __name__ == "__main__":
    main()
