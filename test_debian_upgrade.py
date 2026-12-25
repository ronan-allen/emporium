"""Offline Debian upgrade regression tests. No privileged commands or network access."""
import importlib.util
import io
from types import SimpleNamespace
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location('upgrader', Path(__file__).parent / 'linux/debian-upgrade.py')
u = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(u)


def fixture(n, deb822=False):
    suite = u.RELEASE[n]
    security = u.security(n)
    if deb822:
        return f"""Types: deb deb-src
URIs: http://deb.debian.org/debian
Suites: {suite} {suite}-updates
Components: main non-free
Signed-By: {u.KEY}

Types: deb
URIs: http://security.debian.org/debian-security
Suites: {security}
Components: main

Enabled: no
Types: deb
URIs: https://example.invalid/
Suites: ignored
Components: main
"""
    return f"""# keep this comment
deb http://deb.debian.org/debian {suite} main non-free
deb http://deb.debian.org/debian {suite}-updates main
deb http://security.debian.org/debian-security {security} main
"""


class UpgradeTests(unittest.TestCase):
    def test_paths(self):
        for n in (10, 11, 12):
            for deb822 in (False, True):
                with self.subTest(version=n, deb822=deb822):
                    path = Path('debian.sources' if deb822 else 'sources.list')
                    before = {path: fixture(n, deb822)}
                    current = u.plan(before, n, n)
                    target = u.plan(before, n, n+1)
                    self.assertEqual(u.plan(current, n, n), current)
                    self.assertEqual(u.plan(target, n+1, n+1), target)
                    self.assertIn(u.security(n+1), target[path])
                    self.assertIn(u.RELEASE[n+1]+'-updates', target[path])
                    self.assertEqual('archive.debian.org' in target[path], n == 10)
                    self.assertEqual('non-free-firmware' in target[path], n == 11)
                    if deb822:
                        self.assertIn('Suites: ignored', target[path])
                    else:
                        self.assertIn('# keep this comment', target[path])

    def test_reject_unsupported_sources(self):
        for line in ('deb https://example.org/debian bookworm main',
                     'deb https://deb.debian.org/debian bookworm-backports main',
                     'deb https://deb.debian.org/debian bullseye main',
                     'deb [trusted=yes] https://deb.debian.org/debian bookworm main'):
            with self.assertRaises(ValueError):
                u.plan({Path('bad.list'): fixture(12) + line}, 12, 13)

    def test_failed_index_or_simulation_reverts_files(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(u, 'APT', Path(tmp)):
            path = u.APT / 'sources.list'
            path.write_text(fixture(12))
            before = u.read_sources()
            with patch.object(u, 'apt'), patch.object(u, 'check_candidate', side_effect=ValueError('bad')):
                with self.assertRaises(ValueError):
                    u.activate(before, u.plan(before, 12, 13), 13)
            self.assertEqual(before, u.read_sources())

    def test_read_only_and_skip_protection(self):
        with patch.object(u, 'detect', return_value=10), patch.object(u, 'upgrade') as upgrade, \
             patch.object(u, 'preflight'), patch.object(u, 'read_sources', return_value={Path('sources.list'):fixture(10)}):
            with patch('sys.argv', ['test', '--dry-run']):
                u.main()
            with patch('sys.argv', ['test', '--target', '13']):
                with self.assertRaises(ValueError):
                    u.main()
            upgrade.assert_not_called()

    def test_upgrade_stages(self):
        for n, failure in [(10, None), (11, None), (12, None), (12, 'update'), (12, 'dist-upgrade')]:
            with self.subTest(n=n, failure=failure), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                sources = root / 'apt'
                sources.mkdir()
                path = sources / 'sources.list'
                path.write_text(fixture(n))
                (root / 'status').write_text('test')
                calls = []

                def command(action):
                    calls.append(action)
                    if len(calls) > 4 and failure == action:
                        raise ValueError('simulated failure')

                with patch.multiple(u, APT=sources, RUN=root, STATUS=root/'status', BACKUPS=root/'backups',
                                    apt=command, free_space=lambda: None, check_ssh=lambda: None,
                                    capture=lambda *args: '', check_candidate=lambda v: None, detect=iter((n, n+1)).__next__), \
                     patch.object(u.os, 'geteuid', return_value=0), patch.object(u.sys, 'stdin') as stdin, \
                     patch('builtins.input', return_value=u.RELEASE[n+1]):
                    stdin.isatty.return_value = True
                    files = u.read_sources()
                    prepared = u.plan(files, n, n)
                    target = u.plan(files, n, n+1)
                    if failure:
                        with self.assertRaisesRegex(ValueError, 'simulated failure'):
                            u.upgrade(n, files, prepared, target)
                    else:
                        u.upgrade(n, files, prepared, target)
                        self.assertEqual(calls, ['update', 'check', 'upgrade', 'dist-upgrade',
                                                 'update', 'upgrade', 'dist-upgrade', 'check'])
                    self.assertEqual(u.read_sources(), prepared if failure == 'update' else target)
                    backup = next((root/'backups').iterdir())
                    self.assertEqual((backup/'apt/sources.list').read_text(), fixture(n))
                    self.assertEqual(backup.stat().st_mode & 0o077, 0)

    def test_legacy_security_host(self):
        path = Path('sources.list')
        old = fixture(10).replace('security.debian.org/debian-security', 'security.debian.org/')
        self.assertIn('archive.debian.org/debian-security bullseye-security', u.plan({path: old}, 10, 11)[path])

    def test_grouped_preview_and_optional_diff(self):
        path = Path('/etc/apt/sources.list')
        text = fixture(12)
        files = {path: text + text.replace('deb ', 'deb-src ')}
        for detailed in (False, True):
            out = io.StringIO()
            with patch.object(u, 'detect', return_value=12), patch.object(u, 'preflight'), \
                 patch.object(u, 'read_sources', return_value=files), patch.object(u, 'upgrade') as upgrade, \
                 patch('sys.stdout', out), patch('sys.argv', ['test', '--dry-run'] + (['--diff'] if detailed else [])):
                u.main()
            upgrade.assert_not_called()
            report = out.getvalue()
            self.assertEqual(report.count('deb + deb-src'), 3)
            self.assertEqual(report.count('--- ' + str(path)), 2 if detailed else 0)
            self.assertEqual('Prepare current release' in report, detailed)
            self.assertEqual('Switch release' in report, detailed)
            self.assertNotIn('\x1b', report)

    def test_filesystems_group_by_device_not_free_space(self):
        size = SimpleNamespace(total=10*u.GIB, free=7.2*u.GIB)
        for boot_device in (1, 2):
            def device(path):
                return SimpleNamespace(st_dev=boot_device if path == '/boot' else 1)
            out = io.StringIO()
            with patch.object(u.os, 'stat', side_effect=device), patch.object(u.shutil, 'disk_usage', return_value=size), \
                 patch('sys.stdout', out):
                u.free_space()
            self.assertEqual(out.getvalue().count('7.20 GiB'), boot_device)
            self.assertIn('/boot', out.getvalue())

    def test_noninteractive_package_operations(self):
        for operation in ('upgrade', 'dist-upgrade', 'check'):
            with patch.object(subprocess, 'run') as run:
                u.apt(operation)
            args, options = run.call_args
            command = args[0]
            self.assertEqual(command[-1], operation)
            self.assertIn('APT::Get::AllowUnauthenticated=false', command)
            self.assertEqual('-y' in command, operation != 'check')
            if operation != 'check':
                self.assertIn('Dpkg::Options::=--force-confold', command)
            self.assertTrue(options['check'])
            self.assertEqual(options['stdin'], subprocess.DEVNULL)
            env = options['env']
            self.assertEqual(env['DEBIAN_FRONTEND'], 'noninteractive')
            self.assertEqual(env['NEEDRESTART_MODE'], 'a')
            self.assertEqual(env['UCF_FORCE_CONFFOLD'], '1')
            self.assertNotIn('UCF_FORCE_CONFFNEW', env)
            self.assertEqual(env['APT_LISTCHANGES_FRONTEND'], 'none')

    def test_cancel_before_package_operations(self):
        with patch.object(u.os, 'geteuid', return_value=0), patch.object(u.sys, 'stdin') as stdin, \
             patch('builtins.input', return_value=''), patch.object(u, 'apt') as apt:
            stdin.isatty.return_value = True
            u.upgrade(12, {}, {}, {})
            apt.assert_not_called()

    def test_cloudpanel_report_is_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'preferences.d').mkdir()
            pin = root / 'preferences.d/00packages.cloudpanel.io.pref'
            original = 'Package: nginx\nPin: origin packages.cloudpanel.io\nPin-Priority: 990\n'
            pin.write_text(original)
            (root / 'sources.list').write_text('deb https://user:secret@packages.cloudpanel.io/private bookworm main\n')
            out = io.StringIO()
            with patch.object(u, 'APT', root), patch.object(u, 'detect', return_value=12), \
                 patch.object(u, 'capture', side_effect=['amd64', 'ii \tcloudpanel\t2.5.0', '']), \
                 patch.object(u, 'upgrade') as upgrade, patch.object(u, 'preflight') as preflight, \
                 patch('sys.stdout', out), patch('sys.argv', ['test', '--diagnose']):
                u.main()
                preflight.assert_not_called()
                upgrade.assert_not_called()
            self.assertEqual(pin.read_text(), original)
            self.assertIn('990', out.getvalue())
            self.assertIn('2.5.0', out.getvalue())
            self.assertIn('packages.cloudpanel.io  bookworm', out.getvalue())
            self.assertNotIn('secret', out.getvalue())
            self.assertNotIn('/private', out.getvalue())

    def test_deb822_report(self):
        rows = list(u.source_summary(Path('debian.sources'), fixture(12, True)))
        self.assertEqual(rows, [('deb.debian.org', 'bookworm bookworm-updates'),
                                ('security.debian.org', 'bookworm-security')])

    def test_vendor_mode(self):
        path = Path('vendor.list')
        vendor = ('deb [arch=amd64 signed-by=/etc/keyrings/vendor.gpg] '
                  'https://packages.cloudpanel.io/ce/v2/deb/bookworm/ stable main\n'
                  'deb https://vendor.example/packages bookworm main\n'
                  'deb https://vendor.example/common ./\n')
        files = {Path('sources.list'): fixture(12), path: vendor}
        with self.assertRaises(ValueError):
            u.plan(files, 12, 13)
        changes = []
        self.assertEqual(u.plan(files, 12, 12, vendors=[])[path], vendor)
        self.assertEqual(u.plan(files, 12, 13, vendors=changes)[path], vendor.replace('bookworm', 'trixie'))
        self.assertEqual(len(changes), 3)
        with self.assertRaises(ValueError):
            u.plan({path: fixture(12) + 'deb [trusted=yes] https://vendor.example bookworm main'}, 12, 13, vendors=[])
        with self.assertRaises(ValueError):
            u.plan({path: fixture(12) + 'deb https://vendor.example bullseye main'}, 12, 13, vendors=[])

    def test_vendor_deb822(self):
        path = Path('vendor.sources')
        data = ('Types: deb\nURIs: https://vendor.example/apt\nSuites: bookworm\n'
                'Architectures: amd64\nComponents: main\nSigned-By: /etc/keyrings/vendor.gpg\n')
        files = {path: data, Path('sources.list'): fixture(12)}
        self.assertEqual(u.plan(files, 12, 13, vendors=[])[path], data.replace('bookworm', 'trixie'))

    def test_protected_removals(self):
        for package in ('cloudpanel', 'nginx', 'php8.2-fpm', 'mysql-server', 'mariadb-server', 'openssh-server',
                        'docker-ce', 'docker-ce-cli', 'containerd.io', 'docker-compose-plugin', 'docker-buildx-plugin'):
            with patch.object(u, 'capture', return_value='Remv ' + package + ' [1.2]'), self.assertRaises(ValueError):
                u.check_removals()
        with patch.object(u, 'capture', return_value='Remv old-library [1.0]'):
            u.check_removals()

    def test_pinned_host_requires_opt_in(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'preferences.d').mkdir()
            pin = root/'preferences.d/00packages.cloudpanel.io.pref'
            pin.write_text('Package: *\nPin: origin packages.cloudpanel.io\nPin-Priority: 1000\n')
            (root/'sources.list').write_text(fixture(12)+'deb https://packages.cloudpanel.io/ce/v2/deb/bookworm/ stable main\n')
            def capture(*args):
                if args[0] == 'dpkg' and '--print-architecture' in args:
                    return 'amd64'
                if 'LIST' in args:
                    return 'LIST=/etc/apt/sources.list PARTS=/etc/apt/sources.list.d/'
                return ''
            with patch.multiple(u, APT=root, RUN=root, KEY=str(pin), detect=lambda:12, capture=capture, free_space=lambda:None), \
                 patch.object(u.os.path, 'lexists', return_value=False), patch.object(u.shutil, 'which', return_value=None), \
                 patch.object(Path, 'is_symlink', lambda path: path.name in ('bin','sbin','lib')), \
                 patch.object(u, 'upgrade') as upgrade, patch('sys.stdout', io.StringIO()) as out:
                with patch('sys.argv', ['test']), self.assertRaisesRegex(ValueError, 'with-vendors'):
                    u.main()
                with patch('sys.argv', ['test','--with-vendors','--dry-run']):
                    u.main()
                upgrade.assert_not_called()
                self.assertIn('/deb/trixie/', out.getvalue())
                with patch('sys.argv', ['test','--with-vendors']):
                    u.main()
                upgrade.assert_called_once()
                self.assertTrue(upgrade.call_args[0][-1])

    def test_cloud_mirrors_with_pins_and_vendor(self):
        path = Path('debian.sources')
        vendor = Path('cloudpanel.list')
        sources = (fixture(12, True)
                   .replace('http://deb.debian.org/debian', 'mirror+file:///etc/apt/mirrors/debian.list')
                   .replace('http://security.debian.org/debian-security',
                            'mirror+file:///etc/apt/mirrors/debian-security.list')
                   .replace('bookworm-updates', 'bookworm-updates bookworm-backports'))
        files = {path: sources, vendor: 'deb https://example.org/ce/bookworm/ stable main\n'}
        vendors, entries = [], []
        current = u.plan(files, 12, 12, vendors=[])
        target = u.plan(files, 12, 13, entries, vendors)
        self.assertEqual(len(vendors), 1)
        self.assertIn('/ce/trixie/', target[vendor])
        self.assertIn('bookworm-backports', [entry.old for entry in entries])
        self.assertNotIn('backports', current[path])
        self.assertIn('Suites: trixie trixie-updates\n', target[path])
        self.assertIn('Suites: trixie-security\n', target[path])
        self.assertEqual(target[path].count('mirror+file:///etc/apt/mirrors/'), 2)
        self.assertEqual(target, u.plan(current, 12, 13, vendors=[]))
        self.assertEqual(target[path], u.plan({path:sources}, 12, 13)[path])

    def test_standalone_backports_and_unknown_mirrors(self):
        path = Path('debian.sources')
        stanza = 'Types: deb\nURIs: mirror+file:/etc/apt/mirrors/debian.list\nSuites: bookworm-backports\nComponents: main\n'
        source = fixture(12, True) + '\n' + stanza
        self.assertIn('Enabled: no\n' + stanza, u.plan({path:source},12,13,vendors=[])[path])
        for invalid in ('mirror+file:///tmp/unknown.list', 'https://login:pass@vendor.example/apt',
                        'mirror+file:///etc/apt/mirrors/debian-security.list'):
            with self.assertRaises(ValueError):
                u.plan({path:source.replace('mirror+file:/etc/apt/mirrors/debian.list',invalid)},12,13,vendors=[])

    def test_docker_ahead_of_bookworm(self):
        uri = 'https://download.docker.com/linux/debian'
        key = '/usr/share/keyrings/docker-archive-keyring.gpg'
        for name, data in [
            ('docker.list', f'deb [arch=amd64 signed-by={key}] {uri} trixie stable\n'),
            ('docker.sources', f'Types: deb\nURIs: {uri}/\nSuites: trixie\nComponents: stable\n'
                               f'Architectures: amd64\nSigned-By: {key}\n')
        ]:
            with self.subTest(name=name):
                path = Path(name)
                files = {Path('sources.list'): fixture(12), path: data}
                preparations = []
                prepared = u.plan(files, 12, 12, vendors=preparations)
                target = u.plan(files, 12, 13, vendors=[])
                self.assertEqual(prepared[path], data.replace('trixie', 'bookworm'))
                self.assertEqual(target[path], data)
                self.assertEqual(target, u.plan(prepared, 12, 13, vendors=[]))
                self.assertTrue(preparations[0][1].endswith(' bookworm'))
                self.assertEqual(files[path], data)
                self.assertEqual(u.plan(files, 12, 12), prepared)
                self.assertEqual(u.plan(files, 12, 13), target)
                self.assertEqual(u.plan(prepared, 12, 13), target)

    def test_default_docker_scope(self):
        for source in ['https://other.example/debian bookworm stable',
                       'https://download.docker.com/linux/debian bookworm test',
                       'https://download.docker.com/linux/debian-extra bookworm stable',
                       'https://download.docker.com/linux/debian bullseye stable']:
            with self.assertRaises(ValueError):
                u.plan({Path('sources.list'): fixture(12) + 'deb [signed-by=/key] ' + source},12,13)
        for opts in ('', '[trusted=yes] ', '[signed-by=/key trusted=yes] '):
            with self.assertRaises(ValueError):
                u.plan({Path('sources.list'): fixture(12) + 'deb ' + opts +
                        'https://download.docker.com/linux/debian bookworm stable'},12,13)

    def test_no_flag_docker_upgrade(self):
        path = Path('docker.list')
        line = ('deb [arch=amd64 signed-by=/usr/share/keyrings/docker-archive-keyring.gpg] '
                'https://download.docker.com/linux/debian trixie stable\n')
        files = {Path('sources.list'):fixture(12), path:line}
        with patch.object(u,'detect',return_value=12), patch.object(u,'preflight') as pre, \
             patch.object(u,'read_sources',return_value=files), patch.object(u,'upgrade') as upgrade, \
             patch.object(u,'report_docker'), patch('sys.argv',['test']), patch('sys.stdout',io.StringIO()) as out:
            u.main()
            pre.assert_called_once_with(12,False)
            self.assertIn('Preparation',out.getvalue())
            upgrade.assert_called_once_with(12, files, u.plan(files,12,12), u.plan(files,12,13), True)
        files[Path('extra.list')] = 'deb https://vendor.example/apt bookworm main'
        with self.assertRaises(ValueError):
            u.plan(files,12,13)

    def test_docker_exception_is_narrow(self):
        uri = 'https://download.docker.com/linux/debian'
        for url, suites in [(uri, ['bullseye']), (uri, ['bookworm', 'trixie']),
                            (uri + '/other', ['trixie']), ('https://vendor.example/apt', ['trixie'])]:
            with self.assertRaisesRegex(ValueError, 'Mixed vendor releases'):
                u.vendor_entry(url, suites, 12, 13, [])

    def test_docker_version_report(self):
        packages = 'ii \tdocker-ce\t5:29.0~debian.13~trixie\nii \tcontainerd.io\t1.7\nrc \tdocker-ce-cli\t1'
        with patch.object(u, 'capture', return_value=packages), patch('sys.stdout', io.StringIO()) as out:
            u.report_docker()
        self.assertIn('debian.13', out.getvalue())
        self.assertIn('containerd.io', out.getvalue())
        self.assertNotIn('docker-ce-cli', out.getvalue())

    def test_candidate(self):
        with patch.object(subprocess, 'check_output', return_value='  Candidate: 12.4+deb12u6'):
            u.check_candidate(12)
            with self.assertRaises(ValueError):
                u.check_candidate(13)


if __name__ == '__main__':
    unittest.main()
