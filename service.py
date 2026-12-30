"""Android foreground service: waits for calls and records them."""
import os
import time

from jnius import autoclass

from recorder import (CallWatcher, Recording, add_caller_name, export_to_downloads,
                      read_json, write_json)

service = autoclass("org.kivy.android.PythonService").mService
service.setAutoRestartService(False)
audio = service.getSystemService("audio")
BASE = os.path.join(service.getFilesDir().getAbsolutePath(), "callrec")
CONFIG, STATUS = os.path.join(BASE, "config.json"), os.path.join(BASE, "status.json")
FOLDER = os.path.join(BASE, "recordings")
os.makedirs(FOLDER, exist_ok=True)

watcher, rec, message = CallWatcher(), None, ""


def accessibility_on():
    Secure = autoclass("android.provider.Settings$Secure")
    enabled = Secure.getString(service.getContentResolver(), "enabled_accessibility_services")
    return "CallAccessService" in (enabled or "")


def finish():
    global rec, message
    path, silent, error = rec.stop(), rec.silent, rec.error
    source, started = rec.source, rec.started
    rec = None
    if error:
        message = "Recording error: " + error
        return
    state = "ON" if accessibility_on() else "OFF"
    if silent:
        message = f"Last recording is SILENT.\nAccessibility: {state}. All microphone sources tried."
    else:
        message = f"Last call saved ({source})\nAccessibility: {state}"
    path = add_caller_name(path, os.path.join(BASE, "caller.txt"), started)
    try:
        export_to_downloads(service, path)
    except Exception as e:
        message = f"Saved in the app only ({e})"


while True:
    cfg = read_json(CONFIG, {"enabled": True, "incoming_only": True})
    if not cfg.get("enabled"):
        break
    watcher.incoming_only = cfg.get("incoming_only", True)
    action = watcher.update(audio.getMode(), time.monotonic())
    if action == "start" and rec is None:
        try:
            rec = Recording(FOLDER)
        except Exception as e:
            message = f"Could not record: {e}"
    elif action == "stop" and rec:
        finish()
    write_json(STATUS, {"beat": time.time(), "message": message,
                        "since": rec.started if rec else None})
    time.sleep(0.4)

if rec:
    finish()
write_json(STATUS, {"beat": 0, "message": message, "since": None})
service.stopSelf()
