"""Inject case-collided resources into the rebuilt APK.

The original APK ships two pairs of files that differ only by letter case:
  res/Hi.png + res/hI.png
  res/IN.xml + res/in.xml
NTFS is case-insensitive, so apktool round-trip loses one of each pair and the
client hits Resources$NotFoundException. The APK filesystem is case-sensitive,
so the missing variants are re-added as zip entries after the build.

Source of the two extras: resources/case-res/ (pre-extracted from the original
base.apk). resource.arsc is forced STORED because Android 11+ refuses to install
targetSdk 30 APKs with a compressed resource table.
"""
import os
import shutil
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASE_DIR = os.path.join(ROOT, 'resources', 'case-res')
EXTRA = ['res/Hi.png', 'res/IN.xml']
STORE_ASIS = {'resources.arsc'}


def load_extras():
    extras = {}
    for name in EXTRA:
        p = os.path.join(CASE_DIR, name.split('/')[-1])
        if not os.path.exists(p):
            raise SystemExit('missing case resource: %s' % p)
        with open(p, 'rb') as f:
            extras[name] = f.read()
    return extras


def main():
    if len(sys.argv) != 3:
        raise SystemExit('usage: inject_case_res.py <unsigned.apk> <out.apk>')
    src_apk, dst_apk = sys.argv[1], sys.argv[2]
    extras = load_extras()

    zin = zipfile.ZipFile(src_apk)
    have = set(zin.namelist())
    tmp = dst_apk + '.tmp'
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = zipfile.ZIP_STORED if info.filename in STORE_ASIS else info.compress_type
            zi.external_attr = info.external_attr
            zout.writestr(zi, data)
        for name, data in extras.items():
            if name in have:
                continue
            zi = zipfile.ZipInfo(name, date_time=(2024, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zout.writestr(zi, data)
    zin.close()
    shutil.move(tmp, dst_apk)
    print('injected', [n for n in extras if n not in have])


if __name__ == '__main__':
    main()
