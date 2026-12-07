#!/usr/bin/env python3
"""Compare Android incremental/clean builds and verify artifact provenance."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
BUILD_COMMAND = "flutter build apk --release --target-platform android-arm64"
APP_GRADLE = ROOT / "android/app/build.gradle.kts"
PUBSPEC = ROOT / "pubspec.yaml"
PUBSPEC_LOCK = ROOT / "pubspec.lock"
EXPECTED_ABI = "arm64-v8a"


class IntegrityError(RuntimeError):
    pass


def fail(message: str) -> None:
    raise IntegrityError(message)


def run(command: list[str]) -> str:
    result = subprocess.run(
        command,
        cwd=ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    if result.returncode != 0:
        fail(f"Command failed ({result.returncode}): {' '.join(command)}\n{result.stdout}")
    return result.stdout.strip()


def find_android_tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found

    sdk_roots = [
        os.environ.get("ANDROID_HOME"),
        os.environ.get("ANDROID_SDK_ROOT"),
        str(Path.home() / "Library/Android/sdk"),
        str(Path.home() / "Android/Sdk"),
    ]
    candidates: list[Path] = []
    for root in filter(None, sdk_roots):
        build_tools = Path(root) / "build-tools"
        if build_tools.is_dir():
            for version_dir in build_tools.iterdir():
                candidate = version_dir / name
                if candidate.is_file():
                    candidates.append(candidate)
    if not candidates:
        fail(f"Android SDK tool '{name}' was not found on PATH or under build-tools.")

    def version_key(path: Path) -> tuple[int, ...]:
        parent_version = path.parent.name
        return tuple(int(part) for part in re.findall(r"\d+", parent_version))

    return str(max(candidates, key=version_key))


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def source_configuration() -> dict[str, Any]:
    gradle = APP_GRADLE.read_text(encoding="utf-8")
    pubspec = PUBSPEC.read_text(encoding="utf-8")
    app_id_match = re.search(r'applicationId\s*=\s*"([^"]+)"', gradle)
    version_match = re.search(r"^version:\s*([^\s#]+)", pubspec, re.MULTILINE)
    if not app_id_match:
        fail("Could not read applicationId from android/app/build.gradle.kts.")
    if not version_match:
        fail("Could not read version from pubspec.yaml.")

    pubspec_version = version_match.group(1)
    if "+" in pubspec_version:
        version_name, version_code_text = pubspec_version.rsplit("+", 1)
        version_code = int(version_code_text)
    else:
        version_name = pubspec_version
        version_code = None

    signing_line = next(
        (
            line.strip()
            for line in gradle.splitlines()
            if "signingConfig = signingConfigs.getByName" in line
        ),
        None,
    )
    if signing_line is None:
        fail("Could not identify the Android release signing configuration.")

    return {
        "application_id": app_id_match.group(1),
        "pubspec_version": pubspec_version,
        "version_name": version_name,
        "version_code": version_code,
        "release_signing_config": signing_line,
        "build_mode": "release",
        "target_platform": "android-arm64",
        "target_abi": EXPECTED_ABI,
        "build_command": BUILD_COMMAND,
        "inputs": {
            "android_app_gradle_sha256": sha256_file(APP_GRADLE),
            "pubspec_sha256": sha256_file(PUBSPEC),
            "pubspec_lock_sha256": sha256_file(PUBSPEC_LOCK),
        },
    }


def git_value(*args: str) -> str:
    return run(["git", *args])


def toolchain_information() -> dict[str, Any]:
    version = json.loads(run(["flutter", "--version", "--machine"]))
    java_home = os.environ.get("JAVA_HOME")
    java_binary = Path(java_home) / "bin/java" if java_home else None
    java_executable = (
        str(java_binary)
        if java_binary is not None and java_binary.is_file()
        else shutil.which("java")
    )
    if java_executable is None:
        fail("Could not find the Java executable selected for the build.")
    java = run([java_executable, "--version"]).splitlines()[0]
    java_match = re.search(r"\bopenjdk\s+(\d+)", java, re.IGNORECASE)
    if not java_match:
        fail(f"Could not read Java major version from: {java}")
    return {
        "flutter_version": version["frameworkVersion"],
        "flutter_revision": version["frameworkRevision"],
        "dart_version": version["dartSdkVersion"],
        "java_version": java,
        "java_major": int(java_match.group(1)),
    }


def apk_information(path: Path, configuration: dict[str, Any]) -> dict[str, Any]:
    if not path.is_file():
        fail(f"APK does not exist: {path}")

    aapt = find_android_tool("aapt")
    apksigner = find_android_tool("apksigner")
    with zipfile.ZipFile(path) as apk:
        bad_member = apk.testzip()
        if bad_member is not None:
            fail(f"APK zip integrity check failed at {bad_member}: {path}")
        names = [info.filename for info in apk.infolist() if not info.is_dir()]
        if len(names) != len(set(names)):
            fail(f"APK contains duplicate zip entries: {path}")
        entries = {
            info.filename: sha256_bytes(apk.read(info.filename))
            for info in apk.infolist()
            if not info.is_dir()
        }

    abi_set = sorted(
        {
            name.split("/")[1]
            for name in entries
            if name.startswith("lib/") and len(name.split("/")) > 2
        }
    )
    if abi_set != [EXPECTED_ABI]:
        fail(
            f"Expected only {EXPECTED_ABI} native libraries in {path}; found {abi_set}."
        )
    if f"lib/{EXPECTED_ABI}/libapp.so" not in entries:
        fail(f"APK is missing lib/{EXPECTED_ABI}/libapp.so: {path}")
    if f"lib/{EXPECTED_ABI}/libflutter.so" not in entries:
        fail(f"APK is missing lib/{EXPECTED_ABI}/libflutter.so: {path}")
    if "assets/flutter_assets/kernel_blob.bin" in entries:
        fail(f"APK contains a debug Dart kernel; expected a release APK: {path}")

    badging = run([aapt, "dump", "badging", str(path)])
    package_line = next(
        (line for line in badging.splitlines() if line.startswith("package: ")), None
    )
    if package_line is None:
        fail(f"aapt did not report package metadata for {path}.")
    package = dict(re.findall(r"([A-Za-z]+)='([^']*)'", package_line))
    actual = {
        "application_id": package.get("name"),
        "version_code": int(package["versionCode"])
        if package.get("versionCode", "").isdigit()
        else None,
        "version_name": package.get("versionName"),
        "abis": abi_set,
    }
    for field in ("application_id", "version_code", "version_name"):
        if actual[field] != configuration[field]:
            fail(
                f"APK {path.name} has {field}={actual[field]!r}; "
                f"expected {configuration[field]!r} from this commit."
            )

    signature_output = run([apksigner, "verify", "--print-certs", str(path)])
    certificate_match = re.search(
        r"(?:Signer #1 certificate|V[0-9.]+ Signer: certificate) "
        r"SHA-256 digest: ([0-9a-fA-F:]+)",
        signature_output,
    )
    if not certificate_match:
        fail(f"Could not verify the APK signing certificate: {path}")

    return {
        "file": path.name,
        "sha256": sha256_file(path),
        "size_bytes": path.stat().st_size,
        "entry_count": len(entries),
        "entries": entries,
        "package": actual,
        "signer_certificate_sha256": certificate_match.group(1)
        .replace(":", "")
        .lower(),
    }


def is_critical_entry(name: str) -> bool:
    return (
        name == "AndroidManifest.xml"
        or name == "resources.arsc"
        or name.startswith("lib/")
        or name.startswith("assets/flutter_assets/")
        or name.endswith(".dex")
    )


def compare_apks(incremental: dict[str, Any], clean: dict[str, Any]) -> dict[str, Any]:
    before = incremental["entries"]
    after = clean["entries"]
    before_names = set(before)
    after_names = set(after)
    common = before_names & after_names
    changed = sorted(name for name in common if before[name] != after[name])
    incremental_only = sorted(before_names - after_names)
    clean_only = sorted(after_names - before_names)
    critical_changes = sorted(
        name
        for name in changed + incremental_only + clean_only
        if is_critical_entry(name)
    )
    if critical_changes:
        fail(
            "Incremental and clean APK payloads differ in critical files: "
            + ", ".join(critical_changes[:20])
        )

    return {
        "apk_bytes_identical": incremental["sha256"] == clean["sha256"],
        "apk_sha256_equal": incremental["sha256"] == clean["sha256"],
        "incremental_size_bytes": incremental["size_bytes"],
        "clean_size_bytes": clean["size_bytes"],
        "identical_entry_count": sum(1 for name in common if before[name] == after[name]),
        "changed_entries": changed,
        "incremental_only_entries": incremental_only,
        "clean_only_entries": clean_only,
        "critical_payload_equal": True,
    }


def workflow_information() -> dict[str, str | None]:
    keys = {
        "repository": "GITHUB_REPOSITORY",
        "workflow": "GITHUB_WORKFLOW",
        "event": "GITHUB_EVENT_NAME",
        "run_id": "GITHUB_RUN_ID",
        "run_attempt": "GITHUB_RUN_ATTEMPT",
        "ref": "GITHUB_REF",
    }
    return {field: os.environ.get(env_name) for field, env_name in keys.items()}


def compare_command(args: argparse.Namespace) -> None:
    expected_commit = args.expected_commit
    actual_commit = git_value("rev-parse", "HEAD")
    if actual_commit != expected_commit:
        fail(
            f"Checkout commit mismatch: HEAD is {actual_commit}, "
            f"but workflow expected {expected_commit}."
        )

    configuration = source_configuration()
    toolchain = toolchain_information()
    for field, expected in (
        ("flutter_version", args.expected_flutter_version),
        ("dart_version", args.expected_dart_version),
        ("java_major", args.expected_java_major),
    ):
        if toolchain[field] != expected:
            fail(
                f"Build used {field}={toolchain[field]}, "
                f"but CI configuration requires {expected}."
            )
    incremental = apk_information(Path(args.incremental_apk), configuration)
    clean = apk_information(Path(args.clean_apk), configuration)
    if incremental["signer_certificate_sha256"] != clean["signer_certificate_sha256"]:
        fail("Incremental and clean APKs were signed with different certificates.")
    comparison = compare_apks(incremental, clean)

    manifest = {
        "schema_version": 1,
        "source": {
            "commit": actual_commit,
            "tree": git_value("rev-parse", "HEAD^{tree}"),
        },
        "workflow": workflow_information(),
        "build": {
            **configuration,
            "toolchain": toolchain,
        },
        "artifacts": {
            "incremental": {key: value for key, value in incremental.items() if key != "entries"},
            "clean": {key: value for key, value in clean.items() if key != "entries"},
        },
        "comparison": comparison,
        "build_duration_seconds": {
            "incremental": args.incremental_build_seconds,
            "clean": args.clean_build_seconds,
        },
    }

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / "provenance.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    sums_path = output_dir / "SHA256SUMS"
    sums_path.write_text(
        f"{incremental['sha256']}  {incremental['file']}\n"
        f"{clean['sha256']}  {clean['file']}\n"
        f"{sha256_file(manifest_path)}  {manifest_path.name}\n",
        encoding="utf-8",
    )

    print(f"Commit: {actual_commit}")
    print(f"APK configuration verified: {configuration['application_id']} {configuration['pubspec_version']}")
    print(f"Toolchain: Flutter {toolchain['flutter_version']} / Dart {toolchain['dart_version']}")
    print(f"Incremental APK SHA-256: {incremental['sha256']}")
    print(f"Clean APK SHA-256:       {clean['sha256']}")
    print(f"APK files byte-identical: {comparison['apk_bytes_identical']}")
    print(f"Critical payload identical: {comparison['critical_payload_equal']}")
    print(
        "Build durations (incremental/clean): "
        f"{args.incremental_build_seconds}s / {args.clean_build_seconds}s"
    )
    print(f"Provenance: {manifest_path}")


def audit_command(args: argparse.Namespace) -> None:
    manifest_path = Path(args.manifest)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != 1:
        fail("Unsupported or missing provenance manifest schema version.")

    actual_commit = git_value("rev-parse", "HEAD")
    actual_tree = git_value("rev-parse", "HEAD^{tree}")
    source = manifest.get("source", {})
    if actual_commit != args.expected_commit:
        fail(
            f"Audit checkout commit mismatch: HEAD is {actual_commit}, "
            f"but workflow expected {args.expected_commit}."
        )
    if source.get("commit") != args.expected_commit or source.get("tree") != actual_tree:
        fail(
            "Artifact provenance does not match the checked-out source commit/tree: "
            f"manifest commit={source.get('commit')} tree={source.get('tree')}; "
            f"checkout commit={actual_commit} tree={actual_tree}."
        )
    recorded_workflow = manifest.get("workflow", {})
    current_workflow = workflow_information()
    for field, current_value in current_workflow.items():
        if recorded_workflow.get(field) != current_value:
            fail(
                f"Artifact came from a different workflow context for {field}: "
                f"manifest={recorded_workflow.get(field)!r}, current={current_value!r}."
            )

    configuration = source_configuration()
    build = manifest.get("build", {})
    for field in (
        "application_id",
        "pubspec_version",
        "version_name",
        "version_code",
        "release_signing_config",
        "build_mode",
        "target_platform",
        "target_abi",
        "build_command",
        "inputs",
    ):
        if build.get(field) != configuration[field]:
            fail(
                f"Artifact build configuration mismatch for {field}: "
                f"manifest={build.get(field)!r}, checkout={configuration[field]!r}."
            )
    recorded_toolchain = build.get("toolchain", {})
    for field, expected in (
        ("flutter_version", args.expected_flutter_version),
        ("dart_version", args.expected_dart_version),
        ("java_major", args.expected_java_major),
    ):
        if recorded_toolchain.get(field) != expected:
            fail(
                f"Artifact toolchain mismatch for {field}: "
                f"manifest={recorded_toolchain.get(field)!r}, expected={expected!r}."
            )
    if build["build_command"] != BUILD_COMMAND:
        fail(f"Unexpected Android build command: {build['build_command']!r}")

    durations = manifest.get("build_duration_seconds", {})
    for name in ("incremental", "clean"):
        if not isinstance(durations.get(name), int) or durations[name] < 0:
            fail(f"Missing or invalid {name} build duration in provenance manifest.")

    incremental = apk_information(Path(args.incremental_apk), configuration)
    clean = apk_information(Path(args.clean_apk), configuration)
    recorded_artifacts = manifest.get("artifacts", {})
    for label, actual in (("incremental", incremental), ("clean", clean)):
        recorded = recorded_artifacts.get(label, {})
        for field in ("file", "sha256", "size_bytes", "entry_count", "package", "signer_certificate_sha256"):
            if recorded.get(field) != actual[field]:
                fail(
                    f"Uploaded {label} APK does not match provenance field {field}: "
                    f"manifest={recorded.get(field)!r}, actual={actual[field]!r}."
                )
    if incremental["signer_certificate_sha256"] != clean["signer_certificate_sha256"]:
        fail("Downloaded APKs use different signing certificates.")

    comparison = compare_apks(incremental, clean)
    if manifest.get("comparison") != comparison:
        fail("Downloaded APK comparison does not match the recorded comparison.")

    sums_path = manifest_path.parent / "SHA256SUMS"
    expected_sums = {
        f"{incremental['sha256']}  {incremental['file']}",
        f"{clean['sha256']}  {clean['file']}",
        f"{sha256_file(manifest_path)}  {manifest_path.name}",
    }
    actual_sums = {
        line.strip()
        for line in sums_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    if actual_sums != expected_sums:
        fail("SHA256SUMS does not match the downloaded APKs and provenance manifest.")

    print(f"Artifact audit passed for commit {actual_commit}.")
    print(f"APK package/version verified: {configuration['application_id']} {configuration['pubspec_version']}")
    print(f"Clean APK SHA-256 verified: {clean['sha256']}")
    print(f"Cached/incremental versus clean comparison: {comparison['apk_bytes_identical']} byte-identical.")
    print(f"Recorded build durations: {durations['incremental']}s / {durations['clean']}s")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    compare = commands.add_parser("compare", help="verify and record two local APK builds")
    compare.add_argument("--incremental-apk", required=True)
    compare.add_argument("--clean-apk", required=True)
    compare.add_argument("--expected-commit", required=True)
    compare.add_argument("--output-dir", required=True)
    compare.add_argument("--incremental-build-seconds", type=int, required=True)
    compare.add_argument("--clean-build-seconds", type=int, required=True)
    compare.add_argument("--expected-flutter-version", required=True)
    compare.add_argument("--expected-dart-version", required=True)
    compare.add_argument("--expected-java-major", type=int, required=True)
    compare.set_defaults(function=compare_command)

    audit = commands.add_parser("audit", help="verify downloaded APKs against provenance")
    audit.add_argument("--incremental-apk", required=True)
    audit.add_argument("--clean-apk", required=True)
    audit.add_argument("--manifest", required=True)
    audit.add_argument("--expected-commit", required=True)
    audit.add_argument("--expected-flutter-version", required=True)
    audit.add_argument("--expected-dart-version", required=True)
    audit.add_argument("--expected-java-major", type=int, required=True)
    audit.set_defaults(function=audit_command)

    args = parser.parse_args()
    try:
        args.function(args)
    except (IntegrityError, OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
        print(f"Build integrity failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
