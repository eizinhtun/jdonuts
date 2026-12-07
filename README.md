# J’Donuts Flutter Code Test

Offline-first Flutter implementation of the supplied Madivizion code test. The client PDF and design screenshots are not stored in this repository.

## Run locally

The latest stable release verified on 2026-11-11 is Flutter 3.47.9 with Dart 3.13.7, listed in the [Flutter changelog](https://github.com/flutter/flutter/blob/master/CHANGELOG.md). Android SDK is required for Android builds; Xcode is required for iOS Simulator builds.

The existing workspace SDK is Flutter 3.47.5 / Dart 3.13.4. The full test suite and platform builds passed with that SDK. A separate Flutter 3.47.9 / Dart 3.13.7 checkout passed formatting, analysis, and the full unit/widget suite; the existing SDK checkout and project lockfile were left unchanged.

To install the verified stable release in a clean location:

    mkdir -p ~/development
    git clone --depth 1 --branch 3.47.9 https://github.com/flutter/flutter.git ~/development/flutter-3.47.9
    export PATH="$HOME/development/flutter-3.47.9/bin:$PATH"
    flutter --version

    flutter pub get
    flutter gen-l10n
    flutter run

Demo OTP: 123456. Returning demo phone: +95 987654321. Any valid new Myanmar mobile number can register locally.

## Verified toolchain

- Installed verification Flutter 3.47.5 stable, revision 6a19cca564; Dart 3.13.4
- Latest stable release checked in the upstream changelog and tested separately: Flutter 3.47.9 / Dart 3.13.7; formatting, `flutter analyze`, and all 93 unit/widget tests passed
- Xcode 27.1, build 27A9275
- macOS 27.0.1, arm64
- Resolved direct packages include Riverpod 3.5.0, go_router 16.3.0, Drift 2.35.4, flutter_secure_storage 9.2.4, connectivity_plus 7.3.2, cached_network_image 3.4.1, and flutter_svg 2.3.2. pubspec.lock contains the full resolved graph.

## Architecture

The code is organized by auth, home, product, and rewards features. Each feature separates presentation, domain contracts/models, and data adapters. Domain code does not import Flutter. Repositories return typed Result values with typed Failure variants; models are immutable. Infrastructure failures retain their cause and stack trace for diagnosis while UI surfaces use safe localized messages rather than raw exception text.

Theme colors, common spacing values, and shared text roles live in `lib/core/theme/tokens.dart`. Home and Rewards reuse those tokens; dimensions and styles tied to a specific reference composition stay with the component that owns that layout.

Riverpod is used for dependency injection and state. Providers construct the database, repositories, reachability service, session restore, router state, and auth draft. Tests override providers to supply in-memory storage, controlled clocks, delays, and connectivity streams. go_router applies the session guard and provides the stable /product/:id route.

Riverpod was chosen because provider overrides make the offline repositories and auth flows testable, while FutureProvider and StreamProvider expose loading, error, and data states to the UI. Shared application state lives in providers; widget-local interaction state and animation controllers stay with their widgets.

Folder map:

- lib/app: provider graph and router
- lib/core: Result/Failure, Drift database, reachability, theme and motion tokens, currency formatting, and shared presentation helpers
- lib/features/auth: pure validation and OTP policy, repository contract, local fake, account/session stores, and flow UI
- lib/features/home: shared immutable catalog models, HomeRepository, SQLite adapter, and Home UI/widgets
- lib/features/product: ProductRepository, local adapter, and detail UI
- lib/features/rewards: RewardsRepository, local adapter, painters, and UI/widgets
- assets/data: bundled seed JSON and English ARB source
- assets/images: bundled SVG artwork and original offline raster images
- lib/l10n: generated localization code
- test and integration_test: unit, repository, widget, and device-flow checks

## Offline data and images

The first local repository read seeds bundled JSON into versioned Drift/SQLite tables in a transaction. The database is the rendered source of truth after seeding. Home, Product, and Rewards read through feature-local repository interfaces backed by the same catalog/member records. Schema v2 added the member avatar column; schema v3 migrates bundled image paths; schema v4 and v5 migrate the untouched demo member balance while preserving other locally edited records; schema v6 links member rows to account phones and adds local account rows; schema v7 stores challenge progress per account while keeping challenge definitions shared.

Home and Rewards resolve the active account by its normalized phone and read the same persisted member row. Registration creates a member profile once with Silver tier, 680,000 points, and 500 points remaining to Gold. The demo profile is seeded once; repeated reads only add missing challenge-progress rows and never replace account membership values. A registered account with a missing profile gets a recoverable data error rather than a replacement profile. Challenge progress is account-scoped; available challenge definitions are shared. The demo account uses the bundled Hania profile. Rewards counts up to the stored 680,000 points and fills 68% of its 1,000,000-point artwork range; the remaining 32% stays grey. The Silver-to-Gold ladder uses its separate 500-point next-tier progress. Schema v5 returns only the untouched demo balance from 1,000,000 to 680,000; other member rows and edited balances remain unchanged. The seed does not provide a Gold-to-Platinum threshold, so the UI does not fabricate that later-tier progress.

Challenge counters, art fractions, completion states, and earnable point labels are normalized from their persisted challenge rows. Zero targets are incomplete and render zero progress; negative or over-target values are clamped. Earn only displays placeholder feedback and does not change the member balance or challenge record. Gift switches the displayed tab content without a redemption operation.

The onboarding hero donut, coconut and chocolate donuts, Dalgona coffee, seasonal donut box, shop banner, and nearby-shops pastry display are original images generated specifically for this app with OpenAI image generation; they are not stock photography. The vector donut and striped-donut Welcome tiles and member avatar are hand-authored SVG illustrations. The PDF and its screenshots are not bundled. SeedImage renders bundled SVG, PNG, and JPEG assets offline and supports cached remote raster images, placeholders, and an error view if a future data source supplies URLs. Drift schema v3 migrates previously seeded image paths to the bundled photos without replacing custom image paths; v4 migrates only the untouched demo member balance.

connectivity_plus interface changes are combined with an HTTP reachability probe. `NetworkStatus` keeps interface availability separate from internet reachability and reports unknown status when a probe fails. Home shows an offline or status-check notice, refreshes on reconnection and pull-to-refresh, and coalesces overlapping refresh requests. Failed refreshes show localized generic feedback without clearing cached content. There is no backend in this assignment slice, so refresh re-reads SQLite and cannot download catalog updates; server-specific errors do not apply.

## Authentication

The replaceable AuthRepository uses a local fake implementation with an injectable one-second delay. OTP 123456 is test-only. Normalized phone, first name, optional last name, and date of birth persist in SQLite; the phone is the stable account key and the account row is separate from its member profile. flutter_secure_storage holds the active phone identifier. Invalid sessions are cleared and reported as typed storage failures, and sessions without a matching account are cleared without fabricating a user. Registration writes account and member rows in one SQLite transaction; if secure-session persistence fails, it removes the newly created rows. Logout clears only the session. An absolute resend deadline and failure count live in the shared auth draft so route navigation does not reset them. Settings logs out and the router returns to the auth entry.

This does not provide real SMS delivery, social sign-in, legal-document destinations, or server authentication. The UI labels social/legal actions as placeholders.

## Motion and accessibility

Named motion durations and curves are centralized in lib/core/motion/motion.dart. The app includes onboarding and welcome entrances, registration transitions and progress feedback, auth error/OTP feedback, Home shimmer/stagger and carousel, Product Hero/quantity transitions, Rewards points/tier/challenge animations, tab transitions, badge pop, and the active navigation pill. Repeating motion is stopped and animated values settle when MediaQuery.disableAnimations is enabled. Controllers and timers are disposed with their owners. The PDF supplies no font file or family name. On iOS, the onboarding and registration headlines request the system SF Pro Rounded face as a local rounded fallback; the exact reference typeface remains unverified. Other text and Android use platform system sans.

## Checks run on 2026-11-12

- `dart format` on modified source, test, and integration-test files — passed
- `flutter analyze` — no issues found after this audit's source changes
- `flutter pub get --enforce-lockfile` — passed with the CI-pinned Flutter 3.47.9 / Dart 3.13.7
- `flutter gen-l10n` — completed after adding the localized unknown-network-status message
- `flutter test --concurrency=1` — all 107 unit and widget tests passed on Flutter 3.47.5 / Dart 3.13.4.
- `flutter test integration_test/registration_to_product_test.dart -d 19EA97F4-DD99-47EF-BAA2-516BADF6E230` — passed on the iPhone 17 Pro Simulator, including offline registration, Home and Rewards data, Product routing, session restoration, logout, and returning-user login.
- `flutter build apk --release --target-platform android-arm64` — passed; current APK is 34.0 MB.
- `flutter build ios --simulator` — passed; `build/jdonuts-ios-simulator-current.zip` passed `unzip -t`. iOS Simulator builds are debug configuration because Flutter does not support release mode for Simulator.
- `flutter drive --profile` could not profile on the simulator because Flutter does not support profile builds for iOS Simulator. The connected physical iPhone requires Developer Mode; no Android device is available for the requested mid-range profile.
- The current Android release APK is arm64-only and signed with the demo debug signing config. Configure production signing before distribution.
- The existing `build/jdonuts-demo-walkthrough.mov` is 211 seconds (3:31), but it predates the final visual pass. A fresh recording of the current UI was not verified, so treat this video as an older walkthrough.
- Captured and reviewed all ten supplied design states on an iPhone 17 Pro Simulator on 2026-11-11. The review was visual; no pixel-diff tool was used.

Profile timing remains unverified. The trace test is available at `integration_test/rewards_performance_test.dart`; this run was rejected for iOS Simulator before profile instrumentation could start, and the connected physical phone requires Developer Mode. No frame timings or 60 fps claim are available. The integration fixture forces the app's network provider offline, but system airplane mode was not toggled. No pixel-diff comparison was captured.

## Build artifacts and commands

Current Android release APK (arm64 only, signed with the project's demo debug signing config):

    flutter build apk --release --target-platform android-arm64

Output: build/app/outputs/flutter-apk/app-release.apk. Configure a production application ID and signing key before distribution.

iOS Simulator app:

    flutter build ios --simulator
    ditto -c -k --sequesterRsrc --keepParent build/ios/iphonesimulator/Runner.app build/jdonuts-ios-simulator-current.zip

The `.app` and zip are local workspace artifacts and were not published or submitted. Flutter rejects `--release` for Simulator builds. A signed iPhone device/App Store archive requires a configured Apple team and provisioning profile.

## Known gaps and scope

- There is no server, live catalog sync, SMS provider, social auth provider, or legal document content.
- Add-to-cart and challenge Earn feedback are transient; they do not persist or change the member balance.
- Burmese localization is an optional PDF bonus and is not implemented. GitHub Actions CI runs formatting, analysis, guarded tests, an Android release build, and an uploaded-artifact audit on pushes, pull requests, and manual dispatch.
- The current forced-offline iOS integration path passed. A physical system airplane-mode/relaunch check remains unverified.
- Flutter 3.47.9 / Dart 3.13.7 is the latest stable release confirmed upstream; formatting, analysis, lockfile resolution and the full unit/widget suite passed. Integration and platform build checks used Flutter 3.47.5 / Dart 3.13.4.
- Layouts are tested at a compact 320×667 logical-pixel viewport with text scale 1.3, not every physical 4.7–6.9 inch device size.
- The bundled original food photos approximate the reference imagery; they are not photos of the client’s actual products or shops. Two Welcome tiles use those generated donut photos; the other two use vector illustrations.
- Android release APK signing is for the demo, and only arm64 is packaged.
- No repository was published, and no email or external submission was made.

## CI/CD integrity demonstration

The original workflow stopped after analysis and tests. It had no build job, no artifact to inspect, and no check that the checked-out source matched the event commit. A successful test exit code could also hide skipped tests. The updated workflow verifies the checkout SHA in each job, runs tests through `tool/verify_test_run.dart`, and only builds after the test job succeeds (`needs: analyze-and-test`). The test guard compares Flutter's JSON events with the complete `test/**/_test.dart` inventory and rejects skipped tests, incomplete events, empty suites, or unsuccessful runner completion.

The clean-source check also exposed `.flutter-plugins-dependencies`: Flutter generates it with machine-specific absolute paths, but it was tracked in Git. The repository now ignores and untracks that generated file while retaining the local copy, so dependency setup does not make a clean checkout appear modified.

The build job pins Temurin JDK 17 and Flutter 3.47.9 / Dart 3.13.7. It runs an initial Android arm64 release build to warm Gradle, records the next incremental build's duration and APK, runs `flutter clean`, resolves the locked dependencies again, then records the clean build's duration and APK. Dependency and Gradle download caches remain warm; “clean” here means Flutter build outputs were removed. `tool/verify_build_artifact.py` compares APK hashes and contents, fails if code, Flutter assets, manifest, resources, or native libraries differ, and verifies each APK's package ID, version, ABI, signing certificate, release payload, and archive integrity. It writes `provenance.json` and `SHA256SUMS` with the source commit/tree, toolchain, build inputs/configuration, timings, and APK hashes. GitHub uploads both APKs and the manifest; a dependent audit job downloads them and verifies the commit, configuration, hashes, and recorded comparison again.

To demonstrate an artifact provenance failure after producing the APKs, change the `source.commit` field in `provenance.json` to a different SHA and run the audit step. It fails because the recorded commit/tree does not match the checked-out source. Fix it by regenerating the manifest from the expected commit (`$GITHUB_SHA`). I reproduced this: the tampered manifest failed with exit code 1, and the regenerated manifest passed the audit. A second reproducible false-green example is a test marked `skip`: plain `flutter test` returns success when all tests are skipped, while `tool/verify_test_run.dart` rejects that run. I reproduced that case: the plain command returned 0 with “All tests skipped,” and the guard returned 1. The normal guarded suite passed with 110 tests across 19 files and no skips.

For a code-level red/green run, temporarily change `value.substring(1)` to `value.substring(2)` in `normalizePhone` in `lib/features/auth/domain/validators.dart`. The phone test and auth-flow test fail because normalization removes two digits instead of one. Fix it by restoring `substring(1)`. I ran this regression and fix; the full guarded suite then passed with 110 tests. The intentional bug is not left in the source.

To repeat the skipped-test demonstration, temporarily add `test/ci_skip_demo_test.dart`:

    import 'package:flutter_test/flutter_test.dart';

    void main() {
      test('the body never runs', () => fail('unexpected execution'),
          skip: 'demonstrate a silent CI skip');
    }

`flutter test --concurrency=1 test/ci_skip_demo_test.dart` returns success although the body did not run. `dart run tool/verify_test_run.dart test/ci_skip_demo_test.dart` returns nonzero. Remove the temporary fixture afterward.

The workflow creates a [signed GitHub build attestation](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations) for all uploaded files on non-PR runs in public repositories. Pull requests and private repositories still run the commit/configuration/hash audit; attestation is skipped where the repository plan may not support GitHub artifact attestations.

## Time spent

Time spent was not tracked, so no reliable duration is available. An actual total or a clearly labeled estimate from the author is still needed to fully satisfy the time-spent requirement.
