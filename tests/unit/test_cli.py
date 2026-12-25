import contextlib
import io
import unittest
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from wuwa_story.cli import main


class CliTests(unittest.TestCase):
    def test_version_without_game_data(self):
        from wuwa_story import __version__
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as raised:
            main(["--version"])
        self.assertEqual(raised.exception.code, 0)
        self.assertEqual(output.getvalue().strip(), f"wuwa-story-parser {__version__}")

    def test_redirected_help_uses_utf8_without_database(self):
        root = Path(__file__).resolve().parents[2]
        env = {**os.environ, 'PYTHONPATH': str(root / 'src'),
               'PYTHONIOENCODING': 'cp1252', 'WUWA_CONFIG_DB': str(root / 'missing-ci-data')}
        result = subprocess.run([sys.executable, '-B', '-m', 'wuwa_story', '--help'],
                                cwd=root, env=env, capture_output=True, check=True)
        output = result.stdout.decode('utf-8')
        self.assertIn('export-reading-batch', output)

    def test_help_lists_reading_commands(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as raised:
            main(['--help'])
        self.assertEqual(raised.exception.code, 0)
        self.assertIn('export-review', output.getvalue())
        self.assertIn('export-recap', output.getvalue())

    def test_review_requires_all_paths(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            main(['export-review'])
        self.assertEqual(raised.exception.code, 2)

    def test_review_dispatch_preserves_paths(self):
        with patch('wuwa_story.output.review.export_review') as export, contextlib.redirect_stdout(io.StringIO()):
            main(['export-review','--batch','batch','--review','review.json','--output','out'])
        export.assert_called_once_with(Path('batch'), Path('review.json'), Path('out'))

    def test_reject_inapplicable_options(self):
        for args in (['export-recap'], ['export-candidates', '--context', 'foo'],
                     ['export-reading-batch', '--choices', 'foo'], ['export-task'],
                     ['export-reading-batch', '--source', 'legacy']):
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(args)

    def test_missing_database_does_not_create_a_file(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory, patch("wuwa_story.cli.DATABASE_DIR", Path(directory)):
            errors = io.StringIO()
            with contextlib.redirect_stderr(errors), self.assertRaises(SystemExit):
                main(["inventory"])
            self.assertIn("ConfigDB", errors.getvalue())
            self.assertEqual(list(Path(directory).iterdir()), [])
