#!/usr/bin/env python3
"""Patch GameSDK.getInstallPackageNames() in client-src to return '' without querying PackageManager."""
import os
import re

TARGET = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    'client-src', 'smali', 'com', 'locojoy', 'sdk', 'GameSDK.smali',
)

REPLACEMENT = """.method public static getInstallPackageNames()Ljava/lang/String;
    .locals 1

    const-string v0, ""

    return-object v0
.end method"""


def main() -> None:
    with open(TARGET, 'r', encoding='utf-8') as f:
        src = f.read()

    pattern = re.compile(
        r'\.method public static getInstallPackageNames\(\)Ljava/lang/String;.*?\.end method',
        re.DOTALL,
    )
    if not pattern.search(src):
        raise SystemExit('getInstallPackageNames() not found in ' + TARGET)

    patched, count = pattern.subn(REPLACEMENT, src, count=1)
    assert count == 1
    if patched != src:
        with open(TARGET, 'w', encoding='utf-8', newline='\n') as f:
            f.write(patched)
        print('Patched getInstallPackageNames() in', TARGET)
    else:
        print('Already patched:', TARGET)


if __name__ == '__main__':
    main()
