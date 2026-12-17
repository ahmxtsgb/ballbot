# Shared access to the local clone of branch `stats` (/srv/statsrepo): one lock, sync to GitHub, commit + push with retry.
# Used by stats_push.py (daily numbers) and control_agent.py (remote control), so they never write at the same time.
import os, fcntl, subprocess, time

REPO = os.environ.get('STATS_REPO', '/srv/statsrepo')
LOCKF = os.environ.get('STATS_LOCK', '/srv/statsrepo.lock')


def g(*a):
    return subprocess.run(['git', '-C', REPO] + list(a), capture_output=True, text=True)


class lock:
    def __enter__(self):
        self.f = open(LOCKF, 'w'); fcntl.flock(self.f, fcntl.LOCK_EX); return self
    def __exit__(self, *a):
        fcntl.flock(self.f, fcntl.LOCK_UN); self.f.close()


def fetch():
    # explicit refspec: the server's clone is shallow + single-branch (main), so a plain `fetch origin stats`
    # would NOT update origin/stats and Claude's queue entries would never arrive
    return g('fetch', '-q', 'origin', '+refs/heads/stats:refs/remotes/origin/stats')


def sync():
    """local branch = GitHub's branch stats (new queue entries / analyses from Claude arrive here)"""
    r = fetch()
    if r.returncode == 0: g('reset', '-q', '--hard', 'origin/stats')
    return r.returncode == 0


def commit_push(msg):
    g('add', '-A')
    c = g('-c', 'user.name=server', '-c', 'user.email=server@localhost', 'commit', '-qm', msg)
    if 'nothing to commit' in (c.stdout + c.stderr) or 'nothing added' in (c.stdout + c.stderr): return True, ''
    err = ''
    for i in range(4):
        r = g('push', '-q', 'origin', 'HEAD:stats')
        if r.returncode == 0: return True, ''
        err = r.stderr.strip()
        if 'read only' in err or 'denied' in err.lower() or 'not allowed' in err.lower(): return False, err
        fetch()                                                    # someone (Claude) pushed meanwhile -> put ours on top
        if g('rebase', '-q', 'origin/stats').returncode != 0: g('rebase', '--abort'); return False, 'rebase-Konflikt'
        time.sleep(3)
    return False, err
