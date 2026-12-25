#!/usr/bin/env python3
"""Single-confirmation, single-release Debian upgrades for standalone hosts (Python 3.7+)."""
import argparse
from collections import namedtuple
import difflib
import fcntl
import os
from pathlib import Path
from urllib.parse import urlsplit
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


def cloud_mirror(uri):
    """Debian cloud images delegate mirror selection to these two APT lists."""
    match = re.fullmatch(r'mirror\+file:(?://)?/etc/apt/mirrors/(debian(?:-security)?)\.list', uri)
    return match[1] if match else None


def repository(uri, suites, components, types, current, version, seen, entries):
    origin = '/'.join(uri.split('/')[:3])
    if re.fullmatch(r'https?://security\.debian\.org/?', uri):
        uri = 'https://security.debian.org/debian-security'
    match = re.fullmatch(r'https?://(deb|security|archive|ftp(?:\.[a-z]{2})?)\.debian\.org/(debian(?:-security)?)/?', uri)
    cloud = cloud_mirror(uri)
    require(match or cloud, 'Unsupported mirror or third-party repository. Run --diagnose to inspect sources.')
    if cloud:
        origin = uri
    require(types and set(types) <= {'deb', 'deb-src'}, 'Unsupported source type.')
    require(components and set(components) <= {'main', 'contrib', 'non-free', 'non-free-firmware'},
            'Unsupported component.')
    require(suites, 'Missing suite.')
    archive = cloud or match[2]
    is_security = archive == 'debian-security'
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
    preserve = cloud and version >= 12
    destination = uri if preserve else 'https://' + host + '.debian.org'
    if entries is not None:
        for old, new in zip(suites, converted):
            entries.append(Change(old, new, types, origin, destination, added))
    return (uri if preserve else destination + '/' + archive), ' '.join(converted), ' '.join(components)


DOCKER_REPO = 'https://download.docker.com/linux/debian'


def standard_docker(current, uri, suites, components, keys):
    # Only the signed stable channel on Docker's Debian endpoint gets automatic handling.
    return (current == 12 and uri in (DOCKER_REPO, DOCKER_REPO + '/')
            and suites in (['bookworm'], ['trixie']) and components.split() == ['stable']
            and len(keys) == 1 and keys[0].startswith('/') and len(keys[0].split()) == 1)


def vendor_entry(uri, suites, current, version, entries):
    """Retarget only exact Debian codenames, preserving vendor keys and channels."""
    parts = urlsplit(uri)
    host = parts.hostname
    require(host and parts.scheme in ('http', 'https') and not parts.query and not parts.fragment
            and parts.username is None, 'Review custom or authenticated APT URL manually.')
    require(host != 'debian.org' and not host.endswith('.debian.org'),
            'Unrecognised Debian mirror. Review this source manually.')
    old, new = RELEASE[current], RELEASE[version]
    # Docker's official Debian endpoint serves both suites. An entry already
    # on Trixie must use Bookworm during preparation, then return to Trixie.
    if (current == 12 and version in (12, 13) and suites == ['trixie']
            and uri.rstrip('/') == DOCKER_REPO):
        old = 'trixie'
    segments = parts.path.split('/')
    require(not (set(segments + suites) & (set(RELEASE.values()) - {old})),
            'Mixed vendor releases on ' + host)
    for token in segments + suites:
        require(token == old or old not in token, 'Review vendor-specific release syntax on ' + host)
    path = '/'.join(new if item == old else item for item in segments)
    target_uri = parts._replace(path=path).geturl()
    target_suites = [new if item == old else item for item in suites]
    if entries is not None:
        before = uri + ' ' + ' '.join(suites)
        after = target_uri + ' ' + ' '.join(target_suites)
        entries.append((before, after))
    return target_uri, target_suites


def vendor_uri(uri):
    if cloud_mirror(uri):
        return False
    if urlsplit(uri).scheme == 'mirror+file':
        raise ValueError('Nonstandard mirror list. Check the URIs field in this file.')
    host = urlsplit(uri).hostname or ''
    return host != 'debian.org' and not host.endswith('.debian.org')


def convert(text, deb822, current, version, seen, entries, vendors, report):
    # Preserve comments and disabled repositories. Reject options we cannot carry safely.
    if not deb822:
        result = []
        for line in text.splitlines(keepends=True):
            body, mark, comment = line.rstrip('\n').partition('#')
            if not body.strip():
                result.append(line)
                continue
            vendor = re.fullmatch(r'(\s*deb(?:-src)?\s+(?:\[([^\]]+)\]\s+)?)(\S+)(\s+)(\S+)(.*)', body)
            if vendor and vendor_uri(vendor[3]):
                options = (vendor[2] or '').split()
                keys = [option[10:] for option in options if option.startswith('signed-by=')]
                require(vendors is not None or standard_docker(current, vendor[3], [vendor[5]], vendor[6], keys),
                        'Third-party source. Review with --with-vendors --dry-run.')
                for option in options:
                    require(option.startswith(('arch=', 'signed-by=')), 'Unsupported vendor APT option.')
                uri, suites = vendor_entry(vendor[3], [vendor[5]], current, version, report)
                result.append(vendor[1] + uri + vendor[4] + suites[0] + vendor[6] + mark + comment
                              + ('\n' if line.endswith('\n') else ''))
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
        if 'uris' in fields and vendor_uri(fields['uris'][1]):
            require({'types','uris','suites'} <= fields.keys() <=
                    {'types','uris','suites','components','enabled','signed-by','architectures'},
                    'Unsupported vendor deb822 fields.')
            uris = fields['uris'][1].split()
            require(len(uris) == 1, 'Review multi-URI vendor source manually.')
            suites = fields['suites'][1].split()
            require(vendors is not None or standard_docker(
                current, uris[0], suites, fields.get('components', (0, ''))[1],
                fields.get('signed-by', (0, ''))[1].split()),
                'Third-party source. Review with --with-vendors --dry-run.')
            uri, suites = vendor_entry(uris[0], suites, current, version, report)
            for field, value in [('URIs', uri), ('Suites', ' '.join(suites))]:
                idx, previous = fields[field.lower()]
                if previous != value:
                    lines[idx] = field + ': ' + value
            blocks[i] = '\n'.join(lines) + ('\n' if blocks[i].endswith('\n') else '')
            continue
        required = {'types', 'uris', 'suites', 'components'}
        require(required <= fields.keys() <= required | {'signed-by', 'enabled'}, 'Unsupported deb822 fields.')
        require(fields.get('signed-by', (0, KEY))[1] == KEY, 'Custom signing key requires manual review.')
        require(fields.get('enabled', (0, 'yes'))[1].lower() == 'yes', 'Invalid Enabled field.')
        uri = fields['uris'][1]
        suites = fields['suites'][1].split()
        if current == 12 and 'bookworm-backports' in suites:
            # Validate the archive and components even for a backports-only stanza.
            repository(uri, ['bookworm'], fields['components'][1].split(), fields['types'][1].split(),
                       current, version, set(), None)
            suites = [suite for suite in suites if suite != 'bookworm-backports']
            if entries is not None:
                entries.append(Change('bookworm-backports', 'disabled', fields['types'][1].split(),
                                      uri, uri, False))
            if not suites:
                if 'enabled' in fields:
                    lines[fields['enabled'][0]] = 'Enabled: no'
                else:
                    lines.insert(0, 'Enabled: no')
                blocks[i] = '\n'.join(lines) + ('\n' if blocks[i].endswith('\n') else '')
                continue
        data = repository(uri, suites, fields['components'][1].split(),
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


def plan(files, current, version, entries=None, vendors=None, report=None):
    if report is None:
        report = vendors
    seen = set()
    result = {}
    for path, text in files.items():
        try:
            result[path] = convert(text, path.suffix == '.sources', current, version, seen, entries, vendors, report)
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
        if old.endswith('-backports'):
            label = 'Backports'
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


def pins():
    paths = [APT / 'preferences']
    paths.extend(sorted((APT / 'preferences.d').glob('*')))
    for path in paths:
        if path.is_file():
            text = path.read_text(errors='replace')
            if re.search(r'(?im)^[ \t]*Pin[ \t]*:', text):
                yield path, text


def show_pins(found):
    section('APT package priorities')
    if not found:
        row('Pins', 'None found')
    for path, text in found:
        row('File', str(path))
        for line in text.splitlines():
            key, _, value = line.partition(':')
            if key.strip().lower() in ('package', 'pin', 'pin-priority'):
                value = value.split('#', 1)[0].strip()
                if '://' in value or '@' in value:
                    value = '[review locally]'
                row(key.strip(), value)
    if any('cloudpanel' in (path.name + text).lower() for path, text in found):
        print('  CloudPanel priorities detected. Check vendor package compatibility')
        print('  before switching Debian releases. Leave the pin files in place.')


def repo_host(uri):
    if cloud_mirror(uri):
        return uri
    if uri.startswith('mirror+file:'):
        return '[custom mirror list]'
    try:
        return urlsplit(uri).hostname or '[local or custom source]'
    except ValueError:
        return '[unrecognised source]'


def source_summary(path, text):
    # Report hostnames only. APT URLs may contain credentials or private paths.
    if path.suffix == '.sources':
        for block in re.split(r'\n[ \t]*\n', text):
            fields = {}
            for line in re.sub(r'\n[ \t]+', ' ', block).splitlines():
                key, _, value = line.partition(':')
                fields[key.strip().lower()] = value.strip()
            if fields.get('enabled', '').lower() != 'no':
                for uri in fields.get('uris', '').split():
                    yield repo_host(uri), fields.get('suites', '?')
    else:
        for line in text.splitlines():
            match = re.match(r'^\s*deb(?:-src)?\s+(?:\[[^]]*\]\s+)?(\S+)\s+(\S+)', line)
            if match:
                yield repo_host(match[1]), match[2]


def installed_packages():
    packages = capture('dpkg-query', '-W', '-f=${db:Status-Abbrev}\\t${Package}\\t${Version}\\n')
    for line in packages.splitlines():
        status, package, version = line.split('\t')
        if status[1:2] == 'i':
            yield package, version


def diagnose(current):
    section('EMPORIUM   /   DEBIAN   /   READ-ONLY DIAGNOSTICS')
    row('Release', 'Debian {} ({})'.format(current, RELEASE[current]))
    row('Architecture', capture('dpkg', '--print-architecture'))
    show_pins(list(pins()))
    section('Configured APT sources')
    for path, text in read_sources().items():
        for host, suites in dict.fromkeys(source_summary(path, text)):
            if not re.fullmatch(r'[A-Za-z0-9_. +\-]+|buster/updates', suites):
                suites = '[custom suite]'
            row(path.name, host + '  ' + suites)
    section('Installed hosting packages')
    for package, version in installed_packages():
        if re.fullmatch(
                r'cloudpanel(?:-.*)?|clp(?:-.*)?|nginx(?:-core|-full)?|(?:mysql|mariadb|percona)(?:-community)?-server(?:-[0-9.]+)?|php[0-9.]+-fpm',
                package):
            row(package, version)
    row('Holds', ', '.join(capture('apt-mark', 'showhold').splitlines()) or 'None')
    print('\nNo changes made. This report does not establish upgrade compatibility.')


def preflight(current, with_vendors=False):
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
    found = list(pins())
    if found:
        show_pins(found)
        if not with_vendors:
            raise ValueError('No changes made. Use --diagnose or preview with --with-vendors --dry-run.')
        print('  Vendor mode enabled. Existing package pins will stay active.')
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
    check_removals()


def report_docker():
    for package, version in installed_packages():
        if (package.startswith('docker-') or package in ('docker.io', 'containerd.io')):
            row(package, version)
    print('  Repository correction only. No package downgrades are forced.')


def check_removals():
    simulation = capture('apt-get', '-s', 'dist-upgrade')
    removals = re.findall(r'(?m)^Remv (\S+)', simulation)
    print('Simulated removals:', ', '.join(removals) or 'none')
    protected = [p for p in removals if re.match(
        r'^(?:cloudpanel|clp|nginx|php[0-9.]*-fpm|(?:mysql|mariadb|percona)(?:-community)?-server|'
        r'openssh-server|docker-ce|docker\.io|containerd\.io|docker-compose-plugin|docker-buildx-plugin)(?:$|[-:])', p)]
    require(not protected, 'APT would remove hosting, Docker or SSH packages: ' + ', '.join(protected))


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


def upgrade(current, files, prepared, target, with_vendors=False):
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
            if with_vendors:
                check_removals()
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
            if with_vendors:
                check_removals()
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
    parser.add_argument('--with-vendors', action='store_true', help='keep pins and retarget vendor codenames')
    parser.add_argument('--diagnose', action='store_true', help='read-only APT and hosting package report')
    parser.add_argument('--dry-run', '--check', action='store_true', help='read-only checks and upgrade summary')
    parser.add_argument('--diff', action='store_true', help='show exact APT edits in addition to the summary')
    parser.add_argument('--target', type=int, choices=(11, 12, 13), help='require this exact next release')
    args = parser.parse_args()
    current = detect()
    if args.diagnose:
        diagnose(current)
        return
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
    preflight(current, args.with_vendors)
    files = read_sources()
    preparation, entries, vendors = [], [], []
    prepared = plan(files, current, current, vendors=preparation if args.with_vendors else None,
                    report=preparation)
    target = plan(files, current, current+1, entries, vendors if args.with_vendors else None,
                  report=vendors)
    show_plan(files, prepared, target, entries, args.diff)
    if args.with_vendors or vendors:
        section('Third-party sources  /  existing pins retained' if args.with_vendors else 'Docker repository')
        corrections = {before: during for before, during in preparation if before != during}
        if corrections:
            row('Docker', 'Trixie source detected on Bookworm')
            report_docker()
        for before, after in dict.fromkeys(vendors):
            if before in corrections:
                row('Current', before)
                row('Preparation', corrections[before])
                row('Upgrade', after)
            elif before == after:
                row('Unchanged', before)
            else:
                row('From', before)
                row('To', after)
        print(colour('  Verify vendor support and take a restorable snapshot first.', '33'))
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
    upgrade(current, files, prepared, target, args.with_vendors or bool(vendors))


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    signal.signal(signal.SIGHUP, signal.default_int_handler)
    try:
        main()
    except (KeyboardInterrupt, EOFError, OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit('Stopped: ' + (str(error) or 'interrupted'))
