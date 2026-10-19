"""Run a UTF-8 command file on the build host without logging credentials."""
import argparse
import getpass
import os
import sys
import paramiko

def main():
    p = argparse.ArgumentParser()
    p.add_argument('command_file')
    p.add_argument('--sudo', action='store_true')
    p.add_argument('--upload', nargs=2, action='append', default=[], metavar=('LOCAL','REMOTE'))
    p.add_argument('--download', nargs=2, action='append', default=[], metavar=('REMOTE','LOCAL'))
    args = p.parse_args()
    password = os.environ.get('HONGHE_SSH_PASSWORD') or getpass.getpass('SSH password: ')
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect('192.168.1.109', username='yan', password=password, timeout=15)
    with client.open_sftp() as sftp:
        for local, remote in args.upload:
            sftp.put(local, remote)
    command = open(args.command_file, encoding='utf-8-sig').read()
    if args.sudo:
        stdin, stdout, stderr = client.exec_command('sudo -S -p "" bash -s')
        stdin.write(password + '\n')
    else:
        stdin, stdout, stderr = client.exec_command('bash -s')
    stdin.write(command)
    stdin.flush()
    stdin.channel.shutdown_write()
    channel = stdout.channel
    import time
    while not channel.exit_status_ready() or channel.recv_ready() or channel.recv_stderr_ready():
        if channel.recv_ready():
            sys.stdout.write(channel.recv(65536).decode('utf-8', 'replace'))
            sys.stdout.flush()
        if channel.recv_stderr_ready():
            sys.stderr.write(channel.recv_stderr(65536).decode('utf-8', 'replace'))
            sys.stderr.flush()
        time.sleep(0.05)
    status = channel.recv_exit_status()
    if status == 0 and args.download:
        with client.open_sftp() as sftp:
            for remote, local in args.download:
                print('Downloading ' + remote + ' -> ' + local, flush=True)
                last = [-1]
                def progress(done, total):
                    bucket = int(done * 10 / total) if total else 10
                    if bucket != last[0]:
                        print(f'{bucket * 10}% ({done // 1048576}/{total // 1048576} MiB)', flush=True)
                        last[0] = bucket
                sftp.get(remote, local, callback=progress, max_concurrent_prefetch_requests=64)
    client.close()
    sys.exit(status)

if __name__ == '__main__':
    main()
