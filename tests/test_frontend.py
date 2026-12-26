"""Run offline browser logic regressions with the ordinary CI test suite."""
import subprocess
import unittest
from pathlib import Path


class FrontendTests(unittest.TestCase):
    def run_script(self, name):
        subprocess.run(["node", "tests/"+name], check=True,
                       cwd=Path(__file__).resolve().parents[1], timeout=15)

    def test_favorites_isolated_across_sessions(self):
        self.run_script("favorites.cjs")

    def test_evening_radius_and_midnight(self):
        self.run_script("evening.cjs")
