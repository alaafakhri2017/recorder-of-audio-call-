CALL RECORDER  (Python + Kivy)

1) Test on a PC
   Windows: extract the ZIP, then double-click run_windows.bat
   Or by hand:
   pip install kivy lameenc sounddevice
   python main.py
   Press START, then "Simulate incoming call". A 4 second MP3 appears in the list.

2) Build the APK (Linux, or Windows with WSL Ubuntu)
   sudo apt install git zip unzip openjdk-17-jdk autoconf automake libtool libtool-bin pkg-config cmake libffi-dev libssl-dev
   pip install buildozer cython
   buildozer android debug
   The APK is written to bin/. The first build takes a long time.

3) Install from the PC with USB debugging on (recommended)
   adb install -r bin/*.apk

4) On the phone, one time
   - Open the app, allow microphone and notifications.
   - Tap "Enable accessibility service" and switch on Call Recorder.
     If it says "Restricted setting": App info > 3 dots > Allow restricted settings.
   - Tap START AUTO RECORDING. Tap it again after every phone restart.

Recordings are saved to Download/CallRecordings as MP3.

LIMITS
- Sound comes from the microphone. Use the speaker, or the caller will be faint or missing.
- Screen recording is not used: Android does not let it capture the voice of a call,
  and it asks for your confirmation every time, so it cannot start by itself.
- "Incoming calls only" relies on the phone ringing first. If a WhatsApp or Telegram
  call is not recorded, switch this option off.
- Not tested on a real phone, and the APK has not been built yet.
