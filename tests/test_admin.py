"""Testing admin stuff."""

import os
import re
import sys

from packaging.version import Version

import country_converter as coco

TESTPATH = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(TESTPATH, ".."))

CHANGELOG_FILE = os.path.join(TESTPATH, "..", "CHANGELOG.md")


def test_version_consistency():
    """Test CHANGELOG.md latest version consistency with module version."""
    # Assumption: version info is in a header line (starting with #)
    # We capture the version info in the second group
    # Pre/dev suffixes may use ".", "_" or "-" as separator (e.g. 1.3.3_dev)
    version_match = re.compile(r"(#*\s+)(\d+(\.\d+)*([._-]?[a-zA-Z]+\d*)?)")

    with open(CHANGELOG_FILE) as cf:
        for line in cf:
            pot_match = re.match(version_match, line)
            if pot_match:
                version_changelog = pot_match.groups()[1]
                break
        else:
            raise ValueError("No version information found in the CHANGELOG file")
    # Compare normalized versions (PEP 440): 1.3.3_dev == 1.3.3.dev0
    assert Version(coco.__version__) == Version(version_changelog), (
        f"Version module({coco.__version__}) - do not match CHANGELOG version ({version_changelog})"
    )
