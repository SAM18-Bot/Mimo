"""Verify an Android release APK and prepare the requested GitHub downloads."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile

BUILD_TOOLS = Path(os.environ.get("ANDROID_HOME", "")) / "build-tools" / "34.0.0"


def android_tool(name, *args, check=True):
    return subprocess.run(
        [BUILD_TOOLS / name, *args], capture_output=True, text=True, check=check
    )


def verify_package(apk, version, source, debug):
    badging = android_tool("aapt", "dump", "badging", apk).stdout.splitlines()
    if "name='com.mimo.app'" not in badging[0] or f"versionName='{version}'" not in badging[0]:
        raise ValueError(f"Unexpected package name or version in {apk.name}")
    if ("application-debuggable" in badging) != debug or "application-testOnly" in badging:
        raise ValueError(f"Unexpected build type for {apk.name}")
    manifest = android_tool("aapt", "dump", "xmltree", apk, "AndroidManifest.xml").stdout
    if "android:testOnly" in manifest or "android:usesCleartextTraffic(0x010104ec)=(type 0x12)0x0" not in manifest:
        raise ValueError(f"Unexpected test or network configuration in {apk.name}")
    android_tool("zipalign", "-c", "-p", "4", apk)
    signature = android_tool("apksigner", "verify", "--verbose", "--print-certs", apk, check=False)
    if debug:
        v2_signature = "Verified using v2 scheme (APK Signature Scheme v2): true"
        if signature.returncode or "CN=Android Debug" not in signature.stdout or v2_signature not in signature.stdout:
            raise ValueError("The CI development APK must carry its Android debug signature")
    elif signature.returncode == 0 or "Missing META-INF/MANIFEST.MF" not in signature.stdout + signature.stderr:
        raise ValueError("Expected the unsigned release APK")
    focus = source / "web" / "focus"
    with ZipFile(apk) as archive:
        expected = {f"assets/focus/{p.relative_to(focus).as_posix()}": p for p in focus.rglob("*") if p.is_file()}
        actual = {path for path in archive.namelist() if path.startswith("assets/focus/")}
        if archive.testzip() or not expected or actual != set(expected):
            raise ValueError(f"Damaged APK or missing Focus assets in {apk.name}")
        for path, original in expected.items():
            if archive.read(path) != original.read_bytes():
                raise ValueError(f"{path} differs from the released source")


def checksum(path):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return f"{digest}  {path.name}\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--debug-apk", type=Path)
    args = parser.parse_args()
    source = args.source.resolve()
    commit = subprocess.check_output(["git", "-C", source, "rev-parse", "HEAD"], text=True).strip()
    unsigned = source / "android/app/build/outputs/apk/release/app-release-unsigned.apk"
    verify_package(unsigned, args.version, source, debug=False)
    args.output.mkdir(parents=True, exist_ok=True)
    if args.debug_apk is None:
        shutil.copyfile(unsigned, args.output / "Mimo-unsigned.apk")
        return
    verify_package(args.debug_apk, args.version, source, debug=True)
    prefix = f"Mimo-{args.version}-Android"
    debug_apk = args.output / f"{prefix}-debug.apk"
    shutil.copyfile(args.debug_apk, debug_apk)
    kit = args.output / f"{prefix}-signing-kit.zip"
    instructions = (Path(__file__).resolve().parents[1] / "docs/android-signing.md").read_text()
    with ZipFile(kit, "w") as archive:
        archive.write(unsigned, "Mimo-unsigned.apk")
        archive.writestr("SHA256SUMS.txt", f"{hashlib.sha256(unsigned.read_bytes()).hexdigest()}  Mimo-unsigned.apk\n")
        archive.writestr("README.md", instructions + f"\nSource release v{args.version} at commit `{commit}`.\n")
    (args.output / "SHA256SUMS-Android.txt").write_text(checksum(debug_apk) + checksum(kit))


if __name__ == "__main__":
    main()
