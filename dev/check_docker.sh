#!/usr/bin/env bash
# Run the staged tree (or an explicit revision) without mounting the checkout.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
if [[ $# -eq 0 ]]; then
    tree=$(git write-tree)
else
    tree=$(git rev-parse --verify --end-of-options "$1^{tree}")
fi
echo "Testing tree $tree"
git archive "$tree" | docker run --rm -i --network none --pull never \
    --entrypoint /bin/sh sidequest-linux -ec '
        mkdir /tmp/sq
        cd /tmp/sq
        tar xf -
        python3 - <<"PY"
import sys
import unittest

suite = unittest.defaultTestLoader.discover("tests", top_level_dir=".")
result = unittest.TextTestRunner().run(suite)
sys.exit(not result.wasSuccessful() or bool(result.skipped) or not result.testsRun)
PY
    '
