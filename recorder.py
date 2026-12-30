"""Core: MP3 encoding, microphone capture, call detection. Used by GUI and service."""
import array
import ctypes
import json
import os
import threading
import time
from datetime import datetime

try:
    from jnius import autoclass
    from kivy.utils import platform
    ANDROID = platform == "android"
except ImportError:
    ANDROID = False

RATE = 16000       # Hz, mono: enough for speech
KBPS = 64
MODE_NORMAL, MODE_RINGTONE, MODE_IN_CALL, MODE_IN_COMM = 0, 1, 2, 3


# ---------- MP3 encoder ----------
class _Wave(ctypes.Structure):
    _fields_ = [("channels", ctypes.c_int), ("samplerate", ctypes.c_int)]


class _Mpeg(ctypes.Structure):
    _fields_ = [("mode", ctypes.c_int), ("bitr", ctypes.c_int), ("emph", ctypes.c_int),
                ("copyright", ctypes.c_int), ("original", ctypes.c_int)]


class _Config(ctypes.Structure):
    _fields_ = [("wave", _Wave), ("mpeg", _Mpeg)]


class ShineEncoder:
    """libshine (built by buildozer for Android) called through ctypes."""

    def __init__(self, lib="libshine.so"):
        s = self.s = ctypes.CDLL(lib)
        s.shine_initialise.restype = ctypes.c_void_p
        s.shine_initialise.argtypes = [ctypes.POINTER(_Config)]
        s.shine_samples_per_pass.argtypes = [ctypes.c_void_p]
        for f in (s.shine_encode_buffer_interleaved, s.shine_flush):
            f.restype = ctypes.c_void_p
        s.shine_encode_buffer_interleaved.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
        s.shine_flush.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
        s.shine_close.argtypes = [ctypes.c_void_p]
        cfg = _Config()
        s.shine_set_config_mpeg_defaults(ctypes.byref(cfg.mpeg))
        cfg.wave.channels, cfg.wave.samplerate = 1, RATE
        cfg.mpeg.mode, cfg.mpeg.bitr = 3, KBPS          # 3 = mono
        self.h = s.shine_initialise(ctypes.byref(cfg))
        if not self.h:
            raise RuntimeError("MP3 encoder failed to start")
        self.block = s.shine_samples_per_pass(self.h) * 2   # bytes
        self.buf = bytearray()

    def _encode(self, chunk):
        n = ctypes.c_int(0)
        data = (ctypes.c_char * len(chunk)).from_buffer_copy(chunk)
        p = self.s.shine_encode_buffer_interleaved(self.h, data, ctypes.byref(n))
        return ctypes.string_at(p, n.value) if n.value else b""

    def encode(self, pcm):
        self.buf += pcm
        out = bytearray()
        while len(self.buf) >= self.block:
            out += self._encode(bytes(self.buf[:self.block]))
            del self.buf[:self.block]
        return bytes(out)

    def close(self):
        out = bytearray()
        if self.buf:
            out += self._encode(bytes(self.buf).ljust(self.block, b"\0"))
        n = ctypes.c_int(0)
        p = self.s.shine_flush(self.h, ctypes.byref(n))
        if n.value:
            out += ctypes.string_at(p, n.value)
        self.s.shine_close(self.h)
        return bytes(out)


class LameEncoder:
    """Desktop fallback: pip install lameenc"""

    def __init__(self):
        import lameenc
        self.e = lameenc.Encoder()
        self.e.set_bit_rate(KBPS)
        self.e.set_in_sample_rate(RATE)
        self.e.set_channels(1)

    def encode(self, pcm):
        return bytes(self.e.encode(pcm))

    def close(self):
        return bytes(self.e.flush())


def make_encoder():
    try:
        return ShineEncoder()
    except OSError:
        if ANDROID:
            raise
        return LameEncoder()


# ---------- microphone ----------
# Phones differ: if one source gives only zeros, the next one is tried.
SOURCES = ("VOICE_RECOGNITION", "MIC", "VOICE_COMMUNICATION", "UNPROCESSED") if ANDROID else ("PC",)
class AndroidMic:
    def __init__(self, source="VOICE_RECOGNITION"):
        AudioRecord = autoclass("android.media.AudioRecord")
        Source = autoclass("android.media.MediaRecorder$AudioSource")
        Fmt = autoclass("android.media.AudioFormat")
        size = max(AudioRecord.getMinBufferSize(RATE, Fmt.CHANNEL_IN_MONO,
                                                Fmt.ENCODING_PCM_16BIT), 8192)
        self.rec = AudioRecord(getattr(Source, source), RATE, Fmt.CHANNEL_IN_MONO,
                               Fmt.ENCODING_PCM_16BIT, size * 4)
        if self.rec.getState() != AudioRecord.STATE_INITIALIZED:
            self.rec.release()
            raise RuntimeError("Microphone is not available")
        self.tmp = bytearray(3200)          # 0.1 s
        self.rec.startRecording()

    def read(self):
        n = self.rec.read(self.tmp, 0, len(self.tmp))
        return bytes(self.tmp[:n]) if n > 0 else b""

    def close(self):
        self.rec.stop()
        self.rec.release()


class DesktopMic:
    """PC preview: real microphone if 'sounddevice' is installed, else a test tone."""

    def __init__(self):
        try:
            import sounddevice as sd
            self.st = sd.RawInputStream(samplerate=RATE, channels=1, dtype="int16")
            self.st.start()
        except Exception:
            self.st = None

    def read(self):
        if self.st:
            return bytes(self.st.read(1600)[0])
        time.sleep(0.1)
        return array.array("h", [4000 if (i // 18) % 2 else -4000 for i in range(1600)]).tobytes()

    def close(self):
        if self.st:
            self.st.stop()
            self.st.close()


# ---------- volume ----------
TARGET, MAX_GAIN, NOISE = 22000, 8.0, 300


def boost(pcm, gain):
    """Raise quiet parts (the caller on the speaker) without distorting loud ones.
    Takes and returns the gain so that it changes smoothly between chunks."""
    samples = array.array("h", pcm[:len(pcm) // 2 * 2])
    peak = max(map(abs, samples), default=0)
    if peak >= NOISE:                      # do not raise the gain on background noise
        wanted = min(MAX_GAIN, TARGET / peak)
        gain = wanted if wanted < gain else gain + (wanted - gain) * 0.3
    safe = min(gain, 32767 / peak) if peak else gain
    return array.array("h", [max(-32768, int(s * safe)) for s in samples]).tobytes(), gain


# ---------- one recording ----------
class Recording:
    def __init__(self, folder, label="Call"):
        os.makedirs(folder, exist_ok=True)
        self.path = os.path.join(folder, f"{label} {datetime.now():%Y-%m-%d %H-%M-%S}.mp3")
        self.started = time.time()
        self.peak = 0
        self.error = None
        self._stop = threading.Event()
        enc = make_encoder()
        self.index = 0
        self.source = SOURCES[0]
        mic = AndroidMic(self.source) if ANDROID else DesktopMic()
        self._t = threading.Thread(target=self._run, args=(mic, enc), daemon=True)
        self._t.start()

    def _run(self, mic, enc):
        tried_at, gain = time.monotonic(), 1.0
        try:
            with open(self.path, "wb") as f:
                while not self._stop.is_set():
                    pcm = mic.read()
                    if pcm:
                        self.peak = max(self.peak, max(map(abs, array.array("h", pcm[:len(pcm) // 2 * 2]))))
                        louder, gain = boost(pcm, gain)
                        f.write(enc.encode(louder))
                    if (self.peak < 100 and self.index + 1 < len(SOURCES)
                            and time.monotonic() - tried_at > 2):
                        mic, tried_at = self._next_mic(mic), time.monotonic()
                f.write(enc.close())
        except Exception as e:
            self.error = str(e)
        finally:
            if mic:
                mic.close()
            if ANDROID:
                jnius_detach()

    def _next_mic(self, mic):
        mic.close()
        while self.index + 1 < len(SOURCES):
            self.index += 1
            try:
                new = AndroidMic(SOURCES[self.index])
                self.source = SOURCES[self.index]
                return new
            except Exception:
                pass
        return AndroidMic(self.source)

    @property
    def silent(self):
        return self.peak < 100

    def stop(self):
        self._stop.set()
        self._t.join(5)
        return self.path


def jnius_detach():
    try:
        import jnius
        jnius.detach()
    except Exception:
        pass


# ---------- caller name ----------
def add_caller_name(path, caller_file, started):
    """Rename 'Call <date>.mp3' to '<name> <date>.mp3' if this call showed a name."""
    try:
        with open(caller_file, encoding="utf-8") as f:
            stamp, name = f.read().split("\n", 1)
        os.remove(caller_file)
        if float(stamp) < started - 90:          # left over from an earlier call
            return path
        name = "".join(c for c in name if c.isprintable() and c not in '\\/:*?"<>|' and ord(c) < 0x10000)
        name = " ".join(name.split()).strip(". ")[:40]
        if not name:
            return path
        folder, old = os.path.split(path)
        new = os.path.join(folder, f"{name} {old[-23:]}")
        os.replace(path, new)
        return new
    except (OSError, ValueError):
        return path


# ---------- call detection ----------
class CallWatcher:
    """Feed it the audio mode; it answers 'start', 'stop' or None."""

    def __init__(self, incoming_only=True):
        self.incoming_only = incoming_only
        self.rang_at = -100.0
        self.in_call = False
        self.active = False

    def update(self, mode, now):
        if mode == MODE_RINGTONE:
            self.rang_at = now
        call = mode in (MODE_IN_CALL, MODE_IN_COMM)
        action = None
        if call and not self.in_call:
            if not self.incoming_only or now - self.rang_at <= 5:
                self.active, action = True, "start"
        elif not call and self.in_call and self.active:
            self.active, action = False, "stop"
        self.in_call = call
        return action


# ---------- shared files ----------
def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return dict(default)


def write_json(path, data):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(path + ".tmp", path)


def export_to_downloads(context, path):
    """Copy a finished MP3 to Download/CallRecordings so any file manager sees it."""
    ContentValues = autoclass("android.content.ContentValues")
    Downloads = autoclass("android.provider.MediaStore$Downloads")
    values = ContentValues()
    values.put("_display_name", os.path.basename(path))
    values.put("mime_type", "audio/mpeg")
    values.put("relative_path", "Download/CallRecordings")
    resolver = context.getContentResolver()
    uri = resolver.insert(Downloads.EXTERNAL_CONTENT_URI, values)
    out = resolver.openOutputStream(uri)
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                out.write(chunk)
    finally:
        out.close()
