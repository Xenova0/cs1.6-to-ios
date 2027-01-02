#!/usr/bin/env python3
"""
Fix the 64-bit string offset bug in the HLSDK headers used by AMX Mod X.

AMX Mod X 1.10 builds against alliedmodders/hlsdk. Its dlls/util.h has:

    #define STRING(offset) ((const char *)(gpGlobals->pStringBase + (unsigned int)(offset)))

On 64-bit Xash3D FWGS, string_t is a signed 32-bit offset into the engine's
string pool and can be NEGATIVE (SV_MakeString returns (int)(ptr - base) when
it fits in int). Casting such an offset to unsigned int zero-extends it to a
huge positive value, so "pStringBase + (unsigned int)offset" points to garbage
memory. The device log from run 14 proved it:

    [AMXX-DBG] MapChange: pStringBase=0x12eb9c028 mapname=-690415964
               (0xd6d916a4) ptr=0x20592d6cc text '?ki?)%????'
    correct pointer: 0x12eb9c028 + (int)0xd6d916a4 = 0x10592d6cc

AMX Mod X core and every AMX Mod X module include this header through
meta_api.h -> sdk_util.h -> <util.h>, so patching this one header fixes all
of them. The script also scans the AMX Mod X source and the HLSDK for any
remaining "pStringBase +" with an unsigned offset and fails the build if one
is found (or if the known macro no longer matches, so an upstream change is
noticed at build time).

usage: amxx_string_patch.py <hlsdk dir> <amxmodx source dir>
"""
import os
import re
import sys


STRING_RE = re.compile(
    r'(#define\s+STRING\(offset\)\s*\(\(const char \*\)\(gpGlobals->pStringBase \+ )'
    r'\(unsigned int\)\(offset\)(\)\))'
)


def patch_util(path, required):
    with open(path, 'rb') as f:
        data = f.read().decode('utf-8')

    crlf = '\r\n' in data
    if crlf:
        data = data.replace('\r\n', '\n')

    if '(int)(offset)))' in data and 'pStringBase + (int)(offset)' in data:
        print(f'[skip] {path}: STRING() already uses (int)(offset)')
        return

    matches = STRING_RE.findall(data)
    if len(matches) != 1:
        if required:
            sys.exit(f'[fail] {path}: expected the unsigned STRING() macro once, found {len(matches)}')
        print(f'[warn] {path}: STRING() macro not found (optional copy)')
        return

    data = STRING_RE.sub(r'\1(int)(offset)\2', data)
    if crlf:
        data = data.replace('\n', '\r\n')
    with open(path, 'wb') as f:
        f.write(data.encode('utf-8'))
    print(f'[ok]   {path}: STRING() now casts the offset with (int)')


def patch_animation(path):
    """Same bug without the STRING() macro: pStringBase + ALLOC_STRING(...)."""
    if not os.path.exists(path):
        return
    with open(path, 'rb') as f:
        data = f.read().decode('utf-8')

    crlf = '\r\n' in data
    if crlf:
        data = data.replace('\r\n', '\n')

    if 'pStringBase + (int)ALLOC_STRING(' in data:
        print(f'[skip] {path}: ALLOC_STRING addition already uses (int)')
        return

    old = 'gpGlobals->pStringBase + ALLOC_STRING('
    n = data.count(old)
    if n == 0:
        return

    data = data.replace(old, 'gpGlobals->pStringBase + (int)ALLOC_STRING(')
    if crlf:
        data = data.replace('\n', '\r\n')
    with open(path, 'wb') as f:
        f.write(data.encode('utf-8'))
    print(f'[ok]   {path}: {n} pStringBase + ALLOC_STRING() use(s) now cast with (int)')


def scan_tree(root, label):
    """Find remaining pStringBase + uses with an unsigned offset."""
    bad = []
    found = []
    exts = ('.c', '.cpp', '.cc', '.h', '.hpp')
    for dirpath, dirnames, filenames in os.walk(root):
        # skip unrelated heavy trees
        dirnames[:] = [d for d in dirnames if d not in ('.git', 'third_party', 'tools', 'compiler', 'plugins', 'editor', 'msvc12')]
        for name in filenames:
            if not name.endswith(exts):
                continue
            path = os.path.join(dirpath, name)
            try:
                with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                    for lineno, line in enumerate(f, 1):
                        if 'pStringBase' not in line or 'pStringBase +' not in line:
                            continue
                        compact = ' '.join(line.split())
                        found.append(f'{path}:{lineno}: {compact}')
                        if ('(unsigned' in compact or '(uintp' in compact or
                                'ALLOC_STRING(' in compact and '(int)ALLOC_STRING(' not in compact):
                            bad.append(f'{path}:{lineno}: {compact}')
            except OSError:
                pass
    if bad:
        for item in bad:
            print(f'[fail] {label} unsigned pStringBase addition: {item}')
        sys.exit(f'[fail] {label}: unsigned pStringBase additions found')
    for item in found:
        print(f'[scan] {item}')
    print(f'[ok]   {label}: no unsigned pStringBase additions left')


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    hlsdk = sys.argv[1]
    amxx = sys.argv[2]

    main_util = os.path.join(hlsdk, 'dlls', 'util.h')
    if not os.path.isfile(main_util):
        sys.exit(f'[fail] missing HLSDK header: {main_util}')
    patch_util(main_util, required=True)

    # Other HLSDK SDK copies (not built by our scripts, kept consistent).
    for rel in ('dmc/dlls/util.h', 'ricochet/dlls/util.h'):
        p = os.path.join(hlsdk, rel)
        if os.path.isfile(p):
            patch_util(p, required=False)
    for rel in ('dlls/animation.cpp', 'dmc/dlls/animation.cpp', 'ricochet/dlls/animation.cpp'):
        patch_animation(os.path.join(hlsdk, rel))

    scan_tree(amxx, 'AMXX')
    scan_tree(os.path.join(hlsdk, 'dlls'), 'HLSDK dlls')
    scan_tree(os.path.join(hlsdk, 'engine'), 'HLSDK engine')
    print('HLSDK STRING() 64-bit patch done.')


if __name__ == '__main__':
    main()
