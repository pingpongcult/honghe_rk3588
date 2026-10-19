"""Test panel initialization in a disposable overlay, without modifying image."""
import argparse
import http.client
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time


def run(*args):
    return subprocess.check_output(list(map(str, args)), text=True).strip()


def main():
    p = argparse.ArgumentParser(); p.add_argument('image'); p.add_argument('--report', required=True)
    a = p.parse_args()
    image = Path(a.image).resolve(); assert image.is_file()
    # New mount and network namespaces keep the test off the build host's LAN.
    if not Path('/run/honghe-panel-test-namespace').exists():
        raise RuntimeError('Run inside unshare --mount --net after making mounts private')
    loop = run('losetup', '--find', '--show', '--read-only', '--partscan', image)
    directory = Path(tempfile.mkdtemp(prefix='honghe-panel-test-', dir=image.parent))
    mounts = []; processes = []
    try:
        for name in ('lower', 'upper', 'work', 'root'): (directory / name).mkdir()
        lower, root = directory / 'lower', directory / 'root'
        run('mount', '-o', 'ro,noload', loop + 'p1', lower); mounts.append(lower)
        run('mount', '-t', 'overlay', 'overlay', '-o',
            f'lowerdir={lower},upperdir={directory / "upper"},workdir={directory / "work"}', root)
        mounts.append(root)
        for name in ('dev', 'proc'):
            run('mount', '--bind', '/' + name, root / name); mounts.append(root / name)
        assert not (root / 'etc/honghe/panel-access.json').exists()
        run('chroot', root, '/usr/local/sbin/honghe-panel-init')
        secret = root / 'etc/honghe/panel-access.json'
        first = secret.read_bytes(); values = json.loads(first)
        assert secret.stat().st_mode & 0o777 == 0o600
        assert all(len(v['password']) == 24 for v in values.values())
        assert (root / 'etc/honghe/panel-initialized').is_file()
        assert (root / 'var/lib/alist/data.db').is_file()
        run('chroot', root, '/usr/local/sbin/honghe-panel-init')
        assert secret.read_bytes() == first
        assert values['1panel']['password'] in (root / 'usr/local/bin/1pctl').read_text()
        run('ip', 'link', 'set', 'lo', 'up')
        http_checks = {}
        for name, command, port, url in (
                ('alist', ['/usr/local/bin/alist', 'server', '--data', '/var/lib/alist'], 5244, '/'),
                ('1panel-core', ['/usr/local/bin/1panel-core'], 10086,
                 '/' + values['1panel']['entrance'] + '/')):
            process = subprocess.Popen(['chroot', str(root), *command],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            processes.append(process)
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                assert process.poll() is None, name + ' exited before serving HTTP'
                connection = http.client.HTTPConnection('127.0.0.1', port, timeout=2)
                try:
                    connection.request('GET', url); response = connection.getresponse()
                    if response.status in (200, 301, 302, 307, 308):
                        http_checks[name] = response.status; break
                except (OSError, http.client.HTTPException): pass
                finally: connection.close()
                time.sleep(.5)
            assert name in http_checks, name + ' HTTP startup timed out'
        report = {'first_init': 'passed', 'second_init_keeps_credentials': True,
                  'secret_file_mode': '0600', 'alist_database_created': True,
                  'image_mounted_readonly': True, 'network_namespace': 'isolated',
                  'panel_http_status': http_checks, 'docker_and_casaos_runtime_tested': False}
        Path(a.report).write_text(json.dumps(report, indent=2))
        print(json.dumps(report))
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
                try: process.wait(timeout=5)
                except subprocess.TimeoutExpired: process.kill(); process.wait()
        for target in reversed(mounts): run('umount', target)
        run('losetup', '-d', loop)
        # Only this function's generated temporary directory is removed.
        assert directory.parent == image.parent and directory.name.startswith('honghe-panel-test-')
        shutil.rmtree(directory)


if __name__ == '__main__': main()
