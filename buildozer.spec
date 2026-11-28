[app]
title = Cristor TH500 Remote
package.name = cristorremote
package.domain = org.cristor
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,ttf
source.exclude_dirs = bin, .buildozer, venv, __pycache__, .git, .github
version = 1.0

presplash.color = #020B1E

requirements = python3,kivy==2.3.0,pyjnius

orientation = portrait
fullscreen = 0

android.api = 33
android.minapi = 24
android.ndk = 25b
android.ndk_api = 24
android.archs = arm64-v8a
android.accept_sdk_license = True

# صلاحية الأشعة تحت الحمراء لهاتف Redmi Note 11 5G
android.permissions = TRANSMIT_IR

android.allow_backup = False
android.logcat_filters = *:S python:D

p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 1
