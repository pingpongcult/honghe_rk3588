"""Configure and verify domestic APT repositories inside a fresh Armbian root."""
import json
from pathlib import Path
import shutil
import subprocess


def configure(root, mirrors, evidence, packages=()):
    root = Path(root)
    sources = root / 'etc/apt/sources.list.d'
    saved = root / 'etc/honghe/original-apt'
    saved.mkdir(parents=True, exist_ok=True)
    replacements = {
        'http://deb.debian.org/debian': mirrors['debian'],
        'http://security.debian.org/': mirrors['security'],
        'http://apt.armbian.com': mirrors['armbian'],
    }
    for name in ('debian.sources', 'armbian.sources'):
        path = sources / name
        original = path.read_text()
        assert 'Suites: bookworm' in original and 'Signed-By:' in original, name
        shutil.copy2(path, saved / name)
        updated = original
        for old, new in replacements.items():
            assert new.startswith('https://mirrors.ustc.edu.cn/'), new
            updated = updated.replace(old, new.rstrip('/'))
        assert updated != original, 'Unexpected upstream repository: ' + name
        path.write_text(updated)
    # configng is a separate GitHub-hosted repository, not the Armbian mirror.
    # Keep the installed tool and a reversible backup; do not invent a mirror URL.
    config = sources / 'armbian-config.sources'
    if config.exists():
        assert 'https://github.armbian.com/configng' in config.read_text()
        shutil.move(config, saved / config.name)
    files = [root / 'etc/apt/sources.list', *sources.glob('*.sources'), *sources.glob('*.list')]
    active = {str(p.relative_to(root)): p.read_text() for p in files if p.exists()}
    for name, content in active.items():
        for line in content.splitlines():
            if line.strip().startswith(('URIs:', 'deb ', 'deb-src ')):
                assert 'https://mirrors.ustc.edu.cn/' in line, (name, line)
    # Use the host's working DNS only for the offline chroot, then restore the
    # image's systemd-resolved symlink exactly, even when APT fails.
    resolv = root / 'etc/resolv.conf'
    previous = root / 'etc/resolv.conf.honghe-apt-check'
    assert not previous.exists() and not previous.is_symlink()
    resolv.rename(previous)
    device_mount = False
    proc_mount = False
    policy = root / 'usr/sbin/policy-rc.d'
    policy_backup = policy.with_name('policy-rc.d.honghe-build')
    assert not policy_backup.exists()
    had_policy = policy.exists() or policy.is_symlink()
    try:
        if had_policy: policy.rename(policy_backup)
        policy.write_text('#!/bin/sh\nexit 101\n'); policy.chmod(0o755)
        subprocess.run(['mount', '--bind', '/dev', str(root / 'dev')], check=True)
        device_mount = True
        subprocess.run(['mount', '--bind', '/proc', str(root / 'proc')], check=True)
        proc_mount = True
        dns = Path('/run/systemd/resolve/resolv.conf')
        if not dns.is_file(): dns = Path('/etc/resolv.conf')
        shutil.copyfile(dns, resolv)
        result = subprocess.run(['chroot', str(root), 'apt-get',
            '-o', 'APT::Update::Error-Mode=any', '-o', 'Acquire::Retries=2',
            '-o', 'Acquire::https::Timeout=30', 'update'],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=600)
        (Path(evidence) / 'apt-update.txt').write_text(result.stdout)
        print(result.stdout, flush=True)
        assert result.returncode == 0, 'Domestic APT signature/index verification failed'
        if packages:
            installed = subprocess.run(['chroot', str(root), '/usr/bin/env',
                'DEBIAN_FRONTEND=noninteractive', 'apt-get', 'install', '-y',
                '--no-install-recommends', *packages],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=1800)
            (Path(evidence) / 'default-packages-install.txt').write_text(installed.stdout)
            print(installed.stdout, flush=True)
            assert installed.returncode == 0, 'Default package installation failed'
            versions = subprocess.check_output(['chroot', str(root), 'dpkg-query', '-W',
                '-f=${Package}\t${Version}\t${Status}\n', *packages], text=True)
            assert all('install ok installed' in line for line in versions.splitlines())
            (Path(evidence) / 'default-packages.tsv').write_text(versions)
        subprocess.run(['chroot', str(root), 'apt-get', 'clean'], check=True)
    finally:
        if proc_mount:
            subprocess.run(['umount', str(root / 'proc')], check=True)
        if device_mount:
            subprocess.run(['umount', str(root / 'dev')], check=True)
        if resolv.exists() or resolv.is_symlink(): resolv.unlink()
        previous.rename(resolv)
        policy.unlink()
        if had_policy: policy_backup.rename(policy)
    report = {'mirrors': mirrors, 'active_sources': active, 'apt_update_status': 0,
              'signature_verification': 'APT default verification retained',
              'disabled_repository': 'https://github.armbian.com/configng',
              'original_sources_backup': '/etc/honghe/original-apt'}
    (Path(evidence) / 'apt-mirrors.json').write_text(json.dumps(report, indent=2))
    return report
