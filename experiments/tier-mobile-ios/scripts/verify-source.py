#!/usr/bin/env python3
from pathlib import Path
import plistlib
p=Path(__file__).resolve().parents[1]
manifest=plistlib.loads((p/'Resources/Info.plist').read_bytes())
assert manifest['CFBundleIdentifier']=='org.oneirifact.tierprobe'
assert manifest['MinimumOSVersion']=='17.0'
assert manifest['LSRequiresIPhoneOS'] is True
for lang in ('en','de','th'):
    d=(p/f'Resources/{lang}.lproj/Localizable.strings').read_text()
    assert 'source_unverified' in d and 'project_export' in d
s=''.join(x.read_text() for x in (p/'Sources').glob('*.swift'))
assert 'startAccessingSecurityScopedResource' in s
assert 'source' in s and 'sha256' in s and 'applicationSupportDirectory' in s
assert 'URLSession' not in s and 'https://' not in s and 'http://' not in s
print('R267_SOURCE_STATIC_SCREEN_PASS native bundle, scoped file I/O, 3 languages, no network operations')
