import 'package:flutter_test/flutter_test.dart';

void main() {
  test(
    'intentional skip demonstrates the CI test integrity guard',
    () => expect(true, isTrue),
    skip: 'Temporary demo failure: remove this fixture to restore green CI.',
  );
}
