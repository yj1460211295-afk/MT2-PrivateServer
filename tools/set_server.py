"""Rewrite the Unity endpoint table (client-src/assets/Settings.txt).

Usage:
  python tools/set_server.py --show
  python tools/set_server.py --serverlist https://mysrv.example.com
  python tools/set_server.py --ws wss://mysrv.example.com/proxy \
      --http "https://mysrv.example.com/ransmit.cgi?serverId={0}&userid={1}"

Edits both [PlatformSettingTest] and [PlatformSettingRelease] so the client
uses the new endpoints no matter which PlatformParam branch it takes.
Then rebuild: powershell -ExecutionPolicy Bypass -File tools/build_crack.ps1
"""
import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTINGS = os.path.join(ROOT, 'client-src', 'assets', 'Settings.txt')

KEYMAP = {
    'serverlist': 'ServerListURL',
    'role': 'RoleServerURL',
    'ws': 'WebSocketHost',
    'http': 'HttpHost',
    'httpnew': 'HttpHostNew',
    'assetbundle': 'AssetbundleUrl',
    'stable': 'StableResUrl',
}

SECTION_RE = re.compile(r'^\[(PlatformSettingTest|PlatformSettingRelease)\]$')


def load(path):
    with open(path, 'r', encoding='utf-8-sig') as f:
        return f.read().splitlines()


def dump(lines):
    section = None
    for line in lines:
        m = SECTION_RE.match(line.strip())
        if m:
            section = m.group(1)
            print('\n[%s]' % section)
            continue
        if '=' in line and section:
            print('  ' + line)


def rewrite(lines, updates):
    out = []
    section = None
    hits = {k: 0 for k in KEYMAP}
    for line in lines:
        m = SECTION_RE.match(line.strip())
        if m:
            section = m.group(1)
        elif section and '=' in line and not line.strip().startswith('#'):
            key, _, value = line.partition('=')
            for short, full in KEYMAP.items():
                if key.strip() == full and short in updates:
                    line = '%s=%s' % (key.rstrip(), updates[short])
                    hits[short] += 1
        out.append(line)
    return out, hits


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    for short in KEYMAP:
        ap.add_argument('--' + short, dest=short, default=None)
    ap.add_argument('--show', action='store_true')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    if not os.path.exists(SETTINGS):
        print('client project not found:', SETTINGS)
        sys.exit(2)

    lines = load(SETTINGS)
    if args.show:
        dump(lines)
        return

    updates = {k: getattr(args, k) for k in KEYMAP if getattr(args, k)}
    if not updates:
        print('nothing to change; pass --serverlist/--ws/--http/... or --show')
        sys.exit(1)

    out, hits = rewrite(lines, updates)
    for short, n in hits.items():
        if short in updates and n == 0:
            print('WARN: key for --%s not found' % short)
    if args.dry_run:
        dump(out)
        return
    with open(SETTINGS, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(out) + '\n')
    print('Settings.txt updated:', ', '.join('%s=%s' % (k, v) for k, v in updates.items()))
    print('now run: powershell -ExecutionPolicy Bypass -File tools/build_crack.ps1')


if __name__ == '__main__':
    main()
