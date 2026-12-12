import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from contextkit import inspect, main, markdown, load_token_counter, dashboard


class ContextTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def put(self, path, content):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding='utf-8')

    def test_dashboard_inventory_notes_and_budget_percentage(self):
        self.put('a.py', 'x' * 4)
        self.put('photo.png', 'x')
        self.put('.env.local', 'private fixture')
        output = dashboard(inspect(self.root, budget=4))
        self.assertIn('1 / 4 tokens (25.0% used)', output)
        self.assertIn('unsupported: 1', output)
        self.assertIn('sensitive: 1', output)
        self.assertIn('events, not unique files', output)
        self.assertNotIn('private fixture', output)
        self.assertNotIn(chr(27), output)

    def test_dashboard_empty_inventory_notes(self):
        output = dashboard(inspect(self.root, budget=4))
        self.assertIn('0 / 4 tokens (0.0% used)', output)
        self.assertIn('No recorded skip or fallback events.', output)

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

    def test_sensitive_directory_excluded_from_content_reads(self):
        self.put('secrets/nested/config.json', 'private fixture')
        self.put('.env.d/settings.py', 'private fixture')
        self.put('src/keep.py', 'public fixture')
        seen = []
        report = inspect(self.root, scan_secrets=True,
                         token_counter=lambda text: seen.append(text) or 1)
        self.assertEqual(seen, ['public fixture'])
        self.assertEqual(report['files'], 1)
        self.assertEqual(report['skipped']['sensitive'], 2)
        self.assertEqual({w['path'] for w in report['warnings']},
                         {'secrets/nested/config.json', '.env.d/settings.py'})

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


    def test_budget_prioritizes_manifests(self):
        self.put('package.json', 'x' * 12)
        self.put('README.md', 'x' * 8)
        self.put('src/a.py', 'x' * 4)
        self.put('src/large.py', 'x' * 80)
        plan = inspect(self.root, budget=5)['budget_plan']
        self.assertEqual([f['path'] for f in plan['selected']], ['package.json', 'README.md'])
        self.assertEqual(plan['estimated_tokens'], 5)
        self.assertEqual(plan['remaining'], 0)
        self.assertEqual(plan['omitted_files'], 2)

    def test_budget_limit_and_oversized_manifest(self):
        self.put('package.json', 'x' * 100)
        self.put('a.py', 'x' * 4)
        self.put('b.py', 'x' * 8)
        plan = inspect(self.root, limit=1, budget=10)['budget_plan']
        self.assertEqual([f['path'] for f in plan['selected']], ['a.py'])
        self.assertEqual(plan['remaining'], 9)

    def test_custom_exclusions(self):
        self.put('generated/nested/a.py', 'x')
        self.put('a.json', '{}')
        self.put('keep.py', 'x')
        report = inspect(self.root, exclude=['generated/*', '*.json'])
        self.assertEqual(report['files'], 1)
        self.assertEqual(report['skipped']['custom-excluded'], 2)

    def test_invalid_budget(self):
        for value in (0, -1, 100000001, 1.5):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    inspect(self.root, budget=value)

    def test_budget_cli_and_markdown(self):
        self.put('a.py', 'x' * 4)
        self.put('b.py', 'x' * 8)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main([str(self.root), '--budget', '2', '--exclude', 'b.py', '--json']), 0)
        report = json.loads(out.getvalue())
        self.assertEqual(report['budget_plan']['estimated_tokens'], 1)
        self.assertIn('## Suggested starter files', markdown(report))

    def test_tokenizer_budget_and_fallback(self):
        self.put('a.py', 'one two three')
        self.put('b.py', 'x' * (1024 * 1024 + 1))
        report = inspect(self.root, budget=3, token_counter=lambda text: len(text.split()))
        self.assertEqual(report['token_counting']['tokenized_files'], 1)
        self.assertEqual(report['token_counting']['fallback_files'], 1)
        self.assertEqual(report['budget_plan']['selected'][0]['path'], 'a.py')
        self.assertEqual(report['budget_plan']['estimated_tokens'], 3)

    def test_tokenizer_never_reads_excluded_sensitive_file(self):
        self.put('.env.local', 'example-value')
        self.put('keep.py', 'hello')
        seen = []
        inspect(self.root, token_counter=lambda text: seen.append(text) or 1)
        self.assertEqual(seen, ['hello'])

    def test_claude_report(self):
        self.put('a.py', 'x')
        report = inspect(self.root)
        self.assertIn('Claude Code workflow', markdown(report, 'claude'))
        self.assertNotIn('Claude Code workflow', markdown(report))

    def test_local_tokenizer_integration(self):
        try:
            from tokenizers import Tokenizer
            from tokenizers.models import WordLevel
            from tokenizers.pre_tokenizers import Whitespace
        except ImportError:
            self.skipTest('Optional tokenizers package unavailable')
        tokenizer = Tokenizer(WordLevel({'[UNK]': 0, 'hello': 1, 'world': 2}, unk_token='[UNK]'))
        tokenizer.pre_tokenizer = Whitespace()
        tokenizer.enable_truncation(max_length=1)
        tokenizer.save(str(self.root / 'tokenizer.json'))
        counter = load_token_counter(self.root / 'tokenizer.json')
        self.assertEqual(counter('hello world'), 2)

if __name__ == '__main__':
    unittest.main()
