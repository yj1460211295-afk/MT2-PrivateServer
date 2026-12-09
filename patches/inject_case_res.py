"""Inject case-collided resources into the rebuilt APK (APKFS is case-sensitive, NTFS is not).

Preserves each entry's original compression method. resources.arsc is forced
STORED: Android 11+ refuses to install targetSdk 30 APKs with a compressed
resource table.
"""
import sys, zipfile, shutil

SRC_ORIG = r'D:\crackMT2\base.apk'
src_apk = sys.argv[1]
dst_apk = sys.argv[2]
EXTRA = ['res/Hi.png', 'res/IN.xml']
STORE_ASIS = {'resources.arsc'}

zorig = zipfile.ZipFile(SRC_ORIG)
extras = {n: zorig.read(n) for n in EXTRA}
zin = zipfile.ZipFile(src_apk)
have = set(zin.namelist())

tmp = dst_apk + '.tmp'
with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zout:
    for info in zin.infolist():
        data = zin.read(info.filename)
        zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
        if info.filename in STORE_ASIS:
            zi.compress_type = zipfile.ZIP_STORED
        else:
            zi.compress_type = info.compress_type
        zi.external_attr = info.external_attr
        zout.writestr(zi, data)
    for n, data in extras.items():
        if n in have:
            continue
        zi = zipfile.ZipInfo(n, date_time=(2024, 1, 1, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_DEFLATED
        zout.writestr(zi, data)
zin.close()
zorig.close()
shutil.move(tmp, dst_apk)
print('injected', [n for n in extras if n not in have])
