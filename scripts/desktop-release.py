#!/usr/bin/env python3
"""Draft desktop release and put-back; not yet approved for live use."""
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import sys
import time
from urllib.parse import urlsplit

class ReleaseError(Exception):
    pass

class JournalError(ReleaseError):
    pass

# Seconds an owned job may take to finish exiting after a permitted bootout.
JOB_EXIT_SECONDS = 15

REQUIRED = ('release_root', 'plist', 'label', 'bind', 'port', 'https_port',
            'identity', 'allowed_login', 'origin', 'profile', 'credential',
            'launchctl', 'tailscale', 'lsof', 'npm', 'node')

def read_private_input(path, *, content=False):
    path = Path(path)
    if not path.is_absolute():
        raise ReleaseError('private input unavailable')
    try:
        for parent in path.parents:
            if parent.is_symlink():
                raise ReleaseError('private input unavailable')
        parent_info = path.parent.stat()
        before = path.lstat()
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.getuid() or
                stat.S_IMODE(before.st_mode) != 0o600 or not stat.S_ISDIR(parent_info.st_mode) or
                parent_info.st_mode & 0o077 or (content and before.st_size > 1024 * 1024)):
            raise ReleaseError('private input unavailable')
        fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
        try:
            opened = os.fstat(fd)
            if (not stat.S_ISREG(opened.st_mode) or opened.st_uid != os.getuid() or
                    stat.S_IMODE(opened.st_mode) != 0o600 or (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino)):
                raise ReleaseError('private input unavailable')
            with os.fdopen(fd, 'rb', closefd=False) as source:
                data = source.read() if content else source.read(1)
            after = path.lstat()
            if (after.st_dev, after.st_ino) != (opened.st_dev, opened.st_ino):
                raise ReleaseError('private input unavailable')
            return data
        finally:
            os.close(fd)
    except (OSError, ValueError):
        raise ReleaseError('private input unavailable') from None

def acquire_config_lock(path):
    import fcntl
    path = Path(path)
    read_private_input(path, content=True)
    before, parent = path.lstat(), path.parent.lstat()
    fd = os.open(path.parent, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0) | getattr(os, 'O_NOFOLLOW', 0))
    try:
        opened = os.fstat(fd)
        if (not stat.S_ISDIR(opened.st_mode) or opened.st_uid != os.getuid() or opened.st_mode & 0o077 or
                (opened.st_dev, opened.st_ino) != (parent.st_dev, parent.st_ino)):
            raise ReleaseError('private input unavailable')
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ReleaseError('release operation already running') from None
        after, parent_after = path.lstat(), path.parent.lstat()
        if ((after.st_dev, after.st_ino) != (before.st_dev, before.st_ino) or
                (parent_after.st_dev, parent_after.st_ino) != (opened.st_dev, opened.st_ino)):
            raise ReleaseError('private input unavailable')
        return fd
    except Exception:
        os.close(fd)
        raise

def load_config(path, *, for_rollback=False):
    path = Path(path)
    parent = path.parent
    if parent.is_symlink():
        raise ReleaseError('private config parent is not private')
    parent_info = parent.stat()
    if not stat.S_ISDIR(parent_info.st_mode) or parent_info.st_uid != os.getuid() or parent_info.st_mode & 0o077:
        raise ReleaseError('private config parent is not private')
    if path.is_symlink():
        raise ReleaseError('private config must be a private regular file')
    info = path.stat()
    mode = info.st_mode
    if not stat.S_ISREG(mode) or info.st_uid != os.getuid() or mode & 0o077:
        raise ReleaseError('private config must be a private regular file')
    config = json.loads(read_private_input(path, content=True))
    if any(key not in config for key in REQUIRED):
        raise ReleaseError('private config is incomplete')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', config['label']):
        raise ReleaseError('invalid service label')
    try:
        loopback = ipaddress.ip_address(config['bind']).is_loopback
    except ValueError:
        raise ReleaseError('invalid listener') from None
    if not loopback:
        raise ReleaseError('listener must be loopback')
    if (type(config['port']) is not int or type(config['https_port']) is not int
            or not (1 <= config['port'] <= 65535 and 1 <= config['https_port'] <= 65535)):
        raise ReleaseError('invalid configured port')
    origin = urlsplit(config['origin'])
    if (config['identity'] != 'tailscale' or not config['allowed_login'] or origin.scheme != 'https'
            or not origin.hostname or origin.username or origin.password or origin.path not in ('', '/')
            or origin.query or origin.fragment or (origin.port or 443) != config['https_port']):
        raise ReleaseError('identity configuration is incomplete')
    for name in ('release_root', 'plist', 'profile', 'credential', 'launchctl', 'tailscale', 'lsof', 'npm', 'node'):
        if not Path(config[name]).is_absolute():
            raise ReleaseError('deployment paths must be absolute')
    if for_rollback:
        return config, None
    read_private_input(config['credential'])
    profile_bytes = read_private_input(config['profile'], content=True)
    source = profile_bytes.decode('utf8')
    prefix = 'module.exports = '
    if not source.startswith(prefix) or not source.endswith(';\n'):
        raise ReleaseError('private profile unavailable')
    profile = json.loads(source[len(prefix):-2])
    stream = profile.get('chatStream', {})
    token_path = stream.get('tokenPath') if isinstance(stream, dict) else None
    if (not isinstance(token_path, str) or not Path(token_path).is_absolute() or
            Path(token_path).resolve() != Path(config['credential']).resolve() or stream.get('token')):
        raise ReleaseError('profile credential mismatch')
    read_private_input(token_path)
    daemon = urlsplit(stream.get('url', ''))
    if daemon.scheme not in ('ws', 'wss') or not daemon.hostname or daemon.username or daemon.password:
        raise ReleaseError('profile daemon endpoint unavailable')
    roles = profile.get('dashboards', {})
    roots = []
    for role in ('catalogRoot', 'designLibraryRoot'):
        value = roles.get(role)
        if not isinstance(value, str) or not Path(value).is_absolute():
            raise ReleaseError('private data root unavailable')
        root = Path(value).resolve(strict=True)
        if not root.is_dir() or not os.access(root, os.R_OK | os.X_OK):
            raise ReleaseError('private data root unavailable')
        roots.append(root)
    destinations = [Path(config['release_root']).resolve(), Path(config['plist']).resolve(),
                    (path.parent/'.desktop-release-state.json').resolve()]
    for root in roots:
        if any(destination.is_relative_to(root) or root.is_relative_to(destination) for destination in destinations):
            raise ReleaseError('deployment overlaps a data root')
    return config, __import__('hashlib').sha256(profile_bytes).hexdigest()

_rollback_journal_fd = None
_rollback_step_name = None

def open_rollback_journal(config_path):
    global _rollback_journal_fd
    if _rollback_journal_fd is not None:
        return
    parent = Path(config_path).parent
    path = parent / '.desktop-rollback-log.jsonl'
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        try:
            info = os.fstat(fd)
        except Exception:
            os.close(fd)
            raise
    except OSError:
        raise ReleaseError('journal_open failed') from None
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1:
        os.close(fd)
        raise ReleaseError('journal_open failed: rollback journal unavailable')
    _rollback_journal_fd = fd

def journal(step, exit_status, stderr='', **fields):
    if _rollback_journal_fd is None:
        raise JournalError('rollback journal unavailable')
    row = {'step': step, 'exit_status': exit_status, 'stderr': stderr, **fields}
    data = memoryview((json.dumps(row, sort_keys=True) + '\n').encode())
    try:
        while data:
            written = os.write(_rollback_journal_fd, data)
            if written <= 0:
                raise JournalError('rollback journal unavailable')
            data = data[written:]
        os.fsync(_rollback_journal_fd)
    except OSError:
        raise JournalError('rollback journal unavailable') from None

def rollback_step(name, function):
    global _rollback_step_name
    previous, _rollback_step_name = _rollback_step_name, name
    try:
        try:
            result = function()
        except Exception as error:
            try:
                journal(name, 1, str(error))
            except Exception:
                raise ReleaseError(name + ' failed: journal unavailable') from None
            detail = ': ' + str(error) if isinstance(error, ReleaseError) else ''
            raise ReleaseError(name + ' failed' + detail) from None
        try:
            journal(name, 0)
        except Exception:
            raise ReleaseError(name + ' failed: journal unavailable') from None
        return result
    finally:
        _rollback_step_name = previous

def run_capture(argv, **kwargs):
    try:
        result = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False, **kwargs)
    except subprocess.TimeoutExpired as error:
        if _rollback_step_name is not None:
            stderr = error.stderr or b''
            journal(_rollback_step_name, 124, stderr.decode(errors='replace') if isinstance(stderr, bytes) else str(stderr))
        raise
    except OSError as error:
        if _rollback_step_name is not None:
            journal(_rollback_step_name, 1, str(error))
        raise
    if _rollback_step_name is not None:
        journal(_rollback_step_name, result.returncode, result.stderr.decode(errors='replace'))
    return result

def empty_slots(config):
    plist = Path(config['plist'])
    if plist.exists() or plist.is_symlink():
        raise ReleaseError('existing release or service file requires ownership verification')
    job = run_capture([config['launchctl'], 'print', f"gui/{os.getuid()}/{config['label']}"])
    if job.returncode != 113:
        raise ReleaseError('service absent state not proven')
    status = publication_state(config)
    if (str(config['https_port']) in status['TCP'] or
            any(key.endswith(':' + str(config['https_port'])) for key in status['Web'])):
        raise ReleaseError('publication port occupied')
    if listener_pids(config):
        raise ReleaseError('listener port occupied')
    with socket.socket(socket.AF_INET6 if ':' in config['bind'] else socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((config['bind'], config['port']))

def preflight(config):
    # First-release collision checks; upgrades require a separately verified owner.
    plist, root = Path(config['plist']), Path(config['release_root'])
    if not plist.parent.is_dir() or not root.parent.is_dir():
        raise ReleaseError('deployment parent missing')
    if root.exists() or root.is_symlink():
        raise ReleaseError('existing release or service file requires ownership verification')
    empty_slots(config)

def proxy_target(config):
    bind = config['bind']
    if ':' in bind:
        bind = '[' + bind + ']'
    return f"http://{bind}:{config['port']}"

def publication_state(config):
    result = run_capture([config['tailscale'], 'serve', 'status', '--json'])
    if result.returncode:
        raise ReleaseError('publication state unavailable')
    current = json.loads(result.stdout)
    if not isinstance(current, dict) or not isinstance(current.get('TCP'), dict) or not isinstance(current.get('Web'), dict):
        raise ReleaseError('publication state malformed')
    return current

def owned_mapping(config, current):
    port = str(config['https_port'])
    origin = urlsplit(config['origin'])
    authority = origin.netloc if origin.port else origin.netloc + ':443'
    matching = {key: value for key, value in current['Web'].items()
                if key == authority or key.endswith(':' + port)}
    if port not in current['TCP']:
        if matching:
            raise ReleaseError('publication state inconsistent')
        return False
    expected = {authority: {'Handlers': {'/': {'Proxy': proxy_target(config)}}}}
    if current['TCP'][port] != {'HTTPS': True} or matching != expected:
        raise ReleaseError('publication ownership verification failed')
    return True

def owned_job(config, state):
    plist = Path(config['plist'])
    job = run_capture([config['launchctl'], 'print', f"gui/{os.getuid()}/{config['label']}"])
    if job.returncode == 113:
        return None
    if job.returncode:
        raise ReleaseError('service state unavailable')
    release = Path(config['release_root'])/state['sha']/'app'
    lines = [line.strip() for line in job.stdout.decode(errors='replace').splitlines()]
    if not plist.exists() or 'path = ' + str(plist) not in lines or str(release/'server/index.js') not in lines:
        raise ReleaseError('service ownership verification failed')
    pids = [int(line.split(' = ')[1]) for line in lines if re.fullmatch(r'pid = [1-9][0-9]*', line)]
    if len(pids) > 1:
        raise ReleaseError('service identity ambiguous')
    return pids[0] if pids else 0

def profile_fingerprint(config):
    import hashlib
    return hashlib.sha256(read_private_input(config['profile'], content=True)).hexdigest()

def config_fingerprint(config):
    import hashlib
    return hashlib.sha256(json.dumps(config, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

def state_path(config_path):
    return Path(config_path).parent / '.desktop-release-state.json'

def read_state(path):
    path = Path(path)
    if path.is_symlink():
        raise ReleaseError('release state is not private')
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ReleaseError('release state is not private')
    return json.loads(path.read_text())

def save_state(path, state):
    import tempfile
    fd, temporary = tempfile.mkstemp(prefix='.desktop-state-', dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'w') as out:
            json.dump(state, out, sort_keys=True)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

def verify_release_links(directory):
    root = Path(directory).resolve()
    links = {}
    for base, dirs, files in os.walk(root, followlinks=False):
        for name in dirs + files:
            item = Path(base)/name
            info = item.lstat()
            if stat.S_ISLNK(info.st_mode):
                if not item.resolve(strict=True).is_relative_to(root):
                    raise ReleaseError('external release symlink refused')
            elif stat.S_ISREG(info.st_mode):
                key = (info.st_dev, info.st_ino)
                count, expected = links.get(key, (0, info.st_nlink))
                if expected != info.st_nlink:
                    raise ReleaseError('release links changed')
                links[key] = (count + 1, expected)
            elif not stat.S_ISDIR(info.st_mode):
                raise ReleaseError('unsupported release file')
    if any(count != expected for count, expected in links.values()):
        raise ReleaseError('external hard-linked release file refused')

def freeze_release(directory):
    directory = Path(directory)
    verify_release_links(directory)
    for base, dirs, files in os.walk(directory, topdown=False, followlinks=False):
        for name in files + dirs:
            item = Path(base)/name
            if not item.is_symlink():
                info = item.stat()
                if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
                    raise ReleaseError('unsupported release file')
                item.chmod(info.st_mode & ~0o222)
    directory.chmod(directory.stat().st_mode & ~0o222)

def make_owned_tree_removable(directory):
    directory = Path(directory)
    for base, dirs, _ in os.walk(directory, topdown=True, followlinks=False):
        current = Path(base)
        current.chmod(current.stat().st_mode | 0o700)
        for name in dirs:
            child = current/name
            if not child.is_symlink():
                child.chmod(child.stat().st_mode | 0o700)

def release_digest(directory):
    import hashlib
    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise ReleaseError('release tree unavailable')
    verify_release_links(root)
    digest = hashlib.sha256()
    for base, dirs, files in os.walk(root, followlinks=False):
        dirs.sort()
        files.sort()
        for name in dirs + files:
            item = Path(base)/name
            rel = item.relative_to(root).as_posix().encode()
            info = item.lstat()
            digest.update(len(rel).to_bytes(4, 'big') + rel)
            digest.update(stat.S_IMODE(info.st_mode).to_bytes(4, 'big'))
            if stat.S_ISLNK(info.st_mode):
                target = os.readlink(item).encode()
                if not item.resolve(strict=True).is_relative_to(root.resolve()):
                    raise ReleaseError('external release symlink refused')
                digest.update(b'L' + len(target).to_bytes(4, 'big') + target)
            elif stat.S_ISDIR(info.st_mode):
                digest.update(b'D')
            elif stat.S_ISREG(info.st_mode):
                digest.update(b'F')
                inner = hashlib.sha256()
                with item.open('rb') as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                        inner.update(chunk)
                digest.update(inner.digest())
            else:
                raise ReleaseError('unsupported release file')
    return digest.hexdigest()

def build_release(config_path, config, repo, sha, release):
    import io
    import plistlib
    import tarfile
    import tempfile
    kind = run_capture(['git', '-C', repo, 'cat-file', '-t', sha])
    if kind.returncode or kind.stdout.strip() != b'commit':
        raise ReleaseError('release commit unavailable')
    archive = subprocess.run(['git', '-C', repo, 'archive', sha], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(release, filter='data')
    (release/'build-sha.txt').write_text(sha+'\n')
    with tempfile.TemporaryDirectory(prefix='.build-', dir=release.parent.parent) as tmp:
        build_home, build_tmp = Path(tmp)/'home', Path(tmp)/'tmp'
        build_home.mkdir(mode=0o700)
        build_tmp.mkdir(mode=0o700)
        env = {'PATH': os.environ.get('PATH', ''), 'HOME': str(build_home), 'TMPDIR': str(build_tmp),
               'GIT_CEILING_DIRECTORIES': str(release.parent.parent)}
        for arguments in (['ci', '--ignore-scripts'], ['rebuild', 'node-pty'], ['run', 'build:web']):
            subprocess.run([config['npm'], *arguments], cwd=release, env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    dist = release/'renderer/dist/web'
    if dist.is_symlink() or not dist.is_dir():
        raise ReleaseError('build output missing')
    manifest = {}
    for item in sorted(dist.rglob('*')):
        if item.is_symlink():
            raise ReleaseError('symlink in build output')
        info = item.stat()
        if stat.S_ISREG(info.st_mode):
            manifest[item.relative_to(dist).as_posix()] = __import__('hashlib').sha256(item.read_bytes()).hexdigest()
        elif not stat.S_ISDIR(info.st_mode):
            raise ReleaseError('unsupported build output')
    if 'next/index.html' not in manifest:
        raise ReleaseError('build entry missing')
    manifest_path = release.parent/'asset-manifest.json'
    manifest_path.write_text(json.dumps(manifest, sort_keys=True, separators=(',', ':')))
    freeze_release(release.parent)
    plist = {'Label': config['label'], 'ProgramArguments': [config['node'], str(release/'server/index.js')],
             'WorkingDirectory': str(release), 'RunAtLoad': True,
             'EnvironmentVariables': {'PENTACLE_DESKTOP_CONFIG': str(Path(config_path).resolve())}}
    return plistlib.dumps(plist)

def install_first(config_path, config, repo, sha, expected_profile):
    if not re.fullmatch(r'[0-9a-f]{40}', sha):
        raise ReleaseError('invalid commit')
    preflight(config)
    if profile_fingerprint(config) != expected_profile:
        raise ReleaseError('private profile changed before install')
    state_file = state_path(config_path)
    if state_file.exists() or state_file.is_symlink():
        raise ReleaseError('existing state requires ownership verification')
    root = Path(config['release_root'])
    release = root / sha / 'app'
    state = {'sha': sha, 'phase': 'prepared', 'config_sha256': config_fingerprint(config),
             'profile_sha256': expected_profile, 'plist_preimage': None, 'publication_preimage': None}
    save_state(state_file, state)
    try:
        root.mkdir(mode=0o700)
        state['root_inode'] = str(root.stat().st_ino)
        save_state(state_file, state)
        release.mkdir(parents=True)
        state['release_inode'] = str(release.parent.stat().st_ino)
        state['phase'] = 'building'
        save_state(state_file, state)
        plist_bytes = build_release(config_path, config, repo, sha, release)
        state['release_inode'] = str(release.parent.stat().st_ino)
        state['release_digest'] = release_digest(release.parent)
        state['plist_sha256'] = __import__('hashlib').sha256(plist_bytes).hexdigest()
        if profile_fingerprint(config) != state['profile_sha256']:
            raise ReleaseError('private profile changed during build')
        empty_slots(config)
        state['phase'] = 'service_pending'
        save_state(state_file, state)
        descriptor = os.open(config['plist'], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'wb') as out:
            out.write(plist_bytes)
        service = run_capture([config['launchctl'], 'bootstrap', f'gui/{os.getuid()}', config['plist']])
        if service.returncode:
            raise ReleaseError('service activation failed')
        state['phase'] = 'publication_pending'
        save_state(state_file, state)
        target = proxy_target(config)
        publication = run_capture([config['tailscale'], 'serve', '--bg', f"--https={config['https_port']}", target])
        if publication.returncode:
            raise ReleaseError('publication failed')
        verify_running(config, state)
        state['phase'] = 'active'
        save_state(state_file, state)
    except Exception:
        rollback_first(config_path, config)
        raise

def rollback_first(config_path, config):
    import hashlib
    import shutil
    open_rollback_journal(config_path)
    state_file = state_path(config_path)
    state = rollback_step('state', lambda: read_state(state_file))
    rollback_step('transaction', lambda: journal('transaction', 0, state_sha256=__import__('hashlib').sha256(state_file.read_bytes()).hexdigest(), release_sha=state.get('sha')))
    plist, root = Path(config['plist']), Path(config['release_root'])
    def ownership():
        if state.get('config_sha256') != config_fingerprint(config):
            raise ReleaseError('configuration changed since installation')
        if plist.is_symlink() or (plist.exists() and hashlib.sha256(plist.read_bytes()).hexdigest() != state.get('plist_sha256')):
            raise ReleaseError('service ownership verification failed')
        if root.is_symlink() or (root.exists() and (not root.is_dir() or str(root.stat().st_ino) != state.get('root_inode'))):
            raise ReleaseError('release ownership verification failed')
        if root.exists():
            release = root/state['sha']
            if ([item.name for item in root.iterdir()] != [state['sha']] or release.is_symlink() or
                    not release.is_dir() or str(release.stat().st_ino) != state.get('release_inode') or
                    (state.get('release_digest') is None and state.get('phase') != 'building') or
                    (state.get('release_digest') is not None and release_digest(release) != state['release_digest'])):
                raise ReleaseError('release tree verification failed')
    rollback_step('ownership', ownership)
    current = rollback_step('publication_status', lambda: publication_state(config))
    has_mapping = rollback_step('publication_ownership', lambda: owned_mapping(config, current))
    pid = rollback_step('job_status', lambda: owned_job(config, state))
    rollback_step('listener_ownership', lambda: ensure_listener_owned(config, pid))
    port = str(config['https_port'])
    if has_mapping:
        def remove_publication():
            result = run_capture([config['tailscale'], 'serve', f'--https={port}', 'off'])
            if result.returncode:
                raise ReleaseError('publication rollback failed')
        rollback_step('publication_remove', remove_publication)
        def verify_publication():
            result = run_capture([config['tailscale'], 'serve', 'status', '--json'])
            if result.returncode or port in json.loads(result.stdout).get('TCP', {}):
                raise ReleaseError('publication rollback not verified')
        rollback_step('publication_verify', verify_publication)
    if pid is not None:
        def remove_job():
            result = run_capture([config['launchctl'], 'bootout', f'gui/{os.getuid()}/{config["label"]}'])
            deadline = time.monotonic() + JOB_EXIT_SECONDS
            if result.returncode not in (0, 113):
                raise ReleaseError('service rollback failed')
            if result.returncode == 113 and print_job_within(config, deadline).returncode != 113:
                raise ReleaseError('service still present')
            return deadline
        deadline = rollback_step('job_remove', remove_job)
        rollback_step('job_verify', lambda: wait_job_absent(config, str(root/state['sha']/'app/server/index.js'), deadline))
    rollback_step('listener_verify', lambda: wait_listener_absent(config))
    rollback_step('plist_remove', lambda: plist.unlink() if plist.exists() else None)
    def remove_release():
        if root.exists():
            make_owned_tree_removable(root)
            shutil.rmtree(root)
    rollback_step('release_remove', remove_release)
    def readback():
        current = publication_state(config)
        if (plist.exists() or root.exists() or owned_job(config, state) is not None or listener_pids(config) or
                str(config['https_port']) in current['TCP'] or
                any(key.endswith(':' + str(config['https_port'])) for key in current['Web'])):
            raise ReleaseError('desktop cleanup not verified')
    rollback_step('desktop_readback', readback)
    rollback_step('state_remove', lambda: state_file.unlink())

def listener_pids(config):
    result = run_capture([config['lsof'], '-nP', f"-iTCP:{config['port']}", '-sTCP:LISTEN', '-t'])
    if result.returncode == 1 and not result.stdout.strip():
        return []
    if result.returncode:
        raise ReleaseError('listener status unavailable')
    values = result.stdout.decode(errors='replace').split()
    if any(not re.fullmatch(r'[1-9][0-9]*', value) for value in values):
        raise ReleaseError('listener status malformed')
    return values

def ensure_listener_owned(config, pid):
    listeners = listener_pids(config)
    if listeners and (not pid or set(listeners) != {str(pid)}):
        raise ReleaseError('listener ownership verification failed')

def print_job_within(config, deadline, timed_out='service status read timed out'):
    # Each read gets only the remaining budget, and a status observed after expiry is never accepted.
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ReleaseError('service rollback not verified')
    try:
        result = run_capture([config['launchctl'], 'print', f"gui/{os.getuid()}/{config['label']}"], timeout=remaining)
    except subprocess.TimeoutExpired:
        raise ReleaseError(timed_out) from None
    if time.monotonic() >= deadline:
        raise ReleaseError('service rollback not verified')
    return result

def wait_job_absent(config, program, deadline):
    # A successful bootout can return while the owned job is still exiting; poll read-only, never boot out again.
    timed_out = 'service status read timed out'
    while True:
        result = print_job_within(config, deadline, timed_out)
        if result.returncode == 113:
            return result
        if result.returncode:
            raise ReleaseError('service state unavailable')
        lines = [line.strip() for line in result.stdout.decode(errors='replace').splitlines()]
        if 'path = ' + str(config['plist']) not in lines or program not in lines:
            raise ReleaseError('service ownership verification failed')
        # Once the owned job has been seen still present, a read the deadline cuts off means the job outlived it.
        timed_out = 'service rollback not verified'
        time.sleep(max(0, min(0.2, deadline - time.monotonic())))

def wait_listener_absent(config):
    deadline = time.monotonic() + 15
    while True:
        listeners = listener_pids(config)
        available = False
        try:
            with socket.socket(socket.AF_INET6 if ':' in config['bind'] else socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.bind((config['bind'], config['port']))
                available = True
        except OSError:
            pass
        if not listeners and available:
            return
        if time.monotonic() >= deadline:
            raise ReleaseError('listener rollback not verified')
        time.sleep(0.2)

def verify_running(config, state):
    if not owned_mapping(config, publication_state(config)):
        raise ReleaseError('publication activation not verified')
    deadline = time.monotonic() + 30
    while True:
        pid = owned_job(config, state)
        listeners = listener_pids(config)
        if pid and listeners and set(listeners) == {str(pid)}:
            return
        if listeners and (not pid or set(listeners) != {str(pid)}):
            raise ReleaseError('listener identity not verified')
        if time.monotonic() >= deadline:
            raise ReleaseError('service activation not verified')
        time.sleep(0.2)

def replace_plist(path, content, mode):
    import tempfile
    fd, temporary = tempfile.mkstemp(prefix='.desktop-plist-', dir=path.parent)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, 'wb') as output:
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

def install_upgrade(config_path, config, repo, sha, expected_profile):
    import base64
    import hashlib
    if not re.fullmatch(r'[0-9a-f]{40}', sha):
        raise ReleaseError('invalid commit')
    state_file = state_path(config_path)
    old = read_state(state_file)
    root, plist = Path(config['release_root']), Path(config['plist'])
    if (old.get('phase') != 'active' or old.get('config_sha256') != config_fingerprint(config)
            or root.is_symlink() or not root.is_dir() or str(root.stat().st_ino) != old.get('root_inode')
            or plist.is_symlink() or not plist.is_file()):
        raise ReleaseError('existing release ownership verification failed')
    previous_bytes = plist.read_bytes()
    if hashlib.sha256(previous_bytes).hexdigest() != old.get('plist_sha256'):
        raise ReleaseError('service ownership verification failed')
    if expected_profile != old.get('profile_sha256') or profile_fingerprint(config) != expected_profile:
        raise ReleaseError('private profile changed')
    old_release = root/old['sha']
    if (old_release.is_symlink() or not old_release.is_dir()
            or str(old_release.stat().st_ino) != old.get('release_inode')
            or release_digest(old_release) != old.get('release_digest')):
        raise ReleaseError('release tree verification failed')
    verify_running(config, old)
    publication = publication_state(config)
    if not owned_mapping(config, publication):
        raise ReleaseError('publication preimage missing')
    release_dir = root/sha
    if release_dir.exists() or release_dir.is_symlink():
        raise ReleaseError('release commit already exists')
    new = {'sha': sha, 'phase': 'upgrade_build', 'config_sha256': config_fingerprint(config),
           'root_inode': old['root_inode'], 'profile_sha256': old['profile_sha256'], 'previous': old,
           'previous_plist': base64.b64encode(previous_bytes).decode(),
           'previous_plist_mode': stat.S_IMODE(plist.stat().st_mode),
           'publication_preimage': {'TCP': publication['TCP'][str(config['https_port'])],
               'Web': {key: value for key, value in publication['Web'].items()
                       if key.endswith(':' + str(config['https_port']))}}}
    save_state(state_file, new)
    try:
        release_dir.mkdir(mode=0o700)
        new['release_inode'] = str(release_dir.stat().st_ino)
        save_state(state_file, new)
        release = release_dir/'app'
        release.mkdir()
        plist_bytes = build_release(config_path, config, repo, sha, release)
        new['release_digest'] = release_digest(release_dir)
        new['plist_sha256'] = hashlib.sha256(plist_bytes).hexdigest()
        new['phase'] = 'upgrade_switch'
        save_state(state_file, new)
        if (hashlib.sha256(plist.read_bytes()).hexdigest() != old['plist_sha256'] or
                release_digest(old_release) != old['release_digest'] or
                profile_fingerprint(config) != old['profile_sha256']):
            raise ReleaseError('preimage changed during build')
        verify_running(config, old)
        if run_capture([config['launchctl'], 'bootout', f"gui/{os.getuid()}/{config['label']}"]).returncode:
            raise ReleaseError('service stop failed')
        deadline = time.monotonic() + JOB_EXIT_SECONDS
        try:
            wait_job_absent(config, str(old_release/'app/server/index.js'), deadline)
        except ReleaseError as error:
            raise ReleaseError('service stop not verified: ' + str(error)) from None
        wait_listener_absent(config)
        replace_plist(plist, plist_bytes, new['previous_plist_mode'])
        if run_capture([config['launchctl'], 'bootstrap', f'gui/{os.getuid()}', str(plist)]).returncode:
            raise ReleaseError('service activation failed')
        verify_running(config, new)
        new['phase'] = 'active'
        save_state(state_file, new)
    except Exception:
        rollback_upgrade(config_path, config)
        raise

def rollback_upgrade(config_path, config):
    import base64
    import hashlib
    import shutil
    open_rollback_journal(config_path)
    state_file = state_path(config_path)
    state = rollback_step('state', lambda: read_state(state_file))
    old = state['previous']
    root, plist = Path(config['release_root']), Path(config['plist'])
    release_dir, old_release = root/state['sha'], root/old['sha']
    def ownership():
        if (state.get('config_sha256') != config_fingerprint(config) or root.is_symlink() or
                not root.is_dir() or str(root.stat().st_ino) != state.get('root_inode') or plist.is_symlink()):
            raise ReleaseError('release ownership verification failed')
        old_bytes = base64.b64decode(state['previous_plist'], validate=True)
        if hashlib.sha256(old_bytes).hexdigest() != old.get('plist_sha256'):
            raise ReleaseError('preimage verification failed')
        if release_dir.is_symlink() or (release_dir.exists() and
                (not release_dir.is_dir() or str(release_dir.stat().st_ino) != state.get('release_inode'))):
            raise ReleaseError('release ownership verification failed')
        if (old_release.is_symlink() or not old_release.is_dir() or str(old_release.stat().st_ino) != old.get('release_inode') or
                release_digest(old_release) != old.get('release_digest')):
            raise ReleaseError('preimage release verification failed')
        if release_dir.exists() and ((state.get('release_digest') is None and state.get('phase') != 'upgrade_build') or
                (state.get('release_digest') is not None and release_digest(release_dir) != state['release_digest'])):
            raise ReleaseError('release tree verification failed')
        current_bytes = plist.read_bytes() if plist.exists() else None
        digest = hashlib.sha256(current_bytes).hexdigest() if current_bytes is not None else None
        if digest not in (old.get('plist_sha256'), state.get('plist_sha256')):
            raise ReleaseError('service ownership verification failed')
        return old_bytes, digest
    old_bytes, plist_digest = rollback_step('ownership', ownership)
    def validate_profile():
        try:
            fingerprint = profile_fingerprint(config)
            result = run_capture([config['node'], str(old_release/'app/server/index.js'), '--validate-desktop-config'],
                env={'PATH': os.environ.get('PATH', ''), 'PENTACLE_DESKTOP_CONFIG': str(Path(config_path).resolve())}, timeout=30)
            if result.returncode or profile_fingerprint(config) != fingerprint:
                raise ReleaseError('previous release profile invalid')
            return fingerprint
        except (ReleaseError, OSError, subprocess.TimeoutExpired):
            raise ReleaseError('previous release profile invalid') from None
    validated_profile = rollback_step('profile_validation', validate_profile)
    def publication_preimage():
        publication = publication_state(config)
        if not owned_mapping(config, publication):
            raise ReleaseError('publication preimage missing')
        snapshot = {'TCP': publication['TCP'][str(config['https_port'])],
                    'Web': {key: value for key, value in publication['Web'].items() if key.endswith(':' + str(config['https_port']))}}
        if snapshot != state.get('publication_preimage'):
            raise ReleaseError('publication preimage changed')
    rollback_step('publication_preimage', publication_preimage)
    job = rollback_step('job_status', lambda: run_capture([config['launchctl'], 'print', f"gui/{os.getuid()}/{config['label']}"]))
    if job.returncode == 0:
        lines = [line.strip() for line in job.stdout.decode(errors='replace').splitlines()]
        old_program = str(old_release/'app/server/index.js')
        new_program = str(release_dir/'app/server/index.js')
        if 'path = ' + str(plist) not in lines or sum(item in lines for item in (old_program, new_program)) != 1:
            rollback_step('job_ownership', lambda: (_ for _ in ()).throw(ReleaseError('service ownership verification failed')))
        active = state if new_program in lines else old
        rollback_step('listener_ownership', lambda: ensure_listener_owned(config, owned_job(config, active)))
        if new_program in lines:
            def remove_job():
                result = run_capture([config['launchctl'], 'bootout', f"gui/{os.getuid()}/{config['label']}"])
                deadline = time.monotonic() + JOB_EXIT_SECONDS
                if result.returncode not in (0, 113):
                    raise ReleaseError('service rollback failed')
                if result.returncode == 113 and print_job_within(config, deadline).returncode != 113:
                    raise ReleaseError('service still present')
                return deadline
            deadline = rollback_step('job_remove', remove_job)
            job = rollback_step('job_verify', lambda: wait_job_absent(config, new_program, deadline))
            rollback_step('listener_verify', lambda: wait_listener_absent(config))
    if job.returncode not in (0, 113):
        rollback_step('job_status', lambda: (_ for _ in ()).throw(ReleaseError('service state unavailable')))
    if job.returncode == 113:
        rollback_step('listener_ownership', lambda: ensure_listener_owned(config, None))
    def recheck_profile():
        if profile_fingerprint(config) != validated_profile:
            raise ReleaseError('previous release profile invalid')
    rollback_step('profile_recheck', recheck_profile)
    def restore_plist():
        if plist_digest != old.get('plist_sha256'):
            replace_plist(plist, old_bytes, state['previous_plist_mode'])
        if plist.is_symlink() or not plist.is_file() or hashlib.sha256(plist.read_bytes()).hexdigest() != old.get('plist_sha256'):
            raise ReleaseError('previous service plist restoration not verified')
    rollback_step('plist_restore', restore_plist)
    if job.returncode == 113:
        def restore_job():
            result = run_capture([config['launchctl'], 'bootstrap', f'gui/{os.getuid()}', str(plist)])
            if result.returncode:
                raise ReleaseError('service rollback failed')
        rollback_step('job_restore', restore_job)
    rollback_step('service_verify', lambda: verify_running(config, old))
    def remove_release():
        if release_dir.exists():
            make_owned_tree_removable(release_dir)
            shutil.rmtree(release_dir)
    rollback_step('release_remove', remove_release)
    def verify_restoration():
        if release_dir.exists() or not plist.exists() or hashlib.sha256(plist.read_bytes()).hexdigest() != old['plist_sha256']:
            raise ReleaseError('upgrade restoration not verified')
        publication_preimage()
        verify_running(config, old)
    rollback_step('desktop_readback', verify_restoration)
    old['profile_sha256'] = validated_profile
    rollback_step('state_restore', lambda: save_state(state_file, old))

def continuity_after_cleanup(config_path, config, release_sha):
    try:
        checkout = Path.cwd().resolve()
        root = Path(config['release_root']).resolve()
        receipt = Path(config_path).parent / 'before-receipt.json'
        checker = checkout / 'scripts' / 'desktop-probe.cjs'
        if (checkout.is_relative_to(root) or checker.is_symlink() or not checker.is_file() or
                not checker.resolve().is_relative_to(checkout) or not re.fullmatch(r'[0-9a-f]{40}', release_sha or '')):
            return 'continuity_unproven'
        read_private_input(config['profile'], content=True)
        read_private_input(receipt, content=True)
        top = run_capture(['git', '-C', str(checkout), 'rev-parse', '--show-toplevel'])
        clean = run_capture(['git', '-C', str(checkout), 'status', '--porcelain', '--untracked-files=normal'])
        tracked = run_capture(['git', '-C', str(checkout), 'ls-files', '--error-unmatch', 'scripts/desktop-probe.cjs'])
        head_tree = run_capture(['git', '-C', str(checkout), 'rev-parse', 'HEAD^{tree}'])
        release_tree = run_capture(['git', '-C', str(checkout), 'rev-parse', release_sha + '^{tree}'])
        if (top.returncode or Path(top.stdout.decode().strip()).resolve() != checkout or clean.returncode or clean.stdout.strip() or
                tracked.returncode or head_tree.returncode or release_tree.returncode or head_tree.stdout.strip() != release_tree.stdout.strip()):
            return 'continuity_unproven'
        result = run_capture([config['node'], str(checker), 'continuity', str(config_path), str(receipt)])
        try:
            value = json.loads(result.stdout)
        except (ValueError, TypeError):
            return 'continuity_unproven'
        if result.returncode == 0 and value.get('ok') is True and value.get('verdicts', {}).get('continuity') is True:
            return 'pass'
        if value.get('verdicts', {}).get('continuity') is False:
            return 'fail'
        return 'continuity_unproven'
    except JournalError:
        raise
    except (OSError, ValueError, ReleaseError):
        return 'continuity_unproven'

if __name__ == '__main__':
    lock_fd = None
    try:
        if len(sys.argv) < 3 or sys.argv[1] not in ('install', 'rollback'):
            raise ReleaseError('invalid invocation')
        try:
            lock_fd = acquire_config_lock(sys.argv[2])
        except ReleaseError as error:
            raise ReleaseError('config_lock failed: ' + str(error)) from None
        if sys.argv[1] == 'rollback':
            open_rollback_journal(sys.argv[2])
            config, expected_profile = rollback_step('config', lambda: load_config(sys.argv[2], for_rollback=True))
        else:
            config, expected_profile = load_config(sys.argv[2])
        state_file = state_path(sys.argv[2])
        if sys.argv[1] == 'install' and len(sys.argv) == 5:
            if state_file.exists() or state_file.is_symlink():
                install_upgrade(sys.argv[2], config, sys.argv[3], sys.argv[4], expected_profile)
            else:
                install_first(sys.argv[2], config, sys.argv[3], sys.argv[4], expected_profile)
        elif sys.argv[1] == 'rollback' and len(sys.argv) == 3:
            state = rollback_step('state', lambda: read_state(state_file))
            (rollback_upgrade if state.get('previous') else rollback_first)(sys.argv[2], config)
            continuity = rollback_step('continuity', lambda: continuity_after_cleanup(sys.argv[2], config, state['sha']))
            rollback_step('continuity_verdict', lambda: journal('continuity', 0 if continuity == 'pass' else (1 if continuity == 'fail' else 2), verdict=continuity))
            if continuity != 'pass':
                print('continuity failed' if continuity == 'fail' else continuity, file=sys.stderr)
                sys.exit(1 if continuity == 'fail' else 2)
            print('rollback pass')
        else:
            raise ReleaseError('invalid invocation')
    except ReleaseError as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
    except Exception:
        print('release operation failed', file=sys.stderr)
        sys.exit(1)
    finally:
        if lock_fd is not None:
            os.close(lock_fd)
        if _rollback_journal_fd is not None:
            os.close(_rollback_journal_fd)
