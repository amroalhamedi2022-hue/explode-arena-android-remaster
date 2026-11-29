from pathlib import Path
from xml.etree import ElementTree as ET
r=Path(__file__).resolve().parents[1]
src=r/'web';dst=r/'android/app/src/main/assets'
sources={p.relative_to(src):p for p in src.rglob('*') if p.is_file()}
android={p.relative_to(dst):p for p in dst.rglob('*') if p.is_file()}
assert sources.keys()==android.keys(),'Legacy Android source mirror must match the web resources'
for relative,p in sources.items():
    assert p.read_bytes()==android[relative].read_bytes(),f'Android source out of sync: {relative}'
manifest=ET.parse(r/'android/app/src/main/AndroidManifest.xml').getroot()
ns='{http://schemas.android.com/apk/res/android}'
assert not any(p.attrib.get(ns+'name')=='android.permission.INTERNET' for p in manifest.findall('uses-permission'))
activity=(r/'android/app/src/main/java/com/explodearena/remaster/MainActivity.java').read_text()
for required in ('WebViewAssetLoader','appassets.androidplatform.net','shouldInterceptRequest','shouldOverrideUrlLoading','Asset not found'):
    assert required in activity
assert (r/'.github/workflows/android-debug.yml').is_file()
print('PASS Android packaging integrity:',len(sources),'source resources exactly synchronized; no INTERNET permission; origin restricted (source inspection only, APK not compiled)')

# The default packaging must start the native engine with the legacy mirror excluded.
native = ET.parse(r/'android/app/src/engineOnly/AndroidManifest.xml').getroot()
launchers = [a for a in native.findall('./application/activity')
             if any(x.attrib.get(ns+'name') == 'android.intent.category.LAUNCHER'
                    for x in a.findall('intent-filter/category'))]
assert [a.attrib.get(ns+'name') for a in launchers] == ['.NativeGameActivity']
assert all(a.attrib.get(ns+'name') != '.MainActivity'
           for a in native.findall('./application/activity'))
assert not any(p.attrib.get(ns+'name')=='android.permission.INTERNET' for p in native.findall('uses-permission'))
print('PASS native launcher manifest and offline permissions (source inspection only)')
