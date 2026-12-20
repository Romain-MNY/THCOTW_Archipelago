import os
import unittest

FIXTURES = os.environ.get("COTW_FIXTURES", "D:/THCOTW_Archipelago/fixtures")


def fixture(name: str) -> str:
    path = os.path.join(FIXTURES, name)
    if not os.path.exists(path):
        raise unittest.SkipTest(f"fixture missing: {path}")
    return path
