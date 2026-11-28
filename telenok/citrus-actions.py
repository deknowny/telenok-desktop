"""Telenok Desktop builds as Citrus runs them (.citrus/desktop.ci): GitHub Actions does the build, this waits for it.

  citrus-actions.py build <workflow> <artifact>
      dispatch <workflow> (telenok-linux.yml, telenok-win.yml) on the branch whose tip is HEAD, follow the run of
      exactly this commit to its end (fails with it), download <artifact> into telenok/out/citrus/<artifact>/ and
      check its sha256 sums. A run of this commit that already passed is reused instead of dispatching again.

The workflows are the repository's own (.github/workflows/telenok-*.yml, workflow_dispatch). The branch is
CITRUS_DESKTOP_REF, else the current branch; it must be pushed and its tip must be HEAD. Needs `gh` signed in.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

REPO = os.environ.get('TELENOK_DESKTOP_REPO', 'deknowny/telenok-desktop')


def fail(msg):
    print('FAIL', msg, flush=True)
    sys.exit(1)


def sh(*args, check=True):
    r = subprocess.run(list(args), capture_output=True, text=True)
    if check and r.returncode != 0:
        fail(' '.join(args[:4]) + ': ' + (r.stderr or r.stdout).strip()[-400:])
    return r.stdout.strip()


def runs(workflow, commit):
    out = sh('gh', 'run', 'list', '-R', REPO, '--workflow', workflow, '--commit', commit, '--limit', '20',
             '--json', 'databaseId,status,conclusion,createdAt')
    return json.loads(out or '[]')


def build(workflow, artifact):
    commit = sh('git', 'rev-parse', 'HEAD')
    ref = os.environ.get('CITRUS_DESKTOP_REF') or sh('git', 'rev-parse', '--abbrev-ref', 'HEAD')
    remote = sh('git', 'ls-remote', 'origin', 'refs/heads/' + ref).split()
    if not remote or remote[0] != commit:
        fail('origin/%s is not HEAD %s: push the branch (or set CITRUS_DESKTOP_REF)' % (ref, commit[:10]))
    passed = [r for r in runs(workflow, commit) if r['conclusion'] == 'success']
    if passed:
        run_id = passed[0]['databaseId']
        print('reusing passed run', run_id, flush=True)
    else:
        live = [r for r in runs(workflow, commit) if r['status'] != 'completed']
        if live:
            run_id = live[0]['databaseId']
        else:
            before = {r['databaseId'] for r in runs(workflow, commit)}
            sh('gh', 'workflow', 'run', workflow, '-R', REPO, '--ref', ref)
            run_id = None
            for _ in range(60):
                new = [r for r in runs(workflow, commit) if r['databaseId'] not in before]
                if new:
                    run_id = new[0]['databaseId']
                    break
                time.sleep(5)
            if run_id is None:
                fail('the dispatched run of %s did not show up' % workflow)
        print('following run', run_id, 'https://github.com/%s/actions/runs/%s' % (REPO, run_id), flush=True)
        r = subprocess.run(['gh', 'run', 'watch', str(run_id), '-R', REPO, '--exit-status', '--interval', '60'],
                           stdout=subprocess.DEVNULL)
        if r.returncode != 0:
            fail('run %s of %s failed' % (run_id, workflow))
    out = os.path.join('telenok', 'out', 'citrus', artifact)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    sh('gh', 'run', 'download', str(run_id), '-R', REPO, '-n', artifact, '-D', out)
    sums = [f for f in os.listdir(out) if f.endswith('.sha256') or f == 'SHA256SUMS']
    if not sums:
        fail(artifact + ': no sha256 sums in the artifact')
    for f in sums:
        for line in open(os.path.join(out, f)):
            parts = line.split()
            if len(parts) < 2:
                continue
            want, name = parts[0], parts[-1].lstrip('*')
            h = hashlib.sha256()
            with open(os.path.join(out, name), 'rb') as data:
                for chunk in iter(lambda: data.read(1 << 20), b''):
                    h.update(chunk)
            if h.hexdigest() != want:
                fail(name + ': sha256 does not match')
            print('ok', name, want[:16])
    with open(os.path.join(out, 'commit'), 'w') as f:
        f.write(commit + '\n')
    print(artifact, 'of', commit[:10], 'in', out)


if __name__ == '__main__':
    if len(sys.argv) != 4 or sys.argv[1] != 'build':
        fail('usage: citrus-actions.py build <workflow> <artifact>')
    build(sys.argv[2], sys.argv[3])
