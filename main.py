"""Call Recorder: GUI (Kivy). Run on PC with:  python main.py"""
import os
import re
import time

from kivy.app import App
from kivy.clock import Clock
from kivy.core.audio import SoundLoader
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.popup import Popup
from kivy.uix.label import Label

from recorder import (ANDROID, MODE_IN_CALL, MODE_NORMAL, MODE_RINGTONE, CallWatcher,
                      Recording, read_json, write_json)

if ANDROID:
    from android.permissions import Permission, check_permission, request_permissions
    from jnius import autoclass
else:
    Window.size = (390, 780)

KV = """
#:import dp kivy.metrics.dp
<Card@BoxLayout>:
    orientation: 'vertical'
    padding: dp(14)
    spacing: dp(8)
    size_hint_y: None
    height: self.minimum_height
    canvas.before:
        Color:
            rgba: .10, .13, .20, 1
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(18)]
<Pill@Button>:
    bg: .20, .45, .95, 1
    background_normal: ''
    background_down: ''
    background_color: 0, 0, 0, 0
    bold: True
    size_hint_y: None
    height: dp(46)
    canvas.before:
        Color:
            rgba: [c * (.75 if self.state == 'down' else 1) for c in self.bg[:3]] + [1]
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(14)]
<Txt@Label>:
    size_hint_y: None
    text_size: self.width, None
    height: self.texture_size[1]
    halign: 'center'
<Option@BoxLayout>:
    size_hint_y: None
    height: dp(36)
    text: ''
    active: False
    Label:
        text: root.text
        text_size: self.width, None
    Switch:
        size_hint_x: None
        width: dp(90)
        active: root.active
        on_active: root.active = self.active

<Root>:
    orientation: 'vertical'
    padding: dp(16)
    spacing: dp(12)
    Txt:
        text: 'Call Recorder'
        font_size: '24sp'
        bold: True
    Card:
        Txt:
            id: state
            text: 'Off'
            font_size: '18sp'
            bold: True
        Txt:
            id: timer
            text: '00:00'
            font_size: '42sp'
        Txt:
            id: info
            color: .65, .72, .85, 1
        Pill:
            id: power
            text: 'START AUTO RECORDING'
            on_release: app.toggle()
        Option:
            id: incoming
            text: 'Incoming calls only'
            active: True
            on_active: app.save_config()
        Pill:
            id: access
            text: 'Enable accessibility service'
            bg: .55, .35, .85, 1
            on_release: app.open_accessibility()
        Pill:
            id: names
            text: 'Enable caller names'
            bg: .15, .55, .50, 1
            on_release: app.open_names()
        Pill:
            id: simulate
            text: 'Simulate incoming call (PC test)'
            bg: .22, .27, .38, 1
            on_release: app.simulate()
    Txt:
        text: 'Use speaker during the call.'
        font_size: '12sp'
        color: .95, .75, .35, 1
    Txt:
        text: 'Recordings'
        font_size: '17sp'
        bold: True
    ScrollView:
        BoxLayout:
            id: files
            orientation: 'vertical'
            spacing: dp(8)
            size_hint_y: None
            height: self.minimum_height
"""


try:
    from arabic_reshaper import reshape
except ImportError:
    reshape = None


def shown(text):
    """Kivy draws Arabic letters separated and left to right, so prepare them here."""
    if not reshape or not re.search("[\u0600-\u06ff]", text):
        return text
    flipped = reshape(text)[::-1]
    return re.sub("[A-Za-z0-9+]+(?: [A-Za-z0-9+]+)*", lambda m: m.group()[::-1], flipped)


class Root(BoxLayout):
    pass


class CallRecorderApp(App):
    title = "Call Recorder"

    def build(self):
        Window.clearcolor = (.05, .07, .11, 1)
        base = (os.path.join(autoclass("org.kivy.android.PythonActivity").mActivity
                             .getFilesDir().getAbsolutePath(), "callrec")
                if ANDROID else os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"))
        self.folder = os.path.join(base, "recordings")
        os.makedirs(self.folder, exist_ok=True)
        self.config_path = os.path.join(base, "config.json")
        self.status_path = os.path.join(base, "status.json")
        self.enabled, self.rec, self.sound, self.seen = False, None, None, None
        self.message = ""
        Builder.load_string(KV)
        self.ui = Root()
        if ANDROID:   # the service may still be running from before
            self.enabled = time.time() - read_json(self.status_path, {}).get("beat", 0) < 3
        ids = self.ui.ids
        ids.incoming.active = read_json(self.config_path, {}).get("incoming_only", True)
        hidden = ids.simulate if ANDROID else ids.access
        hidden.parent.remove_widget(hidden)
        if not ANDROID:
            ids.names.parent.remove_widget(ids.names)
        if ANDROID:
            request_permissions([Permission.RECORD_AUDIO, "android.permission.POST_NOTIFICATIONS"])
        else:
            self.watcher = CallWatcher()
            self.mode = MODE_NORMAL
        Clock.schedule_interval(self.tick, .4)
        self.load_files()
        return self.ui

    def on_pause(self):
        return True

    def on_stop(self):
        if self.rec:
            self.rec.stop()

    def save_config(self):
        write_json(self.config_path, {"enabled": self.enabled,
                                      "incoming_only": self.ui.ids.incoming.active})

    def toggle(self):
        if ANDROID and not check_permission(Permission.RECORD_AUDIO):
            request_permissions([Permission.RECORD_AUDIO])
            return
        self.enabled = not self.enabled
        self.save_config()
        if ANDROID and self.enabled:
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            autoclass("org.ayat.callrec.ServiceRecorder").start(activity, "")
        if not ANDROID and not self.enabled and self.rec:
            self.finish_desktop()

    def open_accessibility(self):
        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        Intent = autoclass("android.content.Intent")
        activity.startActivity(Intent("android.settings.ACCESSIBILITY_SETTINGS"))

    def open_names(self):
        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        Intent = autoclass("android.content.Intent")
        activity.startActivity(Intent("android.settings.ACTION_NOTIFICATION_LISTENER_SETTINGS"))

    # ----- PC test: ring 1 s, talk 4 s, hang up -----
    def simulate(self):
        if not self.enabled:
            self.message = "Press START first"
            return
        self.mode = MODE_RINGTONE
        Clock.schedule_once(lambda *_: setattr(self, "mode", MODE_IN_CALL), 1)
        Clock.schedule_once(lambda *_: setattr(self, "mode", MODE_NORMAL), 5)

    def finish_desktop(self):
        self.rec.stop()
        self.message = self.rec.error or "Last call saved"
        self.rec = None

    def tick(self, _dt):
        if ANDROID:
            status = read_json(self.status_path, {})
            since, self.message = status.get("since"), status.get("message", self.message)
        else:
            if self.enabled:
                self.watcher.incoming_only = self.ui.ids.incoming.active
                action = self.watcher.update(self.mode, time.monotonic())
                if action == "start":
                    self.rec = Recording(self.folder)
                elif action == "stop" and self.rec:
                    self.finish_desktop()
            since = self.rec.started if self.rec else None
        ids = self.ui.ids
        ids.state.text = "RECORDING" if since else "Waiting for a call" if self.enabled else "Off"
        ids.state.color = (1, .35, .4, 1) if since else (.4, .9, .6, 1) if self.enabled else (.7, .7, .75, 1)
        sec = int(time.time() - since) if since else 0
        ids.timer.text = f"{sec // 60:02d}:{sec % 60:02d}"
        ids.info.text = self.message
        ids.power.text = "STOP AUTO RECORDING" if self.enabled else "START AUTO RECORDING"
        ids.power.bg = (.85, .25, .32, 1) if self.enabled else (.20, .45, .95, 1)
        files = self.list_files()
        if (files, since) != self.seen:
            self.seen = (files, since)
            self.load_files()

    def list_files(self):
        return sorted((f for f in os.listdir(self.folder) if f.endswith(".mp3")),
                      key=lambda f: f[-23:], reverse=True)

    def load_files(self):
        box = self.ui.ids.files
        box.clear_widgets()
        for name in self.list_files():
            path = os.path.join(self.folder, name)
            card = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
            size = os.path.getsize(path) // 1024
            who, when = name[:-4][:-20], name[:-4][-19:]
            label = Label(text=f"{shown(who)}\n{when}   {size} KB", font_name="DejaVuSans",
                          font_size="13sp", halign="left", valign="middle")
            label.bind(size=lambda w, s: setattr(w, "text_size", s))
            card.add_widget(label)
            for text, action in (("Play", self.play), ("Delete", self.confirm_delete)):
                b = Builder.load_string("Pill:\n    size_hint_x: None\n    width: dp(70)\n")
                b.text = text
                if text == "Delete":
                    b.bg = (.45, .18, .24, 1)
                b.bind(on_release=lambda _b, a=action, p=path: a(p))
                card.add_widget(b)
            box.add_widget(card)

    def play(self, path):
        """Press once to play, press again to stop."""
        try:
            playing = self.stop_sound() == path
            if playing:
                return
            if ANDROID:   # Android's own player
                player = autoclass("android.media.MediaPlayer")()
                player.setDataSource(path)
                player.prepare()
                player.start()
            else:
                player = SoundLoader.load(path)
                player.play()
            self.sound, self.sound_path = player, path
        except Exception as e:
            Popup(title="Cannot play", content=Label(text=str(e)[:200], text_size=(dp(280), None)),
                  size_hint=(.9, None), height=dp(220)).open()

    def stop_sound(self):
        """Stop what is playing and return its path, or None if nothing was playing."""
        if not self.sound:
            return None
        playing = self.sound.isPlaying() if ANDROID else self.sound.state == "play"
        self.sound.stop()
        if ANDROID:
            self.sound.release()
        self.sound = None
        return self.sound_path if playing else None

    def confirm_delete(self, path):
        content = BoxLayout(orientation="vertical", spacing=dp(10), padding=dp(10))
        content.add_widget(Label(text="Delete this recording?"))
        button = Builder.load_string("Pill:\n    text: 'Delete'\n    bg: .85, .25, .32, 1\n")
        content.add_widget(button)
        popup = Popup(title="Confirm", content=content, size_hint=(.85, None), height=dp(210))

        def delete(*_):
            self.stop_sound()
            if os.path.exists(path):
                os.remove(path)
            popup.dismiss()
            self.load_files()

        button.bind(on_release=delete)
        popup.open()


if __name__ == "__main__":
    CallRecorderApp().run()
