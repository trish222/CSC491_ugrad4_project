import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILLS = ("remember", "guess", "certify", "flow", "blame",
          "justify", "choose", "fix", "spot", "race")


class HumanDemoTests(unittest.TestCase):
    def test_demos_return_results_for_all_three_seeds(self):
        for skill in SKILLS:
            for seed in (491, 492, 493):
                with self.subTest(skill=skill, seed=seed):
                    result = subprocess.run(
                        [sys.executable, "human.py", skill, "--seed", str(seed)],
                        cwd=ROOT, capture_output=True, text=True, timeout=30,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    answer = json.loads(result.stdout)
                    self.assertIsInstance(answer, dict)
                    self.assertTrue(answer)
