import importlib.util
import os
from pathlib import Path
import unittest
from unittest.mock import patch


LLM_PATH = Path(__file__).resolve().parents[1] / "studio_pkg" / "studio" / "v2" / "llm.py"


class StudioBudgetCapsTests(unittest.TestCase):
    def load_caps(self, video, day, month):
        with patch.dict(os.environ, {"BW_VIDEO_CAP": video, "BW_DAY_CAP": day, "BW_MONTH_CAP": month}):
            spec = importlib.util.spec_from_file_location("budget_caps_under_test", LLM_PATH)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module.CAPS

    def test_environment_cannot_raise_hard_limits(self):
        self.assertEqual(self.load_caps("0.10", "0.30", "5.00"),
                         {"video": 0.06, "day": 0.25, "month": 4.00})

    def test_environment_can_choose_lower_limits(self):
        self.assertEqual(self.load_caps("0.015", "0.10", "1.00"),
                         {"video": 0.015, "day": 0.10, "month": 1.00})


if __name__ == "__main__":
    unittest.main()
