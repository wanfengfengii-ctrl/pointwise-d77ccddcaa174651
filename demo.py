"""Demonstration entry: ordinary sampling/proofs plus the partition walkthrough.

Runs the original day scenario (ordinary trial colours and the original proofs) and
then the PRESS-PROOFS.md partition exchange on independent workshop/press desks.
Both parts use real HTTP pages over temporary databases.
"""
import json
import sys
import unittest

import reprint.walkthrough


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromName('tests.test_day')
    result = unittest.TextTestRunner(verbosity=1, stream=sys.stderr).run(suite)
    if not result.wasSuccessful():
        print('普通试色与清样演示失败。', file=sys.stderr)
        return 1
    report = reprint.walkthrough.run_in_temporary_directory()
    print('POINTWISE_PARTITION ' + json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
