# CI/CD Integrity Demonstration Report

> Fill in the run IDs, commit SHAs, timings, checksums, and screenshots after the GitHub Actions runs finish. Do not describe the synthetic APK verifier fixture as a real application build.

## 1. Demonstration details

| Field | Value |
|---|---|
| Project | J’Donuts Flutter app |
| Repository | `eizinhtun/jdonuts` |
| Demo branch | `[branch name]` |
| Presenter / author | `[name]` |
| Date | `[YYYY-MM-DD]` |
| Workflow | `Flutter CI` |
| Baseline run URL | `[GitHub Actions URL]` |
| Intentional failure run URL | `[GitHub Actions URL]` |
| Fixed run URL | `[GitHub Actions URL]` |

## 2. Goal

Show that a successful test command alone does not prove that the intended tests ran or that a downloadable APK came from the expected commit and configuration. The demonstration deliberately supplies a wrong expected commit SHA, observes CI reject the artifact provenance, then restores the expected SHA and verifies a passing workflow.

## 3. Original root causes

- The original workflow ended after formatting, analysis, and tests. It produced no CI APK to inspect and recorded no artifact provenance.
- Flutter can return success when tests are skipped. Trusting only the process exit code could therefore produce a false green result.
- The workflow did not verify that each job checked out the event commit.
- `.flutter-plugins-dependencies` was tracked even though Flutter generates it with machine-specific paths. Dependency setup could make a clean checkout appear modified.

## 4. Intentional failure and fix

### Deliberate mistake

In `.github/workflows/flutter-ci.yml`, the build verification step temporarily passed an all-zero SHA instead of `$GITHUB_SHA`:

```text
--expected-commit "0000000000000000000000000000000000000000"
```

The test job should pass. The build job should fail with a checkout/provenance SHA mismatch. The artifact audit job should be skipped because it depends on the build job.

### Fix

Restore the argument to:

```text
--expected-commit "$GITHUB_SHA"
```

The fixed run should pass the test, build/provenance, and uploaded-artifact audit jobs.

## 5. Run results

| Run | Commit SHA | Analyze and test | Build and provenance | Artifact audit | Result |
|---|---|---|---|---|---|
| Baseline | `[SHA]` | `[pass/fail]` | `[pass/fail]` | `[pass/fail]` | `[pass/fail]` |
| Intentional wrong-SHA | `[SHA]` | `[pass/fail]` | `[expected failure: SHA mismatch]` | `[skipped]` | `[failed as intended]` |
| Fixed | `[SHA]` | `[pass/fail]` | `[pass/fail]` | `[pass/fail]` | `[pass/fail]` |

### Failure log excerpt

Paste a short excerpt from the failing `Measure clean build and verify configuration` step. Include the actual checkout SHA and the intentionally incorrect expected SHA shown in the error.

```text
[paste log excerpt here]
```

### Fix log excerpt

Paste the success summary from the artifact audit job.

```text
[paste log excerpt here]
```

## 6. Test-skip false-green check

The temporary test `test/ci_skip_demo_test.dart` uses `skip:` so its body does not execute.

| Command | Expected result | Observed result |
|---|---|---|
| `flutter test --concurrency=1 test/ci_skip_demo_test.dart` | Exit 0 despite the skip | `[record result]` |
| `dart run tool/verify_test_run.dart test/ci_skip_demo_test.dart` | Nonzero exit and skipped-test message | `[record result]` |

Remove the temporary fixture after recording this check. Do not include it in the final test suite.

Normal guarded test suite:

- Completed tests: `[count]`
- Test files: `[count]`
- Skipped tests: `[count; expected 0]`
- Workflow test job result: `[pass/fail]`

## 7. Local implementation checks

Keep these separate from the GitHub Actions run results above:

- Guarded local suite: 110 tests across 19 files; no tests skipped.
- `flutter analyze`: no issues found.
- Dart format check: 81 files checked, no formatting changes required.
- Provenance verifier: a synthetic signed APK pair passed the audit; a tampered commit SHA and a differing app-library payload were rejected.
- A real local Android APK comparison was not completed because this machine was downloading the missing NDK. Use the GitHub Actions APKs for the actual build comparison; the synthetic verifier fixtures are not product artifacts.

## 8. Build configuration and provenance evidence

Copy these values from the uploaded `provenance.json` and `SHA256SUMS` for the **fixed** run.

| Evidence | Recorded value |
|---|---|
| Source commit | `[source.commit]` |
| Source tree | `[source.tree]` |
| Workflow run ID / attempt | `[workflow.run_id] / [workflow.run_attempt]` |
| Flutter / Dart | `[build.toolchain.flutter_version] / [build.toolchain.dart_version]` |
| Java | `[build.toolchain.java_version]` |
| Build command | `[build.build_command]` |
| Build mode / target | `[build.build_mode] / [build.target_platform]` |
| Application ID | `[build.application_id]` |
| App version | `[build.pubspec_version]` |
| ABI | `[build.target_abi]` |
| Release signing configuration | `[build.release_signing_config]` |
| Incremental APK SHA-256 | `[artifacts.incremental.sha256]` |
| Clean APK SHA-256 | `[artifacts.clean.sha256]` |
| APK bytes identical | `[comparison.apk_bytes_identical]` |
| Incremental / clean build duration | `[build_duration_seconds.incremental] / [build_duration_seconds.clean] seconds` |

Record any changed or missing APK entries reported by the comparison. Critical code, Flutter assets, manifest, resources, or native-library differences should fail verification.

## 9. Evidence to attach

- Screenshot of the failed run showing tests pass, build/provenance fails, and artifact audit is skipped.
- Screenshot of the fixed run showing all three jobs pass.
- Screenshot or log excerpt showing the provenance SHA mismatch.
- Screenshot of `provenance.json` fields and the APK checksums from the fixed run.
- Optional short terminal capture of the skipped-test false-green check.
- Link to the recorded demonstration video: `[video link or file name]`.

## 10. Conclusion

Replace this paragraph with the observed outcome. State whether CI rejected the wrong commit, whether the fixed artifact matched the expected commit and configuration, and whether the incremental and clean APK payloads matched. Mention any job that did not complete and why.

## 11. Scope and limitations

The clean build uses `flutter clean`; dependency and Gradle download caches remain available. This measures an incremental build against a Flutter-clean rebuild, not a machine with every cache removed.

The workflow creates a signed GitHub build attestation on eligible public-repository runs. Record whether the attestation step ran or was skipped for the demo repository/event.

Local synthetic APK fixtures may be used to test the verifier itself. They are not the app’s release APK and must not be reported as a real build comparison.
