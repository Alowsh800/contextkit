import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

import contextkit


class DashboardTests(unittest.TestCase):
    def test_budget_and_escaped_paths(self):
        report = {
            'files': 1, 'inventory_mode': 'walk', 'rough_tokens': 4,
            'warnings': [{'kind': 'sensitive-filename', 'path': 'secret\x1b.txt'}],
            'budget_plan': {'budget': 8, 'estimated_tokens': 4, 'remaining': 4,
                            'omitted_files': 0,
                            'selected': [{'path': 'a\n.py', 'rough_tokens': 4}]},
        }
        output = contextkit.dashboard(report)
        self.assertIn('[##########..........] 4 / 8', output)
        self.assertIn('RECOMMENDED CONTEXT', output)
        self.assertIn(json.dumps('a\n.py'), output)
        self.assertNotIn('\x1b', output)

    def test_cli_formats(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, 'main.py').write_text('print(1)', encoding='utf-8')
            for flags, expected in [([], '# Project context inventory'),
                                    (['--json'], '"largest_files"'),
                                    (['--dashboard'], 'LARGEST CANDIDATES'),
                                    (['--dashboard', '--budget', '8'], 'RECOMMENDED CONTEXT')]:
                with self.subTest(flags=flags), contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(contextkit.main([directory, *flags]), 0)
                    self.assertIn(expected, out.getvalue())
                    if '--json' in flags:
                        self.assertEqual(json.loads(out.getvalue())['files'], 1)

    def test_empty_inventory(self):
        with tempfile.TemporaryDirectory() as directory:
            output = contextkit.dashboard(contextkit.inspect(directory, budget=1))
            self.assertIn('[....................] 0 / 1', output)
            self.assertIn('(none)', output)

    def test_conflicting_formats(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            contextkit.main(['--json', '--dashboard'])
        self.assertEqual(exc.exception.code, 2)
