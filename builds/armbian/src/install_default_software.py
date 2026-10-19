"""Install pinned ARM64 panels offline; start them only on the target device."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from patch_casaos_bond import patch


def install(root, cfg, assets, evidence):
    root, assets, evidence = map(Path, (root, assets, evidence))
    lock = json.loads((assets / 'software-lock.json').read_text())
    cache = Path(cfg['remote_project']) / 'software-cache'
    cache.mkdir(parents=True, exist_ok=True)
    checked = {}

    def write(name, text, mode=0o644):
        p = root / name; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text); p.chmod(mode)

    def fetch(item):
        name = item.get('name', item['url'].rsplit('/', 1)[-1])
        p = cache / name
        if not p.exists():
            temp = p.with_suffix(p.suffix + '.part')
            with urllib.request.urlopen(item['url'], timeout=120) as source, temp.open('wb') as target:
                shutil.copyfileobj(source, target, 1024**2)
            temp.replace(p)
        with p.open('rb') as stream: h = hashlib.file_digest(stream, 'sha256').hexdigest()
        assert h == item['sha256'], 'Archive digest mismatch: ' + name
        checked[name] = h
        return p

    def extract(archive, directory):
        # Downloaded packages must not write outside the isolated staging tree.
        with tarfile.open(archive) as t:
            for m in t.getmembers():
                assert not m.name.startswith('/') and '..' not in Path(m.name).parts, m.name
                assert not m.isdev() and not m.isfifo(), m.name
                if m.issym() or m.islnk():
                    # Official setup scripts link to ../setup-*.sh; the data
                    # filter checks the resolved target stays inside staging.
                    assert not m.linkname.startswith('/'), m.name
            t.extractall(directory, filter='data')

    def enable(name):
        subprocess.run(['systemctl', '--root=' + str(root), 'enable', name], check=True)

    with tempfile.TemporaryDirectory(prefix='honghe-software-', dir=cache) as stage_name:
        stage = Path(stage_name)
        casa = stage / 'casa'; casa.mkdir()
        for component in lock['casaos']['components']: extract(fetch(component), casa)
        sysroot = casa / 'build/sysroot'
        assert (sysroot / 'usr/bin/casaos').is_file()
        shutil.copytree(sysroot, root, dirs_exist_ok=True, symlinks=True)
        for sample in (root / 'etc/casaos').glob('*.sample'):
            target = sample.with_suffix('')
            if not target.exists(): shutil.copy2(sample, target)
        gateway = root / 'etc/casaos/gateway.ini'
        text, count = re.subn(r'^port\s*=.*$', 'port=' + str(lock['casaos']['port']), gateway.read_text(), flags=re.M)
        assert count == 1; gateway.write_text(text)
        patch(root)
        casa_services = [p.name for p in (sysroot / 'usr/lib/systemd/system').glob('casaos*.service')]
        for name in casa_services: enable(name)

        panel = stage / 'panel'; panel.mkdir(); extract(fetch(lock['1panel']), panel)
        source = panel / ('1panel-' + lock['1panel']['version'] + '-linux-arm64')
        for name in ('1panel-core', '1panel-agent', '1pctl'):
            target = root / 'usr/local/bin' / name; target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / name, target); target.chmod(0o700 if name == '1pctl' else 0o755)
        for name, target in [('1panel', '1panel-core'), ('1panel-core', '1panel-core'), ('1panel-agent', '1panel-agent')]:
            p = root / 'usr/bin' / name
            if p.exists() or p.is_symlink(): p.unlink()
            p.symlink_to('/usr/local/bin/' + target)
        shutil.copytree(source / 'lang', root / 'usr/local/bin/lang', dirs_exist_ok=True)
        shutil.copytree(source / 'initscript', root / 'opt/1panel/resource/initscript', dirs_exist_ok=True)
        geo = root / 'opt/1panel/geo'; geo.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / 'GeoIP.mmdb', geo / 'GeoIP.mmdb')
        ctl = root / 'usr/local/bin/1pctl'; text = ctl.read_text()
        for key, value in {'BASE_DIR': '/opt', 'ORIGINAL_PORT': str(lock['1panel']['port']),
                           'ORIGINAL_ENTRANCE': 'pending_first_boot', 'ORIGINAL_USERNAME': 'admin',
                           'ORIGINAL_PASSWORD': 'pending_first_boot', 'LANGUAGE': 'zh'}.items():
            text, count = re.subn('^' + key + '=.*$', key + '=' + value, text, flags=re.M)
            assert count == 1, key
        ctl.write_text(text)
        for name in ('1panel-core.service', '1panel-agent.service'):
            shutil.copy2(source / 'initscript' / name, root / 'etc/systemd/system' / name)
            write('etc/systemd/system/' + name + '.d/honghe-init.conf',
                  '[Unit]\nRequires=honghe-panel-init.service\nAfter=honghe-panel-init.service\n')
            enable(name)

        alist = stage / 'alist'; alist.mkdir(); extract(fetch(lock['alist']), alist)
        shutil.copy2(alist / 'alist', root / 'usr/local/bin/alist')
        (root / 'usr/local/bin/alist').chmod(0o755)
        (root / 'var/lib/alist').mkdir(parents=True, exist_ok=True)
        write('etc/systemd/system/alist.service', '[Unit]\nDescription=AList file manager\n'
              'Requires=honghe-panel-init.service\nAfter=network.target honghe-panel-init.service\n'
              '[Service]\nType=simple\nWorkingDirectory=/var/lib/alist\n'
              'ExecStart=/usr/local/bin/alist server --data /var/lib/alist\nRestart=on-failure\nRestartSec=5\n'
              '[Install]\nWantedBy=multi-user.target\n')
        enable('alist.service')

    compose = root / 'usr/local/lib/docker/cli-plugins/docker-compose'
    compose.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(fetch(lock['compose']), compose); compose.chmod(0o755)

    write('usr/local/sbin/honghe-panel-init', (assets / 'honghe-panel-init.py').read_text(), 0o700)
    write('etc/systemd/system/honghe-panel-init.service', (assets / 'honghe-panel-init.service').read_text())
    enable('honghe-panel-init.service')
    write('usr/local/sbin/honghe-fan-cycle', (assets / 'honghe-fan-cycle.py').read_text(), 0o755)
    write('etc/honghe/fan-cycle.json', (assets / 'fan-cycle.json').read_text())
    write('etc/systemd/system/honghe-fan-cycle.service', (assets / 'honghe-fan-cycle.service').read_text())
    enable('honghe-fan-cycle.service')
    mirrors = cfg.get('docker_mirrors', [])
    assert all(x.startswith('https://') for x in mirrors)
    write('etc/docker/daemon.json', json.dumps({'registry-mirrors': mirrors,
          'data-root': '/data/docker', 'log-driver': 'json-file',
          'log-opts': {'max-size': '10m', 'max-file': '3'}}, indent=2) + '\n')
    # Never let containers fill the eMMC if the SATA disk is missing.
    write('etc/systemd/system/docker.service.d/honghe-data.conf',
          '[Unit]\nRequiresMountsFor=/data\n[Service]\nExecStartPre=/usr/bin/mountpoint -q /data\n')
    data = root / 'DATA'
    if data.is_dir() and not data.is_symlink():
        assert not any(data.iterdir()); data.rmdir()
    if not data.is_symlink(): data.symlink_to('/data/casaos')
    write('etc/systemd/system/honghe-data-directories.service',
          '[Unit]\nDescription=Prepare directories on mounted SATA data disk\nRequiresMountsFor=/data\n'
          'Before=docker.service casaos.service casaos-local-storage.service\n'
          '[Service]\nType=oneshot\nExecStartPre=/usr/bin/mountpoint -q /data\n'
          'ExecStart=/usr/bin/install -d -m 0755 /data/casaos /data/docker /data/recordings\nRemainAfterExit=yes\n'
          '[Install]\nWantedBy=multi-user.target\n')
    enable('honghe-data-directories.service'); enable('docker.service'); enable('chrony.service')
    write('etc/systemd/system/docker.service.d/honghe-directories.conf',
          '[Unit]\nRequires=honghe-data-directories.service\nAfter=honghe-data-directories.service\n')
    for name in ('casaos.service', 'casaos-local-storage.service'):
        write('etc/systemd/system/' + name + '.d/honghe-data.conf',
              '[Unit]\nWants=honghe-data-directories.service\nAfter=honghe-data-directories.service\n')
    assert not (root / 'etc/honghe/panel-access.json').exists()
    assert not (root / 'etc/honghe/panel-initialized').exists()
    for name in ('usr/local/bin/1pctl', 'usr/share/casaos/shell/helper.sh'):
        subprocess.run(['bash', '-n', root / name], check=True)
    commands = [('docker', '--version'), ('docker', 'compose', 'version'),
                ('ifconfig', '--version'), ('chronyd', '-v'), ('alist', 'version')]
    smoke = []
    for command in commands:
        result = subprocess.run(['chroot', str(root), *command], text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        smoke.append('$ ' + ' '.join(command) + '\n' + result.stdout)
        assert result.returncode == 0, smoke[-1]
    (evidence / 'software-command-check.txt').write_text('\n'.join(smoke))
    report = {'versions': {k: v['version'] for k, v in lock.items()}, 'archive_sha256': checked,
              'ports': {k: v['port'] for k, v in lock.items() if 'port' in v}, 'docker_mirrors': mirrors,
              'docker_data_root': '/data/docker', 'credentials': 'Generated on first target boot only',
              'casaos_bond_patch': True, 'runtime_tested_on_new_image': False}
    (evidence / 'default-software.json').write_text(json.dumps(report, indent=2))
    return report
