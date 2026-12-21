#!/usr/bin/env python3
"""Single-confirmation, single-release Debian upgrades for standalone hosts (Python 3.7+)."""
import argparse
from collections import namedtuple
import difflib
import fcntl
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile

RELEASE = {10: 'buster', 11: 'bullseye', 12: 'bookworm', 13: 'trixie'}
APT = Path('/etc/apt')
RUN = Path('/run')
BACKUPS = Path('/var/backups')
STATUS = Path('/var/lib/dpkg/status')
KEY = '/usr/share/keyrings/debian-archive-keyring.gpg'
GIB = 1024**3


def require(condition, message):
    if not condition:
        raise ValueError(message)


def capture(*args):
    return subprocess.check_output(args, universal_newlines=True).strip()


def detect():
    fields = {}
    for line in Path('/etc/os-release').read_text().splitlines():
        key, _, value = line.partition('=')
        fields[key] = value.strip('"\'')
    require(fields.get('ID') == 'debian', 'Only Debian is supported.')
    version = int(fields.get('VERSION_ID', '0'))
    require(version in RELEASE and fields.get('VERSION_CODENAME') == RELEASE[version],
            'Expected Debian 10, 11, 12 or 13 with a matching codename.')
    return version


def security(version):
    return 'buster/updates' if version == 10 else RELEASE[version] + '-security'


Change = namedtuple('Change', 'old new types origin destination firmware')


def repository(uri, suites, components, types, current, version, seen, entries):
    origin = '/'.join(uri.split('/')[:3])
    if re.fullmatch(r'https?://security\.debian\.org/?', uri):
        uri = 'https://security.debian.org/debian-security'
    match = re.fullmatch(r'https?://(deb|security|archive|ftp(?:\.[a-z]{2})?)\.debian\.org/(debian(?:-security)?)/?', uri)
    require(match, 'Unsupported mirror or third-party repository. Review it manually.')
    require(types and set(types) <= {'deb', 'deb-src'}, 'Unsupported source type.')
    require(components and set(components) <= {'main', 'contrib', 'non-free', 'non-free-firmware'},
            'Unsupported component.')
    require(suites, 'Missing suite.')
    is_security = match[2] == 'debian-security'
    converted = []
    for suite in suites:
        if is_security:
            require(suite == security(current), 'Unexpected security suite: ' + suite)
            converted.append(security(version))
        else:
            require(suite in (RELEASE[current], RELEASE[current] + '-updates'),
                    'Mixed releases, aliases and backports require manual review: ' + suite)
            converted.append(suite.replace(RELEASE[current], RELEASE[version], 1))
        if 'deb' in types and 'main' in components:
            seen.add(suite)
    added = current == 11 and version == 12 and 'non-free' in components and 'non-free-firmware' not in components
    if added:
        components.append('non-free-firmware')
    host = 'archive' if version <= 11 else 'deb'
    if entries is not None:
        for old, new in zip(suites, converted):
            entries.append(Change(old, new, types, origin, 'https://' + host + '.debian.org', added))
    return 'https://' + host + '.debian.org/' + match[2], ' '.join(converted), ' '.join(components)


def convert(text, deb822, current, version, seen, entries):
    # Preserve comments and disabled repositories. Reject options we cannot carry safely.
    if not deb822:
        result = []
        for line in text.splitlines(keepends=True):
            body, mark, comment = line.rstrip('\n').partition('#')
            if not body.strip():
                result.append(line)
                continue
            match = re.fullmatch(r'\s*(deb(?:-src)?)\s+(?:\[([^\]]+)\]\s+)?(\S+)\s+(\S+)\s+(.+)', body)
            require(match, 'Unknown sources.list syntax.')
            kind, options, uri, suite, components = match.groups()
            require(options is None or options == 'signed-by=' + KEY, 'Unsupported APT options.')
            data = repository(uri, [suite], components.split(), [kind], current, version, seen, entries)
            prefix = kind + (' [' + options + ']' if options else '')
            result.append(prefix + ' ' + ' '.join(data) + (' #' + comment if mark else '') + '\n')
        return ''.join(result)

    blocks = re.split(r'(\n[ \t]*\n)', text)
    for i in range(0, len(blocks), 2):
        lines = blocks[i].splitlines()
        fields = {}
        for idx, line in enumerate(lines):
            if not line.strip() or line.lstrip().startswith('#'):
                continue
            key, sep, value = line.partition(':')
            key = key.lower()
            require(sep and key not in fields and key == key.strip(), 'Unsupported or repeated deb822 field.')
            fields[key] = (idx, value.strip())
        if not fields or fields.get('enabled', (0, 'yes'))[1].lower() == 'no':
            continue
        required = {'types', 'uris', 'suites', 'components'}
        require(required <= fields.keys() <= required | {'signed-by', 'enabled'}, 'Unsupported deb822 fields.')
        require(fields.get('signed-by', (0, KEY))[1] == KEY, 'Custom signing key requires manual review.')
        require(fields.get('enabled', (0, 'yes'))[1].lower() == 'yes', 'Invalid Enabled field.')
        data = repository(fields['uris'][1], fields['suites'][1].split(), fields['components'][1].split(),
                          fields['types'][1].split(), current, version, seen, entries)
        for field, value in zip(('URIs', 'Suites', 'Components'), data):
            lines[fields[field.lower()][0]] = field + ': ' + value
        blocks[i] = '\n'.join(lines) + ('\n' if blocks[i].endswith('\n') else '')
    return ''.join(blocks)


def read_sources():
    directory = APT / 'sources.list.d'
    require(not directory.is_symlink(), 'Unsupported symlinked sources directory.')
    files = {}
    for path in [APT / 'sources.list'] + sorted(directory.glob('*.list')) + sorted(directory.glob('*.sources')):
        require(not path.is_symlink(), 'Symlinked source: ' + str(path))
        if path.exists():
            require(re.fullmatch(r'[a-zA-Z0-9_.-]+', path.name), 'Unsupported source filename.')
            files[path] = path.read_text()
    return files


def plan(files, current, version, entries=None):
    seen = set()
    result = {}
    for path, text in files.items():
        try:
            result[path] = convert(text, path.suffix == '.sources', current, version, seen, entries)
        except ValueError as error:
            raise ValueError('{}: {}'.format(path, error)) from error
    require(RELEASE[current] in seen, 'Missing Debian main binary repository.')
    require(security(current) in seen, 'Missing Debian security repository for ' + RELEASE[current] + '.')
    return result


def health():
    audit = capture('dpkg', '--audit')
    require(not audit, 'Resolve dpkg issues first:\n' + audit)
    held = capture('apt-mark', 'showhold')
    require(not held, 'Review held packages first:\n' + held)


def colour(text, code='1;36'):
    if sys.stdout.isatty() and 'NO_COLOR' not in os.environ and os.getenv('TERM') != 'dumb':
        return '\033[' + code + 'm' + text + '\033[0m'
    return text


def section(title):
    print('\n' + colour(title))


def row(label, value):
    print('  {:<13} {}'.format(label, value))


def show_plan(files, prepared, target, entries, detailed):
    section('APT changes')
    changed = [str(path) for path in files if files[path] != target[path] or files[path] != prepared[path]]
    for path in changed:
        row('File', path)
    groups = {}
    mirrors = {}
    for entry in entries:
        groups.setdefault((entry.old, entry.new), set()).update(entry.types)
        if entry.origin != entry.destination:
            mirrors[entry.origin] = entry.destination
    for (old, new), kinds in groups.items():
        label = 'Security' if new.endswith('-security') else 'Updates' if new.endswith('-updates') else 'Base'
        row(label, '{:<20} →  {:<19} {}'.format(old, new, ' + '.join(sorted(kinds))))
    if any(entry.old.startswith('bullseye') for entry in entries):
        row('Preparation', 'Update Bullseye from archive.debian.org first')
    for old, new in mirrors.items():
        row('Mirror', old + ' → ' + new)
    if any(entry.firmware for entry in entries):
        row('Component', 'Add non-free-firmware alongside non-free')
    if detailed:
        for label, first, second in [('Prepare current release', files, prepared), ('Switch release', prepared, target)]:
            if first == second:
                continue
            section(label)
            for path in first:
                delta = difflib.unified_diff(first[path].splitlines(True), second[path].splitlines(True),
                                             str(path), str(path), n=0)
                for line in delta:
                    code = '32' if line.startswith('+') else '31' if line.startswith('-') else '36'
                    print(colour(line.rstrip('\n'), code))


def free_space():
    volumes = {}
    for location in ('/', '/var', '/boot'):
        size = shutil.disk_usage(location)
        device = os.stat(location).st_dev
        volumes.setdefault(device, (size.free, []))[1].append(location)
        if location == '/boot':
            require(size.total >= 768000000 and size.free >= 300000000, 'Insufficient /boot space.')
        else:
            require(size.free >= 2 * GIB, 'Keep at least 2 GiB free on ' + location)
    for free, paths in volumes.values():
        row('Free space', '{:.2f} GiB  ({})'.format(free / GIB, ', '.join(paths)))


def preflight(current):
    for path in ('/etc/pve/local', '/usr/bin/pveversion', '/usr/sbin/proxmox-backup-manager',
                 '/usr/bin/pmgversion', '/.dockerenv', '/run/.containerenv', '/run/systemd/container'):
        require(not os.path.lexists(path), 'Unsupported Proxmox host or container: ' + path)
    if shutil.which('systemd-detect-virt'):
        require(subprocess.run(['systemd-detect-virt', '--container', '--quiet']).returncode == 1,
                'Run on a standalone machine or VM.')
    require(not os.environ.get('APT_CONFIG'), 'Unset APT_CONFIG and review the standard APT configuration.')
    source_paths = shlex.split(capture('apt-config', 'shell', 'LIST', 'Dir::Etc::sourcelist/f',
                                       'PARTS', 'Dir::Etc::sourceparts/d'))
    require(source_paths == ['LIST=/etc/apt/sources.list', 'PARTS=/etc/apt/sources.list.d/'],
            'Custom APT source paths require manual review.')
    require(Path(KEY).is_file(), 'Install debian-archive-keyring before continuing.')
    arch = capture('dpkg', '--print-architecture')
    row('Host', os.uname().nodename + '  ·  ' + arch)
    supported = {'amd64', 'arm64', 'armhf', 'ppc64el', 's390x'}
    if current < 12:
        supported.update(('i386', 'armel', 'mipsel', 'mips64el'))
    require(arch in supported, 'Target release requires manual architecture review: ' + arch)
    if current == 12:
        require(all(Path('/' + d).is_symlink() for d in ('bin', 'sbin', 'lib')),
                'Finish the merged-/usr migration before moving to Trixie.')
    for path in [APT / 'preferences'] + list((APT / 'preferences.d').glob('*')):
        if path.is_file():
            require(not re.search(r'(?im)^\s*Pin\s*:', path.read_text()), 'Review APT pinning in ' + str(path))
    require(not capture('apt-config', 'shell', 'TARGET', 'APT::Default-Release'),
            'Remove or review APT::Default-Release first.')
    health()
    row('Packages', 'No holds or dpkg audit issues')
    free_space()


def replace_file(path, text):
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix='.emporium-')
    try:
        with os.fdopen(fd, 'w') as out:
            out.write(text)
            out.flush()
            os.fsync(fd)
        shutil.copymode(path, tmp)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def apt(*args):
    # APT in Buster may return success even when an index failed to download.
    cmd = ['apt-get', '-o', 'APT::Get::AllowUnauthenticated=false']
    env = dict(os.environ, DEBIAN_FRONTEND='noninteractive', APT_LISTCHANGES_FRONTEND='none',
               NEEDRESTART_MODE='a', UCF_FORCE_CONFFOLD='1')
    env.pop('UCF_FORCE_CONFFNEW', None)
    installing = args[0] in ('upgrade', 'dist-upgrade')
    if installing:
        cmd.extend(['-y', '-o', 'Dpkg::Options::=--force-confold'])
    print('\n  + apt-get', '-y' if installing else '', *args, flush=True)
    if args[0] != 'update':
        subprocess.run(cmd + list(args), check=True, env=env, stdin=subprocess.DEVNULL)
        return
    errors = False
    with subprocess.Popen(cmd + ['-o', 'APT::Update::Error-Mode=any', '--allow-releaseinfo-change-suite', 'update'],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                          errors='replace', env=dict(env, LC_ALL='C'), stdin=subprocess.DEVNULL) as proc:
        for line in proc.stdout:
            print(line, end='', flush=True)
            errors |= line.startswith(('Err:', 'E:', 'W: Failed to fetch', 'W: Some index files failed'))
        require(proc.wait() == 0 and not errors, 'APT could not refresh all signed indexes.')


def check_candidate(version):
    policy = subprocess.check_output(['apt-cache', 'policy', 'base-files'], universal_newlines=True,
                                     env=dict(os.environ, LC_ALL='C'))
    require(re.search(r'(?m)^\s*Candidate:\s+' + str(version) + r'\.', policy),
            'APT did not select base-files for Debian ' + str(version) + '.')
    # Verify dependency resolution before making changes to installed packages.
    simulation = capture('apt-get', '-s', 'dist-upgrade')
    removals = re.findall(r'(?m)^Remv (\S+)', simulation)
    print('Simulated removals:', ', '.join(removals) or 'none')


def activate(before, after, version):
    require(read_sources() == before, 'APT sources changed since review. Run the preview again.')
    changed = []
    try:
        for path in before:
            if before[path] != after[path]:
                replace_file(path, after[path])
                changed.append(path)
        apt('update')
        check_candidate(version)
    except BaseException:
        # No packages from this stage have been installed yet.
        for path in reversed(changed):
            replace_file(path, before[path])
        print('Source edits for this stage reverted. Check apt-get update before continuing.', file=sys.stderr)
        raise


def check_ssh():
    pkg = subprocess.run(['dpkg-query', '-W', '-f=${db:Status-Abbrev} ${Version}', 'openssh-server'],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True)
    if pkg.stdout.startswith('ii'):
        require(subprocess.run(['dpkg', '--compare-versions', pkg.stdout.split()[-1],
                                'ge', '1:9.2p1-2+deb12u7']).returncode == 0,
                'Update openssh-server on Bookworm before continuing.')


def upgrade(current, files, prepared, target):
    require(os.geteuid() == 0, 'Run the interactive upgrade as root.')
    require(sys.stdin.isatty(), 'Use an interactive terminal.')
    name = RELEASE[current + 1]
    print('\nTake a tested backup or VM snapshot and arrange console access first.')
    print('APT will accept package changes, including removals, and may restart services.\n'
          'Local configuration edits will be kept. Reboot manually after verification.')
    if input('Type {} to begin, or Enter to cancel: '.format(name)).strip() != name:
        print('Cancelled. No changes made.')
        return
    with (RUN / 'emporium-debian-upgrade.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        BACKUPS.mkdir(mode=0o755, exist_ok=True)
        require(detect() == current and not (RUN / 'emporium-debian-upgraded').exists(),
                'Release state changed since preview. Review the host before continuing.')
        backup = Path(tempfile.mkdtemp(prefix='debian-{}-to-{}-'.format(current, current+1), dir=str(BACKUPS)))
        print('Private backup:', backup, flush=True)
        shutil.copytree(str(APT), str(backup / 'apt'), symlinks=True)
        shutil.copy2(str(STATUS), str(backup / 'dpkg-status'))
        (backup / 'packages.tsv').write_text(capture('dpkg-query', '-W') + '\n')
        (backup / 'manual.txt').write_text(capture('apt-mark', 'showmanual') + '\n')

        def stage(label):
            section(label)
            with (backup / 'progress.log').open('a') as log:
                print(label, file=log)

        try:
            stage('1/5  Bring ' + RELEASE[current] + ' fully up to date')
            activate(files, prepared, current)
            apt('check')
            apt('upgrade')
            apt('dist-upgrade')
            health()
            free_space()
            if current == 12:
                check_ssh()
            require(not (RUN / 'reboot-required').exists(),
                    'Current release requires a reboot. Reboot, check services and run again.')
            stage('2/5  Switch sources and verify ' + name + ' indexes')
            activate(prepared, target, current+1)
            (RUN / 'emporium-debian-upgraded').write_text(name + '\n')
            stage('3/5  Minimal upgrade without new packages')
            apt('upgrade')
            stage('4/5  Full distribution upgrade')
            apt('dist-upgrade')
            stage('5/5  Verify packages and running userspace')
            apt('check')
            health()
            require(detect() == current + 1, 'Unexpected release after upgrade.')
            require(read_sources() == target, 'APT configuration changed during the upgrade. Review it.')
            print('Debian {} installed. Reboot, then check networking, SSH and services.'.format(current+1))
            print('Review systemctl --failed and apt-get -s autoremove. No reboot or cleanup was forced.')
        except BaseException:
            print('\nStopped. Inspect {} and /var/log/apt before retrying.'.format(backup), file=sys.stderr)
            print('Restoring APT files cannot reverse installed packages.', file=sys.stderr)
            raise


def main():
    parser = argparse.ArgumentParser(prog='debian-upgrade.py', description=__doc__)
    parser.add_argument('--dry-run', '--check', action='store_true', help='read-only checks and upgrade summary')
    parser.add_argument('--diff', action='store_true', help='show exact APT edits in addition to the summary')
    parser.add_argument('--target', type=int, choices=(11, 12, 13), help='require this exact next release')
    args = parser.parse_args()
    current = detect()
    require(not (RUN / 'emporium-debian-upgraded').exists(),
            'An upgrade already started this boot. Check its status before rebooting or proceeding.')
    if current == 13:
        require(args.target in (None, 13), 'Downgrades are unsupported.')
        print('Debian 13 is the latest release covered here. No changes made.')
        return
    require(args.target in (None, current+1), 'Upgrade exactly one release at a time.')
    mode = 'DRY RUN' if args.dry_run else 'UPGRADE'
    section('EMPORIUM   /   DEBIAN   /   ' + mode)
    row('Release', 'Debian {} ({})  →  Debian {} ({})'.format(
        current, RELEASE[current].title(), current+1, RELEASE[current+1].title()))
    preflight(current)
    files = read_sources()
    prepared = plan(files, current, current)
    entries = []
    target = plan(files, current, current+1, entries)
    show_plan(files, prepared, target, entries, args.diff)
    if current <= 11:
        print(colour('\n  Legacy release uses Debian archives. Continue after reboot.', '33'))
    if os.environ.get('SSH_CONNECTION'):
        print(colour('\n  SSH session  ·  Use tmux and keep console access available.', '33'))
    if args.dry_run:
        print(colour('\nLocal checks passed. No changes made.', '1;32'))
        print('Mirror access and dependencies are checked during the upgrade.')
        if not args.diff:
            print('Add --diff to see the exact APT edits.')
        return
    upgrade(current, files, prepared, target)


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    signal.signal(signal.SIGHUP, signal.default_int_handler)
    try:
        main()
    except (KeyboardInterrupt, EOFError, OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit('Stopped: ' + (str(error) or 'interrupted'))
