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

    def test_history_retention_keeps_newest_per_label(self):
        records = {
            "g1": {"label": "gls", "updated_at": "2026-01-01"},
            "g2": {"label": "gls", "updated_at": "2026-01-03"},
            "g3": {"label": "gls", "updated_at": "2026-01-02"},
            "a1": {"label": "amazon", "updated_at": "2026-01-01"},
            "n1": {"label": "non_corriere", "updated_at": "2026-01-04"},
        }
        self.assertEqual(cleanup.classification_cleanup_ids(records, "retention", 2), ["g1"])
        self.assertEqual(cleanup.classification_cleanup_ids(records, "non_carrier"), ["n1"])

    def test_combined_cleanup_contract_has_stale_check_shared_refs_and_rollback(self):
        root = Path(__file__).parents[1] / "custom_components/llm_vision_trainer"
        api = (root / "api.py").read_text()
        store = (root / "store.py").read_text()
        self.assertIn('"memory": memory["confirm_token"]', api)
        self.assertIn("rollback_history_cleanup", api)
        self.assertIn("image_id not in referenced", store)
        self.assertIn("protected_images", store)
        self.assertLess(store.index('temp.write_text(json.dumps(original'),
                        store.index('await self._store.async_save(data)', store.index('apply_history_cleanup')))

if __name__ == "__main__": unittest.main()
