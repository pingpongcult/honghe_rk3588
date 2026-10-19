"""Adapt a fresh Armbian image file; never writes a physical disk or base image."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from configure_apt_mirrors import configure as configure_apt_mirrors
from install_default_software import install as install_default_software


def run(*args):
    return subprocess.check_output(list(map(str, args)), text=True).strip()


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    os.environ['LC_ALL'] = 'C'
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    parser.add_argument('--base', required=True)
    parser.add_argument('--version', required=True)
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error('Offline image adaptation requires root')
    if not args.version or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in args.version):
        parser.error('Invalid version')
    cfg = json.loads(Path(args.config).read_text())
    assert cfg['pipeline'] == 'armbian-experimental'
    source = Path(args.base).resolve()
    assert source.is_file() and source.suffix == '.img'
    out = Path(cfg['output_dir']); out.mkdir(parents=True, exist_ok=True)
    image = out / f'armbian_honghe_rk3588_bookworm_vendor_{args.version}.img'
    assert not image.exists() and image.resolve() != source
    assets = Path(__file__).parent
    evidence = out / ('dts-armbian-' + args.version)
    evidence.mkdir(exist_ok=False)
    parts = json.loads(run('sfdisk', '-J', source))['partitiontable']
    assert parts['label'] == 'gpt' and len(parts['partitions']) == 1, parts
    original_start = parts['partitions'][0]['start']
    run('cp', '--reflink=auto', '--sparse=always', source, image)
    # The upstream family overrides OFFSET to 16MiB. Relocate from the intact
    # base into the NEW image if needed, keeping the partition's full size.
    partition = parts['partitions'][0]
    if original_start < 65536:
        delta = (65536 - original_start) * 512
        with image.open('r+b') as dst, source.open('rb') as src:
            dst.truncate(image.stat().st_size + delta)
            src.seek(original_start * 512); dst.seek(65536 * 512)
            remaining = partition['size'] * 512
            while remaining:
                chunk = src.read(min(4 * 1024**2, remaining))
                assert chunk, 'Truncated base partition'
                dst.write(chunk); remaining -= len(chunk)
            dst.seek(original_start * 512)
            remaining = delta
            while remaining:
                size = min(4 * 1024**2, remaining)
                dst.write(bytes(size)); remaining -= size
        run('sgdisk', '-e', '-d', '1', '-n', f'1:65536:{65536 + partition["size"] - 1}',
            '-t', '1:' + partition['type'], '-u', '1:' + partition['uuid'],
            '-c', '1:' + partition.get('name', 'rootfs'), image)
        parts = json.loads(run('sfdisk', '-J', image))['partitiontable']
    assert parts['partitions'][0]['start'] * 512 >= 32 * 1024 * 1024
    requested_size = cfg['image_size_mib'] * 1024**2
    if image.stat().st_size < requested_size:
        partition = parts['partitions'][0]
        with image.open('r+b') as stream: stream.truncate(requested_size)
        run('sgdisk', '-e', '-d', '1', '-n', f'1:{partition["start"]}:0',
            '-t', '1:' + partition['type'], '-u', '1:' + partition['uuid'],
            '-c', '1:rootfs', image)
        parts = json.loads(run('sfdisk', '-J', image))['partitiontable']
    loop = run('losetup', '--find', '--show', '--partscan', image)
    mount = Path(tempfile.mkdtemp(prefix='.adapt-' + args.version + '-', dir=out))
    mounted = False
    try:
        run('udevadm', 'settle')
        assert run('blkid', '-s', 'TYPE', '-o', 'value', loop + 'p1') == 'ext4'
        # The original 2017 U-Boot needs the legacy ext4 feature set to load
        # /boot from the root partition. Only convert the fresh image copy.
        features = next(line.split(':', 1)[1].split() for line in run('tune2fs', '-l', loop + 'p1').splitlines()
                        if line.startswith('Filesystem features:'))
        check = subprocess.run(['e2fsck', '-fp', loop + 'p1'], capture_output=True, text=True)
        assert check.returncode in (0, 1), check.stdout + check.stderr
        if '64bit' in features: run('resize2fs', '-s', loop + 'p1')
        incompatible = [x for x in ('metadata_csum_seed', 'metadata_csum', 'orphan_file') if x in features]
        if incompatible: run('tune2fs', '-O', ','.join('^' + x for x in incompatible), loop + 'p1')
        check = subprocess.run(['e2fsck', '-fp', loop + 'p1'], capture_output=True, text=True)
        assert check.returncode in (0, 1), check.stdout + check.stderr
        run('resize2fs', loop + 'p1')
        run('tune2fs', '-U', 'random', loop + 'p1')
        uuid = run('blkid', '-s', 'UUID', '-o', 'value', loop + 'p1')
        run('mount', loop + 'p1', mount); mounted = True
        boot = mount / 'boot'
        releases = [p.name for p in (mount / 'lib/modules').iterdir() if p.is_dir()]
        assert len(releases) == 1, releases
        release = releases[0]
        assert release.startswith('6.1.'), release
        native = boot / 'dtb/rockchip/rk3588-orangepi-5-plus.dtb'
        assert native.is_file() and native.resolve().is_relative_to(mount)
        dtb = native.parent / 'rk3588-honghe-e088.dtb'
        run(sys.executable, assets / 'adapt_honghe_dtb.py', '--base', native,
            '--stock', cfg['stock_dtb'], '--flavor', 'ubuntu-6.1.99', '--out', dtb)
        run('fdtput', '-t', 's', dtb, '/', 'model', 'HiteVision HongHe E088 RK3588 (Armbian ' + release + ')')
        run('fdtput', '-t', 's', dtb, '/chosen', 'honghe,os', 'armbian-vendor')
        assert run('fdtget', dtb, '/serial@feb50000', 'status') == 'okay'
        assert run('fdtget', dtb, '/phy@fed90000', 'status') == 'disabled'
        assert run('fdtget', dtb, '/i2c@fd880000', 'status') == 'disabled'
        for node in ('/i2c@fec80000/rk8602@42', '/i2c@fec80000/rk8603@43'):
            run('fdtget', dtb, node, 'regulator-name')
        for node in ('/pcie@fe150000', '/pcie@fe160000', '/sata@fe220000'):
            assert run('fdtget', dtb, node, 'status') == 'okay'
        modules = mount / 'lib/modules' / release
        driver = 'r8168' if any(modules.rglob('r8168.ko*')) else 'r8169'
        assert any(modules.rglob(driver + '.ko*')), 'Missing NIC module'
        assert (mount / 'usr/bin/nmcli').is_file()
        for tool in ('ffmpeg', 'v4l2-ctl', 'gst-launch-1.0', 'gst-inspect-1.0', 'amixer'):
            assert (mount / 'usr/bin' / tool).is_file(), 'Missing recording/audio dependency: ' + tool
        assert (boot / 'Image').is_file() and (boot / 'Image').resolve().is_relative_to(mount)
        assert 'ARM64' in run('file', '-L', boot / 'Image')
        assert (boot / 'uInitrd').is_file()
        run('dumpimage', '-l', boot / 'uInitrd')

        def write(relative, text, mode=0o644):
            p = mount / relative; p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text); p.chmod(mode)

        def install_service(stem):
            target = mount / 'usr/local/sbin' / stem
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(assets / (stem + '.sh'), target); target.chmod(0o755)
            unit = mount / 'etc/systemd/system' / (stem + '.service')
            shutil.copyfile(assets / (stem + '.service'), unit)
            wants = mount / 'etc/systemd/system/multi-user.target.wants'; wants.mkdir(parents=True, exist_ok=True)
            link = wants / unit.name
            if link.is_symlink() or link.exists(): link.unlink()
            link.symlink_to('../' + unit.name)

        for service in ('honghe-poe-network', 'honghe-network-display', 'honghe-audio-init'):
            install_service(service)
        write('etc/NetworkManager/conf.d/20-honghe.conf', '[main]\nno-auto-default=*\n')
        write('etc/NetworkManager/system-connections/honghe-poe-bond.nmconnection',
              '[connection]\nid=honghe-poe-bond\nuuid=7bb4e1f6-e088-4358-8a05-192168010105\n'
              'type=bond\ninterface-name=bond0\nautoconnect=true\nautoconnect-slaves=1\n\n'
              '[bond]\nmode=active-backup\nmiimon=100\n\n[ipv4]\nmethod=auto\n'
              'dhcp-client-id=mac\nmay-fail=false\n\n[ipv6]\nmethod=disabled\n', 0o600)
        write('etc/modules-load.d/honghe-network.conf', driver + '\nbonding\n')
        saved = mount / 'etc/honghe/original-netplan'; saved.mkdir(parents=True, exist_ok=True)
        for p in (mount / 'etc/netplan').glob('*.yaml'): shutil.move(p, saved / p.name)
        write('etc/netplan/20-honghe.yaml', 'network:\n  version: 2\n  renderer: NetworkManager\n', 0o600)
        write('etc/update-motd.d/99-honghe-network', (assets / 'honghe-network-motd.sh').read_text(), 0o755)
        with (mount / 'etc/issue').open('a') as stream:
            stream.write('\nHongHe IP (DHCP): \\4{bond0}\n')
        write('etc/systemd/system/serial-getty@ttyS2.service.d/baud.conf',
              '[Service]\nExecStart=\nExecStart=-/sbin/agetty --noclear -L %I 1500000 vt100\n')
        getty = mount / 'etc/systemd/system/getty.target.wants'; getty.mkdir(parents=True, exist_ok=True)
        fiq = getty / 'serial-getty@ttyFIQ0.service'
        if fiq.exists() or fiq.is_symlink(): fiq.unlink()
        serial = getty / 'serial-getty@ttyS2.service'
        if not serial.is_symlink(): serial.symlink_to('/lib/systemd/system/serial-getty@.service')
        data_uuid = cfg.get('data_uuid', '')
        assert not data_uuid or all(c in '0123456789abcdefABCDEF-' for c in data_uuid)
        fstab = f'UUID={uuid} / ext4 defaults,noatime 0 1\ntmpfs /tmp tmpfs defaults,nosuid 0 0\n'
        if data_uuid: fstab += f'UUID={data_uuid} /data ext4 defaults,noatime,nofail,x-systemd.device-timeout=10s 0 2\n'
        write('etc/fstab', fstab)
        (mount / 'data/recordings').mkdir(parents=True, exist_ok=True)
        write('usr/local/bin/honghe-record', (assets / 'honghe-record.sh').read_text(), 0o755)
        bootargs = (f'root=UUID={uuid} rootfstype=ext4 rw rootwait console=tty1 console=ttyS2,1500000 '
                    'earlycon=uart8250,mmio32,0xfeb50000 irqchip.gicv3_pseudo_nmi=0 '
                    'net.ifnames=0 loglevel=4 no_console_suspend panic=10')
        write('boot/extlinux/extlinux.conf', 'default HongHe-Armbian\ntimeout 30\n\n'
              'label HongHe-Armbian\n    menu label HongHe Armbian vendor DHCP\n'
              '    kernel /boot/Image\n    initrd /boot/uInitrd\n'
              '    fdt /boot/dtb/rockchip/rk3588-honghe-e088.dtb\n    append ' + bootargs + '\n')
        script = ('setenv kernel_addr_r 0x02080000\nsetenv fdt_addr_r 0x08300000\n'
                  'setenv ramdisk_addr_r 0x0a200000\nsetenv bootargs "' + bootargs + '"\n'
                  'if load ${devtype} ${devnum}:1 ${kernel_addr_r} /boot/Image; then\n'
                  ' if load ${devtype} ${devnum}:1 ${ramdisk_addr_r} /boot/uInitrd; then\n'
                  '  if load ${devtype} ${devnum}:1 ${fdt_addr_r} /boot/dtb/rockchip/rk3588-honghe-e088.dtb; then\n'
                  '   fdt addr ${fdt_addr_r}\n   fdt resize 65536\n'
                  '   booti ${kernel_addr_r} ${ramdisk_addr_r} ${fdt_addr_r}\n  fi\n fi\nfi\n')
        write('boot/boot.cmd', script)
        run('mkimage', '-C', 'none', '-A', 'arm64', '-T', 'script', '-d', boot / 'boot.cmd', boot / 'boot.scr')
        write('boot/armbianEnv.txt', f'verbosity=4\nconsole=serial\nfdtfile=rockchip/rk3588-honghe-e088.dtb\nrootdev=UUID={uuid}\nrootfstype=ext4\n')
        write('etc/honghe-image-info', 'Experimental HongHe Armbian vendor 6.1, DHCP, signed stock bootloader\n')
        config = boot / ('config-' + release)
        assert config.is_file()
        config_text = config.read_text()
        pending = [key for key in ('CONFIG_VIDEO_LT6911UXC', 'CONFIG_SND_SOC_ES8316', 'CONFIG_SENSORS_PWM_FAN')
                   if key + '=y' not in config_text and key + '=m' not in config_text]
        for p in (dtb, native, config): shutil.copy2(p, evidence / p.name)
        shutil.copy2(cfg['stock_dtb'], evidence / 'stock-honghe.dtb')
        run('dtc', '-q', '-I', 'dtb', '-O', 'dts', dtb, '-o', evidence / 'rk3588-honghe-e088.dts')
        for service in ('honghe-poe-network', 'honghe-network-display', 'honghe-audio-init'):
            run('bash', '-n', mount / 'usr/local/sbin' / service)
        assert run('fdtget', dtb, '/chosen', 'stdout-path') == 'serial2:1500000n8'
        # Kernel and DTB updates require this board adaptation again.
        status = (mount / 'var/lib/dpkg/status').read_text()
        packages = []
        for paragraph in status.split('\n\n'):
            fields = dict(line.split(': ', 1) for line in paragraph.splitlines() if ': ' in line and not line.startswith(' '))
            name = fields.get('Package', '')
            if name.startswith(('linux-image-', 'linux-dtb-', 'linux-u-boot-')) and fields.get('Status') == 'install ok installed': packages.append(name)
        if packages: run('chroot', mount, 'apt-mark', 'hold', *packages)
        apt_report = configure_apt_mirrors(mount, cfg['apt_mirrors'], evidence,
                                           cfg.get('default_packages', []))
        software_report = install_default_software(mount, cfg, assets, evidence)
        run('sync')
        run('umount', mount); mounted = False
        result = subprocess.run(['e2fsck', '-fn', loop + 'p1'], capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
        (evidence / 'filesystem-check.txt').write_text(result.stdout + result.stderr)
    finally:
        if mounted: run('umount', mount)
        run('losetup', '-d', loop)
        mount.rmdir()
    backup = Path(cfg['backup_dir'])
    chunks = [(64 * 512, (backup / 'gpt_loader_16M.img').read_bytes()[64 * 512:16384 * 512]),
              (16384 * 512, (backup / 'uboot.img').read_bytes()),
              (24576 * 512, (backup / 'trust.img').read_bytes())]
    first = parts['partitions'][0]['start'] * 512
    with image.open('r+b') as stream:
        for offset, data in chunks:
            assert offset + len(data) <= first
            stream.seek(offset); stream.write(data)
    with image.open('rb') as stream:
        for offset, data in chunks:
            stream.seek(offset); assert stream.read(len(data)) == data
    assert 'No problems found' in run('sgdisk', '--verify', image)
    run(sys.executable, assets / 'verify_gpt.py', image, '--report', out / ('gpt-check-' + args.version + '.json'))
    sha = digest(image)
    (out / ('SHA256SUMS.' + args.version)).write_text(sha + '  ' + image.name + '\n')
    manifest = {'pipeline': cfg['pipeline'], 'version': args.version, 'image': str(image),
                'sha256': sha, 'size': image.stat().st_size, 'kernel': release, 'nic_driver': driver,
                'upstream_commit': cfg['upstream_commit'], 'base_sha256': digest(source),
                'kernel_source_commit': cfg['kernel_commit'],
                'base_partition_start_lba': original_start,
                'image_partition_start_lba': parts['partitions'][0]['start'],
                'pending_driver_config': pending, 'hardware_tested': False,
                'held_packages': packages, 'dts_dir': str(evidence),
                'apt_mirrors': apt_report,
                'default_software': software_report,
                'asset_sha256': {p.name: digest(p) for p in assets.iterdir() if p.is_file()}}
    (out / ('build-' + args.version + '.json')).write_text(json.dumps(manifest, indent=2))
    image.chmod(0o644)
    print('HONGHE_ARMBIAN_IMAGE_VERIFIED ' + json.dumps(manifest), flush=True)


if __name__ == '__main__':
    main()
