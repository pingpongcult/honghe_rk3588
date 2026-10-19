#!/usr/bin/python3
"""One-time device-local credentials; never generate them in the build image."""
import json
import os
from pathlib import Path
import re
import secrets
import subprocess

os.umask(0o077)
access = Path('/etc/honghe/panel-access.json')
if access.exists():
    values = json.loads(access.read_text())
else:
    values = {'1panel': {'username': 'admin', 'password': secrets.token_hex(12),
                        'entrance': 'honghe-' + secrets.token_hex(5), 'port': 10086},
              'alist': {'username': 'admin', 'password': secrets.token_hex(12), 'port': 5244}}
    temporary = access.with_suffix('.tmp')
    temporary.write_text(json.dumps(values, indent=2)); temporary.replace(access)
access.chmod(0o600)
ctl = Path('/usr/local/bin/1pctl')
settings = {'ORIGINAL_PASSWORD': values['1panel']['password'],
            'ORIGINAL_ENTRANCE': values['1panel']['entrance']}
text = ctl.read_text()
for key, value in settings.items():
    text, count = re.subn('^' + key + '=.*$', key + '=' + value, text, flags=re.M)
    assert count == 1
ctl.write_text(text); ctl.chmod(0o700)
done = Path('/etc/honghe/panel-initialized')
if not done.exists():
    # The command initializes the database without starting the HTTP service.
    subprocess.run(['/usr/local/bin/alist', 'admin', 'set', values['alist']['password'],
                    '--data', '/var/lib/alist'], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    done.write_text('Per-device credentials initialized\n')
