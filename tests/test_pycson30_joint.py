"""Exercise the actual browser bindings on synthetic pages, never the market."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest


class JointChromeTest(unittest.TestCase):
    def test_page_list_offline(self):
        folder = Path(__file__).resolve().parents[1] / 'research/pycson30/audits/youpin'
        result = subprocess.run(
            [sys.executable, '-B', '-m', 'unittest', 'Joint.test_page_list'],
            cwd=folder, capture_output=True, text=True, timeout=55,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_joint_chrome_offline(self):
        # Use installed Chrome. The standard Linux runner must not silently skip.
        required = sys.platform == 'linux' and os.environ.get('GITHUB_ACTIONS') == 'true'
        if not required and not shutil.which('google-chrome'):
            self.skipTest('needs installed Google Chrome for synthetic page integration')
        folder = Path(__file__).resolve().parents[1] / 'research/pycson30/audits/youpin/Joint'
        result = subprocess.run(
            [sys.executable, '-B', 'offline.py', '--browser', 'chrome'],
            cwd=folder, capture_output=True, text=True, timeout=150,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('ok conditional_candidates', result.stdout)
        self.assertIn('anonymous no_numeric_overlap', result.stdout)
        self.assertIn('text_only no_numeric_overlap', result.stdout)
        self.assertIn('filtered filtered_or_extra', result.stdout)
        self.assertIn('extra filtered_or_extra', result.stdout)
        self.assertTrue(result.stdout.strip().endswith('PASS'))
