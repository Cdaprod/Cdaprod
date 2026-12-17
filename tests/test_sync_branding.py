import importlib.util
import pathlib
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("sync", pathlib.Path(__file__).parents[1] / "scripts/sync-branding.py")
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)

class BrandingTests(unittest.TestCase):
    def test_preservation_and_idempotency(self):
        raw = b"# Project\r\n![logo](project.png)\r\n"
        status, new = sync.reconcile(raw)
        self.assertEqual(status, "prepend")
        self.assertTrue(new.endswith(raw))
        self.assertEqual(sync.reconcile(new), ("already-branded", new))
    def test_ambiguous(self):
        for raw in (sync.START.encode(), b"---\nname: test\n---\n", sync.ROOT.encode()):
            self.assertTrue(sync.reconcile(raw)[0].startswith("review"))
    def test_eligibility(self):
        r = dict(owner=dict(login="Cdaprod"), fork=False, archived=False, mirror_url=None)
        self.assertTrue(sync.eligible(r))
        for key, value in (("fork", True), ("archived", True), ("mirror_url", "https://example.com")):
            self.assertFalse(sync.eligible(dict(r, **{key: value})))
    def test_discovery(self):
        rows = [dict(id=i, pushed_at=str(i)) for i in range(101)]
        with patch.object(sync, "api", side_effect=[dict(repositories=rows[:100], total_count=101), dict(repositories=rows[100:], total_count=101)]):
            self.assertEqual(len(sync.discover()), 101)
    def test_no_unapproved_apply(self):
        with self.assertRaises(ValueError):
            sync.apply({"entries":[]}, [])

if __name__ == "__main__":
    unittest.main()
