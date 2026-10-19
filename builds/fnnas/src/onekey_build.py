"""Upload maintained build assets, build fresh images, and verify downloaded hashes."""
import argparse
import datetime
import getpass
import gzip
import shutil
import hashlib
import json
import os
from pathlib import Path
import shlex
import sys
import time

import paramiko


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    root = Path(__file__).resolve().parents[3]
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', default=str(root / 'configs/fnnas/build.json'))
    parser.add_argument('--distro', choices=['fnnas'], default='fnnas')
    parser.add_argument('--version', default=datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
    parser.add_argument('--no-download', action='store_true')
    parser.add_argument('--output-dir', help='Local artifact directory; choose a disk with enough free space')
    parser.add_argument('--fetch-only', action='store_true', help='Download an existing successful build without rebuilding')
    args = parser.parse_args()
    cfg = json.loads(Path(args.config).read_text(encoding='utf-8-sig'))
    if cfg.get('pipeline') != 'fnnas-experimental':
        parser.error('Use a fnnas-experimental configuration; cross-pipeline configuration is rejected.')
    if not args.version or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in args.version):
        parser.error('Version may contain letters, numbers, underscore and hyphen only.')
    password = os.environ.get('HONGHE_SSH_PASSWORD') or getpass.getpass('Build host SSH password: ')
    # Keep each run's uploaded code immutable while another build is running.
    runs = cfg['remote_project'].rstrip('/') + '/runs'
    run = runs + '/' + args.version
    remote = run + '/assets'
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(cfg['host'], username=cfg['user'], password=password, timeout=15)
    client.get_transport().channel_timeout = 30
    client.get_transport().set_keepalive(20)
    local = Path(args.output_dir).resolve() if args.output_dir else root / 'output/fnnas'
    local.mkdir(parents=True, exist_ok=True)
    try:
        if not args.fetch_only:
            _, out, err = client.exec_command('mkdir -p ' + shlex.quote(runs) + ' && mkdir ' + shlex.quote(run) + ' && mkdir ' + shlex.quote(remote))
            if out.channel.recv_exit_status():
                raise RuntimeError(err.read().decode())
            names = ['onekey_build.py', 'adapt_honghe_dtb.py', 'build_ip105_images.sh', 'verify_ip105_images.sh',
                     'honghe-poe-network.sh', 'honghe-poe-network.service',
                     'honghe-boot-status.sh', 'honghe-boot-status.service',
                     'honghe-network-display.sh', 'honghe-network-display.service', 'honghe-network-motd.sh',
                     'honghe-audio-init.sh', 'honghe-audio-init.service', 'honghe-record.sh', 'honghe-autodiag.sh']
            with client.open_sftp() as sftp:
                for name in names:
                    # Shell files must retain LF when uploaded from Windows.
                    data = (Path(__file__).parent / name).read_text(encoding='utf-8-sig').replace('\r\n', '\n')
                    with sftp.file(remote + '/' + name, 'w') as f:
                        f.write(data.encode())
                    sftp.chmod(remote + '/' + name, 0o755 if name.endswith('.sh') else 0o644)
                with sftp.file(remote + '/build-config.json', 'w') as f:
                    f.write(json.dumps(cfg, indent=2).encode())
            env = {'DISTRO': args.distro, 'VERSION': args.version, 'OUT': cfg['output_dir'],
                   'BACKUP': cfg['backup_dir'], 'STOCK_DTB': cfg['stock_dtb'],
                   'UBUNTU_BASE': cfg['ubuntu_base'], 'FN_BASE': cfg['fnnas_base'],
                   'DATA_UUID': cfg.get('data_uuid', ''),
                   'FN_BOOT_EXTRA_ARGS': cfg.get('fnnas_boot_extra_args', ''),
                   'FN_EARLY_CONSOLE_ONLY': '1' if cfg.get('fnnas_early_console_only', False) else '0',
                   'FN_HEADLESS': '1' if cfg.get('fnnas_headless', False) else '0',
                   'FN_DISABLE_PCIE3': '1' if cfg.get('fnnas_disable_pcie3', False) else '0',
                   'FN_DISABLE_USBDP_PHY': '1' if cfg.get('fnnas_disable_usbdp_phy', False) else '0',
                   'FN_DISABLE_DWC3': '1' if cfg.get('fnnas_disable_dwc3', False) else '0',
                   'FN_DISABLE_GMAC': '1' if cfg.get('fnnas_disable_gmac', False) else '0',
                   'FN_RESCUE_SHELL': '1' if cfg.get('fnnas_rescue_shell', False) else '0',
                   'FN_AUTO_DIAG': '1' if cfg.get('fnnas_auto_diag', False) else '0',
                   'INSTALL_MEDIA_TOOLS': '1' if cfg.get('install_media_tools', False) else '0'}
            command = 'sudo -S -p "" env ' + ' '.join(shlex.quote(k + '=' + v) for k, v in env.items()) + ' bash ' + shlex.quote(remote + '/build_ip105_images.sh')
            stdin, stdout, _ = client.exec_command(command + ' 2>&1')
            stdin.write(password + '\n'); stdin.flush(); stdin.channel.shutdown_write()
            channel = stdout.channel
            with (local / ('build-' + args.version + '.log')).open('w', encoding='utf-8') as log:
                while not channel.exit_status_ready() or channel.recv_ready():
                    if channel.recv_ready():
                        text = channel.recv(65536).decode('utf-8', 'replace')
                        print(text, end='', flush=True); log.write(text); log.flush()
                    time.sleep(.1)
            if channel.recv_exit_status():
                raise RuntimeError('Build failed; inspect the saved log. Existing images were not overwritten.')
        with client.open_sftp() as sftp:
            prefix = cfg['output_dir'].rstrip('/')
            manifest = local / ('build-' + args.version + '.json')
            sums = local / ('SHA256SUMS.' + args.version)
            sftp.get(prefix + '/' + manifest.name, str(manifest))
            sftp.get(prefix + '/' + sums.name, str(sums))
            metadata = json.loads(manifest.read_text())
            (local / ('config-' + args.version + '.json')).write_text(json.dumps(cfg, indent=2), encoding='utf-8')
            if not args.no_download:
                hashes = {line.split(None, 1)[1].strip(): line.split()[0] for line in sums.read_text().splitlines()}
                for image in metadata['images']:
                    destination = local / Path(image).name
                    expected = hashes[image]
                    if destination.exists():
                        with destination.open('rb') as f:
                            digest = hashlib.file_digest(f, 'sha256').hexdigest()
                        if digest == expected:
                            print('Already verified: ' + destination.name, flush=True)
                            continue
                        incomplete = destination.with_name(destination.name + '.incomplete-' + datetime.datetime.now().strftime('%H%M%S'))
                        destination.rename(incomplete)
                        print('Preserved incomplete download: ' + incomplete.name, flush=True)
                    # Compress zero-filled free space for transfer; the final raw
                    # image must match the original server-side SHA-256.
                    cache = runs + '/download-cache'
                    packed = cache + '/' + Path(image).name + '.gz'
                    command = 'mkdir -p ' + shlex.quote(cache) + ' && (test -s ' + shlex.quote(packed) + ' || (gzip -1 -c ' + shlex.quote(image) + ' > ' + shlex.quote(packed + '.tmp') + ' && mv ' + shlex.quote(packed + '.tmp') + ' ' + shlex.quote(packed) + '))'
                    print('Preparing compressed download: ' + destination.name, flush=True)
                    _, compressed_out, compressed_err = client.exec_command(command)
                    if compressed_out.channel.recv_exit_status():
                        raise RuntimeError(compressed_err.read().decode())
                    compressed_local = destination.with_name(destination.name + '.gz.part')
                    temporary = destination.with_name(destination.name + '.part')
                    raw_size = sftp.stat(image).st_size
                    packed_size = sftp.stat(packed).st_size
                    reclaim = sum(p.stat().st_size for p in (temporary, compressed_local) if p.exists())
                    required = raw_size + packed_size + 64 * 1024 * 1024
                    available = shutil.disk_usage(local).free + reclaim
                    if available < required:
                        raise RuntimeError(f'Insufficient space in {local}: need {(required-reclaim)/1024**3:.2f} GiB free. Use --output-dir on another disk, or keep the remote image and retry with --fetch-only.')
                    last_progress = [-1]
                    def progress(done, total):
                        percent = int(done * 100 / total) if total else 100
                        if percent // 10 > last_progress[0]:
                            last_progress[0] = percent // 10
                            print('Download %d%%' % percent, flush=True)
                    if compressed_local.exists() and compressed_local.stat().st_size == packed_size:
                        print('Reusing complete compressed download; raw SHA256 will be checked.', flush=True)
                    else:
                        sftp.get(packed, str(compressed_local), callback=progress, max_concurrent_prefetch_requests=64)
                    print('Decompressing and checking SHA256', flush=True)
                    with gzip.open(compressed_local, 'rb') as src, temporary.open('wb') as dst:
                        shutil.copyfileobj(src, dst, 1024 * 1024)
                    with temporary.open('rb') as f:
                        digest = hashlib.file_digest(f, 'sha256').hexdigest()
                    if digest != expected:
                        raise RuntimeError('Downloaded image hash mismatch: ' + destination.name)
                    temporary.replace(destination)
                    compressed_local.unlink()
                    print('SHA256 verified: ' + digest, flush=True)
            for name in sftp.listdir(prefix):
                if name.startswith('dts-') and name.endswith('-' + args.version):
                    destination = root / 'dts/fnnas' / name
                    destination.mkdir(parents=True, exist_ok=True)
                    for filename in sftp.listdir(prefix + '/' + name):
                        sftp.get(prefix + '/' + name + '/' + filename, str(destination / filename))
        print('Build complete: ' + str(local))
    finally:
        client.close()


if __name__ == '__main__':
    main()
