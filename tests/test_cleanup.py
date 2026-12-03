import importlib.util
import os
from pathlib import Path
import tempfile
import unittest

MODULE = Path(__file__).parents[1] / "custom_components/llm_vision_trainer/cleanup.py"
spec = importlib.util.spec_from_file_location("trainer_cleanup", MODULE)
cleanup = importlib.util.module_from_spec(spec); spec.loader.exec_module(cleanup)

class CleanupPlanningTests(unittest.TestCase):
    def test_normalizes_carrier_prefix_case_and_spacing(self):
        self.assertEqual(cleanup.normalize_label("  Corriere   GLS "), "gls")
        self.assertEqual(cleanup.normalize_label("Amazon"), "amazon")

    def test_retention_is_per_carrier_and_keeps_newest(self):
        with tempfile.TemporaryDirectory() as root:
            paths = [Path(root)/name for name in ("g1.jpg","a1.jpg","g2.jpg","a2.jpg","g3.jpg")]
            for i, path in enumerate(paths):
                path.write_bytes(b"x"); os.utime(path, (100+i, 100+i))
            descriptions = ["Corriere GLS","Corriere Amazon","GLS","Amazon","Corriere GLS"]
            self.assertEqual(cleanup.retention_indexes(paths, descriptions, 1), [0, 1, 2])

    def test_non_carrier_is_separate_from_retention(self):
        descriptions = ["Non corriere", "Corriere GLS", "not a courier"]
        self.assertEqual(cleanup.non_carrier_indexes(descriptions), [0, 2])
        self.assertEqual(cleanup.retention_indexes(["a","b","c"], descriptions, 1), [])

    def test_rejects_unsafe_limits(self):
        for value in (0, 101):
            with self.assertRaises(ValueError): cleanup.retention_indexes([], [], value)

    def test_candidate_purge_contract_prevents_reingestion(self):
        source = (Path(__file__).parents[1] / "custom_components/llm_vision_trainer/store.py").read_text()
        self.assertIn('event_id not in data["dismissed"]', source)
        self.assertIn('data["dismissed"][event_id]', source)
        self.assertLess(source.index('backup.parent.mkdir'), source.index('data["candidates"] = {}'))

if __name__ == "__main__": unittest.main()
