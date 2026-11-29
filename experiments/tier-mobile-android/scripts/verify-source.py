#!/usr/bin/env python3
"""Source-bound security and rights screen for the original Android study only."""
from pathlib import Path
import xml.etree.ElementTree as ET

root=Path(__file__).resolve().parents[1]
manifest=ET.parse(root/'AndroidManifest.xml').getroot()
android='{http://schemas.android.com/apk/res/android}'
assert manifest.attrib['package']=='org.oneirifact.tierprobe'
assert not manifest.findall('uses-permission'), 'no ambient storage/network/device permissions admitted'
app=manifest.find('application')
assert app.attrib[android+'allowBackup']=='false'
assert app.attrib[android+'usesCleartextTraffic']=='false'
activity=app.find('activity')
assert activity.attrib[android+'exported']=='true'
strings=[root/'res/values/strings.xml',root/'res/values-de/strings.xml',root/'res/values-th/strings.xml']
sets=[]
for p in strings:
    entries=ET.parse(p).getroot().findall('string')
    names={e.attrib['name'] for e in entries}
    assert len(entries)==len(names)
    sets.append(names)
assert sets[0]==sets[1]==sets[2] and len(sets[0])==6
java=(root/'src/org/oneirifact/tierprobe/MainActivity.java').read_text()
assert 'Intent.ACTION_OPEN_DOCUMENT' in java
assert 'Intent.ACTION_CREATE_DOCUMENT' in java
assert 'RawProject.read(in)' in java
assert 'openFileOutput(PRIVATE_SOURCE_FILE, MODE_PRIVATE)' in java
assert 'android.permission.INTERNET' not in java
assert 'JSON.parse' not in java and 'JSONObject' not in java
print('R266_SOURCE_SCREEN_PASS package, permissions, EN/DE/TH strings, SAF open/save, sandbox storage')
