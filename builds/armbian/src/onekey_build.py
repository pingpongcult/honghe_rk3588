"""Independent Armbian build, board adaptation, and verified artifact download."""
import argparse
import datetime
import getpass
import gzip
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import sys
import time
import paramiko
from verify_gpt import verify as verify_gpt


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    root = Path(__file__).resolve().parents[3]
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', default=str(root / 'configs/armbian/build.json'))
    parser.add_argument('--version', default=datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
    parser.add_argument('--output-dir')
    parser.add_argument('--no-download', action='store_true')
    parser.add_argument('--fetch-only', action='store_true')
    parser.add_argument('--reuse-upstream-image', action='store_true')
    args = parser.parse_args()
    config_path = Path(args.config).resolve()
    cfg = json.loads(config_path.read_text(encoding='utf-8-sig'))
    if cfg.get('pipeline') != 'armbian-experimental': parser.error('Wrong build pipeline')
    if not args.version or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in args.version): parser.error('Invalid version')
    password = os.environ.get('HONGHE_SSH_PASSWORD') or getpass.getpass('SSH/sudo password: ')
    local = Path(args.output_dir).resolve() if args.output_dir else root / 'output/armbian'
    local.mkdir(parents=True, exist_ok=True)
    project = cfg['remote_project']; build = project + '/build'
    assets = project + '/runs/' + args.version + '/assets'
    client = paramiko.SSHClient(); client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(cfg['host'], username=cfg['user'], password=password, timeout=20)
    client.get_transport().set_keepalive(20)

    def execute(command, sudo=False):
        if sudo: command = 'sudo -S -p "" ' + command
        stdin, stdout, _ = client.exec_command(command + ' 2>&1')
        if sudo: stdin.write(password + '\n'); stdin.flush()
        stdin.channel.shutdown_write()
        channel = stdout.channel
        with (local / ('build-' + args.version + '.log')).open('a', encoding='utf-8') as log:
            while not channel.exit_status_ready() or channel.recv_ready():
                if channel.recv_ready():
                    text = channel.recv(65536).decode('utf-8', 'replace')
                    print(text, end='', flush=True); log.write(text); log.flush()
                time.sleep(.15)
        if channel.recv_exit_status(): raise RuntimeError('Build failed; review the saved log and use a new version')

    try:
        if not args.fetch_only:
            execute('mkdir -p ' + shlex.quote(project + '/runs/' + args.version) + ' && mkdir ' + shlex.quote(assets))
            with client.open_sftp() as sftp:
                for p in Path(__file__).parent.iterdir():
                    if p.is_file():
                        with sftp.file(assets + '/' + p.name, 'w') as stream:
                            stream.write(p.read_text(encoding='utf-8-sig').replace('\r\n', '\n').encode())
                with sftp.file(assets + '/build-config.json', 'w') as stream: stream.write(json.dumps(cfg, indent=2).encode())
                with sftp.file(assets + '/software-lock.json', 'w') as stream:
                    stream.write((config_path.parent / cfg['software_lock']).read_bytes())
                with sftp.file(assets + '/fan-cycle.json', 'w') as stream:
                    stream.write((config_path.parent / 'fan-cycle.json').read_bytes())
            if not args.reuse_upstream_image:
                # Fetch the pinned framework commit in this dedicated checkout.
                prepare = (f'test -d {shlex.quote(build)}/.git || git clone --depth 1 {shlex.quote(cfg["upstream"])} {shlex.quote(build)}; '
                           f'git -C {shlex.quote(build)} fetch --depth 1 origin {shlex.quote(cfg["upstream_commit"])} && '
                           f'git -C {shlex.quote(build)} checkout --detach {shlex.quote(cfg["upstream_commit"])}')
                execute('bash -eu -c ' + shlex.quote(prepare))
                execute('mkdir -p ' + shlex.quote(build + '/userpatches/config/boards'))
                execute('mkdir -p ' + shlex.quote(build + '/userpatches/extensions'))
                with client.open_sftp() as sftp:
                    for name, remote in [('honghe-e088.csc', '/userpatches/config/boards/honghe-e088.csc'),
                                         ('linux-rk35xx-vendor.config', '/userpatches/linux-rk35xx-vendor.config')]:
                        with sftp.file(build + remote, 'w') as stream:
                            stream.write((Path(__file__).parent / name).read_text().replace('\r\n', '\n').encode())
                    with sftp.file(build + '/userpatches/customize-image.sh', 'w') as stream:
                        stream.write((Path(__file__).parent / 'customize-image.sh').read_text().replace('\r\n', '\n').encode())
                    with sftp.file(build + '/userpatches/extensions/honghe-kernel-pin.sh', 'w') as stream:
                        stream.write((Path(__file__).parent / 'honghe-kernel-pin.sh').read_text().replace('\r\n', '\n').encode())
                switches = ['BOARD=honghe-e088', 'BRANCH=vendor', 'RELEASE=bookworm', 'BUILD_MINIMAL=no',
                            'BUILD_DESKTOP=no', 'KERNEL_CONFIGURE=no', 'OFFSET=32', 'IMAGE_PARTITION_TABLE=gpt',
                            'FIXED_IMAGE_SIZE=' + str(cfg['image_size_mib']), 'COMPRESS_OUTPUTIMAGE=sha,img']
                switches += ['HONGHE_KERNEL_COMMIT=' + cfg['kernel_commit']]
                execute('env DEBIAN_FRONTEND=noninteractive TERM=dumb bash ' + shlex.quote(build + '/compile.sh') + ' ' + ' '.join(switches), sudo=True)
            with client.open_sftp() as sftp:
                images = [x for x in sftp.listdir_attr(build + '/output/images') if x.filename.endswith('.img') and 'honghe' in x.filename.lower()]
                if not images: raise RuntimeError('No matching upstream Armbian image was built')
                base = build + '/output/images/' + max(images, key=lambda x: x.st_mtime).filename
            execute('python3 ' + shlex.quote(assets + '/adapt_image.py') + ' --config ' + shlex.quote(assets + '/build-config.json') +
                    ' --base ' + shlex.quote(base) + ' --version ' + shlex.quote(args.version), sudo=True)
            image = cfg['output_dir'] + '/armbian_honghe_rk3588_bookworm_vendor_' + args.version + '.img'
            report = cfg['output_dir'] + '/dts-armbian-' + args.version + '/panel-init-test.json'
            check = ('mount --make-rprivate /; mount -t tmpfs tmpfs /run; '
                     'touch /run/honghe-panel-test-namespace; python3 ' + shlex.quote(assets + '/verify_panel_init.py') +
                     ' ' + shlex.quote(image) + ' --report ' + shlex.quote(report))
            execute('unshare --mount --net bash -eu -c ' + shlex.quote(check), sudo=True)
        prefix = cfg['output_dir']
        with client.open_sftp() as sftp:
            manifest = local / ('build-' + args.version + '.json')
            sftp.get(prefix + '/' + manifest.name, str(manifest))
            sftp.get(prefix + '/SHA256SUMS.' + args.version, str(local / ('SHA256SUMS.' + args.version)))
            meta = json.loads(manifest.read_text())
        if not args.no_download:
            cache = project + '/download-cache'; packed = cache + '/' + Path(meta['image']).name + '.gz'
            execute('mkdir -p ' + shlex.quote(cache) + ' && gzip -1 -c ' + shlex.quote(meta['image']) + ' > ' + shlex.quote(packed + '.tmp') +
                    ' && mv ' + shlex.quote(packed + '.tmp') + ' ' + shlex.quote(packed))
            target = local / Path(meta['image']).name
            partial = target.with_name(target.name + '.part'); compressed = target.with_name(target.name + '.gz.part')
            with client.open_sftp() as sftp:
                required = meta['size'] + sftp.stat(packed).st_size + 64 * 1024**2
                if shutil.disk_usage(local).free < required: raise RuntimeError('Insufficient local disk space; use --output-dir or --fetch-only on another disk')
                sftp.get(packed, str(compressed), max_concurrent_prefetch_requests=16)
            with gzip.open(compressed, 'rb') as source, partial.open('wb') as output: shutil.copyfileobj(source, output, 1024**2)
            with partial.open('rb') as stream: assert hashlib.file_digest(stream, 'sha256').hexdigest() == meta['sha256']
            if target.exists(): raise RuntimeError('Existing destination is preserved: ' + str(target))
            partial.rename(target); compressed.unlink()
            report = verify_gpt(target)
            (local / ('gpt-check-' + args.version + '.json')).write_text(json.dumps(report, indent=2), encoding='utf-8')
            print('Downloaded complete image; SHA256 ' + meta['sha256'], flush=True)
        with client.open_sftp() as sftp:
            evidence = root / 'dts/armbian' / Path(meta['dts_dir']).name; evidence.mkdir(parents=True, exist_ok=True)
            for name in sftp.listdir(meta['dts_dir']): sftp.get(meta['dts_dir'] + '/' + name, str(evidence / name))
        print('Armbian build complete: ' + str(local))
    finally:
        client.close()


if __name__ == '__main__':
    main()
