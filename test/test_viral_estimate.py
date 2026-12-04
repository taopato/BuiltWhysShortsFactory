import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from automation.studio_scoring import viral_estimate  # noqa: E402


def timeline(points, duration):
    return {"chapters": [{"t0": p} for p in points[::2]], "lines": [{"start": p} for p in points],
            "closer": {"t0": duration - 3}}


GOOD_QA = {"longest_still_s": 0.4}


class ViralEstimateTests(unittest.TestCase):
    def test_short_punchy_high_stakes_video_scores_high(self):
        sb = {"chapters": [{"lines": ["What if every elevator cable snapped?"]}], "pool": {"stakes": 0.9}}
        v = viral_estimate(components={"hook": 95, "topic_interest": 90}, storyboard=sb, duration=33,
                           timeline=timeline([0, 3, 6, 9, 12, 15, 18, 21, 24, 27], 33), auto_qa=GOOD_QA)
        self.assertGreaterEqual(v["score"], 85)
        self.assertFalse(v["bad"])

    def test_long_slow_trivia_scores_low_with_plain_reasons(self):
        sb = {"chapters": [{"lines": ["A stapler has an arm."]}], "pool": {"stakes": 0.2}}
        v = viral_estimate(components={"hook": 55, "topic_interest": 60}, storyboard=sb, duration=52,
                           timeline=timeline([0, 12, 24, 36], 52), auto_qa={"longest_still_s": 2.5})
        self.assertLess(v["score"], 60)
        joined = " ".join(v["bad"])
        self.assertIn("Açılış zayıf", joined)
        self.assertIn("sn uzun", joined)
        self.assertIn("yeni bir şey olmuyor", joined)


if __name__ == "__main__":
    unittest.main()
