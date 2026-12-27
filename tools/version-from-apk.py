#!/usr/bin/env python3
"""Write version.json from a built APK, so the site can never disagree with the file people download.

Usage: python3 tools/version-from-apk.py <apk> [--stamp YYYYMMDD-NN] [--notes-file notes.json]

The APK is the only source: versionName, versionCode and the APK file name come out of it.
The stamp is the cache buster the page appends to the download link; it defaults to now in UTC.
"""
import json, os, struct, sys, zipfile
from datetime import datetime, timezone

def parse_manifest(data):
    pos, strings = 8, []
    while pos < len(data):
        ctype, _hsize, csize = struct.unpack_from('<HHI', data, pos)
        if ctype == 0x0001:
            count, _styles, flags, sstart, _sstyle = struct.unpack_from('<IIIII', data, pos + 8)
            utf8 = bool(flags & (1 << 8))
            offs = struct.unpack_from('<%dI' % count, data, pos + 28)
            base = pos + sstart
            for o in offs:
                p = base + o
                if utf8:
                    n = data[p]; p += 1
                    if n & 0x80: n = ((n & 0x7f) << 8) | data[p]; p += 1
                    ln = data[p]; p += 1
                    if ln & 0x80: ln = ((ln & 0x7f) << 8) | data[p]; p += 1
                    strings.append(data[p:p + ln].decode('utf-8', 'replace'))
                else:
                    n = struct.unpack_from('<H', data, p)[0]; p += 2
                    if n & 0x8000:
                        n = ((n & 0x7fff) << 16) | struct.unpack_from('<H', data, p)[0]; p += 2
                    strings.append(data[p:p + n * 2].decode('utf-16-le', 'replace'))
            break
        pos += csize
    out, pos, depth = {}, 8, 0
    while pos < len(data):
        ctype, _hsize, csize = struct.unpack_from('<HHI', data, pos)
        if csize == 0: break
        if ctype == 0x0102:
            name_idx = struct.unpack_from('<I', data, pos + 20)[0]
            attr_start, attr_size, attr_count = struct.unpack_from('<HHH', data, pos + 24)
            name = strings[name_idx] if name_idx < len(strings) else ''
            attrs, apos = {}, pos + 16 + attr_start
            for _ in range(attr_count):
                _ns, aname, raw, _vsize, _res0, vtype, vdata = struct.unpack_from('<IIIHBBI', data, apos)
                key = strings[aname] if aname < len(strings) else ''
                if vtype == 0x03: val = strings[vdata] if vdata < len(strings) else vdata
                elif vtype == 0x10: val = struct.unpack('<i', struct.pack('<I', vdata))[0]
                elif vtype == 0x11: val = vdata
                elif vtype == 0x12: val = bool(vdata)
                else: val = strings[raw] if raw < len(strings) else vdata
                attrs[key] = val; apos += attr_size
            if depth == 0: out['package'] = attrs.get('package')
            if name in ('manifest', 'application') and depth <= 1:
                for k in ('versionName', 'versionCode'):
                    if k in attrs: out[k] = attrs[k]
            depth += 1
        elif ctype == 0x0103:
            depth -= 1
        pos += csize
    return out

def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__); return 1
    apk = args[0]
    stamp = None
    notes = None
    if '--stamp' in args: stamp = args[args.index('--stamp') + 1]
    if '--notes-file' in args:
        notes = json.load(open(args[args.index('--notes-file') + 1], encoding='utf-8'))
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, 'version.json')
    with zipfile.ZipFile(apk) as z:
        info = parse_manifest(z.read('AndroidManifest.xml'))
    old = {}
    if os.path.exists(path):
        old = json.load(open(path, encoding='utf-8'))
    data = {
        'v': stamp or datetime.now(timezone.utc).strftime('%Y%m%d-%H%M'),
        'version': str(info.get('versionName')),
        'versionCode': info.get('versionCode'),
        'url': old.get('url', 'https://ms2sd.github.io/'),
        'notes': notes or old.get('notes', {'ar': '', 'en': ''}),
        'apk': os.path.basename(apk),
    }
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0

if __name__ == '__main__':
    sys.exit(main())
