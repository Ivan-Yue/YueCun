"""Assemble a local test ZIP. This script never publishes a release."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

from build_runtime import ROOT, BUILD, RUNTIME

VERSION = "1.0.0"
FILES = (
    "app.py", "archive.py", "appearance.py", "douyin_archive.py", "transcription.py",
    "note_actions.py", "x_article_format.py", "ui/index.html", "ui/style.css", "ui/library.js",
)


def main():
    if f">V{VERSION}<" not in (ROOT/"ui/index.html").read_text(encoding="utf8"):
        raise ValueError("UI and release versions differ")
    out = ROOT/"dist"
    out.mkdir(exist_ok=True)
    compiler = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    launcher = BUILD/"YueCun.exe"
    subprocess.run([compiler, "/nologo", "/target:winexe", "/platform:x64", "/codepage:65001",
                    "/out:"+str(launcher), "portable_launcher.cs"], check=True, cwd=ROOT)
    dest = out/f"YueCun-v{VERSION}-Windows-x64-local-test.zip"
    with tempfile.TemporaryDirectory(dir=out) as temp:
        path = Path(temp)/dest.name
        shutil.copyfile(RUNTIME, path)
        with zipfile.ZipFile(path, "a", zipfile.ZIP_DEFLATED) as z:
            z.write(launcher, "阅存.exe")
            z.write(ROOT/"portable_readme.txt", "使用说明.txt")
            for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "notices/CTranslate2-LICENSE.txt",
                         "notices/tokenizers-LICENSE.txt", "requirements-win64.lock"):
                z.write(ROOT/name, name)
            z.writestr("app/portable.flag", "")
            for name in FILES:
                z.write(ROOT/name, "app/" + name)
        with zipfile.ZipFile(path) as z:
            if z.testzip() or len(set(z.namelist())) != len(z.namelist()):
                raise ValueError("Invalid archive")
            for name in z.namelist():
                if (Path(name).name.casefold() in {"sources.json","preferences.json","cookies","login data",
                                                   "workspace.txt",".env"} or name.endswith((".mp4",".pyc"))):
                    raise ValueError(f"Unexpected file: {name}")
        path.replace(dest)
    with dest.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    (out/"SHA256SUMS.txt").write_text(f"{digest}  {dest.name}\n", encoding="ascii")
    print(dest, digest)


if __name__ == "__main__":
    main()
