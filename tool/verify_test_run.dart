import 'dart:convert';
import 'dart:io';

Future<void> main(List<String> arguments) async {
  final expectedFiles = await _expectedTestFiles(arguments);
  if (expectedFiles == null) {
    stderr.writeln(
      'Usage: dart run tool/verify_test_run.dart [test_file.dart ...]',
    );
    exitCode = 64;
    return;
  }

  final result = await Process.run('flutter', [
    'test',
    '--no-pub',
    '--reporter=json',
    '--concurrency=1',
    ...arguments,
  ]);
  stderr.write(result.stderr);

  final suites = <String>{};
  final suitePathsById = <int, String>{};
  final suitesWithVisibleTests = <String>{};
  final testsStarted = <int, Map<String, Object?>>{};
  final testsCompleted = <int>{};
  var expectedSuiteCount = -1;
  var visibleCompleted = 0;
  var skipped = 0;
  var failed = 0;
  var sawDone = false;
  var doneSucceeded = false;
  var invalidOutput = false;

  for (final line in (result.stdout as String).split('\n')) {
    if (line.trim().isEmpty) continue;

    Object? decoded;
    try {
      decoded = jsonDecode(line);
    } on FormatException {
      invalidOutput = true;
      stderr.writeln('Unrecognized Flutter test output: $line');
      continue;
    }
    if (decoded is! Map<String, Object?>) {
      invalidOutput = true;
      stderr.writeln('Unexpected Flutter test event: $line');
      continue;
    }

    final event = decoded;
    switch (event['type']) {
      case 'allSuites':
        final count = event['count'];
        if (count is int) expectedSuiteCount = count;
      case 'suite':
        final suite = event['suite'];
        if (suite is Map<String, Object?> &&
            suite['id'] is int &&
            suite['path'] is String) {
          final suiteId = suite['id']! as int;
          final path = _absolutePath(suite['path']! as String);
          suites.add(path);
          suitePathsById[suiteId] = path;
        }
      case 'testStart':
        final test = event['test'];
        if (test is Map<String, Object?> && test['id'] is int) {
          testsStarted[test['id']! as int] = test;
        }
      case 'testDone':
        final testId = event['testID'];
        if (testId is! int || !testsCompleted.add(testId)) {
          invalidOutput = true;
          stderr.writeln('Flutter emitted an invalid test completion.');
          break;
        }

        final test = testsStarted[testId];
        if (test == null) {
          invalidOutput = true;
          stderr.writeln('Flutter completed an unknown test ($testId).');
          break;
        }

        final isHidden = event['hidden'] == true;
        if (!isHidden) {
          visibleCompleted++;
          final suiteId = test['suiteID'];
          if (suiteId is int && suitePathsById.containsKey(suiteId)) {
            suitesWithVisibleTests.add(suitePathsById[suiteId]!);
          }

          final isSkipped =
              event['skipped'] == true || event['result'] == 'skipped';
          if (isSkipped) {
            skipped++;
            final testName = test['name']?.toString() ?? 'unknown test';
            final suitePath = suiteId is int ? suitePathsById[suiteId] : null;
            final location = suitePath == null
                ? testName
                : '${_relativePath(suitePath)}: $testName';
            stderr.writeln('Skipped test: $location');
          } else if (event['result'] != 'success') {
            failed++;
            stderr.writeln('Failed test: ${test['name'] ?? 'unknown test'}');
          }
        }
      case 'error':
        stderr.writeln(event['error'] ?? 'Flutter test runner error.');
        final stackTrace = event['stackTrace'];
        if (stackTrace is String && stackTrace.isNotEmpty) {
          stderr.writeln(stackTrace);
        }
      case 'done':
        sawDone = true;
        doneSucceeded = event['success'] == true;
    }
  }

  final missingFiles = expectedFiles.difference(suites);
  final unexpectedFiles = suites.difference(expectedFiles);
  final suitesWithoutTests = expectedFiles.difference(suitesWithVisibleTests);

  if (expectedSuiteCount < 1 || suites.length != expectedSuiteCount) {
    stderr.writeln(
      'Test integrity failed: expected Flutter to load test suites, '
      'but it reported $expectedSuiteCount suites and emitted ${suites.length}.',
    );
  }
  if (missingFiles.isNotEmpty) {
    stderr.writeln(
      'Test integrity failed: expected test files were not discovered: '
      '${missingFiles.map(_relativePath).join(', ')}',
    );
  }
  if (unexpectedFiles.isNotEmpty) {
    stderr.writeln(
      'Test integrity failed: Flutter discovered unexpected test files: '
      '${unexpectedFiles.map(_relativePath).join(', ')}',
    );
  }
  if (suitesWithoutTests.isNotEmpty) {
    stderr.writeln(
      'Test integrity failed: these test files ran no visible tests: '
      '${suitesWithoutTests.map(_relativePath).join(', ')}',
    );
  }
  if (testsStarted.length != testsCompleted.length) {
    stderr.writeln(
      'Test integrity failed: Flutter started ${testsStarted.length} tests '
      'but completed ${testsCompleted.length}.',
    );
  }
  if (visibleCompleted == 0) {
    stderr.writeln('Test integrity failed: no visible tests completed.');
  }
  if (skipped > 0) {
    stderr.writeln('Test integrity failed: $skipped test(s) were skipped.');
  }
  if (!sawDone || !doneSucceeded) {
    stderr.writeln(
      'Test integrity failed: no successful runner completion event.',
    );
  }
  if (invalidOutput) {
    stderr.writeln(
      'Test integrity failed: Flutter emitted invalid JSON events.',
    );
  }

  final integrityFailed =
      expectedSuiteCount < 1 ||
      suites.length != expectedSuiteCount ||
      missingFiles.isNotEmpty ||
      unexpectedFiles.isNotEmpty ||
      suitesWithoutTests.isNotEmpty ||
      testsStarted.length != testsCompleted.length ||
      visibleCompleted == 0 ||
      skipped > 0 ||
      failed > 0 ||
      !sawDone ||
      !doneSucceeded ||
      invalidOutput;

  final flutterExitCode = result.exitCode;
  if (flutterExitCode != 0 || integrityFailed) {
    exitCode = flutterExitCode == 0 ? 1 : flutterExitCode;
    return;
  }

  stdout.writeln(
    'Test integrity passed: $visibleCompleted tests completed across '
    '${suites.length} test files; no tests were skipped.',
  );
}

Future<Set<String>?> _expectedTestFiles(List<String> arguments) async {
  if (arguments.isNotEmpty) {
    final files = <String>{};
    for (final argument in arguments) {
      final file = File(argument);
      if (!argument.endsWith('.dart') || !await file.exists()) return null;
      files.add(_absolutePath(argument));
    }
    return files;
  }

  final files = <String>{};
  await for (final entity in Directory('test').list(recursive: true)) {
    if (entity is File && entity.path.endsWith('_test.dart')) {
      files.add(_absolutePath(entity.path));
    }
  }
  return files;
}

String _absolutePath(String path) => File(path).absolute.path;

String _relativePath(String path) {
  final root = _absolutePath(Directory.current.path);
  return path.startsWith('$root${Platform.pathSeparator}')
      ? path.substring(root.length + 1)
      : path;
}
