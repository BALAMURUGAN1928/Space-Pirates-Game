import os
import sys
import math
import random
import socket
import threading
import json
import time
from copy import deepcopy

# Resolve base directory path
BASE_DIR = os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else os.getcwd()
ASSETS_DIR = BASE_DIR
from kivy.resources import resource_add_path
resource_add_path(BASE_DIR)

CURRENT_ROCK_DATA = {
    "path": os.path.join(ASSETS_DIR, "rock_asset_1.png"),
    "base_rgba": (0.25, 0.27, 0.35, 1.0),
    "top_rgba": (0.37, 0.41, 0.50, 1.0),
    "outline_rgba": (0.14, 0.16, 0.20, 1.0)
}

PORT = 5555
DISCOVERY_PORT = 5556   # UDP: lets a joiner find the host from the room code alone
MAX_PLAYERS = 6

# ---------------------- SOUND CONTROLLER ---------------------

class SoundController:
    """Android/desktop-compatible audio using Kivy SoundLoader."""
    def __init__(self):
        from kivy.core.audio import SoundLoader
        self.SoundLoader = SoundLoader
        self.volume = 0.8
        names = ['test', 'leap', 'clash', 'coin', 'protect', 'whoosh', 'match', 'explosion', 'click']
        self.sound_files = {n: os.path.join(ASSETS_DIR, f'sfx_{n}.wav') for n in names}
        self.sounds = {}
        self._load_sounds()

    def _load_sounds(self):
        for name, path in self.sound_files.items():
            try:
                if os.path.exists(path):
                    sound = self.SoundLoader.load(path)
                    if sound:
                        sound.volume = self.volume
                        self.sounds[name] = sound
            except Exception as exc:
                print(f'[Audio Load Error] {name}: {exc}')

    def play(self, name):
        if self.volume <= 0.01:
            return
        sound = self.sounds.get(name)
        if sound:
            try:
                sound.stop()
                sound.volume = self.volume
                sound.play()
            except Exception as exc:
                print(f'[Audio Error] {name}: {exc}')

    def set_volume(self, val):
        self.volume = max(0.0, min(1.0, float(val)))
        for sound in self.sounds.values():
            try:
                sound.volume = self.volume
            except Exception:
                pass

SOUNDS = SoundController()

_REQUIRED_ASSETS = (
    'space_bg.png', 'rock_btn.png', 'rock_input.png', 'clash_cloud.png',
    'star_coin.png', 'bomb.png', 'explosion.png', 'bank_vault.png',
    'status_ready.png', 'status_not_ready.png',
    'sfx_click.wav', 'sfx_coin.wav', 'sfx_clash.wav'
)
_MISSING_ASSETS = [n for n in _REQUIRED_ASSETS if not os.path.exists(os.path.join(ASSETS_DIR, n))]
if _MISSING_ASSETS:
    print('[Asset Warning] Missing packaged assets:', ', '.join(_MISSING_ASSETS))

# ---------------------- KIVY IMPORTS ---------------------
from kivy.app import App
from kivy.uix.screenmanager import ScreenManager, Screen, FadeTransition
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.textinput import TextInput
from kivy.uix.slider import Slider
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.clock import Clock
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.graphics import Color, RoundedRectangle, Line, Rectangle, PushMatrix, PopMatrix, Rotate, Ellipse
from kivy.animation import Animation
from kivy.uix.popup import Popup
from kivy.utils import escape_markup as esc

# ---------------------- THEMES / MATCH STYLE ---------------------

SOLO_NAMES = ["YOU", "AI 1", "AI 2", "AI 3", "AI 4", "AI 5"]
ACTIVE_PLAYER_COUNT = 4
ACTIVE_PLAYER_NAMES = SOLO_NAMES[:4]

SPACE_NICKNAMES = [
    "StarLord", "Viper", "Ghost", "Titan", "Cosmo", "Blaze", "Shadow", "Nova",
    "Eclipse", "Falcon", "Raptor", "Astro", "Comet", "Nebula", "Zenith", "Prowler",
    "Specter", "Cipher", "Drifter", "Pulse", "Havoc", "Striker", "Obsidian", "Phantom",
    "Starlight", "Vortex", "Apex", "Zero", "Onyx", "Quantum", "Hyper", "Solar"
]

# (color, bg_tint, hex) - one per seat
PALETTE = [
    ((0.85, 0.22, 0.22, 1.0), (0.45, 0.12, 0.12, 0.95), "e03838"),
    ((0.22, 0.78, 0.35, 1.0), (0.12, 0.42, 0.18, 0.95), "38c759"),
    ((0.20, 0.55, 0.92, 1.0), (0.10, 0.28, 0.50, 0.95), "338ceb"),
    ((0.72, 0.22, 0.85, 1.0), (0.38, 0.10, 0.45, 0.95), "b838d9"),
    ((0.95, 0.65, 0.15, 1.0), (0.48, 0.32, 0.08, 0.95), "f2a627"),
    ((0.15, 0.85, 0.85, 1.0), (0.08, 0.45, 0.45, 0.95), "26d9d9"),
]

DEFAULT_THEME = {
    "color": (0.2, 0.8, 0.9, 1.0), "bg_tint": (0.1, 0.3, 0.4, 0.95), "hex": "33ccff",
    "side": "left", "asset": os.path.join(ASSETS_DIR, "char_sprite_1.png"), "nickname": "Pirate"
}

ALL_PLAYER_THEMES = {}
ALL_100_SPRITES = [os.path.join(ASSETS_DIR, f"char_sprite_{i}.png") for i in range(1, 101)]
ALL_50_ROCKS = [os.path.join(ASSETS_DIR, f"rock_asset_{i}.png") for i in range(1, 51)]


def theme_for(name):
    return ALL_PLAYER_THEMES.get(name, DEFAULT_THEME)


def rock_palette(idx):
    hue_type = idx % 6
    if hue_type == 0:
        return (0.25, 0.27, 0.35, 1.0), (0.37, 0.41, 0.50, 1.0), (0.14, 0.16, 0.20, 1.0)
    if hue_type == 1:
        return (0.43, 0.14, 0.14, 1.0), (0.63, 0.22, 0.22, 1.0), (0.22, 0.06, 0.06, 1.0)
    if hue_type == 2:
        return (0.14, 0.31, 0.22, 1.0), (0.22, 0.49, 0.33, 1.0), (0.08, 0.18, 0.12, 1.0)
    if hue_type == 3:
        return (0.43, 0.33, 0.14, 1.0), (0.67, 0.53, 0.22, 1.0), (0.24, 0.18, 0.06, 1.0)
    if hue_type == 4:
        return (0.29, 0.16, 0.41, 1.0), (0.45, 0.25, 0.61, 1.0), (0.16, 0.08, 0.24, 1.0)
    return (0.14, 0.29, 0.41, 1.0), (0.24, 0.49, 0.65, 1.0), (0.08, 0.18, 0.25, 1.0)


def new_match_style(count):
    """Random look of a match. Only indexes (no paths) so it can be sent over the network."""
    count = max(1, count)
    return {
        "rock": random.randint(1, 50),
        "sprites": random.sample(range(1, 101), count),
        "nicks": random.sample(range(len(SPACE_NICKNAMES)), count),
    }


def apply_match_style(style, names):
    """Applies the same style on every machine (host decides, everyone applies)."""
    global CURRENT_ROCK_DATA
    idx = int(style.get("rock", 1))
    base, top, outline = rock_palette(idx)
    CURRENT_ROCK_DATA = {
        "path": os.path.join(ASSETS_DIR, f"rock_asset_{idx}.png"),
        "base_rgba": base, "top_rgba": top, "outline_rgba": outline
    }
    sprites = style.get("sprites") or [1]
    nicks = style.get("nicks") or [0]
    for i, n in enumerate(names):
        pal = PALETTE[i % len(PALETTE)]
        ALL_PLAYER_THEMES[n] = {
            "color": pal[0], "bg_tint": pal[1], "hex": pal[2],
            "side": "left" if i % 2 == 0 else "right",
            "asset": os.path.join(ASSETS_DIR, f"char_sprite_{sprites[i % len(sprites)]}.png"),
            "nickname": SPACE_NICKNAMES[nicks[i % len(nicks)] % len(SPACE_NICKNAMES)]
        }


def randomize_match_assets():
    """Single player: style for all 6 possible seats."""
    apply_match_style(new_match_style(len(SOLO_NAMES)), SOLO_NAMES)


randomize_match_assets()


def clean_name(raw, default="PLAYER"):
    s = str(raw or "").replace("[", "").replace("]", "").replace("&", "")
    s = " ".join(s.split()).upper()[:12]
    return s or default


def unique_name(name, taken):
    if name not in taken:
        return name
    i = 2
    while f"{name[:10]} {i}" in taken:
        i += 1
    return f"{name[:10]} {i}"


def get_local_ip():
    for target in (('8.8.8.8', 80), ('10.255.255.255', 1), ('192.168.255.255', 1)):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(target)
            ip = s.getsockname()[0]
            if ip and not ip.startswith('127.'):
                return ip
        except Exception:
            pass
        finally:
            s.close()
    return '127.0.0.1'


# ---------------------- LAN NETWORK LAYER ---------------------

class Net:
    """All socket work. Socket threads never touch the UI: everything is handed
    to the Kivy main thread through Clock.schedule_once."""

    def __init__(self):
        self.lock = threading.RLock()
        self.packet_handler = None   # client: called on main thread with every packet
        self.action_handler = None   # host: called on main thread (name, action)
        self.player_left_cb = None   # host: called on main thread when someone disconnects
        self.client_send_lock = threading.Lock()
        self._init_fields()

    def _init_fields(self):
        self.is_host = False
        self.running = False
        self.in_game = False
        self.room_code = ""
        self.my_id = None
        self.my_name = "PLAYER 1"
        self.server_socket = None
        self.client_socket = None
        self.udp_socket = None
        self.conns = {}      # pid -> (socket, send_lock)
        self.players = {}    # pid -> {"name", "ready"}
        self.next_id = 2

    # ---- common ----
    def snapshot_players(self):
        with self.lock:
            return deepcopy(self.players)

    @staticmethod
    def _send(conn, lock, obj):
        data = (json.dumps(obj) + "\n").encode('utf-8')
        with lock:
            conn.sendall(data)

    def broadcast(self, obj):
        with self.lock:
            targets = list(self.conns.values())
        for conn, lk in targets:
            try:
                self._send(conn, lk, obj)
            except Exception:
                pass

    def broadcast_state(self):
        with self.lock:
            payload = {"type": "state", "players": deepcopy(self.players)}
        self.broadcast(payload)

    def send_to_host(self, obj):
        s = self.client_socket
        if not s:
            return False
        try:
            self._send(s, self.client_send_lock, obj)
            return True
        except Exception:
            return False

    def shutdown(self):
        if self.is_host and self.running:
            self.broadcast({"type": "host_closed"})
        socks = []
        with self.lock:
            socks += [c for c, _ in self.conns.values()]
            if self.server_socket:
                socks.append(self.server_socket)
            if self.client_socket:
                socks.append(self.client_socket)
            if self.udp_socket:
                socks.append(self.udp_socket)
            self._init_fields()
        self.player_left_cb = None
        for s in socks:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass
            try:
                s.close()
            except Exception:
                pass

    # ---- host ----
    def start_hosting(self, host_name):
        self.shutdown()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(('0.0.0.0', PORT))
            sock.listen(8)
        except Exception:
            sock.close()
            raise
        with self.lock:
            self.is_host = True
            self.running = True
            self.in_game = False
            self.my_id = 1
            self.my_name = host_name
            self.next_id = 2
            self.room_code = str(random.randint(100000, 999999))
            self.players = {1: {"name": host_name, "ready": True}}
            self.server_socket = sock
        threading.Thread(target=self._accept_loop, args=(sock,), daemon=True).start()
        try:
            usock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            usock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            usock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            usock.bind(('', DISCOVERY_PORT))
            with self.lock:
                self.udp_socket = usock
            threading.Thread(target=self._discovery_loop, args=(usock,), daemon=True).start()
        except Exception as e:
            print("[Discovery] not available:", e)

    def _accept_loop(self, sock):
        while self.running:
            try:
                conn, _ = sock.accept()
            except Exception:
                break
            threading.Thread(target=self._client_thread, args=(conn,), daemon=True).start()

    def _client_thread(self, conn):
        pid = None
        send_lock = threading.Lock()
        try:
            conn.settimeout(8)
            f = conn.makefile('r', encoding='utf-8')
            msg = json.loads(f.readline())
            conn.settimeout(None)
            reason = None
            name = ""
            with self.lock:
                if not self.running:
                    reason = "Room closed"
                elif msg.get("type") != "auth" or str(msg.get("code")) != str(self.room_code):
                    reason = "Invalid Room Code"
                elif self.in_game:
                    reason = "Game already started"
                elif len(self.players) >= MAX_PLAYERS:
                    reason = "Room is full"
                else:
                    pid = self.next_id
                    self.next_id += 1
                    taken = {p["name"] for p in self.players.values()}
                    name = unique_name(clean_name(msg.get("name"), f"PLAYER {pid}"), taken)
                    self.players[pid] = {"name": name, "ready": False}
                    self.conns[pid] = (conn, send_lock)
            if reason:
                self._send(conn, send_lock, {"status": "failed", "reason": reason})
                return
            self._send(conn, send_lock, {"status": "success", "id": pid, "name": name})
            self.broadcast_state()

            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    m = json.loads(line)
                except Exception:
                    continue
                t = m.get("type")
                if t == "ready_toggle":
                    with self.lock:
                        if pid in self.players:
                            self.players[pid]["ready"] = bool(m.get("ready", False))
                    self.broadcast_state()
                elif t == "action":
                    with self.lock:
                        nm = self.players.get(pid, {}).get("name")
                    if nm:
                        Clock.schedule_once(lambda dt, n=nm, a=m.get("action"): self._deliver_action(n, a))
        except Exception:
            pass
        finally:
            if pid is not None:
                with self.lock:
                    self.players.pop(pid, None)
                    self.conns.pop(pid, None)
                if self.running:
                    self.broadcast_state()
                    Clock.schedule_once(lambda dt: self._notify_left())
            try:
                conn.close()
            except Exception:
                pass

    def _deliver_action(self, name, action):
        if self.action_handler:
            self.action_handler(name, action)

    def _notify_left(self):
        if self.player_left_cb:
            self.player_left_cb()

    # ---- room-code discovery ----
    def _discovery_loop(self, usock):
        """Host side: answers 'who has room X?' questions sent over the LAN."""
        while self.running:
            try:
                data, addr = usock.recvfrom(256)
            except Exception:
                break
            try:
                msg = data.decode('utf-8').strip()
            except Exception:
                continue
            if msg.startswith("SPFIND:") and msg[7:] == str(self.room_code) and not self.in_game:
                try:
                    usock.sendto(("SPHERE:%s:%d" % (self.room_code, PORT)).encode('utf-8'), addr)
                except Exception:
                    pass

    def discover_host(self, code, timeout=3.5):
        """Client side (blocking): returns the host's IP for this room code, or None."""
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.settimeout(0.4)
            msg = ("SPFIND:%s" % code).encode('utf-8')
            targets = ['255.255.255.255']
            my_ip = get_local_ip()
            if my_ip.count('.') == 3 and not my_ip.startswith('127.'):
                targets.append(my_ip.rsplit('.', 1)[0] + '.255')
            wanted = "SPHERE:%s:" % code
            end = time.time() + timeout
            while time.time() < end:
                for t in targets:
                    try:
                        s.sendto(msg, (t, DISCOVERY_PORT))
                    except Exception:
                        pass
                try:
                    data, addr = s.recvfrom(256)
                    if data.decode('utf-8', 'ignore').startswith(wanted):
                        return addr[0]
                except socket.timeout:
                    pass
                except Exception:
                    pass
            return None
        finally:
            s.close()

    # ---- client (blocking, call from a worker thread) ----
    def connect(self, ip, code, name):
        self.shutdown()
        try:
            s = socket.create_connection((ip, PORT), timeout=4)
        except Exception:
            return False, "Connection Failed"
        try:
            s.sendall((json.dumps({"type": "auth", "code": code, "name": name}) + "\n").encode('utf-8'))
            s.settimeout(6)
            f = s.makefile('r', encoding='utf-8')
            resp = json.loads(f.readline())
            s.settimeout(None)
        except Exception:
            try:
                s.close()
            except Exception:
                pass
            return False, "Connection Failed"
        if resp.get("status") != "success":
            try:
                s.close()
            except Exception:
                pass
            return False, resp.get("reason", "Invalid Room Code")
        with self.lock:
            self.is_host = False
            self.running = True
            self.in_game = False
            self.client_socket = s
            self.my_id = resp.get("id")
            self.my_name = resp.get("name", name)
            self.room_code = code
            self.players = {}
        threading.Thread(target=self._client_reader, args=(s, f), daemon=True).start()
        return True, ""

    def _client_reader(self, s, f):
        try:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    pkt = json.loads(line)
                except Exception:
                    continue
                Clock.schedule_once(lambda dt, p=pkt: self._dispatch(p))
        except Exception:
            pass
        finally:
            if self.running and self.client_socket is s:
                Clock.schedule_once(lambda dt: self._dispatch({"type": "host_closed"}))

    def _dispatch(self, pkt):
        if self.packet_handler:
            self.packet_handler(pkt)


NET = Net()

# ---------------------- CUSTOM ROCK UI WIDGETS ---------------------

class RockButton(ButtonBehavior, FloatLayout):
    def __init__(self, text="", font_size='15sp', on_press=None, **kwargs):
        super().__init__(**kwargs)
        self.rock_img = Image(
            source=os.path.join(ASSETS_DIR, "rock_btn.png"), fit_mode="fill",
            size_hint=(1, 1), pos_hint={'center_x': 0.5, 'center_y': 0.5}
        )
        self.add_widget(self.rock_img)
        self.lbl = Label(
            text=f"[b]{esc(text)}[/b]", markup=True, font_size=font_size,
            color=(1, 0.95, 0.85, 1), pos_hint={'center_x': 0.5, 'center_y': 0.52}
        )
        self.add_widget(self.lbl)
        if on_press:
            self.bind(on_press=on_press)

    def on_press(self):
        self.rock_img.color = (0.7, 0.7, 0.7, 1)
        SOUNDS.play('click')

    def on_release(self):
        self.rock_img.color = (1, 1, 1, 1)

    def set_text(self, new_text):
        self.lbl.text = f"[b]{esc(new_text)}[/b]"


class RockTextInput(FloatLayout):
    def __init__(self, text="", hint_text="", input_filter=None, multiline=False,
                 font_size='15sp', max_len=None, **kwargs):
        super().__init__(**kwargs)
        self.bg_img = Image(
            source=os.path.join(ASSETS_DIR, "rock_input.png"), fit_mode="fill",
            size_hint=(1, 1), pos_hint={'center_x': 0.5, 'center_y': 0.5}
        )
        self.add_widget(self.bg_img)
        self.input_field = TextInput(
            text=text, hint_text=hint_text, input_filter=input_filter, multiline=multiline,
            font_size=font_size, foreground_color=(1, 0.95, 0.6, 1),
            background_color=(0, 0, 0, 0), cursor_color=(1, 0.8, 0.2, 1),
            size_hint=(0.88, 0.80), pos_hint={'center_x': 0.5, 'center_y': 0.5},
            padding=[10, 10, 10, 10]
        )
        if max_len:
            def _trim(inst, val):
                if len(val) > max_len:
                    inst.text = val[:max_len]
            self.input_field.bind(text=_trim)
        self.add_widget(self.input_field)

    @property
    def text(self):
        return self.input_field.text.upper()

    @text.setter
    def text(self, val):
        self.input_field.text = val.upper()


class CodeInput(TextInput):
    """ONE invisible input holding the whole 6-digit room code. Because focus never
    jumps between boxes, the Android keyboard stays open while typing."""
    def __init__(self, **kwargs):
        kwargs.setdefault('multiline', False)
        super().__init__(**kwargs)
        self.input_type = 'number'
        self.keyboard_suggestions = False
        self.use_bubble = False
        self.use_handles = False
        self.write_tab = False
        self.background_color = (0, 0, 0, 0)
        self.foreground_color = (0, 0, 0, 0)
        self.cursor_color = (0, 0, 0, 0)
        self.selection_color = (0, 0, 0, 0)

    def insert_text(self, substring, from_undo=False):
        digits = ''.join(ch for ch in substring if ch.isdigit())
        room = 6 - len(self.text)
        if room <= 0 or not digits:
            return
        return super().insert_text(digits[:room], from_undo=from_undo)


class RockDigitInputBox(FloatLayout):
    """Display-only box that shows one digit of the room code."""
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bg_img = Image(
            source=os.path.join(ASSETS_DIR, "rock_input.png"), fit_mode="fill",
            size_hint=(1, 1), pos_hint={'center_x': 0.5, 'center_y': 0.5}
        )
        self.add_widget(self.bg_img)
        self.digit_label = Label(
            text="", font_size='24sp', bold=True, color=(0.2, 0.95, 0.4, 1),
            size_hint=(1, 1), pos_hint={'center_x': 0.5, 'center_y': 0.5}
        )
        self.add_widget(self.digit_label)

    def set_digit(self, ch):
        self.digit_label.text = ch


# ---------------------- GAMEPLAY WIDGETS ---------------------

class RockRoundTracker(BoxLayout):
    def __init__(self, max_rounds=7, dot_size=14, spacing=8, **kwargs):
        super().__init__(**kwargs)
        self.orientation = 'horizontal'
        self.spacing = spacing
        self.dot_size = dot_size
        self.max_rounds = max_rounds
        self.current_round = 1
        self.size_hint = (None, None)
        self.height = dot_size
        self.width = max_rounds * dot_size + (max_rounds - 1) * spacing
        self.bind(pos=self._redraw, size=self._redraw)

    def set_round(self, current_round):
        self.current_round = current_round
        self._redraw()

    def _redraw(self, *args):
        self.canvas.clear()
        top_c = CURRENT_ROCK_DATA["top_rgba"]
        out_c = CURRENT_ROCK_DATA["outline_rgba"]
        with self.canvas:
            for i in range(1, self.max_rounds + 1):
                cx = self.x + (i - 1) * (self.dot_size + self.spacing)
                cy = self.y
                if i <= self.current_round:
                    Color(*top_c)
                    Ellipse(pos=(cx, cy), size=(self.dot_size, self.dot_size))
                    Color(*out_c)
                    Line(ellipse=(cx, cy, self.dot_size, self.dot_size), width=2.0)
                else:
                    Color(out_c[0], out_c[1], out_c[2], 0.6)
                    Line(ellipse=(cx, cy, self.dot_size, self.dot_size), width=1.5)


def get_coin_count_and_shape(value):
    if value <= 3500:
        return 3, "2-row pyramid"
    elif value <= 4500:
        return 4, "2x2 square"
    elif value <= 8500:
        return 6, "3-row pyramid"
    elif value <= 11500:
        return 9, "3x3 square"
    elif value <= 15000:
        return 10, "4-row pyramid"
    elif value <= 20000:
        return 12, "3x4 rectangle"
    else:
        return 16, "4x4 square"


class RotatableAvatar(FloatLayout):
    def __init__(self, source_img, **kwargs):
        super().__init__(**kwargs)
        self.angle = 0
        with self.canvas.before:
            PushMatrix()
            self.rot = Rotate(angle=0, origin=self.center)
        with self.canvas.after:
            PopMatrix()
        self.img = Image(source=source_img, fit_mode="contain", size_hint=(1, 1), pos_hint={'center_x': 0.5, 'center_y': 0.5})
        self.add_widget(self.img)
        self.bind(pos=self._update_rot_origin, size=self._update_rot_origin)

    def _update_rot_origin(self, *args):
        self.rot.origin = self.center

    def set_angle(self, deg):
        self.angle = deg
        self.rot.angle = deg

    def set_source(self, src):
        self.img.source = src


class GeometricCoinCluster(FloatLayout):
    def render_coins(self, count):
        self.clear_widgets()
        if count <= 0:
            return
        coin_src = os.path.join(ASSETS_DIR, 'star_coin.png')
        triangular_roots = {3: 2, 6: 3, 10: 4, 15: 5}
        if count in triangular_roots:
            levels = triangular_roots[count]
            c_sz = 0.28 if levels <= 2 else (0.23 if levels == 3 else 0.18)
            y_gap = 0.60 / max(1, (levels - 1)) if levels > 1 else 0
            for row in range(1, levels + 1):
                row_y = 0.82 - (row - 1) * y_gap
                for col in range(row):
                    x_offset = (col - (row - 1) / 2.0) * (c_sz * 0.95)
                    self.add_widget(Image(
                        source=coin_src, fit_mode="contain", size_hint=(c_sz, c_sz),
                        pos_hint={'center_x': 0.5 + x_offset, 'center_y': row_y}))
        else:
            factors = {4: (2, 2), 9: (3, 3), 12: (3, 4), 16: (4, 4)}
            rows, cols = factors.get(count, (1, count))
            c_sz = min(0.70 / cols, 0.60 / rows, 0.24)
            y_gap = 0.50 / max(1, rows - 1) if rows > 1 else 0
            for r in range(rows):
                row_y = 0.78 - r * y_gap if rows > 1 else 0.55
                for c in range(cols):
                    col_x = (0.5 - (cols - 1) * (c_sz * 0.55)) + c * (c_sz * 1.10) if cols > 1 else 0.5
                    self.add_widget(Image(
                        source=coin_src, fit_mode="contain", size_hint=(c_sz, c_sz),
                        pos_hint={'center_x': col_x, 'center_y': row_y}))


class AsteroidCoinPot(ButtonBehavior, FloatLayout):
    def __init__(self, value, coin_count=3, **kwargs):
        super().__init__(**kwargs)
        self.value = value
        self.rock_img = Image(source=CURRENT_ROCK_DATA["path"], fit_mode="contain", size_hint=(1, 0.65), pos_hint={'center_x': 0.5, 'y': 0.05})
        self.add_widget(self.rock_img)

        self.coin_cluster = GeometricCoinCluster(size_hint=(0.85, 0.55), pos_hint={'center_x': 0.5, 'top': 0.98})
        self.coin_cluster.render_coins(coin_count)
        self.add_widget(self.coin_cluster)

        self.val_tag = FloatLayout(size_hint=(0.75, 0.22), pos_hint={'center_x': 0.5, 'y': 0.02})
        with self.val_tag.canvas.before:
            Color(0.08, 0.10, 0.16, 0.95)
            self.tag_bg = RoundedRectangle(radius=[5])
        self.val_tag.bind(
            pos=lambda *a: setattr(self.tag_bg, 'pos', self.val_tag.pos),
            size=lambda *a: setattr(self.tag_bg, 'size', self.val_tag.size)
        )
        self.val_label = Label(text=f"[b]{value}[/b]", markup=True, font_size='12sp', color=(1, 0.85, 0.2, 1), pos_hint={'center_x': 0.5, 'center_y': 0.5})
        self.val_tag.add_widget(self.val_label)
        self.add_widget(self.val_tag)

    def refresh_rock_asset(self):
        self.rock_img.source = CURRENT_ROCK_DATA["path"]

    def set_pot_state(self, val, count):
        self.value = val
        self.val_label.text = f"[b]{val}[/b]"
        self.coin_cluster.render_coins(count)

    def on_press(self):
        SOUNDS.play('click')


class InteractiveCoinBubble(ButtonBehavior, FloatLayout):
    def __init__(self, owner_name, theme_color, on_tap_callback, **kwargs):
        super().__init__(**kwargs)
        self.owner_name = owner_name
        self.on_tap_callback = on_tap_callback
        self.coin_amount = 0

        with self.canvas.before:
            self.bg_color = Color(*theme_color)
            self.bg = RoundedRectangle(radius=[8])
            self.border_color = Color(1, 0.9, 0.2, 0.8)
            self.border = Line(rounded_rectangle=(self.x, self.y, self.width, self.height, 8), width=1.5)

        self.bind(
            pos=lambda *a: (setattr(self.bg, 'pos', self.pos), setattr(self.border, 'rounded_rectangle', (self.x, self.y, self.width, self.height, 8))),
            size=lambda *a: (setattr(self.bg, 'size', self.size), setattr(self.border, 'rounded_rectangle', (self.x, self.y, self.width, self.height, 8)))
        )
        # Coin icon is an image (emoji glyphs are missing from Kivy's default font)
        self.coin_icon = Image(source=os.path.join(ASSETS_DIR, 'star_coin.png'), fit_mode="contain",
                               size_hint=(0.32, 0.72), pos_hint={'x': 0.06, 'center_y': 0.5})
        self.add_widget(self.coin_icon)
        self.label = Label(text="0", markup=True, font_size='10sp', color=(0.7, 0.7, 0.7, 0.9),
                           size_hint=(0.58, 1), pos_hint={'x': 0.40, 'center_y': 0.5})
        self.add_widget(self.label)

    def set_value(self, val):
        self.coin_amount = val
        if val > 0:
            self.label.text = f"[b]{val}[/b]"
            self.label.color = (1, 0.95, 0.3, 1)
        else:
            self.label.text = "0"
            self.label.color = (0.7, 0.7, 0.7, 0.9)

    def on_press(self):
        SOUNDS.play('click')

    def on_release(self):
        self.on_tap_callback(self.owner_name)


class SpaceAsteroidPlayerPod(FloatLayout):
    def __init__(self, name, theme, on_bubble_click_cb, side="left", **kwargs):
        super().__init__(**kwargs)
        self.name = name
        self.theme = theme
        self.side = side

        self.rock_base = Image(source=CURRENT_ROCK_DATA["path"], fit_mode="contain", size_hint=(0.82, 0.62), pos_hint={'center_x': 0.5, 'y': 0.0})
        self.add_widget(self.rock_base)

        self.char_img = Image(source=self.theme["asset"], fit_mode="contain", size_hint=(0.46, 0.52), pos_hint={'center_x': 0.5, 'center_y': 0.66})
        self.add_widget(self.char_img)

        self.bomb_img = Image(source=os.path.join(ASSETS_DIR, 'bomb.png'), fit_mode="contain", size_hint=(0.46, 0.46), pos_hint={'center_x': 0.5, 'center_y': 0.66}, opacity=0)
        self.add_widget(self.bomb_img)

        bubble_pos = {'x': -0.15, 'top': 0.96} if side == "left" else {'right': 1.15, 'top': 0.96}
        self.unsaved_bubble = InteractiveCoinBubble(owner_name=self.name, theme_color=self.theme["bg_tint"], on_tap_callback=on_bubble_click_cb, size_hint=(0.44, 0.28), pos_hint=bubble_pos)
        self.add_widget(self.unsaved_bubble)

        self.name_bar = FloatLayout(size_hint=(0.88, 0.18), pos_hint={'center_x': 0.5, 'y': 0.22})
        with self.name_bar.canvas.before:
            Color(*self.theme["bg_tint"])
            self.n_bg = RoundedRectangle(radius=[5])
        self.name_bar.bind(
            pos=lambda *a: setattr(self.n_bg, 'pos', self.name_bar.pos),
            size=lambda *a: setattr(self.n_bg, 'size', self.name_bar.size)
        )
        self.name_lbl = Label(text=f"[b]{esc(self.name)}[/b] [size=9sp]({esc(self.theme['nickname'])})[/size]", markup=True, font_size='10sp', pos_hint={'center_x': 0.5, 'center_y': 0.5})
        self.name_bar.add_widget(self.name_lbl)
        self.add_widget(self.name_bar)

        self.bank_vault = FloatLayout(size_hint=(0.68, 0.18), pos_hint={'center_x': 0.5, 'y': 0.04})
        self.vault_img = Image(source=os.path.join(ASSETS_DIR, 'bank_vault.png'), fit_mode="contain", size_hint=(1, 1), pos_hint={'center_x': 0.5, 'center_y': 0.5})
        self.bank_vault.add_widget(self.vault_img)
        self.saved_lbl = Label(text="[b]0[/b]", markup=True, font_size='10sp', color=(1, 0.9, 0.25, 1), pos_hint={'center_x': 0.62, 'center_y': 0.5})
        self.bank_vault.add_widget(self.saved_lbl)
        self.add_widget(self.bank_vault)

    def update_data(self, saved, unsaved):
        self.saved_lbl.text = f"[b]{saved}[/b]"
        self.unsaved_bubble.set_value(unsaved)
        self.bomb_img.opacity = 0
        self.char_img.opacity = 1.0


class FullScreenCosmicRoundIntro(FloatLayout):
    """Full screen opaque round intro. While `active` it swallows EVERY touch,
    when idle it is parked off-screen and never touches anything."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.active = False
        self._token = 0
        self._hold_event = None
        self.size_hint = (1, 1)
        with self.canvas.before:
            Color(0.10, 0.20, 0.45, 1.0)
            self.bg = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._update_bg, size=self._update_bg)

        self.round_title = Label(text="ROUND 1", markup=True, font_size='34sp', bold=True, color=(1, 0.9, 0.1, 1), pos_hint={'center_x': 0.5, 'center_y': 0.68})
        self.add_widget(self.round_title)
        self.intro_circles = RockRoundTracker(max_rounds=7, dot_size=18, spacing=10, pos_hint={'center_x': 0.5, 'center_y': 0.57})
        self.add_widget(self.intro_circles)
        self.preview_box = BoxLayout(orientation='horizontal', spacing=14, size_hint=(0.92, 0.28), pos_hint={'center_x': 0.5, 'center_y': 0.32})
        self.add_widget(self.preview_box)

    def _update_bg(self, *args):
        self.bg.pos, self.bg.size = self.pos, self.size

    def on_touch_down(self, touch):
        return self.active

    def on_touch_move(self, touch):
        return self.active

    def on_touch_up(self, touch):
        return self.active

    def trigger_splash(self, round_num, max_rounds, round_gains, names, callback):
        self._token += 1
        token = self._token
        if self._hold_event:
            self._hold_event.cancel()
            self._hold_event = None
        Animation.cancel_all(self)
        self.active = True

        self.round_title.text = f"ROUND {round_num}" if round_num < max_rounds else f"ROUND {max_rounds}\n[size=20sp]LAST ROUND[/size]"
        self.intro_circles.set_round(round_num)

        self.preview_box.clear_widgets()
        card_w_ratio = 1.0 / max(1, len(names))
        for p in names:
            theme = theme_for(p)
            gain = round_gains.get(p, 0)
            card = BoxLayout(orientation='vertical', spacing=3, size_hint_x=card_w_ratio)
            card.add_widget(Image(source=theme["asset"], fit_mode="contain", size_hint=(1, 0.52)))
            card.add_widget(Label(text=f"[b]{esc(p)}[/b]", markup=True, font_size='11sp', color=(0.9, 0.95, 1, 1), size_hint=(1, 0.25), halign='center'))
            gain_color = "55ff55" if gain > 0 else "aaaaaa"
            card.add_widget(Label(text=f"[color={gain_color}]+{gain} Gold[/color]", markup=True, font_size='11sp', size_hint=(1, 0.23)))
            self.preview_box.add_widget(card)

        self.pos_hint = {'x': 1.0, 'y': 0}
        self.opacity = 1
        SOUNDS.play('whoosh')
        slide_in = Animation(pos_hint={'x': 0.0}, duration=0.45, t='out_quad')

        def _after_in(*a):
            if token != self._token:
                return

            def _slide_out(dt):
                if token != self._token:
                    return
                SOUNDS.play('whoosh')
                out = Animation(pos_hint={'x': -1.0}, duration=0.45, t='in_quad')

                def _done(*a2):
                    if token != self._token:
                        return
                    self.active = False
                    callback()
                out.bind(on_complete=_done)
                out.start(self)
            self._hold_event = Clock.schedule_once(_slide_out, 2.25)

        slide_in.bind(on_complete=_after_in)
        slide_in.start(self)

    def cancel_splash(self):
        self._token += 1
        if self._hold_event:
            self._hold_event.cancel()
            self._hold_event = None
        Animation.cancel_all(self)
        self.active = False
        self.opacity = 0
        self.pos_hint = {'x': 1.0, 'y': 0}


# ---------------------- GAME RULES ENGINE (shared by solo + LAN host) ---------------------

def compute_round(state, choices, pot_values, names, is_final):
    """Pure function. state: name -> {"saved_coins","unsaved_coin"}.
    Returns the events to animate and the state after the end-of-round cleanup."""
    st = deepcopy(state)
    gains = {n: 0 for n in names}
    incoming = {n: 0 for n in names}
    pot_claims, steals = {}, {}

    for p, act in choices.items():
        t = act.get("type")
        if t == "POT":
            pot_claims.setdefault(act.get("target_pot"), []).append(p)
        elif t == "STEAL":
            steals.setdefault(act.get("target_player"), []).append(p)

    pot_events = []
    for pk, pickers in pot_claims.items():
        val = pot_values.get(pk, 0)
        if len(pickers) > 1:
            pot_events.append({"pot": pk, "clash": True, "players": pickers, "value": val})
        else:
            p = pickers[0]
            incoming[p] += val
            gains[p] += val
            pot_events.append({"pot": pk, "clash": False, "players": [p], "value": val})

    steal_events = []
    for target, thieves in steals.items():
        if target not in st:
            continue
        t_act = choices.get(target, {}).get("type", "IDLE")
        ts = st[target]
        if t_act == "DEFEND_TRAP":
            ts["saved_coins"] += ts["unsaved_coin"]
            ts["unsaved_coin"] = 0
            steal_events.append({"target": target, "thieves": thieves, "result": "trap", "amount": 0})
        elif len(thieves) > 1:
            ts["saved_coins"] += ts["unsaved_coin"]
            ts["unsaved_coin"] = 0
            steal_events.append({"target": target, "thieves": thieves, "result": "clash", "amount": 0})
        else:
            thief = thieves[0]
            stolen = ts["unsaved_coin"]
            ts["unsaved_coin"] = 0
            incoming[thief] += stolen
            gains[thief] += stolen
            steal_events.append({"target": target, "thieves": thieves, "result": "steal", "amount": stolen})

    # End of round: coins left unsaved from last round are banked, new coins become the new unsaved pile
    for n in names:
        d = st[n]
        d["saved_coins"] += d["unsaved_coin"]
        d["unsaved_coin"] = incoming[n]
        if is_final:
            d["saved_coins"] += d["unsaved_coin"]
            d["unsaved_coin"] = 0

    return {"pot_events": pot_events, "steal_events": steal_events, "gains": gains, "state": st}


# ---------------------- MENU / SETTINGS / ASSETS SCREENS --------------------------

class MenuScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        layout = FloatLayout()
        layout.add_widget(Image(source=os.path.join(ASSETS_DIR, "space_bg.png"), fit_mode="fill", size_hint=(1, 1)))
        layout.add_widget(Label(text="[b][color=e64a4a]SPACE PIRATES[/color][/b]", markup=True, font_size='38sp', pos_hint={"center_x": .5, "center_y": .84}))

        solo = RockButton(text="SINGLEPLAYER (AI)", font_size='15sp', size_hint=(.35, .11), pos_hint={"center_x": .5, "center_y": .67})
        solo.bind(on_press=lambda x: setattr(self.manager, 'current', 'matchmaking'))
        layout.add_widget(solo)

        multi = RockButton(text="MULTIPLAYER LAN", font_size='15sp', size_hint=(.35, .11), pos_hint={"center_x": .5, "center_y": .54})
        multi.bind(on_press=lambda x: setattr(self.manager, 'current', 'start_create'))
        layout.add_widget(multi)

        settings = RockButton(text="SETTINGS", font_size='15sp', size_hint=(.35, .11), pos_hint={"center_x": .5, "center_y": .41})
        settings.bind(on_press=lambda x: setattr(self.manager, 'current', 'settings'))
        layout.add_widget(settings)

        quit_btn = RockButton(text="QUIT", font_size='15sp', size_hint=(.35, .11), pos_hint={"center_x": .5, "center_y": .28})
        quit_btn.bind(on_press=lambda x: App.get_running_app().stop())
        layout.add_widget(quit_btn)

        dev_btn = RockButton(text="ASSETS", font_size='12sp', size_hint=(.18, .08), pos_hint={"x": .02, "y": .02})
        dev_btn.bind(on_press=lambda x: setattr(self.manager, 'current', 'developer_assets'))
        layout.add_widget(dev_btn)

        self.notice = Label(text="", markup=True, font_size='14sp', color=(1, 0.8, 0.3, 1),
                            size_hint=(0.8, 0.06), pos_hint={"center_x": .5, "y": .12})
        layout.add_widget(self.notice)
        self.add_widget(layout)

    def show_notice(self, text):
        self.notice.text = f"[b]{esc(text)}[/b]"

    def on_leave(self, *args):
        self.notice.text = ""


class DeveloperAssetsScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.layout = FloatLayout()
        self.layout.add_widget(Image(source=os.path.join(ASSETS_DIR, "space_bg.png"), fit_mode="fill", size_hint=(1, 1)))
        self.layout.add_widget(Label(text="[b][color=33ff33]DEV ASSETS VIEWER (100 Sprites & 50 Rocks)[/color][/b]", markup=True, font_size='22sp', pos_hint={"center_x": .5, "top": .96}, size_hint=(1, 0.06)))

        toggle_box = BoxLayout(orientation='horizontal', spacing=10, size_hint=(0.45, 0.07), pos_hint={"center_x": .5, "top": .88})
        self.btn_sprites = Button(text="100 CHARACTERS", font_size='12sp', bold=True, background_color=(0.95, 0.75, 0.1, 1))
        self.btn_rocks = Button(text="50 ROCKS", font_size='12sp', bold=True, background_color=(0.3, 0.35, 0.45, 1))
        self.btn_sprites.bind(on_release=lambda x: self.switch_view("sprites"))
        self.btn_rocks.bind(on_release=lambda x: self.switch_view("rocks"))
        toggle_box.add_widget(self.btn_sprites)
        toggle_box.add_widget(self.btn_rocks)
        self.layout.add_widget(toggle_box)

        self.scroll = ScrollView(size_hint=(0.92, 0.70), pos_hint={"center_x": .5, "center_y": .48})
        self.grid = GridLayout(cols=5, spacing=10, size_hint_y=None)
        self.grid.bind(minimum_height=self.grid.setter('height'))
        self.scroll.add_widget(self.grid)
        self.layout.add_widget(self.scroll)

        back = RockButton(text="BACK TO MENU", font_size='14sp', size_hint=(.25, .08), pos_hint={"center_x": .5, "y": .02})
        back.bind(on_press=lambda x: setattr(self.manager, 'current', 'menu'))
        self.layout.add_widget(back)
        self.add_widget(self.layout)

    def on_enter(self):
        self.switch_view("sprites")

    def on_leave(self, *args):
        self.grid.clear_widgets()   # frees 100+ images

    def switch_view(self, view_type):
        self.grid.clear_widgets()
        if view_type == "sprites":
            self.btn_sprites.background_color = (0.95, 0.75, 0.1, 1)
            self.btn_rocks.background_color = (0.3, 0.35, 0.45, 1)
            items = [(os.path.join(ASSETS_DIR, f"char_sprite_{i}.png"), f"Sprite #{i}") for i in range(1, 101)]
        else:
            self.btn_rocks.background_color = (0.95, 0.75, 0.1, 1)
            self.btn_sprites.background_color = (0.3, 0.35, 0.45, 1)
            items = [(os.path.join(ASSETS_DIR, f"rock_asset_{i}.png"), f"Rock #{i}") for i in range(1, 51)]
        for path, desc in items:
            card = BoxLayout(orientation='vertical', spacing=4, size_hint_y=None, height=130)
            if os.path.exists(path):
                img = Image(source=path, fit_mode="contain", size_hint=(1, 0.75))
            else:
                img = Label(text="[Missing]", size_hint=(1, 0.75))
            lbl = Label(text=f"[b]{desc}[/b]", markup=True, font_size='10sp', color=(1, 0.9, 0.4, 1), size_hint=(1, 0.25), halign='center')
            card.add_widget(img)
            card.add_widget(lbl)
            self.grid.add_widget(card)


class SettingsScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.layout = FloatLayout()
        self.layout.add_widget(Image(source=os.path.join(ASSETS_DIR, "space_bg.png"), fit_mode="fill", size_hint=(1, 1)))
        self.layout.add_widget(Label(text="[b][color=e64a4a]SETTINGS[/color][/b]", markup=True, font_size='34sp', pos_hint={"center_x": .5, "center_y": .86}))

        panel = FloatLayout(size_hint=(0.55, 0.35), pos_hint={"center_x": .5, "center_y": .56})
        panel.add_widget(Image(source=os.path.join(ASSETS_DIR, "rock_input.png"), fit_mode="fill", size_hint=(1, 1), pos_hint={"center_x": .5, "center_y": .5}))
        self.volume_label = Label(text="[b]Sound Volume: 80%[/b]", markup=True, font_size='18sp', color=(1, 0.9, 0.3, 1), pos_hint={"center_x": .5, "center_y": .76})
        panel.add_widget(self.volume_label)
        self.slider = Slider(min=0, max=100, value=80, step=1, size_hint=(0.85, 0.3), pos_hint={"center_x": .5, "center_y": .45})
        self.slider.bind(value=self.on_volume_change)
        panel.add_widget(self.slider)
        test_btn = RockButton(text="TEST SOUND", font_size='13sp', size_hint=(0.42, 0.28), pos_hint={"center_x": .5, "center_y": .18})
        test_btn.bind(on_press=lambda x: SOUNDS.play('test'))
        panel.add_widget(test_btn)
        self.layout.add_widget(panel)

        back = RockButton(text="BACK", font_size='16sp', size_hint=(.25, .09), pos_hint={"center_x": .5, "center_y": .18})
        back.bind(on_press=lambda x: setattr(self.manager, 'current', 'menu'))
        self.layout.add_widget(back)
        self.add_widget(self.layout)

    def on_volume_change(self, instance, value):
        val_int = int(value)
        self.volume_label.text = f"[b]Sound Volume: {val_int}%[/b]"
        SOUNDS.set_volume(val_int / 100.0)


# ---------------------- SINGLEPLAYER MATCHMAKING --------------------------

class MatchmakingScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.pending = []
        self.layout = FloatLayout()
        self.layout.add_widget(Image(source=os.path.join(ASSETS_DIR, 'space_bg.png'), fit_mode="fill", size_hint=(1, 1)))
        self.layout.add_widget(Label(text="[b]SPACE PIRATES[/b]", markup=True, font_size='34sp', size_hint=(0.8, 0.08), pos_hint={'center_x': 0.5, 'top': 0.92}))

        self.selector_box = BoxLayout(orientation='horizontal', spacing=8, size_hint=(0.65, 0.07), pos_hint={'center_x': 0.5, 'top': 0.82})
        self.selector_box.add_widget(Label(text="[b]Game Mode:[/b]", markup=True, font_size='13sp', size_hint_x=0.25))
        self.count_buttons = {}
        for count, label_text in [(2, "2P"), (3, "3P"), (4, "4P"), (5, "5P"), (6, "6P")]:
            btn = Button(text=label_text, font_size='11sp', bold=True, size_hint_x=0.15,
                         background_color=(0.95, 0.75, 0.1, 1) if count == 4 else (0.3, 0.35, 0.45, 1))
            btn.bind(on_release=lambda b, c=count: self.set_player_count(c))
            self.count_buttons[count] = btn
            self.selector_box.add_widget(btn)
        self.layout.add_widget(self.selector_box)

        self.match_row = BoxLayout(orientation='horizontal', spacing=10, size_hint=(0.88, 0.22), pos_hint={'center_x': 0.5, 'center_y': 0.52})
        self.slots, self.slot_labels, self.slot_boxes = {}, {}, {}
        for name in SOLO_NAMES:
            box = BoxLayout(orientation='vertical', spacing=3)
            slot = Image(source=theme_for(name)["asset"], fit_mode="contain", opacity=0.3, size_hint=(1, 0.75))
            lbl = Label(text=f"{name}\n({theme_for(name)['nickname']})", font_size='10sp', color=(0.8, 0.85, 0.9, 0.7), size_hint=(1, 0.25), halign='center')
            self.slots[name], self.slot_labels[name], self.slot_boxes[name] = slot, lbl, box
            box.add_widget(slot)
            box.add_widget(lbl)
            self.match_row.add_widget(box)
        self.layout.add_widget(self.match_row)

        self.status_label = Label(text="Choose Game Mode & Press MATCH", font_size='15sp', color=(1, 0.85, 0.3, 1), size_hint=(0.8, 0.06), pos_hint={'center_x': 0.5, 'center_y': 0.34})
        self.layout.add_widget(self.status_label)

        self.btn_match = Button(text="MATCH", font_size='18sp', bold=True, size_hint=(0.32, 0.09), pos_hint={'center_x': 0.5, 'y': 0.16}, background_color=(0.95, 0.75, 0.1, 1))
        self.btn_match.bind(on_release=self.start_matching_anim)
        self.layout.add_widget(self.btn_match)

        back = RockButton(text="BACK TO MENU", font_size='13sp', size_hint=(.25, .08), pos_hint={'center_x': 0.5, 'y': 0.05})
        back.bind(on_press=lambda x: setattr(self.manager, 'current', 'menu'))
        self.layout.add_widget(back)
        self.add_widget(self.layout)

    def set_player_count(self, count):
        global ACTIVE_PLAYER_COUNT, ACTIVE_PLAYER_NAMES
        ACTIVE_PLAYER_COUNT = count
        ACTIVE_PLAYER_NAMES = SOLO_NAMES[:count]
        for c, btn in self.count_buttons.items():
            btn.background_color = (0.95, 0.75, 0.1, 1) if c == count else (0.3, 0.35, 0.45, 1)
        for name in SOLO_NAMES:
            self.slot_boxes[name].opacity = 1.0 if name in ACTIVE_PLAYER_NAMES else 0.0

    def _cancel_pending(self):
        for ev in self.pending:
            ev.cancel()
        self.pending = []

    def on_enter(self):
        self._cancel_pending()
        randomize_match_assets()
        self.set_player_count(ACTIVE_PLAYER_COUNT)
        for name in SOLO_NAMES:
            self.slots[name].source = theme_for(name)["asset"]
            self.slots[name].opacity = 0.3
            self.slot_labels[name].text = f"{name}\n({theme_for(name)['nickname']})"
        self.btn_match.disabled = False
        self.status_label.text = "Choose Game Mode & Press MATCH"

    def on_leave(self, *args):
        self._cancel_pending()

    def start_matching_anim(self, *args):
        self._cancel_pending()
        self.btn_match.disabled = True
        self.status_label.text = "Matching other space pirates..."
        for i, name in enumerate(ACTIVE_PLAYER_NAMES):
            def reveal_slot(dt, n=name):
                self.slots[n].opacity = 1.0
                SOUNDS.play('match')
            self.pending.append(Clock.schedule_once(reveal_slot, (i + 1) * 0.35))

        def go(dt):
            self.manager.get_screen('gameplay').setup_match('solo', ACTIVE_PLAYER_NAMES, "YOU")
            self.manager.current = 'gameplay'
        self.pending.append(Clock.schedule_once(go, len(ACTIVE_PLAYER_NAMES) * 0.35 + 0.6))


# ---------------------- LAN SCREENS --------------------------

class StartScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        layout = FloatLayout()
        layout.add_widget(Image(source=os.path.join(ASSETS_DIR, "space_bg.png"), fit_mode="fill", size_hint=(1, 1)))
        layout.add_widget(Label(text="[b][color=e64a4a]MULTIPLAYER LOBBY[/color][/b]", markup=True, font_size='32sp', pos_hint={"center_x": .5, "center_y": .88}))

        self.name_input = RockTextInput(text="PLAYER 1", hint_text="Enter Your Name", max_len=12, size_hint=(0.42, 0.09), pos_hint={"center_x": .5, "center_y": .73})
        layout.add_widget(self.name_input)

        create_room = RockButton(text="CREATE ROOM", size_hint=(.34, .11), pos_hint={"center_x": .5, "center_y": .57})
        create_room.bind(on_press=self.room_game)
        layout.add_widget(create_room)

        join_room = RockButton(text="JOIN ROOM", size_hint=(.34, .11), pos_hint={"center_x": .5, "center_y": .43})
        join_room.bind(on_press=self.go_join)
        layout.add_widget(join_room)

        self.error_label = Label(text="", markup=True, font_size='14sp', size_hint=(0.8, 0.06), pos_hint={"center_x": .5, "center_y": .34})
        layout.add_widget(self.error_label)

        back = RockButton(text="BACK", size_hint=(.25, .09), pos_hint={"center_x": .5, "center_y": .22})
        back.bind(on_press=lambda x: setattr(self.manager, 'current', 'menu'))
        layout.add_widget(back)
        self.add_widget(layout)

    def on_enter(self):
        if not self.name_input.text.strip():
            self.name_input.text = "PLAYER 1"
        self.error_label.text = ""

    def go_join(self, *a):
        self.manager.get_screen('room_join').name_input.text = self.name_input.text.strip() or "PLAYER 2"
        self.manager.current = 'room_join'

    def room_game(self, instance):
        name = clean_name(self.name_input.text, "HOST")
        try:
            NET.start_hosting(name)
        except Exception:
            self.error_label.text = "[b][color=ff3333]Could not open the room (port 5555 busy?)[/color][/b]"
            return
        self.manager.get_screen("assembly_lobby").setup_lobby(is_host=True)
        self.manager.current = "assembly_lobby"


class Room_join_Screen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.connecting = False
        layout = FloatLayout()
        layout.add_widget(Image(source=os.path.join(ASSETS_DIR, "space_bg.png"), fit_mode="fill", size_hint=(1, 1)))
        layout.add_widget(Label(text="[b][color=e64a4a]JOIN ROOM[/color][/b]", markup=True, font_size='32sp', pos_hint={"center_x": .5, "center_y": .88}))

        self.name_input = RockTextInput(text="PLAYER 2", hint_text="Enter Your Name", max_len=12, size_hint=(0.42, 0.09), pos_hint={"center_x": .5, "center_y": .74})
        layout.add_widget(self.name_input)
        self.ip_input = RockTextInput(text="", hint_text="Host IP (optional)", size_hint=(0.42, 0.09), pos_hint={"center_x": .5, "center_y": .62})
        self.ip_visible = False
        self.ip_input.opacity = 0          # hidden: joining uses the room code only
        self.ip_input.disabled = True
        layout.add_widget(self.ip_input)

        layout.add_widget(Label(text="[b]Enter Room Code:[/b]", markup=True, font_size='15sp', color=(0.8, 0.9, 1, 1), pos_hint={"center_x": .5, "center_y": .52}))

        self.otp_boxes_layout = BoxLayout(orientation='horizontal', spacing=8, size_hint=(0.55, 0.09), pos_hint={"center_x": .5, "center_y": .45})
        self.digit_boxes = []
        for i in range(6):
            box = RockDigitInputBox(size_hint_x=1 / 6)
            self.digit_boxes.append(box)
            self.otp_boxes_layout.add_widget(box)
        layout.add_widget(self.otp_boxes_layout)

        # one invisible input on top of the boxes: tapping the boxes opens the keyboard once
        self.code_input = CodeInput(size_hint=(0.55, 0.09), pos_hint={"center_x": .5, "center_y": .45})
        self.code_input.bind(text=self._on_code_text)
        layout.add_widget(self.code_input)

        joining_room = RockButton(text="CONNECT", size_hint=(.32, .11), pos_hint={"center_x": .5, "y": .22})
        joining_room.bind(on_press=self.joining_start)
        layout.add_widget(joining_room)

        self.error_label = Label(text="", markup=True, font_size='15sp', size_hint=(0.8, 0.06), pos_hint={"center_x": .5, "y": .13})
        layout.add_widget(self.error_label)

        back = RockButton(text="BACK", size_hint=(.24, .09), pos_hint={"center_x": .5, "y": .03})
        back.bind(on_press=lambda x: setattr(self.manager, 'current', 'start_create'))
        layout.add_widget(back)
        self.add_widget(layout)

    def on_enter(self):
        if not self.name_input.text.strip():
            self.name_input.text = "PLAYER 2"

    def _on_code_text(self, inst, val):
        for i, box in enumerate(self.digit_boxes):
            box.set_digit(val[i] if i < len(val) else "")
        if len(val) == 6:
            # all digits typed: close the keyboard so the CONNECT button is visible
            Clock.schedule_once(lambda dt: setattr(self.code_input, 'focus', False), 0.15)

    def _set_ip_visible(self, visible):
        self.ip_visible = visible
        self.ip_input.opacity = 1 if visible else 0
        self.ip_input.disabled = not visible

    def on_leave(self, *args):
        self.ip_input.text = ""
        self._set_ip_visible(False)
        self.code_input.focus = False
        self.code_input.text = ""
        self.error_label.text = ""
        self.connecting = False

    def joining_start(self, instance):
        if self.connecting:
            return
        user_code = self.code_input.text.strip()
        target_ip = self.ip_input.text.strip() if self.ip_visible else ""
        name = clean_name(self.name_input.text, "PLAYER 2")
        if len(user_code) < 6:
            self.error_label.text = "[b][color=ff3333]Enter the 6-digit room code[/color][/b]"
            return
        self.connecting = True
        self.code_input.focus = False
        self.error_label.text = "[b][color=ffd24a]Searching for the room...[/color][/b]"

        def work():
            ip = target_ip
            if not ip:
                ip = NET.discover_host(user_code)
                if not ip:
                    Clock.schedule_once(lambda dt: self._not_found())
                    return
            ok, info = NET.connect(ip, user_code, name)
            Clock.schedule_once(lambda dt: self._join_done(ok, info))
        threading.Thread(target=work, daemon=True).start()

    def _not_found(self):
        if not self.connecting:      # user left the screen meanwhile
            return
        self.connecting = False
        self._set_ip_visible(True)
        self.error_label.text = ("[b][color=ff3333]Room not found. Same Wi-Fi? "
                                 "Or type the HOST IP shown on the host screen[/color][/b]")

    def _join_done(self, ok, info):
        if not self.connecting:      # user left the screen meanwhile
            if ok:
                NET.shutdown()
            return
        self.connecting = False
        if ok:
            self.manager.get_screen("assembly_lobby").setup_lobby(is_host=False)
            self.manager.current = "assembly_lobby"
        else:
            self.error_label.text = f"[b][color=ff3333]{esc(info)}[/color][/b]"


class AssemblyLobbyScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.sync_event = None
        self._last_key = None
        self.layout = FloatLayout()
        self.layout.add_widget(Image(source=os.path.join(ASSETS_DIR, "space_bg.png"), fit_mode="fill", size_hint=(1, 1)))

        self.code_title = Label(text="[b][color=33ff33]ROOM CODE: ------[/color][/b]", markup=True, font_size='22sp', pos_hint={"center_x": .5, "top": .94}, size_hint=(0.8, 0.08))
        self.layout.add_widget(self.code_title)
        self.ip_title = Label(text="", markup=True, font_size='15sp', color=(0.2, 0.6, 1.0, 1), pos_hint={"center_x": .5, "top": .87}, size_hint=(0.8, 0.05))
        self.layout.add_widget(self.ip_title)

        self.scroll_view = ScrollView(size_hint=(0.78, 0.35), pos_hint={"center_x": .5, "top": .79})
        self.players_box = BoxLayout(orientation='vertical', spacing=6, size_hint_y=None)
        self.players_box.bind(minimum_height=self.players_box.setter('height'))
        self.scroll_view.add_widget(self.players_box)
        self.layout.add_widget(self.scroll_view)

        self.warning_label = Label(text="", markup=True, font_size='13sp', pos_hint={"center_x": .5, "y": .28}, size_hint=(0.8, 0.05))
        self.layout.add_widget(self.warning_label)

        self.action_btn = RockButton(text="READY", size_hint=(.34, .11), pos_hint={"center_x": .5, "y": .16})
        self.action_btn.bind(on_press=self.on_action_press)
        self.layout.add_widget(self.action_btn)

        self.leave_btn = RockButton(text="LEAVE LOBBY", size_hint=(.28, .09), pos_hint={"center_x": .5, "y": .04})
        self.leave_btn.bind(on_press=self.leave_lobby)
        self.layout.add_widget(self.leave_btn)
        self.add_widget(self.layout)

    def setup_lobby(self, is_host):
        self.code_title.text = f"[b][color=33ff33]ROOM CODE: {NET.room_code}[/color][/b]"
        if is_host:
            self.ip_title.text = f"[b][color=3399ff]HOST IP: {get_local_ip()}[/color][/b]"
            self.action_btn.set_text("START GAME")
            self.leave_btn.set_text("CLOSE ROOM")
        else:
            self.ip_title.text = ""
            self.action_btn.set_text("READY")
            self.leave_btn.set_text("LEAVE LOBBY")
        self.warning_label.text = ""
        self._last_key = None
        if self.sync_event:
            self.sync_event.cancel()
        self.sync_event = Clock.schedule_interval(self.refresh, 0.25)
        self.refresh()

    def _stop_refresh(self):
        if self.sync_event:
            self.sync_event.cancel()
            self.sync_event = None

    def on_leave(self, *args):
        self._stop_refresh()

    def refresh(self, dt=None):
        if not NET.running:
            return
        snap = NET.snapshot_players()
        key = tuple(sorted((pid, p["name"], p["ready"]) for pid, p in snap.items())) + (NET.is_host,)
        if key == self._last_key:
            return
        self._last_key = key

        if not NET.is_host:
            mine = snap.get(NET.my_id, {}).get("ready", False)
            self.action_btn.set_text("CANCEL READY" if mine else "READY")

        self.players_box.clear_widgets()
        self.players_box.add_widget(Label(
            text="[b][color=ffffff]=== CONNECTED PLAYERS ===[/color][/b]",
            markup=True, font_size='18sp', size_hint_y=None, height=32))

        for pid, info in sorted(snap.items()):
            row = BoxLayout(orientation='horizontal', spacing=10, size_hint=(1, None), height=36)
            role = "[color=ffcc00](HOST)[/color]" if pid == 1 else "[color=888888](PLAYER)[/color]"
            me = " [color=33ff33]<you>[/color]" if pid == NET.my_id else ""
            lbl = Label(text=f"[b]{esc(info['name'])}[/b] {role}{me}", markup=True, font_size='13sp', size_hint_x=0.75, halign='left', valign='middle')
            lbl.bind(size=lbl.setter('text_size'))
            row.add_widget(lbl)
            icon = "status_ready.png" if info.get("ready", False) else "status_not_ready.png"
            wrap = FloatLayout(size_hint_x=0.25)
            wrap.add_widget(Image(source=os.path.join(ASSETS_DIR, icon), fit_mode="contain", size_hint=(None, None), size=(22, 22), pos_hint={'center_x': 0.5, 'center_y': 0.5}))
            row.add_widget(wrap)
            self.players_box.add_widget(row)

    def on_action_press(self, instance):
        if NET.is_host:
            snap = NET.snapshot_players()
            if len(snap) < 2:
                self.warning_label.text = "[b][color=ff6666]Need at least 2 players to start[/color][/b]"
                return
            if not all(p.get("ready") for pid, p in snap.items() if pid != 1):
                self.warning_label.text = "[b][color=ff6666]Waiting for other players to be ready...[/color][/b]"
                return
            self.warning_label.text = ""
            names = [p["name"] for pid, p in sorted(snap.items())]
            style = new_match_style(len(names))
            apply_match_style(style, names)
            NET.in_game = True
            NET.broadcast({"type": "start_game", "names": names, "style": style})
            self._stop_refresh()
            self.manager.get_screen("gameplay").setup_match('host', names, NET.my_name)
            self.manager.current = "gameplay"
        else:
            snap = NET.snapshot_players()
            mine = snap.get(NET.my_id, {}).get("ready", False)
            NET.send_to_host({"type": "ready_toggle", "ready": not mine})

    def on_start_game(self, pkt):
        if self.manager.current != "assembly_lobby" or NET.is_host:
            return
        names = pkt.get("names", [])
        if len(names) < 2 or NET.my_name not in names:
            return
        apply_match_style(pkt.get("style", {}), names)
        NET.in_game = True
        self._stop_refresh()
        self.manager.get_screen("gameplay").setup_match('client', names, NET.my_name)
        self.manager.current = "gameplay"

    def leave_lobby(self, instance):
        self._stop_refresh()
        NET.shutdown()
        self.manager.current = "menu"


# ---------------------- GAMEPLAY (solo + LAN host + LAN client) --------------------------

class GameplayScreen(Screen):
    ROUND_POOLS = {
        1: [2000, 2500, 3000, 3500, 4000, 4500],
        2: [3000, 3500, 4000, 4500, 5000, 5500],
        3: [4000, 5500, 6000, 7000, 8500, 9500],
        4: [9500, 10000, 11500, 12000, 13500, 15000],
        5: [11500, 13000, 14000, 15500, 17000, 17500],
        6: [13500, 14000, 16000, 18500, 19000, 19500],
        7: [18000, 18500, 20000, 20500, 25000, 26000],
    }

    POT_LAYOUT_CONFIGS = {
        2: {"top": {'center_x': 0.50, 'center_y': 0.68}, "bottom": {'center_x': 0.50, 'center_y': 0.36}},
        3: {"left": {'center_x': 0.42, 'center_y': 0.52}, "right": {'center_x': 0.58, 'center_y': 0.52}},
        4: {"top": {'center_x': 0.50, 'center_y': 0.66}, "left": {'center_x': 0.42, 'center_y': 0.44}, "right": {'center_x': 0.58, 'center_y': 0.44}},
        5: {"top": {'center_x': 0.50, 'center_y': 0.66}, "left": {'center_x': 0.42, 'center_y': 0.44}, "right": {'center_x': 0.58, 'center_y': 0.44}},
        6: {"top": {'center_x': 0.50, 'center_y': 0.68}, "bottom": {'center_x': 0.50, 'center_y': 0.36}, "left": {'center_x': 0.38, 'center_y': 0.52}, "right": {'center_x': 0.62, 'center_y': 0.52}}
    }

    PLAYER_LAYOUT_CONFIGS = {
        2: {0: {'center_x': 0.13, 'center_y': 0.50}, 1: {'center_x': 0.87, 'center_y': 0.50}},
        3: {0: {'center_x': 0.13, 'center_y': 0.50}, 1: {'center_x': 0.87, 'center_y': 0.50}, 2: {'center_x': 0.50, 'center_y': 0.18}},
        4: {0: {'center_x': 0.13, 'center_y': 0.20}, 1: {'center_x': 0.13, 'center_y': 0.80}, 2: {'center_x': 0.87, 'center_y': 0.80}, 3: {'center_x': 0.87, 'center_y': 0.20}},
        5: {0: {'center_x': 0.13, 'center_y': 0.34}, 1: {'center_x': 0.13, 'center_y': 0.80}, 2: {'center_x': 0.87, 'center_y': 0.80}, 3: {'center_x': 0.87, 'center_y': 0.34}, 4: {'center_x': 0.50, 'center_y': 0.18}},
        6: {0: {'center_x': 0.13, 'center_y': 0.18}, 1: {'center_x': 0.13, 'center_y': 0.50}, 2: {'center_x': 0.13, 'center_y': 0.82}, 3: {'center_x': 0.87, 'center_y': 0.82}, 4: {'center_x': 0.87, 'center_y': 0.50}, 5: {'center_x': 0.87, 'center_y': 0.18}}
    }

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.max_rounds = 7
        self.mode = 'solo'            # 'solo' | 'host' | 'client'
        self.names = []
        self.local_name = "YOU"
        self.state = {}               # name -> {"saved_coins","unsaved_coin"}
        self.round_gains = {}
        self.current_round = 1
        self.prep_timer = 30
        self.phase = 'idle'           # idle | intro | prep | resolving | between
        self.action_submitted = False
        self.generation = 0
        self.entered = False
        self.timer_event = None
        self.scheduled = []
        self.pending_actions = {}
        self.pot_values = {}
        self.early_packets = []
        self.deferred = []
        self.pending_resolve = None
        self.popup = None

        self.world_widgets = []
        self.pot_widgets, self.clash_clouds = {}, {}
        self.player_widgets, self.jump_avatars = {}, {}
        self.pod_clash_clouds, self.blast_overlays, self.pod_positions = {}, {}, {}
        self.active_pot_keys, self.active_pot_coordinates = [], {}

        self.layout = FloatLayout()
        self.layout.add_widget(Image(source=os.path.join(ASSETS_DIR, 'space_bg.png'), fit_mode="fill", size_hint=(1, 1)))

        self.header_phase = Label(text="", markup=True, font_size='22sp', size_hint=(0.6, 0.08), pos_hint={'center_x': 0.5, 'top': 0.98})
        self.layout.add_widget(self.header_phase)

        self.home_btn = RockButton(text="HOME", font_size='12sp', size_hint=(0.14, 0.06), pos_hint={'right': 0.98, 'top': 0.97})
        self.home_btn.bind(on_press=self.confirm_return_to_menu)
        self.layout.add_widget(self.home_btn)

        self.round_pill_box = BoxLayout(orientation='vertical', spacing=4, size_hint=(None, None), height=38, pos_hint={'x': 0.02, 'y': 0.02})
        self.round_pill_title = Label(text="[b]ROUND 1[/b]", markup=True, font_size='12sp', size_hint_y=None, height=14)
        self.gameplay_circles = RockRoundTracker(max_rounds=7, dot_size=11, spacing=5)
        self.round_pill_box.add_widget(self.round_pill_title)
        self.round_pill_box.add_widget(self.gameplay_circles)
        self.layout.add_widget(self.round_pill_box)

        self.intro_splash = FullScreenCosmicRoundIntro(pos_hint={'x': 1.0, 'y': 0}, opacity=0)
        self.layout.add_widget(self.intro_splash)
        self.add_widget(self.layout)

    # ---------- setup ----------
    def setup_match(self, mode, names, local_name):
        self.mode = mode
        self.names = list(names)
        self.local_name = local_name
        self.state = {n: {"saved_coins": 0, "unsaved_coin": 0} for n in self.names}
        self.round_gains = {n: 0 for n in self.names}
        self.current_round = 1
        self.early_packets = []
        self.deferred = []
        self.pending_resolve = None
        self.entered = False
        self.phase = 'idle'

    def on_enter(self):
        self._cancel_everything()
        self.pending_actions = {}
        self.pot_values = {}
        self.build_world()
        self.refresh_pods()
        self.entered = True
        self.phase = 'idle'
        self.header_phase.text = "[b]Get ready...[/b]"
        self.round_pill_title.text = "[b]ROUND 1[/b]"
        self.gameplay_circles.set_round(1)
        if self.mode == 'host':
            NET.player_left_cb = self.check_all_acted
        if self.mode in ('solo', 'host'):
            self._later(self.host_begin_round, 0.3)
        early, self.early_packets = self.early_packets, []
        for pkt in early:
            self.handle_packet(pkt)

    def on_leave(self, *args):
        self._cancel_everything()
        self.entered = False
        self.phase = 'idle'
        if self.popup:
            self.popup.dismiss()
            self.popup = None

    def _cancel_everything(self):
        self.generation += 1
        if self.timer_event:
            self.timer_event.cancel()
            self.timer_event = None
        for ev in self.scheduled:
            ev.cancel()
        self.scheduled = []
        self.intro_splash.cancel_splash()
        self.stop_gameplay_animations()

    def _later(self, fn, delay):
        gen = self.generation

        def _run(dt):
            if gen != self.generation:
                return
            fn()
        ev = Clock.schedule_once(_run, delay)
        self.scheduled.append(ev)
        return ev

    # ---------- world ----------
    def _add_world(self, widget):
        self.layout.add_widget(widget)
        self.world_widgets.append(widget)

    def _clear_world(self):
        for w in self.world_widgets:
            if w.parent:
                w.parent.remove_widget(w)
        self.world_widgets = []
        self.pot_widgets.clear()
        self.clash_clouds.clear()
        self.player_widgets.clear()
        self.jump_avatars.clear()
        self.pod_clash_clouds.clear()
        self.blast_overlays.clear()
        self.pod_positions.clear()

    def build_world(self):
        """Rebuilt for every match. Unused pots/pods are REMOVED (not just hidden or
        disabled) so they can never leave invisible blockers on the screen."""
        self._clear_world()
        n = len(self.names)
        pot_cfg = self.POT_LAYOUT_CONFIGS.get(n, self.POT_LAYOUT_CONFIGS[4])
        pl_cfg = self.PLAYER_LAYOUT_CONFIGS.get(n, self.PLAYER_LAYOUT_CONFIGS[4])
        self.active_pot_coordinates = {k: dict(v) for k, v in pot_cfg.items()}
        self.active_pot_keys = list(pot_cfg.keys())

        for pk in self.active_pot_keys:
            coords = self.active_pot_coordinates[pk]
            pot = AsteroidCoinPot(value=0, coin_count=3, size_hint=(0.14, 0.15), pos_hint=dict(coords))
            pot.bind(on_release=lambda b, k=pk: self.on_pot_selected(k))
            self.pot_widgets[pk] = pot
            self._add_world(pot)
            cloud = Image(source=os.path.join(ASSETS_DIR, 'clash_cloud.png'), fit_mode="contain", size_hint=(0.20, 0.20), pos_hint=dict(coords), opacity=0)
            self.clash_clouds[pk] = cloud
            self._add_world(cloud)

        for idx, name in enumerate(self.names):
            pos = dict(pl_cfg.get(idx, {'center_x': 0.5, 'center_y': 0.5}))
            self.pod_positions[name] = pos
            theme = theme_for(name)
            side = "left" if pos['center_x'] <= 0.5 else "right"
            pod = SpaceAsteroidPlayerPod(name=name, theme=theme, on_bubble_click_cb=self.handle_bubble_tap,
                                         side=side, size_hint=(0.18, 0.19), pos_hint=dict(pos))
            self.player_widgets[name] = pod
            self._add_world(pod)

            avatar = RotatableAvatar(source_img=theme["asset"], size_hint=(0.08, 0.10), pos_hint=dict(pos), opacity=0)
            self.jump_avatars[name] = avatar
            self._add_world(avatar)

            pod_cloud = Image(source=os.path.join(ASSETS_DIR, 'clash_cloud.png'), fit_mode="contain", size_hint=(0.20, 0.20), pos_hint=dict(pos), opacity=0)
            self.pod_clash_clouds[name] = pod_cloud
            self._add_world(pod_cloud)

            blast = Image(source=os.path.join(ASSETS_DIR, 'explosion.png'), fit_mode="contain", size_hint=(0.24, 0.24), pos_hint=dict(pos), opacity=0)
            self.blast_overlays[name] = blast
            self._add_world(blast)

        # keep the round-intro overlay (and its touch blocking) above everything
        if self.intro_splash.parent is self.layout:
            self.layout.remove_widget(self.intro_splash)
        self.layout.add_widget(self.intro_splash)

    def set_world_visible(self, visible):
        op = 1.0 if visible else 0.0
        for w in self.player_widgets.values():
            w.opacity = op
        for w in self.pot_widgets.values():
            w.opacity = op

    def refresh_pods(self):
        for n, pod in self.player_widgets.items():
            d = self.state.get(n, {})
            pod.update_data(d.get("saved_coins", 0), d.get("unsaved_coin", 0))

    def get_pod_center_coords(self, name):
        pos = self.pod_positions.get(name, {'center_x': 0.5, 'center_y': 0.5})
        return {'center_x': pos['center_x'], 'center_y': pos['center_y']}

    def stop_gameplay_animations(self):
        for group in (self.jump_avatars, self.clash_clouds, self.pod_clash_clouds, self.blast_overlays):
            for w in group.values():
                Animation.cancel_all(w)
        for name, avatar in self.jump_avatars.items():
            avatar.opacity = 0
            avatar.set_angle(0)
            if name in self.pod_positions:
                avatar.pos_hint = dict(self.pod_positions[name])
        for cloud in list(self.clash_clouds.values()) + list(self.pod_clash_clouds.values()):
            cloud.opacity = 0
            cloud.size_hint = (0.20, 0.20)
        for blast in self.blast_overlays.values():
            blast.opacity = 0
            blast.size_hint = (0.24, 0.24)
        for pod in self.player_widgets.values():
            pod.char_img.opacity = 1.0
            pod.bomb_img.opacity = 0

    # ---------- rounds ----------
    def host_begin_round(self):
        """Solo + LAN host: pick the pots, tell everybody, start the round."""
        self.pending_actions = {}
        pool = list(self.ROUND_POOLS[self.current_round])
        random.shuffle(pool)
        pots = {}
        for idx, pk in enumerate(self.active_pot_keys):
            val = pool[idx % len(pool)]
            cnt, _ = get_coin_count_and_shape(val)
            pots[pk] = {"value": val, "count": cnt}
        packet = {"type": "sync_round", "round": self.current_round, "pots": pots,
                  "state": deepcopy(self.state), "gains": dict(self.round_gains)}
        if self.mode == 'host':
            NET.broadcast(packet)
        self.apply_sync_round(packet)

    def apply_sync_round(self, pkt):
        self.current_round = pkt["round"]
        self.state = deepcopy(pkt["state"])
        self.round_gains = dict(pkt.get("gains", {}))
        self.pot_values = {}
        for pk, pd in pkt["pots"].items():
            self.pot_values[pk] = pd["value"]
            if pk in self.pot_widgets:
                pot = self.pot_widgets[pk]
                pot.refresh_rock_asset()
                pot.set_pot_state(pd["value"], pd["count"])
        self.refresh_pods()
        self.show_round_intro()

    def show_round_intro(self):
        self.generation += 1
        gen = self.generation
        self.phase = 'intro'
        self.action_submitted = False
        if self.timer_event:
            self.timer_event.cancel()
            self.timer_event = None
        for ev in self.scheduled:
            ev.cancel()
        self.scheduled = []
        self.stop_gameplay_animations()
        self.set_world_visible(False)
        self.header_phase.text = ""

        def finish_intro():
            if gen != self.generation or not self.manager or self.manager.current != self.name:
                return
            self.set_world_visible(True)
            self.phase = 'prep'
            self.prep_timer = 30
            self.round_pill_title.text = f"[b]ROUND {self.current_round}[/b]"
            self.gameplay_circles.set_round(self.current_round)
            self._update_header()
            if self.pending_resolve:
                pkt, self.pending_resolve = self.pending_resolve, None
                self.begin_resolution(pkt)
                return
            if self.mode in ('solo', 'host'):
                self.timer_event = Clock.schedule_interval(self._timer_tick, 1.0)
                self.check_all_acted()

        self.intro_splash.trigger_splash(self.current_round, self.max_rounds, self.round_gains, self.names, finish_intro)

    def _update_header(self):
        if self.phase == 'prep':
            label = "Locked in" if self.action_submitted else "Preparation"
            self.header_phase.text = f"[b]{label}[/b]  [color=ff6666]{self.prep_timer}s[/color]"

    def _timer_tick(self, dt):
        if self.phase != 'prep':
            self.timer_event = None
            return False
        self.prep_timer = max(0, self.prep_timer - 1)
        self._update_header()
        if self.mode == 'host':
            NET.broadcast({"type": "timer_tick", "timer": self.prep_timer})
        if self.prep_timer == 0:
            self.timer_event = None
            self.resolve_round()
            return False
        return True

    # ---------- player input ----------
    def on_pot_selected(self, pot_key):
        if self.phase != 'prep' or self.action_submitted or pot_key not in self.pot_values:
            return
        self.submit_action({"type": "POT", "value": self.pot_values[pot_key], "target_pot": pot_key})

    def handle_bubble_tap(self, target_name):
        if self.phase != 'prep' or self.action_submitted or target_name not in self.player_widgets:
            return
        if target_name == self.local_name:
            self.submit_action({"type": "DEFEND_TRAP"})
        elif self.state.get(target_name, {}).get("unsaved_coin", 0) > 0:
            self.submit_action({"type": "STEAL", "target_player": target_name})

    def submit_action(self, action):
        if self.phase != 'prep' or self.action_submitted:
            return
        self.action_submitted = True
        self._update_header()
        if self.mode == 'client':
            if not NET.send_to_host({"type": "action", "action": action}):
                self.action_submitted = False
                self._update_header()
        else:
            self.receive_action(self.local_name, action)

    # ---------- host side ----------
    def on_remote_action(self, name, action):
        if self.mode == 'host' and self.entered:
            self.receive_action(name, action)

    def receive_action(self, name, action):
        if self.phase not in ('intro', 'prep') or name not in self.names:
            return
        t = action.get("type") if isinstance(action, dict) else None
        if t == "POT" and action.get("target_pot") in self.pot_values:
            pk = action["target_pot"]
            action = {"type": "POT", "target_pot": pk, "value": self.pot_values[pk]}
        elif t == "STEAL" and action.get("target_player") in self.names and action["target_player"] != name:
            action = {"type": "STEAL", "target_player": action["target_player"]}
        elif t == "DEFEND_TRAP":
            action = {"type": "DEFEND_TRAP"}
        else:
            action = {"type": "IDLE"}
        self.pending_actions[name] = action
        self.check_all_acted()

    def required_names(self):
        if self.mode == 'solo':
            return [self.local_name]
        req = [p["name"] for p in NET.snapshot_players().values() if p["name"] in self.names]
        if self.local_name not in req:
            req.append(self.local_name)
        return req

    def check_all_acted(self):
        if self.phase != 'prep' or self.mode == 'client':
            return
        if all(n in self.pending_actions for n in self.required_names()):
            self.resolve_round()

    def ai_choice(self, p):
        has_unsaved = self.state.get(p, {}).get("unsaved_coin", 0) > 0
        candidates = [o for o in self.names if o != p and self.state.get(o, {}).get("unsaved_coin", 0) > 0]
        roll = random.random()
        if has_unsaved and roll < 0.35:
            return {"type": "DEFEND_TRAP"}
        if candidates and roll < 0.70:
            return {"type": "STEAL", "target_player": random.choice(candidates)}
        if roll < 0.95 and self.active_pot_keys:
            pk = random.choice(self.active_pot_keys)
            return {"type": "POT", "value": self.pot_values[pk], "target_pot": pk}
        return {"type": "IDLE"}

    def resolve_round(self):
        if self.phase != 'prep' or self.mode == 'client':
            return
        self.phase = 'resolving'
        if self.timer_event:
            self.timer_event.cancel()
            self.timer_event = None
        choices = {}
        for n in self.names:
            if n in self.pending_actions:
                choices[n] = self.pending_actions[n]
            elif self.mode == 'solo' and n != self.local_name:
                choices[n] = self.ai_choice(n)
            else:
                choices[n] = {"type": "IDLE"}      # no action / disconnected
        self.pending_actions = {}
        outcome = compute_round(self.state, choices, self.pot_values, self.names,
                                is_final=(self.current_round >= self.max_rounds))
        packet = {"type": "resolve_turn", "round": self.current_round, "choices": choices, "outcome": outcome}
        if self.mode == 'host':
            NET.broadcast(packet)
        self.begin_resolution(packet)

    # ---------- client side ----------
    def handle_packet(self, pkt):
        if self.mode != 'client' or not NET.running:
            return
        if not self.entered:
            self.early_packets.append(pkt)
            return
        t = pkt.get("type")
        if t == "timer_tick":
            self.prep_timer = pkt.get("timer", self.prep_timer)
            self._update_header()
        elif t == "sync_round":
            if self.phase == 'resolving':
                self.deferred.append(pkt)
            else:
                self.apply_sync_round(pkt)
        elif t == "resolve_turn":
            if self.phase in ('idle', 'intro', 'between'):
                self.pending_resolve = pkt
            elif self.phase == 'prep':
                self.begin_resolution(pkt)
        elif t == "game_over":
            if self.phase == 'resolving':
                self.deferred.append(pkt)
            else:
                self.go_to_results(pkt.get("state", self.state))

    # ---------- resolution animation (identical on every machine) ----------
    def begin_resolution(self, packet):
        self.phase = 'resolving'
        if self.timer_event:
            self.timer_event.cancel()
            self.timer_event = None
        self.header_phase.text = "[b]Action Time[/b]"
        choices = packet["choices"]
        outcome = packet["outcome"]
        me = self.local_name

        for p, act in choices.items():
            if act.get("type") == "DEFEND_TRAP" and p in self.player_widgets:
                pod = self.player_widgets[p]
                pod.char_img.opacity = 0
                pod.bomb_img.opacity = 1.0
                if p == me:
                    SOUNDS.play('protect')

        for p, act in choices.items():
            if p not in self.player_widgets:
                continue
            t = act.get("type")
            if t == "POT":
                target = self.active_pot_coordinates.get(act.get("target_pot"))
            elif t == "STEAL" and act.get("target_player") in self.pod_positions:
                target = self.get_pod_center_coords(act["target_player"])
            else:
                continue
            if not target:
                continue
            start = self.get_pod_center_coords(p)
            avatar = self.jump_avatars[p]
            avatar.set_angle(0)
            self.player_widgets[p].char_img.opacity = 0
            avatar.pos_hint = dict(start)
            avatar.opacity = 1.0
            arc_y = max(start['center_y'], target['center_y']) + 0.12
            mid_x = (start['center_x'] + target['center_x']) / 2.0
            if p == me:
                SOUNDS.play('leap')
            anim = Animation(pos_hint={'center_x': mid_x, 'center_y': arc_y}, duration=0.45, t='out_quad') + \
                Animation(pos_hint={'center_x': target['center_x'], 'center_y': target['center_y']}, duration=0.45, t='in_quad')
            anim.start(avatar)

        self._later(lambda: self._play_landings(outcome), 0.95)
        self._later(lambda: self._finish_resolution(packet), 4.5)

    @staticmethod
    def _pulse(widget, repeat=3):
        Animation.cancel_all(widget)
        anim = Animation(size_hint=(0.24, 0.24), duration=0.25) + Animation(size_hint=(0.20, 0.20), duration=0.25)
        anim.repeat = repeat
        anim.start(widget)

    def _play_landings(self, outcome):
        me = self.local_name
        sound = None

        for ev in outcome.get("pot_events", []):
            base = self.active_pot_coordinates.get(ev["pot"])
            if not base:
                continue
            if ev["clash"]:
                cloud = self.clash_clouds[ev["pot"]]
                cloud.opacity = 1.0
                self._pulse(cloud)
                for idx, p in enumerate(ev["players"]):
                    if p in self.jump_avatars:
                        self.jump_avatars[p].pos_hint = {'center_x': base['center_x'] + [-0.04, 0.04][idx % 2], 'center_y': base['center_y']}
                    if p == me:
                        sound = 'clash'
            else:
                p = ev["players"][0]
                if p in self.jump_avatars:
                    avatar = self.jump_avatars[p]
                    avatar.pos_hint = dict(base)
                    Animation.cancel_all(avatar)
                    hop = Animation(pos_hint={'center_x': base['center_x'], 'center_y': base['center_y'] + 0.05}, duration=0.25) + \
                        Animation(pos_hint=dict(base), duration=0.25)
                    hop.repeat = 2
                    hop.start(avatar)
                if p == me:
                    sound = 'coin'

        for ev in outcome.get("steal_events", []):
            target = ev["target"]
            if target not in self.pod_positions:
                continue
            thieves = ev["thieves"]
            pod_coords = self.get_pod_center_coords(target)
            if ev["result"] == "trap":
                blast = self.blast_overlays[target]
                blast.opacity = 1.0
                Animation.cancel_all(blast)
                Animation(size_hint=(0.30, 0.30), duration=0.18).start(blast)
                for thief in thieves:
                    if thief in self.jump_avatars:
                        avatar = self.jump_avatars[thief]
                        Animation(pos_hint={'center_x': pod_coords['center_x'], 'center_y': pod_coords['center_y'] - 0.04}, duration=0.35, t='out_bounce').start(avatar)
                        avatar.set_angle(90)
                if me in thieves or target == me:
                    sound = 'explosion'
            elif ev["result"] == "clash":
                pod_cloud = self.pod_clash_clouds[target]
                pod_cloud.opacity = 1.0
                self._pulse(pod_cloud)
                offsets = [-0.04, 0.04, -0.08, 0.08, -0.12, 0.12]
                for idx, thief in enumerate(thieves):
                    if thief in self.jump_avatars:
                        self.jump_avatars[thief].pos_hint = {'center_x': pod_coords['center_x'] + offsets[idx % len(offsets)], 'center_y': pod_coords['center_y']}
                if me in thieves:
                    sound = 'clash'
            else:
                if thieves[0] == me and ev["amount"] > 0:
                    sound = 'coin'

        if sound:
            SOUNDS.play(sound)

    def _finish_resolution(self, packet):
        outcome = packet["outcome"]
        self.stop_gameplay_animations()
        self.state = deepcopy(outcome["state"])
        self.round_gains = dict(outcome.get("gains", {}))
        self.refresh_pods()
        self.phase = 'between'
        is_last = packet.get("round", self.current_round) >= self.max_rounds

        if self.mode in ('solo', 'host'):
            if not is_last:
                self.current_round = packet.get("round", self.current_round) + 1
                self.host_begin_round()
            else:
                if self.mode == 'host':
                    NET.broadcast({"type": "game_over", "state": self.state})
                self.go_to_results(self.state)
        else:
            deferred, self.deferred = self.deferred, []
            for pkt in deferred:
                self.handle_packet(pkt)

    def go_to_results(self, final_state):
        res = self.manager.get_screen('result')
        res.setup_leaderboard(final_state, self.names, self.mode)
        self.manager.current = 'result'

    # ---------- leaving ----------
    def confirm_return_to_menu(self, *args):
        if self.popup:
            return
        msg = "Are you sure you want to quit the match?" if self.mode == 'solo' else "Quit the multiplayer match?"
        content = FloatLayout()
        content.add_widget(Label(text=f"[b]{msg}[/b]", markup=True, font_size='14sp', pos_hint={'center_x': 0.5, 'center_y': 0.65}))
        yes_btn = RockButton(text="YES", font_size='13sp', size_hint=(0.35, 0.28), pos_hint={'center_x': 0.30, 'center_y': 0.22})
        no_btn = RockButton(text="NO", font_size='13sp', size_hint=(0.35, 0.28), pos_hint={'center_x': 0.70, 'center_y': 0.22})
        popup = Popup(title="Return to Menu", content=content, size_hint=(0.55, 0.30), auto_dismiss=True)
        popup.bind(on_dismiss=lambda *a: setattr(self, 'popup', None))
        yes_btn.bind(on_press=lambda x: (popup.dismiss(), self.return_to_menu()))
        no_btn.bind(on_press=lambda x: popup.dismiss())
        content.add_widget(yes_btn)
        content.add_widget(no_btn)
        self.popup = popup
        popup.open()

    def return_to_menu(self, *args):
        self._cancel_everything()
        if self.mode in ('host', 'client'):
            NET.shutdown()
        self.manager.current = 'menu'


# ---------------------- RESULT SCREEN ----------------------------

class ResultScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.mode = 'solo'
        self.layout = FloatLayout()
        self.layout.add_widget(Image(source=os.path.join(ASSETS_DIR, 'space_bg.png'), fit_mode="fill", size_hint=(1, 1)))

        self.board = FloatLayout(size_hint=(0.82, 0.86), pos_hint={'center_x': 0.5, 'center_y': 0.50})
        with self.board.canvas.before:
            Color(0.12, 0.16, 0.24, 0.96)
            self.b_bg = RoundedRectangle(radius=[12])
            Color(0.25, 0.45, 0.70, 1)
            self.b_border = Line(rounded_rectangle=(self.x, self.y, self.width, self.height, 12), width=2)
        self.board.bind(
            pos=lambda *a: (setattr(self.b_bg, 'pos', self.board.pos), setattr(self.b_border, 'rounded_rectangle', (self.board.x, self.board.y, self.board.width, self.board.height, 12))),
            size=lambda *a: (setattr(self.b_bg, 'size', self.board.size), setattr(self.b_border, 'rounded_rectangle', (self.board.x, self.board.y, self.board.width, self.board.height, 12)))
        )

        header_box = BoxLayout(orientation='horizontal', size_hint=(0.92, 0.08), pos_hint={'center_x': 0.5, 'top': 0.96})
        for txt, w in (("Rank", 0.20), ("Player", 0.45), ("Total Gold", 0.35)):
            header_box.add_widget(Label(text=f"[b]{txt}[/b]", markup=True, font_size='13sp', color=(0.7, 0.8, 0.9, 1), size_hint_x=w))
        self.board.add_widget(header_box)

        self.roster_box = BoxLayout(orientation='vertical', spacing=4, size_hint=(0.92, 0.64), pos_hint={'center_x': 0.5, 'center_y': 0.52})
        self.board.add_widget(self.roster_box)

        self.btn_main = Button(text="PLAY AGAIN", font_size='14sp', bold=True, size_hint=(0.35, 0.11), pos_hint={'center_x': 0.5, 'y': 0.04}, background_color=(0.95, 0.65, 0.1, 1))
        self.btn_main.bind(on_release=self.on_main_button)
        self.board.add_widget(self.btn_main)
        self.layout.add_widget(self.board)
        self.add_widget(self.layout)

    def on_main_button(self, *args):
        if self.mode == 'solo':
            self.manager.current = 'matchmaking'
        else:
            NET.shutdown()
            self.manager.current = 'menu'

    def setup_leaderboard(self, players_state, names, mode='solo'):
        self.mode = mode
        self.btn_main.text = "PLAY AGAIN" if mode == 'solo' else "MAIN MENU"
        SOUNDS.play('coin')
        self.roster_box.clear_widgets()

        rows = []
        for n in names:
            d = players_state.get(n, {})
            rows.append((n, d.get("saved_coins", 0) + d.get("unsaved_coin", 0)))
        ranked = sorted(rows, key=lambda r: r[1], reverse=True)
        row_h_ratio = 1.0 / max(1, len(ranked))
        ordinals = {1: "st", 2: "nd", 3: "rd"}

        for rank, (name, total) in enumerate(ranked, start=1):
            row = BoxLayout(orientation='horizontal', size_hint_y=row_h_ratio)
            theme = theme_for(name)
            rank_col = (0.2, 0.95, 0.3, 1) if rank == 1 else ((0.95, 0.25, 0.25, 1) if rank == len(ranked) else (0.8, 0.8, 0.8, 1))
            lbl_rank = Label(text=f"[b]{rank}{ordinals.get(rank, 'th')}[/b]", markup=True, font_size='13sp', color=rank_col, size_hint_x=0.20)

            name_box = BoxLayout(orientation='horizontal', spacing=8, size_hint_x=0.45)
            name_box.add_widget(Image(source=theme["asset"], fit_mode="contain", size_hint=(0.35, 1)))
            lbl_name = Label(text=f"[color={theme['hex']}][b]{esc(name)}[/b][/color]", markup=True, font_size='12sp', halign='left')
            lbl_name.bind(size=lbl_name.setter('text_size'))
            name_box.add_widget(lbl_name)

            lbl_score = Label(text=f"[b]{total}[/b]", markup=True, font_size='13sp',
                              color=(0.3, 0.9, 0.4, 1) if total > 0 else (0.6, 0.6, 0.6, 1), size_hint_x=0.35, halign='right')
            lbl_score.bind(size=lbl_score.setter('text_size'))

            row.add_widget(lbl_rank)
            row.add_widget(name_box)
            row.add_widget(lbl_score)
            self.roster_box.add_widget(row)


# ---------------------- KEEP SCREEN ON (ANDROID) ---------------------

def set_keep_screen_on(enabled):
    """Stops the phone from dimming/locking the screen while enabled=True."""
    try:
        from kivy.utils import platform
        if platform != 'android':
            return
        from android.runnable import run_on_ui_thread
        from jnius import autoclass

        @run_on_ui_thread
        def _apply():
            PythonActivity = autoclass('org.kivy.android.PythonActivity')
            LayoutParams = autoclass('android.view.WindowManager$LayoutParams')
            window = PythonActivity.mActivity.getWindow()
            if enabled:
                window.addFlags(LayoutParams.FLAG_KEEP_SCREEN_ON)
            else:
                window.clearFlags(LayoutParams.FLAG_KEEP_SCREEN_ON)
        _apply()
    except Exception as e:
        print("[KeepScreenOn] error:", e)


_MCAST_LOCK = None

def set_multicast_lock(enabled):
    """Lets the phone receive the LAN 'find room' broadcasts (some phones filter them)."""
    global _MCAST_LOCK
    try:
        from kivy.utils import platform
        if platform != 'android':
            return
        from jnius import autoclass
        PythonActivity = autoclass('org.kivy.android.PythonActivity')
        Context = autoclass('android.content.Context')
        wifi = PythonActivity.mActivity.getSystemService(Context.WIFI_SERVICE)
        if enabled:
            if _MCAST_LOCK is None:
                _MCAST_LOCK = wifi.createMulticastLock("spacepirates")
                _MCAST_LOCK.setReferenceCounted(False)
            if not _MCAST_LOCK.isHeld():
                _MCAST_LOCK.acquire()
        elif _MCAST_LOCK is not None and _MCAST_LOCK.isHeld():
            _MCAST_LOCK.release()
    except Exception as e:
        print("[MulticastLock] error:", e)


# ---------------------- MAIN APP ----------------------------

class PirateCoinApp(App):
    def _kick_redraw(self, *args):
        from kivy.core.window import Window
        Window.canvas.ask_update()
        if self.root:
            self.root.canvas.ask_update()

    def on_start(self):
        set_multicast_lock(True)
        for t in (0.2, 0.5, 1, 2, 3, 5):
            Clock.schedule_once(self._kick_redraw, t)

    def on_pause(self):
        return True

    def on_resume(self):
        for t in (0.2, 0.5, 1):
            Clock.schedule_once(self._kick_redraw, t)
        if self.root:
            self._on_screen_change(self.root, self.root.current)

    def _on_screen_change(self, sm, name):
        # screen stays on from the room lobby until the result page
        set_keep_screen_on(name in ('assembly_lobby', 'gameplay'))

    def on_stop(self):
        set_keep_screen_on(False)
        set_multicast_lock(False)
        NET.shutdown()

    def route_packet(self, pkt):
        """Every packet a client receives lands here (main thread)."""
        sm = self.root
        t = pkt.get("type")
        if t == "host_closed":
            if sm.current in ('assembly_lobby', 'gameplay'):
                NET.shutdown()
                sm.get_screen('menu').show_notice("The host closed the room.")
                sm.current = 'menu'
            elif sm.current == 'result':
                NET.shutdown()
        elif t == "state":
            with NET.lock:
                NET.players = {int(k): v for k, v in pkt.get("players", {}).items()}
        elif t == "start_game":
            sm.get_screen('assembly_lobby').on_start_game(pkt)
        else:
            sm.get_screen('gameplay').handle_packet(pkt)

    def build(self):
        from kivy.core.window import Window
        Window.softinput_mode = 'below_target'   # keyboard pushes the typed field into view
        sm = ScreenManager(transition=FadeTransition(duration=0.3))
        sm.add_widget(MenuScreen(name='menu'))
        sm.add_widget(DeveloperAssetsScreen(name='developer_assets'))
        sm.add_widget(SettingsScreen(name='settings'))
        sm.add_widget(MatchmakingScreen(name='matchmaking'))
        sm.add_widget(StartScreen(name='start_create'))
        sm.add_widget(Room_join_Screen(name='room_join'))
        sm.add_widget(AssemblyLobbyScreen(name='assembly_lobby'))
        sm.add_widget(GameplayScreen(name='gameplay'))
        sm.add_widget(ResultScreen(name='result'))
        sm.bind(current=self._on_screen_change)
        NET.packet_handler = self.route_packet
        NET.action_handler = lambda n, a: sm.get_screen('gameplay').on_remote_action(n, a)
        return sm


if __name__ == '__main__':
    PirateCoinApp().run()
