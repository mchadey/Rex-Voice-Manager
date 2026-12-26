"""Run ONLY in native-install.Dockerfile's disposable, networkless container."""
import base64
import json
import os
from pathlib import Path
import subprocess

assert Path('/run/rvm-native-install-test-marker').is_file() and Path('/.dockerenv').exists()
bootstrap = Path('/var/www/fusionpbx/resources/require.php')
bootstrap.parent.mkdir(parents=True)
bootstrap.write_text('<?php throw new Exception("Synthetic bootstrap must never execute");')
key = 'ssh-ed25519 ' + base64.b64encode(b'\0\0\0\x0bssh-ed25519\0\0\0\x20' + bytes(range(32))).decode()
manifest = Path('/test/manifest.json')
data = {'tenant_domains': ['alpha.example'], 'native_activation': {'public_key': key, 'source_ip': '192.0.2.10'}}
manifest.write_text(json.dumps(data))
command = ['python3', '/test/install.py', '--manifest', str(manifest), '--source', '/test/native']
subprocess.run(command + ['--check'], check=True)
assert not Path('/opt/rvm-connector').exists()
for bad in ['0.0.0.0', '192.0.2.0/24', '192.0.2.10,192.0.2.11', '$(id)']:
    data['native_activation']['source_ip'] = bad
    manifest.write_text(json.dumps(data))
    assert subprocess.run(command + ['--check'], capture_output=True).returncode != 0
data['native_activation']['source_ip'] = '192.0.2.10'
manifest.write_text(json.dumps(data))
subprocess.run(command, check=True)
subprocess.run(command, check=True)  # Identical disabled install is repeatable.
config = Path('/etc/rvm-connector/native.json')
assert json.loads(config.read_text()) == {'enabled': False, 'tenant_domains': ['alpha.example']}
assert config.stat().st_mode & 0o777 == 0o640 and config.stat().st_uid == 0
keys = Path('/var/lib/rvm-connector/ssh/.ssh/authorized_keys').read_text()
assert 'restrict,from="192.0.2.10",command="/usr/local/libexec/rvm-native-ssh"' in keys
rule = Path('/etc/sudoers.d/rvm-native-activation').read_text()
assert rule.strip() == 'rvm_connector ALL=(www-data) NOPASSWD: /usr/local/libexec/rvm-native-activate ""'
assert subprocess.run(['runuser', '-u', 'rvm_connector', '--', 'sudo', '-n', '-u', 'root', 'id'], capture_output=True).returncode != 0
assert subprocess.run(['runuser', '-u', 'rvm_connector', '--', 'sudo', '-n', '-u', 'www-data', '/usr/local/libexec/rvm-native-activate', 'extra'], capture_output=True).returncode != 0
env = dict(os.environ, SSH_ORIGINAL_COMMAND='id')
assert subprocess.run(['runuser', '-u', 'rvm_connector', '--', '/usr/local/libexec/rvm-native-ssh'], env=env, capture_output=True).returncode == 64
env['SSH_ORIGINAL_COMMAND'] = 'rvm-activate'
result = subprocess.run(['runuser', '-u', 'rvm_connector', '--', '/usr/local/libexec/rvm-native-ssh'], input=b'{}', env=env, capture_output=True)
assert result.returncode != 0 and json.loads(result.stdout)['state'] == 'outcome_unknown'
assert b'Synthetic bootstrap' not in result.stderr + result.stdout
before = Path('/opt/rvm-connector/native/activate.php').read_bytes()
config.write_text(json.dumps({'enabled': True, 'tenant_domains': ['alpha.example']}))
assert subprocess.run(command, capture_output=True).returncode != 0
assert Path('/opt/rvm-connector/native/activate.php').read_bytes() == before
print('PASS real isolated install, repeatability, source restrictions, exact sudo, forced command and disabled bootstrap')
