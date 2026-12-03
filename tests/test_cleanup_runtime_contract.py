import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
MEMORY = (ROOT / "custom_components/llm_vision_trainer/memory.py").read_text()
STORE = (ROOT / "custom_components/llm_vision_trainer/store.py").read_text()
CARD = (ROOT / "custom_components/llm_vision_trainer/frontend/llm-vision-trainer-card.js").read_text()


class CleanupRuntimeContractTests(unittest.TestCase):
    def test_constant_time_comparison_uses_hmac_on_python_314(self):
        for source in (MEMORY, STORE):
            self.assertIn("import hmac", source)
            self.assertIn("hmac.compare_digest", source)
            self.assertNotIn("hashlib.compare_digest", source)

    def test_card_renders_structured_api_errors(self):
        self.assertIn("e?.body?.error", CARD)
        self.assertIn("errText(e)", CARD)


if __name__ == "__main__":
    unittest.main()
