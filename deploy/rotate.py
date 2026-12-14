"""Run on the host as root. Produces one new high-entropy view key."""
import hashlib
import os
import secrets
import subprocess
from pathlib import Path

os.umask(0o077)
folder = Path('/etc/statbeam')
key = secrets.token_urlsafe(24)
for name, value in [('access.key', key), ('access.sha256', hashlib.sha256(key.encode()).hexdigest())]:
    tmp = folder / (name + '.new')
    tmp.write_text(value + '\n')
    tmp.replace(folder / name)
subprocess.run(['systemctl', 'restart', 'statbeam-web'], check=True)
