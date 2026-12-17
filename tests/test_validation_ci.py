"""Offline CI contract tests, not native Windows/official-validator proof."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / '.github/workflows/validate.yml'


class ValidationCI(unittest.TestCase):
    def test_utf8_is_enabled_for_all_job_processes(self):
        text = WORKFLOW.read_text(encoding='utf-8')
        self.assertRegex(text, r"(?m)^    env:\n(?:      #[^\n]*\n)*      PYTHONUTF8: '1'$")
        local = (ROOT / 'validate-all.sh').read_text(encoding='utf-8')
        self.assertIn('export PYTHONUTF8=1', local)
        self.assertNotIn('skills-ref', local)
        env = dict(os.environ, PYTHONUTF8='1', LC_ALL='C')
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'SKILL.md'
            path.write_text('迁移上下文 🧭', encoding='utf-8')
            result = subprocess.run([sys.executable, '-c',
                'import pathlib,sys; assert sys.flags.utf8_mode == 1; '
                'assert pathlib.Path(sys.argv[1]).read_text() == "迁移上下文 🧭"',
                str(path)], env=env, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(os.name == 'posix' and shutil.which('bash'), 'Local validator requires Bash')
    def test_explicit_python_must_confirm_version_even_if_command_exits_zero(self):
        for candidate in ('true', '/no-such-python-for-validation-test'):
            with self.subTest(candidate=candidate):
                result = subprocess.run(
                    ['bash', 'validate-all.sh'],
                    cwd=ROOT,
                    env=dict(os.environ, PYTHON=candidate),
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, '')
                self.assertIn('PYTHON must identify a working Python 3.11+ interpreter', result.stderr)
                self.assertNotIn('Ran ', result.stderr)

    def test_each_validator_has_its_own_unconditional_step(self):
        text = WORKFLOW.read_text(encoding='utf-8')
        self.assertNotIn('skills-ref', text)
        self.assertNotIn('run: |', text)
        steps = [line.strip() for line in text.splitlines()]
        for command in (
            "python -B -m unittest discover -s tests -p 'test_*.py' -v",
            'python -B skills/agent-skills-setup/scripts/migrate_context.py --help',
            'python -B scripts/package_skill.py --output "${{ runner.temp }}/agent-skills-setup.zip"',
        ):
            self.assertEqual(steps.count(f'run: {command}'), 1, command)
        self.assertNotIn('continue-on-error:', text)
        self.assertNotIn('if: always()', text)

    def test_individual_commands_preserve_failure_exit_codes(self):
        shell = shutil.which('pwsh' if os.name == 'nt' else 'bash')
        self.assertIsNotNone(shell, 'The CI runner must provide its native workflow shell')
        command = f'"{sys.executable}" -c "import os, sys; sys.exit(int(os.environ[\'VALIDATOR_STATUS\']))"'
        with tempfile.TemporaryDirectory() as temp:
            for status in (0, 7):
                with self.subTest(status=status):
                    env = dict(os.environ, VALIDATOR_STATUS=str(status))
                    if os.name == 'nt':
                        script = Path(temp) / 'step.ps1'
                        script.write_text(
                            '$ErrorActionPreference = \'stop\'\n& ' + command + '\n'
                            'if (Test-Path -LiteralPath variable:LASTEXITCODE) '
                            '{ exit $LASTEXITCODE }\n', encoding='utf-8')
                        argv = [shell, '-NoLogo', '-NoProfile', '-NonInteractive',
                                '-ExecutionPolicy', 'Bypass', '-File', str(script)]
                    else:
                        argv = [shell, '--noprofile', '--norc', '-e', '-c', command]
                    result = subprocess.run(argv, env=env, capture_output=True, timeout=30)
                    self.assertEqual(result.returncode, status, result.stderr)
