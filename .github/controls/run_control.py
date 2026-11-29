#!/usr/bin/env python3
"""Apply one mutation to a disposable checkout and prove its control fails at the named assertion.

mutate <control>   apply the mutation, run the control, print the verdict, exit 1 (RED) unless it survives
receipt <control>  run the same control unmutated on the same runner; exit 0 only if it passes
check              verify every mutation matches exactly once (reads files only)
"""
import subprocess, sys
from pathlib import Path

RELEASE = 'scripts/desktop-release.py'
PROBE = 'scripts/desktop-probe.cjs'

def py(test):
    return ['python3', 'scripts/desktop-release-test.py', 'ReleaseRehearsal.' + test]

def js(pattern):
    return ['node', '--test', '--test-reporter=spec', '--test-name-pattern=' + pattern, 'scripts/desktop-probe.test.cjs']

SKIP_CHECKER = (RELEASE, "def continuity_after_cleanup(config_path, config, release_sha):\n    try:",
                "def continuity_after_cleanup(config_path, config, release_sha):\n    return 'continuity_unproven'  # mutation: skip checker\n    try:")
DROP_STDERR_FORWARD = (PROBE, "forwardStderr ? 'inherit' : 'pipe'", "'pipe'")
DROP_DISCONNECTED = (PROBE, "  if (snapshot?.connected === false) throw new ObservedContinuityFailure('current daemon disconnected', 'daemonConnected');\n", "")
DROP_EMPTY_TABLES = (PROBE, "  if (publicationsEmpty(publications)) throw new ObservedContinuityFailure('current service publication absent', 'publication');\n", "")
LOSS_E2E = "self.assertEqual(result.returncode,1,result.stderr);self.assertIn('continuity failed',result.stderr)"

CONTROLS = {
    'desktop_readback': ([(RELEASE, "    rollback_step('desktop_readback', readback)", "    pass  # mutation: omit readback")],
        py('test_desktop_readback_fault_is_named_and_logged'), ['self.assertNotEqual(result.returncode, 0)']),
    'state_remove': ([(RELEASE, "    rollback_step('state_remove', lambda: state_file.unlink())", "    pass  # mutation: omit state removal")],
        py('test_state_removal_fault_is_named_and_logged'), ['self.assertNotEqual(result.returncode,0)']),
    'plist_restore': ([(RELEASE, "        if plist.is_symlink() or not plist.is_file() or hashlib.sha256(plist.read_bytes()).hexdigest() != old.get('plist_sha256'):\n            raise ReleaseError('previous service plist restoration not verified')\n",
                        "        pass  # mutation: omit plist readback\n")],
        py('test_upgrade_plist_restore_noop_is_named_and_logged'), ["'plist_restore' not found in"]),
    'real_checker': ([SKIP_CHECKER],
        py('test_release_started_real_checker_uses_controlled_observations'), ['self.assertEqual(result.returncode,0,result.stderr)']),
    'checker_stderr': ([(RELEASE, "        journal(_rollback_step_name, result.returncode, result.stderr.decode(errors='replace'))", "        pass  # mutation: discard command stderr")],
        py('test_continuity_subprocess_stderr_is_journaled'), ["'fixture-nested-stderr' in row.get('stderr','')"]),
    'absent_113_success': ([SKIP_CHECKER],
        py('test_rollback_113_with_absent_job_finishes_desktop_cleanup'), ['self.assertEqual(result.returncode, 0, result.stderr)']),
    'journal_continuity': ([(RELEASE, "    except JournalError:\n        raise\n", "")],
        py('test_journal_append_failure_during_continuity_fails_the_step'), [LOSS_E2E]),
    'stderr_success_unit': ([DROP_STDERR_FORWARD],
        js('continuity forwards stderr from a successful nested command'), ['nested-success-stderr']),
    'stderr_failure_unit': ([(PROBE, "forwardStderr ? 'inherit' : 'pipe'", "'ignore'")],
        js('continuity command preserves nested stderr'), ['nested-failure-stderr']),
    'stderr_success_e2e': ([DROP_STDERR_FORWARD],
        py('test_continuity_successful_nested_command_stderr_is_journaled'), ["'fixture-nested-success-stderr' in row.get('stderr','')"]),
    'loss_disconnected_unit': ([DROP_DISCONNECTED],
        js('continuity separates observed loss'), ['loss-disconnected']),
    'loss_empty_tables_unit': ([DROP_EMPTY_TABLES],
        js('continuity separates observed loss'), ['loss-empty-tables']),
    'loss_disconnected_e2e': ([DROP_DISCONNECTED],
        py('test_observed_disconnected_daemon_fails_after_owned_cleanup'), [LOSS_E2E]),
    'loss_empty_tables_e2e': ([DROP_EMPTY_TABLES],
        py('test_observed_empty_publication_fails_after_owned_cleanup'), [LOSS_E2E]),
    'job_restore': ([(RELEASE, "            result = run_capture([config['launchctl'], 'bootstrap', f'gui/{os.getuid()}', str(plist)])\n            if result.returncode:\n                raise ReleaseError('service rollback failed')\n",
                      "            result = run_capture([config['launchctl'], 'bootstrap', f'gui/{os.getuid()}', str(plist)])\n            pass  # mutation: ignore restoration failure\n")],
        py('test_upgrade_job_restore_fault_is_named_and_logged'), ["'job_restore' not found in"]),
    'service_verify': ([(RELEASE, "    rollback_step('service_verify', lambda: verify_running(config, old))", "    rollback_step('service_verify', lambda: None)")],
        py('test_upgrade_service_verify_fault_is_named_and_logged'), ["'service_verify' not found in"]),
    'state_restore': ([(RELEASE, "    rollback_step('state_restore', lambda: save_state(state_file, old))", "    rollback_step('state_restore', lambda: None)")],
        py('test_upgrade_state_restore_fault_is_named_and_logged'), ['self.assertNotEqual(result.returncode,0)']),
}

def run(command):
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print(result.stdout)
    return result

def apply(name):
    edits = CONTROLS[name][0]
    for target, old, new in edits:
        source = Path(target).read_text()
        if source.count(old) != 1:
            print('MUTATION_NOT_APPLIED ' + name + ' ' + target + ' matches=' + str(source.count(old)))
            sys.exit(3)
        Path(target).write_text(source.replace(old, new))
    print('MUTATION_APPLIED ' + name + ' files=' + ','.join(sorted({target for target, _, _ in edits})))

def main():
    mode, name = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else None)
    if mode == 'check':
        bad = [(key, target) for key, (edits, _, _) in CONTROLS.items() for target, old, _ in edits if Path(target).read_text().count(old) != 1]
        print('controls=%d unmatched=%s' % (len(CONTROLS), bad))
        sys.exit(1 if bad else 0)
    command, expected = CONTROLS[name][1], CONTROLS[name][2]
    if mode == 'mutate':
        apply(name)
        result = run(command)
        if result.returncode == 0:
            print('MUTATION_SURVIVED ' + name)
        elif all(marker in result.stdout for marker in expected):
            print('RED_AT_NAMED_ASSERTION ' + name + ' marker=' + expected[0])
        else:
            print('RED_AT_UNEXPECTED_POINT ' + name)
        sys.exit(1)
    if mode == 'receipt':
        result = run(command)
        print(('GREEN_RECEIPT ' if result.returncode == 0 else 'GREEN_RECEIPT_FAILED ') + name)
        sys.exit(result.returncode)
    sys.exit(2)

main()
