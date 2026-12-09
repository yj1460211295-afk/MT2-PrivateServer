#!/usr/bin/env python3
"""Mirror the MT2 hot-update asset bundles.

The client keeps its manifest request at
  <AssetbundleUrl>/AssetBundleList.txt?t=<timestamp>
and each listed bundle under the same base. This tool reuses that manifest,
resolves every entry against the base URL, and downloads to a local mirror
that can be served statically (or packed into a single-player build).

Usage:
  # manifest already captured from logcat / proxy
  python tools/fetch_assets.py --list-file out/AssetBundleList.txt ^
      --base https://update-a.locojoy.com/MT2_S/.../StreamingAssets/ ^
      --out out/assets

  # fetch the manifest itself first
  python tools/fetch_assets.py --list-url "https://host/path/AssetBundleList.txt?t=0" ^
      --out out/assets

  # inspect only
  python tools/fetch_assets.py --list-file out/AssetBundleList.txt --dry-run

Manifest tolerance: entries are taken as the first token of each non-empty line;
".unity3d/.ab/.bundle/.bytes/.dat" suffixes are preferred, rows that look like
"name|size|md5" or "name,size,md5" are accepted.
"""
import argparse
import concurrent.futures
import hashlib
import os
import re
import sys
import time
import urllib.parse
import urllib.request

UA = 'UnityPlayer/2021.3.14f1 (UnityWebRequest/1.0, libcurl/7.80.0-DEV)'
EXT = ('.unity3d', '.ab', '.bundle', '.bytes', '.dat', '.assetbundle')


def read_manifest(path):
    with open(path, 'r', encoding='utf-8-sig', errors='ignore') as f:
        return f.read()


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def parse_entries(text):
    entries = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        tok = re.split(r'[|,\s]+', line)[0].strip()
        if not tok or tok in ('/', '..'):
            continue
        if '/' in tok and tok.endswith('/'):
            continue
        entries.append(tok)
    return entries


def hashed_name(name):
    h = hashlib.md5(name.encode()).hexdigest()[:8]
    return h


def download_one(base, name, outdir, retries=3):
    url = urllib.parse.urljoin(base if base.endswith('/') else base + '/', name)
    dst = os.path.join(outdir, name.replace('/', os.sep))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(dst) and os.path.getsize(dst) > 0:
        return (name, 0, 'skip')
    part = dst + '.part'
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=60) as r, open(part, 'wb') as f:
                total = 0
                while True:
                    chunk = r.read(1 << 16)
                    if not chunk:
                        break
                    f.write(chunk)
                    total += len(chunk)
            os.replace(part, dst)
            return (name, total, 'ok')
        except Exception as e:
            last = e
            time.sleep(1 + attempt * 2)
    return (name, 0, 'fail: %s' % last)


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument('--list-url')
    ap.add_argument('--list-file')
    ap.add_argument('--base')
    ap.add_argument('--out', default='out/assets')
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    if args.list_file:
        text = read_manifest(args.list_file)
        base = args.base
    elif args.list_url:
        print('fetch manifest:', args.list_url)
        text = fetch(args.list_url).decode('utf-8', 'ignore')
        base = args.base or args.list_url.rsplit('/', 1)[0] + '/'
        os.makedirs(args.out, exist_ok=True)
        with open(os.path.join(args.out, 'AssetBundleList.txt'), 'w', encoding='utf-8') as f:
            f.write(text)
    else:
        ap.error('need --list-url or --list-file')

    if not base:
        ap.error('need --base (asset root URL) when using --list-file')

    entries = parse_entries(text)
    print('entries:', len(entries))
    for e in entries[:15]:
        print('  ', e)
    if len(entries) > 15:
        print('   ...')

    if args.dry_run:
        return

    os.makedirs(args.out, exist_ok=True)
    ok = skip = fail = 0
    total_bytes = 0
    failures = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(download_one, base, e, args.out) for e in entries]
        for i, fut in enumerate(concurrent.futures.as_completed(futs), 1):
            name, size, status = fut.result()
            total_bytes += size
            if status == 'ok':
                ok += 1
            elif status == 'skip':
                skip += 1
            else:
                fail += 1
                failures.append((name, status))
            if i % 25 == 0 or i == len(futs):
                print('[%d/%d] ok=%d skip=%d fail=%d %.1f MB'
                      % (i, len(futs), ok, skip, fail, total_bytes / 1048576))
    for name, st in failures[:30]:
        print('FAIL', name, st)
    print('done: ok=%d skip=%d fail=%d' % (ok, skip, fail))


if __name__ == '__main__':
    main()
