#!/usr/bin/env python3
"""Install the bounded SSH native connector; never reload PBX services."""
import argparse
import base64
import ipaddress
import json
import os
from pathlib import Path
import pwd
import re
import subprocess
import tempfile

FILES = ('NativeActivation.php', 'FusionPbxRuntime.php', 'ActivationService.php', 'activate.php')
LIB = Path('/opt/rvm-connector/native')
HOME = Path('/var/lib/rvm-connector/ssh')
LAUNCHER = Path('/usr/local/libexec/rvm-native-activate')
FORCED = Path('/usr/local/libexec/rvm-native-ssh')
SUDO = Path('/etc/sudoers.d/rvm-native-activation')

def validate(manifest, source):
    config = manifest.get('native_activation')
    if not isinstance(config, dict) or set(config) != {'public_key', 'source_ip'}:
        raise ValueError('Native activation requires public_key and source_ip')
    source_ip = str(ipaddress.ip_address(config['source_ip']))
    if ipaddress.ip_address(source_ip).is_unspecified or ipaddress.ip_address(source_ip).is_multicast:
        raise ValueError('An explicit manager egress IP is required')
    parts = config['public_key'].split()
    if len(parts) != 2 or parts[0] != 'ssh-ed25519':
        raise ValueError('Expected an Ed25519 public key without options or comment')
    raw = base64.b64decode(parts[1], validate=True)
    if len(raw) != 51 or raw[:19] != b'\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20':
        raise ValueError('Invalid Ed25519 public key')
    domains = manifest.get('tenant_domains')
    if not isinstance(domains, list) or not domains or any(
        not isinstance(d, str) or len(d) > 253 or not re.fullmatch(
            r'[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+', d, re.I)
        for d in domains):
        raise ValueError('An explicit valid tenant allowlist is required')
    for name in FILES:
        if (source / name).is_symlink() or not (source / name).is_file():
            raise ValueError('Missing or symlinked native source: ' + name)
    return source_ip, ' '.join(parts), sorted(set(d.lower() for d in domains))

def directory(path, uid=0, gid=0, mode=0o755):
    for parent in (path, *path.parents):
        if parent.is_symlink():
            raise ValueError('Symlink in installation path')
    path.mkdir(parents=True, exist_ok=True)
    if path.stat().st_uid not in (0, uid):
        raise ValueError('Unexpected installation directory owner')
    os.chown(path, uid, gid)
    path.chmod(mode)

def write(path, content, mode=0o644, uid=0, gid=0):
    if path.is_symlink():
        raise ValueError('Symlinked installation target')
    fd, temporary = tempfile.mkstemp(prefix='.rvm-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chown(temporary, uid, gid)
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text())
    source_ip, public_key, domains = validate(manifest, args.source)
    if args.check:
        print('PASS native manifest, tenant scope, public key and payload validation; no changes')
        return
    if os.geteuid() != 0:
        raise ValueError('Run the reviewed installer as root on the PBX')
    for executable in ('/usr/bin/php', '/usr/bin/sudo', '/usr/sbin/visudo', '/usr/sbin/useradd'):
        if not os.access(executable, os.X_OK):
            raise ValueError('Required executable unavailable: ' + executable)
    if not Path('/var/www/fusionpbx/resources/require.php').is_file():
        raise ValueError('FusionPBX bootstrap not found')
    runtime = pwd.getpwnam('www-data')
    config_path = Path('/etc/rvm-connector/native.json')
    targets = [LIB / name for name in FILES] + [LAUNCHER, FORCED, SUDO, config_path, HOME / '.ssh/authorized_keys']
    for target in targets:
        if any(p.is_symlink() for p in (target, *target.parents)):
            raise ValueError('Symlink in installation target')
    if config_path.exists():
        current = json.loads(config_path.read_text())
        if current.get('tenant_domains') != domains or current.get('enabled') is not False:
            raise ValueError('Existing activation configuration requires reviewed reconciliation')
    authorized = f'restrict,from="{source_ip}",command="{FORCED}" {public_key}\n'
    keys = HOME / '.ssh/authorized_keys'
    if keys.exists() and keys.read_text() != authorized:
        raise ValueError('Existing connector key requires reviewed rotation')
    for name in FILES:
        subprocess.run(['/usr/bin/php', '-l', str(args.source / name)], check=True, capture_output=True)
    try:
        account = pwd.getpwnam('rvm_connector')
        if account.pw_dir != str(HOME) or account.pw_shell != '/bin/sh':
            raise ValueError('Existing rvm_connector OS account differs; refusing to repurpose it')
    except KeyError:
        subprocess.run(['/usr/sbin/useradd', '--system', '--no-create-home', '--home-dir', str(HOME),
                        '--shell', '/bin/sh', '--password', '!', 'rvm_connector'], check=True)
    directory(LIB)
    directory(LAUNCHER.parent)
    directory(Path('/etc/rvm-connector'), gid=runtime.pw_gid, mode=0o750)
    directory(Path('/var/lib/rvm-connector'))
    directory(Path('/var/lib/rvm-connector/activations'), runtime.pw_uid, runtime.pw_gid, 0o700)
    directory(HOME)
    directory(HOME / '.ssh')
    # Root owns code and authorized_keys; the connector cannot replace its forced command.
    for name in FILES:
        write(LIB / name, (args.source / name).read_bytes())
    write(LAUNCHER, b'#!/bin/sh\nset -eu\n[ "$#" -eq 0 ] || exit 64\nexec /usr/bin/php -d display_errors=0 /opt/rvm-connector/native/activate.php\n', 0o755)
    write(FORCED, b'#!/bin/sh\nset -eu\n[ "${SSH_ORIGINAL_COMMAND:-}" = rvm-activate ] || exit 64\nexec /usr/bin/sudo -n -u www-data -- /usr/local/libexec/rvm-native-activate\n', 0o755)
    rule = b'rvm_connector ALL=(www-data) NOPASSWD: /usr/local/libexec/rvm-native-activate ""\n'
    with tempfile.NamedTemporaryFile() as candidate:
        candidate.write(rule); candidate.flush()
        subprocess.run(['/usr/sbin/visudo', '-cf', candidate.name], check=True, capture_output=True)
    write(SUDO, rule, 0o440)
    config = json.dumps({'enabled': False, 'tenant_domains': domains}, indent=2).encode() + b'\n'
    write(config_path, config, 0o640, 0, runtime.pw_gid)
    # Install access last. A failed installation cannot expose an incomplete service.
    write(HOME / '.ssh/authorized_keys', authorized.encode())
    print('Installed disabled native connector. No PBX database changes or runtime reloads. Isolated acceptance is required before enablement.')

if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        raise SystemExit('Native connector installation failed: ' + str(error))
