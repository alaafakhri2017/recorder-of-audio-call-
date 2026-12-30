"""Adds the accessibility service to the Android manifest (buildozer has no option for it)."""
from pathlib import Path

SERVICE = """
        <service android:name="org.ayat.callrec.CallAccessService"
                 android:label="Call Recorder"
                 android:exported="true"
                 android:permission="android.permission.BIND_ACCESSIBILITY_SERVICE">
            <intent-filter>
                <action android:name="android.accessibilityservice.AccessibilityService" />
            </intent-filter>
            <meta-data android:name="android.accessibilityservice"
                       android:resource="@xml/call_access" />
        </service>
        <service android:name="org.ayat.callrec.CallNameService"
                 android:label="Call Recorder names"
                 android:exported="true"
                 android:permission="android.permission.BIND_NOTIFICATION_LISTENER_SERVICE">
            <intent-filter>
                <action android:name="android.service.notification.NotificationListenerService" />
            </intent-filter>
        </service>
    </application>"""


def after_apk_build(toolchain):
    manifest = Path("src/main/AndroidManifest.xml")   # hook runs inside the dist folder
    text = manifest.read_text(encoding="utf-8")
    if "CallAccessService" not in text:
        manifest.write_text(text.replace("</application>", SERVICE), encoding="utf-8")
    target = Path("src/main/res/xml/call_access.xml")
    target.parent.mkdir(parents=True, exist_ok=True)
    source = Path(__file__).resolve().parent / "res" / "xml" / "call_access.xml"
    target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
