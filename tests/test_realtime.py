"""Run the offline chat regression test in the normal Python CI suite."""
import subprocess
import unittest
from pathlib import Path


class RealtimeTests(unittest.TestCase):
    def test_chat_delivery_and_fallback(self):
        subprocess.run(["node", "tests/realtime.cjs"], check=True,
                       cwd=Path(__file__).resolve().parents[1], timeout=15)
