[app]
title = Call Recorder
package.name = callrec
package.domain = org.ayat
source.dir = .
source.include_exts = py
source.exclude_dirs = data, bin, java, res
source.exclude_patterns = hook.py
version = 1.0
requirements = python3,kivy,pyjnius,libshine,arabic-reshaper
orientation = portrait
fullscreen = 0

android.accept_sdk_license = False
android.api = 34
android.minapi = 33
android.archs = arm64-v8a
android.permissions = RECORD_AUDIO,FOREGROUND_SERVICE,FOREGROUND_SERVICE_MICROPHONE,POST_NOTIFICATIONS
services = Recorder:service.py:foreground:foregroundServiceType=microphone
android.add_src = java
p4a.hook = hook.py

[buildozer]
log_level = 2
warn_on_root = 1
