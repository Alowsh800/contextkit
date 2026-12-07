import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from contextkit import inspect, main, markdown


class ContextTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def put(self, path, content):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding='utf-8')

    def test_inventory_and_order(self):
        self.put('a.py', 'x' * 16)
        self.put('b.js', 'x' * 40)
        self.put('package.json', '{}')
        report = inspect(self.root, limit=1)
        self.assertEqual(report['files'], 3)
        self.assertEqual(report['rough_tokens'], 15)
        self.assertEqual(report['largest_files'][0]['path'], 'b.js')
        self.assertEqual(report['manifests'], ['package.json'])

    def test_excluded_and_unsupported(self):
        self.put('node_modules/x.js', 'x')
        self.put('build/x.py', 'x')
        self.put('photo.png', 'x')
        self.assertEqual(inspect(self.root)['files'], 0)

    def test_sensitive_filename(self):
        self.put('.env.local', 'example-value')
        report = inspect(self.root, scan_secrets=True)
        self.assertEqual(report['files'], 0)
        self.assertEqual(report['warnings'][0]['kind'], 'sensitive-filename')
        self.assertNotIn('example-value', json.dumps(report))

    def test_opt_in_and_redaction(self):
        fixture = 'test-placeholder-12345'
        self.put('app.py', f'api_key = "{fixture}"')
        self.assertFalse(inspect(self.root)['warnings'])
        report = inspect(self.root, scan_secrets=True)
        self.assertEqual(report['warnings'][0]['kind'], 'possible-literal-credential')
        self.assertNotIn(fixture, json.dumps(report))
        self.assertNotIn(fixture, markdown(report))

    def test_symlink_not_read(self):
        self.put('real.py', 'x')
        (self.root / 'link.py').symlink_to(self.root / 'real.py')
        self.assertEqual(inspect(self.root)['files'], 1)

    def test_size_limit(self):
        self.put('large.py', 'x' * (256 * 1024 + 1))
        self.assertEqual(inspect(self.root, scan_secrets=True)['skipped']['scan-size-limit'], 1)

    @unittest.skipUnless(shutil.which('git'), 'Git unavailable')
    def test_gitignore(self):
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        self.put('.gitignore', 'ignored.py\n')
        self.put('ignored.py', 'x')
        self.put('kept.py', 'x')
        report = inspect(self.root)
        self.assertEqual(report['inventory_mode'], 'git')
        self.assertEqual(report['files'], 1)
        self.assertEqual(report['largest_files'][0]['path'], 'kept.py')

    def test_invalid_limit(self):
        with self.assertRaises(ValueError):
            inspect(self.root, 0)

    def test_json_cli(self):
        self.put('a.py', 'x')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main([str(self.root), '--json']), 0)
        self.assertEqual(json.loads(out.getvalue())['files'], 1)


undefined

if __name__ == '__main__':
    unittest.main()
