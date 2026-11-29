#!/usr/bin/env python3
"""Build a portable Windows zip: embedded Python + dependencies + the app. No install needed.

Works from Windows, macOS or Linux (needs internet: python.org + PyPI).

    python build_portable.py                      # downloads Python's official embeddable zip
    python build_portable.py --python-zip FILE    # use a local copy instead

Output: dist/GiftTally-v<version>-win64.zip  and  dist/GiftTally-v<version>-win64.zip.sha256
"""
import argparse, hashlib, re, shutil, subprocess, sys, urllib.request, zipfile
from pathlib import Path

PY_VERSION = "3.12.8"                      # embeddable build to bundle
# Pure-Python dependencies that only ship as source on PyPI. We build a universal wheel for them
# here so the Windows install can stay wheels-only. (If one ever stops being pure Python, the build stops.)
SDIST_ONLY = ["protobuf3-to-dict"]
ROOT = Path(__file__).resolve().parent
APP_FILES = ["tally.py", "overlay.html", "overlay.css", "setup.html", "README.txt", "requirements.txt"]

LAUNCHER = r'''@echo off
title Gift Tally
cd /d "%~dp0"
"python\python.exe" tally.py %*
echo.
echo Gift Tally stopped. Press any key to close.
pause >nul
'''

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--python-zip", help="path to python-<ver>-embed-amd64.zip (skips the download)")
    args = ap.parse_args()

    version = re.search(r'VERSION\s*=\s*"([^"]+)"', (ROOT / "tally.py").read_text()).group(1)
    name = f"GiftTally-v{version}-win64"
    build, dist = ROOT / "build", ROOT / "dist"
    out = build / "GiftTally"
    shutil.rmtree(build, ignore_errors=True)
    out.mkdir(parents=True)
    dist.mkdir(exist_ok=True)

    # 1) embeddable Python
    zpath = Path(args.python_zip) if args.python_zip else build / "python-embed.zip"
    if not args.python_zip:
        url = f"https://www.python.org/ftp/python/{PY_VERSION}/python-{PY_VERSION}-embed-amd64.zip"
        print("Downloading", url)
        urllib.request.urlretrieve(url, zpath)
    py_dir = out / "python"
    with zipfile.ZipFile(zpath) as z:
        z.extractall(py_dir)

    # 2) let the embedded Python see site-packages
    pth = next(py_dir.glob("python*._pth"))
    stem = pth.name.split("._pth")[0]                       # e.g. python312
    pth.write_text(f"{stem}.zip\n.\nLib\\site-packages\nimport site\n")
    site = py_dir / "Lib" / "site-packages"
    site.mkdir(parents=True)

    # 3) Windows wheels for the dependencies (works from any OS)
    major_minor = "".join(PY_VERSION.split(".")[:2])        # 312
    wheelhouse = build / "wheelhouse"
    wheelhouse.mkdir()
    for pkg in SDIST_ONLY:
        subprocess.check_call([sys.executable, "-m", "pip", "wheel", "--quiet", "--no-deps",
                               "--wheel-dir", str(wheelhouse), pkg])
    if not all(w.name.endswith("-py3-none-any.whl") for w in wheelhouse.glob("*.whl")):
        sys.exit("A source-only dependency isn't pure Python any more - it needs a real Windows build.")
    print("Installing dependencies for Windows...")
    subprocess.check_call([
        sys.executable, "-m", "pip", "install", "--quiet", "--target", str(site),
        "--find-links", str(wheelhouse),
        "--platform", "win_amd64", "--python-version", PY_VERSION.rsplit(".", 1)[0],
        "--implementation", "cp", "--abi", f"cp{major_minor}", "--only-binary=:all:",
        "-r", str(ROOT / "requirements.txt"),
    ])
    for cache in site.rglob("__pycache__"):
        shutil.rmtree(cache, ignore_errors=True)

    # 4) app + launcher
    for f in APP_FILES:
        shutil.copy2(ROOT / f, out / f)
    (out / "Start Gift Tally.bat").write_text(LAUNCHER.replace("\n", "\r\n"))

    # 5) zip + checksum (data/ is deliberately not included, so updates never touch user data)
    zip_path = dist / f"{name}.zip"
    zip_path.unlink(missing_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(out.rglob("*")):
            if p.is_file():
                z.write(p, Path("GiftTally") / p.relative_to(out))
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    Path(str(zip_path) + ".sha256").write_text(f"{digest}  {zip_path.name}\n")
    shutil.rmtree(build, ignore_errors=True)
    print(f"\nBuilt {zip_path}  ({zip_path.stat().st_size / 1e6:.1f} MB)\nSHA-256 {digest}")

if __name__ == "__main__":
    main()
