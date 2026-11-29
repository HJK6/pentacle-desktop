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

DEADLINE = "        if time.monotonic() >= deadline:\n            raise ReleaseError('service rollback not verified')\n        time.sleep(0.2)\n"

CONTROLS = {
    'job_verify_deadline': ([(RELEASE, "            raise ReleaseError('service rollback not verified')\n", "            return result  # mutation: accept persistent presence\n")],
        py('test_rollback_job_verify_deadline_fails_closed'), ['persistent presence must fail job_verify']),
    'job_verify_foreign': ([(RELEASE, "        if 'path = ' + str(config['plist']) not in lines or program not in lines:\n            raise ReleaseError('service ownership verification failed')\n",
                             "        pass  # mutation: skip descriptor ownership\n")],
        py('test_rollback_job_verify_foreign_descriptor_fails_closed'), ["'job_verify failed: service ownership verification failed' not found in"]),
    'job_verify_second_bootout': ([(RELEASE, DEADLINE, DEADLINE.replace("        time.sleep(0.2)\n",
                                    "        run_capture([config['launchctl'], 'bootout', f\"gui/{os.getuid()}/{config['label']}\"])  # mutation: repeat removal\n        time.sleep(0.2)\n"))],
        py('test_rollback_waits_for_exiting_job_without_second_bootout'), ['rollback must not issue a second bootout']),
    'daemon_snapshot_binding': ([(PROBE, "current.runtime_sha === baseline.runtime_sha && snapshot?.runtime_sha === baseline.runtime_sha", "current.runtime_sha === baseline.runtime_sha")],
        js('post readback checks every surface'), ['unrelated desktop snapshot must fail daemonIdentity']),
    'daemon_before_binding': ([(PROBE, "current.runtime_sha === baseline.runtime_sha && snapshot?.runtime_sha === baseline.runtime_sha", "snapshot?.runtime_sha === current.runtime_sha")],
        js('post readback checks every surface'), ['drifted serving runtime must fail daemonIdentity']),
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
