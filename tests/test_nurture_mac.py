"""What nurture.py keeps of a page on a Mac when it writes it: its Finder tags and its creation date. test_nurture has the rest, for every system."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "template" / "System" / "tools"


@unittest.skipUnless(sys.platform == "darwin", "extended attributes by the Mac's own command, and a creation date")
class WriteNofollowOnAMac(unittest.TestCase):
    def test_the_page_keeps_its_tags_and_its_creation_date(self):
        sys.path.insert(0, str(TOOLS))
        self.addCleanup(sys.path.remove, str(TOOLS))
        import nurture
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        page = root / "Zones" / "Work" / "Page.md"
        page.parent.mkdir(parents=True)
        page.write_text("old\n", encoding="utf-8")
        tag = "com.apple.metadata:_kMDItemUserTags"
        subprocess.run(["xattr", "-w", tag, "Red", str(page)], check=True)
        os.utime(page, (1000000000, 1000000000))          # on APFS an earlier modified time moves the creation date back
        born = page.stat().st_birthtime
        nurture.write_nofollow(root, page, None, "new\n")
        self.assertEqual("new\n", page.read_text(encoding="utf-8"))
        self.assertEqual(born, page.stat().st_birthtime)
        self.assertIn(tag, subprocess.run(["xattr", str(page)], capture_output=True, text=True).stdout)


if __name__ == "__main__":
    unittest.main()
