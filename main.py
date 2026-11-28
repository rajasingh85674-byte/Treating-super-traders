# main.py
# -*- coding: utf-8 -*-

"""
Tactical Neural Matrix (TDN) v5.7.0
Android Trading Research Terminal

Python + Kivy
NSE / Forex
Paper Trading / Live Trading

IMPORTANT:
Live execution requires verified broker integration.
No fake market data or simulated live prices.
"""

import json
import os
import threading
import time
import traceback
import math

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Line, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.screenmanager import NoTransition, Screen, ScreenManager
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.utils import platform


# ============================================================
# CONFIGURATION
# ============================================================

APP_VERSION = "5.7.0"

DEFAULT_ELEVEN_ID = "iWNf11sz1GrUE4ppxTOL"

FEEDS = ("AUTO", "BROKER", "YAHOO")
TRADE_MODES = ("PAPER", "LIVE")
LIVE_SOURCES = ("KITE", "UPSTOX", "OANDA", "YAHOO")

MARKETS = ("NSE", "FX")

MAX_DATA_AGE = 300.0

WATCHLIST = [
    "SBIN",
    "RELIANCE",
    "TCS",
    "INFY",
    "HDFCBANK",
    "ICICIBANK",
    "ITC",
    "LT",
    "AXISBANK",
    "KOTAKBANK",
]

REFERENCE_CAPITAL = 100000.0
FX_REFERENCE_CAPITAL = 10000.0

SCREENS = [
    ("hud", "HUD"),
    ("scan", "SCAN"),
    ("agents", "AGENTS"),
    ("reply", "REPLY"),
    ("depth", "DEPTH"),
    ("config", "CONFIG"),
]

BOOT_ERROR = ""


# ============================================================
# SAFE UTILITIES
# ============================================================

def safe_float(value, default=0.0):

    try:
        value = float(value)

        if not math.isfinite(value):
            return default

        return value

    except (TypeError, ValueError, OverflowError):
        return default


def safe_text(value, limit=500):

    try:
        return str(value or "")[:limit]

    except Exception:
        return ""


def safe_file_write(path, data):

    temp_path = path + ".tmp"

    try:

        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=2)

        os.replace(temp_path, path)

        return True

    except Exception:

        try:
            if os.path.exists(temp_path):
                os.remove(temp_path)
        except Exception:
            pass

        return False


def safe_file_read(path, default=None):

    if default is None:
        default = {}

    try:

        if not os.path.exists(path):
            return default

        with open(path, "r", encoding="utf-8") as file:
            data = json.load(file)

        return data if isinstance(data, dict) else default

    except Exception:
        return default


def looks_like_error(text):

    words = (
        "error",
        "failed",
        "failure",
        "problem",
        "cannot",
        "could not",
        "refused",
        "denied",
        "timeout",
        "unreachable",
        "exception",
        "traceback",
        "no data feed",
    )

    low = safe_text(text).lower()

    return any(word in low for word in words)


def guess_module(text):

    low = safe_text(text).lower()

    hints = {

        "OPENAI": ("openai", "whisper"),

        "MIC": ("mic", "record", "listen", "permission"),

        "VOICE": ("tts", "voice", "speech"),

        "SCANNER": ("scan", "watchlist"),

        "BROKER": ("broker", "kite", "zerodha", "upstox", "order"),

        "MARKET FEED": ("yahoo", "feed", "network", "internet", "candle"),

        "AGENTS": ("agent", "consensus"),

        "RISK": ("risk", "kill", "lock"),

        "CONFIG": ("config", "save", "credential"),

    }

    for module, words in hints.items():

        if any(word in low for word in words):
            return module

    return "APP"


# ============================================================
# MODULE IMPORTS
# ============================================================

try:

    import ui_hud

    from ui_hud import (
        ANIM,
        THEMES,
        AutoLabel,
        HudButton,
        HudChart,
        HudNav,
        MicButton,
        apply_theme,
        esc,
        inr,
        set_currency,
        set_price_format,
    )

    from agents import (
        BUY,
        SELL,
        MIN_AGREE,
        ConsensusEngine,
    )

    from broker import (
        AppLock,
        CredentialStore,
        IntegrityGuard,
        MarketStream,
        PaperBroker,
        TickStream,
        YahooFeed,
        clean_secret,
        clean_text,
        ist_now,
        load_env_files,
        make_broker,
        redact,
    )

    from agent_brain import AgentBrain

    from agent_memory import AgentMemory

    from agent_roster import (
        ALL_NAMES,
        role_of,
    )

    from agent_talk import AgentTalk

    from budget import Budget

    from multi_scan import (
        market_verdict,
        report as multi_scan_report,
        scan as multi_scan_run,
    )

    from market_flow import FlowCollector

    from forex import (
        FX_WATCHLIST,
        FxPaperBroker,
        NoTicks,
        OandaBroker,
        YahooFxFeed,
        fx_open,
        is_pair,
        price_dp,
    )

    from voice_forex import FxVoiceGate

    from risk_manager import (
        PaperLearner,
        RiskManager,
    )

    from voice_engine import (
        ChatAI,
        ElevenLabsClient,
        OpenAIClient,
        VoiceEngine,
    )

    from voice_mic import VoiceMic

    from reply_agent import ReplyAgent

except Exception:

    BOOT_ERROR = traceback.format_exc()


# ============================================================
# MARKET UTILITIES
# ============================================================

def nse_open():

    try:

        now = ist_now()

        if now.weekday() >= 5:
            return False

        minutes = now.hour * 60 + now.minute

        return 555 <= minutes <= 930

    except Exception:
        return False


def session_is_open(market):

    if market == "FX":

        try:
            return bool(fx_open())
        except Exception:
            return False

    return nse_open()


def open_url(url):

    try:

        if platform == "android":

            from jnius import autoclass

            Intent = autoclass("android.content.Intent")
            Uri = autoclass("android.net.Uri")

            activity = autoclass(
                "org.kivy.android.PythonActivity"
            ).mActivity

            activity.startActivity(
                Intent(
                    Intent.ACTION_VIEW,
                    Uri.parse(url)
                )
            )

        else:

            import webbrowser
            webbrowser.open(url)

        return True

    except Exception:
        return False


def scroll_column(spacing=10):

    scroll = ScrollView(
        do_scroll_x=False,
        bar_width=dp(3)
    )

    column = BoxLayout(
        orientation="vertical",
        spacing=dp(spacing),
        size_hint_y=None,
        padding=(0, dp(4))
    )

    column.bind(
        minimum_height=column.setter("height")
    )

    scroll.add_widget(column)

    return scroll, column


# ============================================================
# CUSTOM PANEL
# ============================================================

class ChatGptLandingPanel(BoxLayout):

    def __init__(
        self,
        border_rgba=(0.141, 0.224, 0.314, 0.92),
        fill_rgba=(0.043, 0.078, 0.129, 0.96),
        **kwargs
    ):

        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("padding", dp(10))
        kwargs.setdefault("spacing", dp(6))

        super().__init__(**kwargs)

        self.border_rgba = border_rgba
        self.fill_rgba = fill_rgba

        self.bind(
            pos=self.redraw,
            size=self.redraw
        )

        self.redraw()

    def redraw(self, *_):

        self.canvas.before.clear()

        with self.canvas.before:

            Color(0.010, 0.025, 0.050, 0.72)

            RoundedRectangle(
                pos=self.pos,
                size=self.size,
                radius=[dp(7)]
            )

            Color(*self.fill_rgba)

            RoundedRectangle(
                pos=self.pos,
                size=self.size,
                radius=[dp(7)]
            )

            Color(*self.border_rgba)

            Line(
                rounded_rectangle=(
                    self.x,
                    self.y,
                    self.width,
                    self.height,
                    dp(7)
                ),
                width=1.1
            )


# ============================================================
# MAIN APPLICATION
# ============================================================

class TDNApp(App):

    title = "Tactical Neural Matrix"

    def build(self):

        Window.clearcolor = (
            0.020,
            0.039,
            0.071,
            1
        )

        try:
            Window.softinput_mode = "below_target"
        except Exception:
            pass

        if BOOT_ERROR:

            return self.error_screen(BOOT_ERROR)

        try:

            return self.build_inner()

        except Exception:

            return self.error_screen(
                traceback.format_exc()
            )

    # --------------------------------------------------------
    # ERROR SCREEN
    # --------------------------------------------------------

    def error_screen(self, error):

        root = BoxLayout(
            orientation="vertical",
            padding=dp(12),
            spacing=dp(8)
        )

        root.add_widget(
            AutoLabel(
                text="[b][color=ff5368]TDN STARTUP ERROR[/color][/b]"
                if not BOOT_ERROR
                else "[b][color=ff5368]TDN MODULE ERROR[/color][/b]"
            )
        )

        scroll = ScrollView()

        label = AutoLabel(
            text=esc(safe_text(error, 10000)),
            font_size=sp(11)
        )

        scroll.add_widget(label)

        root.add_widget(scroll)

        return root

    # --------------------------------------------------------
    # INITIALIZATION
    # --------------------------------------------------------

    def build_inner(self):

        self.data_dir = (
            self.user_data_dir
            if platform == "android"
            else os.path.join(
                os.path.expanduser("~"),
                ".tdn"
            )
        )

        os.makedirs(
            self.data_dir,
            exist_ok=True
        )

        load_env_files([
            os.path.join(self.data_dir, ".env"),
            os.path.join(os.getcwd(), ".env")
        ])

        self.ui_path = os.path.join(
            self.data_dir,
            "ui.json"
        )

        self.ui = {

            "theme": "TIGER HUD",
            "feed": "AUTO",
            "symbol": WATCHLIST[0],
            "anim": True,
            "speak_errors": False,
            "market": "NSE",
            "fx_symbol": FX_WATCHLIST[0],
            "side": "AUTO",
            "voice_engine": "eleven",
            "eleven_voice_id": DEFAULT_ELEVEN_ID,

            "speech_preview":
                "Hello. Tactical Neural Matrix is ready."

        }

        saved = safe_file_read(self.ui_path)

        for key in self.ui:

            if key in saved:
                self.ui[key] = saved[key]

        if self.ui["theme"] not in THEMES:
            self.ui["theme"] = "TIGER HUD"

        if self.ui["market"] not in MARKETS:
            self.ui["market"] = "NSE"

        if self.ui["feed"] not in FEEDS:
            self.ui["feed"] = "AUTO"

        if self.ui["symbol"] not in WATCHLIST:
            self.ui["symbol"] = WATCHLIST[0]

        if self.ui["fx_symbol"] not in FX_WATCHLIST:
            self.ui["fx_symbol"] = FX_WATCHLIST[0]

        apply_theme(self.ui["theme"])

        ANIM.enabled = bool(self.ui["anim"])

        self.market = self.ui["market"]

        self.symbol = (
            self.ui["fx_symbol"]
            if self.market == "FX"
            else self.ui["symbol"]
        )

        self.watchlist = list(
            FX_WATCHLIST
            if self.market == "FX"
            else WATCHLIST
        )

        self.mode = "PAPER"

        self.timeframe = "1m"

        self.decision = None

        self.candles = []

        self.price = 0.0

        self.source = "NONE"

        self.last_candle_ts = 0.0

        self.note = ""

        self.errors = []

        self.last_err = ("", 0.0)

        self.live_unlocked = False

        self.busy = {}

        self.tamper = []

        self.guard_warning = ""

        self.scan_rows = {}

        self.scan_time = 0.0

        self.scan_view = "green"

        self.sv = {}

        self.chat_lines = []

        self.agent_search = ""

        self.selected_agent = (
            ALL_NAMES[0]
            if ALL_NAMES
            else "TrendMaster"
        )

        self.screen_name = "hud"

        self.mic_text = "HOLD THE MIC AND SPEAK"

        self.stop_event = threading.Event()

        self.feed_lock = threading.RLock()

        # SECURITY

        self.store = CredentialStore(
            os.path.join(
                self.data_dir,
                "credentials.json"
            )
        )

        self.applock = AppLock(
            os.path.join(
                self.data_dir,
                "applock.json"
            )
        )

        self.app_locked = self.applock.enabled

        self.guard = IntegrityGuard(
            self.data_dir,
            os.path.dirname(
                os.path.abspath(__file__)
            ),
            APP_VERSION
        )

        try:

            if not self.guard.run():
                self.tamper = list(
                    self.guard.problems
                )

        except Exception as exc:

            self.guard_warning = (
                "Integrity check warning: "
                + redact(str(exc))[:100]
            )

        # RISK MANAGEMENT

        self.risks = {

            ("NSE", "LIVE"): RiskManager(
                os.path.join(
                    self.data_dir,
                    "risk_data.json"
                )
            ),

            ("NSE", "PAPER"): RiskManager(
                os.path.join(
                    self.data_dir,
                    "risk_paper.json"
                )
            ),

            ("FX", "LIVE"): RiskManager(
                os.path.join(
                    self.data_dir,
                    "risk_fx_live.json"
                )
            ),

            ("FX", "PAPER"): RiskManager(
                os.path.join(
                    self.data_dir,
                    "risk_fx_paper.json"
                )
            )

        }

        for risk in self.risks.values():

            if self.tamper:
                risk.kill("integrity check failed")

            elif not risk.is_killed():
                risk.kill("app start: disarmed")

        self.learner_nse = PaperLearner(
            os.path.join(
                self.data_dir,
                "paper_learn.json"
            )
        )

        self.learner_fx = PaperLearner(
            os.path.join(
                self.data_dir,
                "paper_learn_fx.json"
            )
        )

        self.brain = AgentBrain(self.data_dir)

        # BROKERS

        self.nse_live = self.make_broker(
            self.store.get("broker") or "UPSTOX"
        )

        self.nse_paper = PaperBroker(
            self.store,
            self.data_dir,
            price_fn=self.paper_price,
            on_close=self.closed_hook(
                "NSE",
                self.learner_nse
            )
        )

        self.fx_live = OandaBroker(
            self.store,
            self.data_dir
        )

        self.fx_paper = FxPaperBroker(
            self.store,
            self.data_dir,
            price_fn=self.paper_price,
            on_close=self.closed_hook(
                "FX",
                self.learner_fx
            )
        )

        self.engine = ConsensusEngine(
            self.risks[(self.market, self.mode)]
        )

        self.ticks = TickStream(NoTicks())

        self.select_books()

        # AI

        self.openai = OpenAIClient(
            lambda: self.store.get("openai_key")
        )

        self.eleven = ElevenLabsClient(
            lambda: self.store.get("eleven_key"),
            lambda: (
                self.ui.get("eleven_voice_id")
                or DEFAULT_ELEVEN_ID
            )
        )

        self.voice = VoiceEngine(
            self.data_dir,
            self.status,
            self.openai,
            self.eleven,
            self.store.get
        )

        self.mic = VoiceMic(
            on_state=self.mic_state_cb,
            on_level=self.mic_level_cb,
            on_result=self.mic_result_cb,
            on_error=self.mic_error_cb,
            openai=self.openai,
            data_dir=self.data_dir
        )

        self.chat = ChatAI(self.openai)

        self.reply_agent = ReplyAgent(
            self.openai
        )

        self.agent_memory = AgentMemory(
            self.data_dir
        )

        self.budget = Budget(self.data_dir)

        self.voice.budget = self.budget

        self.talk = AgentTalk(
            self.openai,
            self.agent_memory,
            self.budget
        )

        self.fxgate = FxVoiceGate()

        # MARKET STREAM

        self.ticks.set_symbol(self.symbol)

        self.ticks.start()

        self.stream = MarketStream(
            self.symbol
        )

        self.stream.attach_ticks(
            self.ticks
        )

        self.stream.start()

        # UI

        self.shell = BoxLayout(
            orientation="vertical",
            padding=dp(8),
            spacing=dp(6)
        )

        self.build_ui()

        ANIM.start()

        self.feed_thread = threading.Thread(
            target=self.feed_worker,
            daemon=True
        )

        self.feed_thread.start()

        Clock.schedule_interval(
            self.tick,
            1.0
        )

        Clock.schedule_once(
            lambda dt: self.startup_security(),
            0.6
        )

        Clock.schedule_once(
            lambda dt: self.first_run_checks(),
            3.0
        )

        Clock.schedule_once(
            lambda dt: self.voice.say(
                "Tactical Neural Matrix online. "
                "Trading is disarmed. Capital first."
            ),
            2.0
        )

        return self.shell

    # --------------------------------------------------------
    # BROKER
    # --------------------------------------------------------

    def make_broker(self, name):

        try:

            return make_broker(
                name or "UPSTOX",
                self.store,
                self.data_dir
            )

        except Exception as exc:

            self.status(
                "Broker initialization error: "
                + redact(str(exc))
            )

            return make_broker(
                "UPSTOX",
                self.store,
                self.data_dir
            )

    # --------------------------------------------------------
    # DATA MANAGEMENT
    # --------------------------------------------------------

    def paper_price(self, symbol):

        with self.feed_lock:

            if (
                symbol == self.symbol
                and self.price > 0
                and self.data_is_live()
            ):

                return float(self.price)

            row = self.scan_rows.get(symbol)

            if isinstance(row, dict):

                value = safe_float(
                    row.get("price")
                )

                if value > 0:
                    return value

        return 0.0

    def data_is_live(self):

        with self.feed_lock:

            if self.source not in LIVE_SOURCES:
                return False

            if self.price <= 0:
                return False

            if not self.candles:
                return False

            age = time.time() - self.last_candle_ts

            if age > MAX_DATA_AGE:
                return False

            return True

    def session_open(self):

        return session_is_open(
            self.market
        )

    def scan_feed(self, symbol):

        try:

            if self.market == "FX":

                return YahooFxFeed().candles(
                    symbol
                )

            return YahooFeed().candles(
                symbol
            )

        except Exception as exc:

            self.status(
                "Scan feed error: "
                + redact(str(exc))
            )

            return []

    # --------------------------------------------------------
    # BOOK SELECTION
    # --------------------------------------------------------

    def select_books(self):

        if self.market == "FX":

            self.broker = (
                self.fx_live
                if self.mode == "LIVE"
                else self.fx_paper
            )

        else:

            self.broker = (
                self.nse_live
                if self.mode == "LIVE"
                else self.nse_paper
            )

        self.risk = self.risks[
            (self.market, self.mode)
        ]

        self.engine = ConsensusEngine(
            self.risk
        )

        set_currency(
            "USD"
            if self.market == "FX"
            else "INR"
        )

        digits = (
            price_dp(self.symbol)
            if self.market == "FX"
            else 2
        )

        set_price_format(digits)

    # --------------------------------------------------------
    # UI SAVE
    # --------------------------------------------------------

    def save_ui(self):

        safe_file_write(
            self.ui_path,
            self.ui
        )

    # --------------------------------------------------------
    # TRADE CLOSE CALLBACK
    # --------------------------------------------------------

    def closed_hook(self, market, learner):

        def hook(trade):

            if not isinstance(trade, dict):
                return

            try:

                learner.record(trade)

            except Exception:
                pass

            try:

                ctx = dict(
                    trade.get("ctx") or {}
                )

                self.brain.record_trade(
                    market,
                    trade,
                    ctx
                )

            except Exception:
                pass

            try:

                symbol = str(
                    trade.get("symbol", "")
                )

                votes = getattr(
                    self,
                    "entry_votes",
                    {}
                ).get(symbol, {})

                self.agent_memory.learn_from_trade(
                    trade,
                    votes
                )

            except Exception:
                pass

        return hook

    # --------------------------------------------------------
    # STATUS
    # --------------------------------------------------------

    def status(self, text):

        clean = clean_text(
            redact(
                safe_text(text)
            )
        )

        if not clean:
            return

        self.note = clean

        if looks_like_error(clean):

            now = time.time()

            if (
                clean != self.last_err[0]
                or now - self.last_err[1] > 5
            ):

                self.last_err = (
                    clean,
                    now
                )

                stamp = ist_now().strftime(
                    "%H:%M:%S"
                )

                self.errors.append(
                    (
                        stamp,
                        guess_module(clean),
                        clean
                    )
                )

                self.errors = self.errors[-60:]

                if (
                    self.ui.get("speak_errors")
                    and hasattr(self, "voice")
                ):

                    self.voice.say(
                        clean[:140]
                    )

        Clock.schedule_once(
            self.refresh_status_widgets,
            0
        )

    def refresh_status_widgets(self, _dt=0):

        if "err_btn" in self.sv:

            count = len(self.errors)

            self.sv["err_btn"].text = (
                "ERR (%d)" % count
                if count
                else "NO ERR"
            )

        if "activity_lbl" in self.sv:

            self.sv["activity_lbl"].text = esc(
                self.note
            )

    # --------------------------------------------------------
    # STARTUP
    # --------------------------------------------------------

    def first_run_checks(self):

        if (
            not self.store.get("openai_key")
            and not self.store.get("eleven_key")
        ):

            self.status(
                "Tip: Add API keys in CONFIG."
            )

    def startup_security(self):

        if self.tamper:

            self.status(
                "SECURITY LOCK: Integrity check failed."
            )

        elif self.guard_warning:

            self.status(
                self.guard_warning
            )

        if self.app_locked:
            self.open_lock_popup()

    # --------------------------------------------------------
    # APP LOCK
    # --------------------------------------------------------

    def open_lock_popup(self):

        box = BoxLayout(
            orientation="vertical",
            padding=dp(12),
            spacing=dp(8)
        )

        box.add_widget(
            AutoLabel(
                text="Enter PIN to unlock TDN"
            )
        )

        pin_input = TextInput(
            password=True,
            multiline=False,
            input_filter="int",
            size_hint_y=None,
            height=dp(42)
        )

        box.add_widget(pin_input)

        button = HudButton(
            text="UNLOCK",
            size_hint_y=None,
            height=dp(44)
        )

        popup = Popup(
            title="APP LOCKED",
            content=box,
            size_hint=(0.85, 0.42),
            auto_dismiss=False
        )

        def unlock(*_):

            if self.applock.verify(
                pin_input.text
            ):

                self.app_locked = False

                popup.dismiss()

            else:

                pin_input.text = ""

                self.status("Wrong PIN.")

        button.bind(
            on_release=unlock
        )

        box.add_widget(button)

        popup.open()

    # --------------------------------------------------------
    # BUILD UI
    # --------------------------------------------------------

    def build_ui(self):

        self.shell.clear_widgets()

        self.sv = {}

        header = ChatGptLandingPanel(
            border_rgba=(
                0.176,
                0.286,
                0.404,
                0.95
            ),
            fill_rgba=(
                0.051,
                0.102,
                0.169,
                0.98
            ),
            size_hint_y=None,
            height=dp(72)
        )

        top_row = BoxLayout(
            spacing=dp(6)
        )

        top_row.add_widget(
            AutoLabel(
                text=(
                    "[b][color=e7f0fb]"
                    "Tactical Neural"
                    "[/color] "
                    "[color=39d9e8]"
                    "Matrix"
                    "[/color][/b]\n"
                    "[color=8fa4bb]"
                    "TRADING RESEARCH TERMINAL"
                    "[/color]"
                ),
                font_size=sp(11)
            )
        )

        self.sv["err_btn"] = HudButton(
            text="NO ERR",
            size_hint_x=None,
            width=dp(74)
        )

        self.sv["err_btn"].bind(
            on_release=lambda *_: self.show_errors_popup()
        )

        top_row.add_widget(
            self.sv["err_btn"]
        )

        header.add_widget(top_row)

        badge_row = GridLayout(
            cols=4,
            spacing=dp(4),
            size_hint_y=None,
            height=dp(24)
        )

        self.sv["arm"] = HudButton(
            text="DISARMED"
        )

        self.sv["mode_badge"] = HudButton(
            text="PAPER MODE"
        )

        self.sv["live_lock"] = HudButton(
            text="LIVE LOCKED"
        )

        self.sv["feed_badge"] = AutoLabel(
            text="[color=ffc45c]NO LIVE DATA[/color]",
            font_size=sp(9)
        )

        self.sv["arm"].bind(
            on_release=lambda *_: self.toggle_arm()
        )

        self.sv["mode_badge"].bind(
            on_release=lambda *_: self.toggle_mode()
        )

        self.sv["live_lock"].bind(
            on_release=lambda *_: self.toggle_live_lock()
        )

        for widget in (
            self.sv["arm"],
            self.sv["mode_badge"],
            self.sv["live_lock"],
            self.sv["feed_badge"]
        ):

            badge_row.add_widget(widget)

        header.add_widget(badge_row)

        self.shell.add_widget(header)

        self.sm = ScreenManager(
            transition=NoTransition()
        )

        for name, label in SCREENS:

            screen = Screen(
                name=name
            )

            screen.add_widget(
                self.make_screen(name)
            )

            self.sm.add_widget(screen)

        self.shell.add_widget(self.sm)

        self.nav = HudNav(
            items=SCREENS,
            on_select=self.go_screen
        )

        self.shell.add_widget(
            self.nav
        )

        self.go_screen(
            self.screen_name
        )

        self.tick(0)

    # --------------------------------------------------------
    # SCREEN FACTORY
    # --------------------------------------------------------

    def make_screen(self, name):

        scroll, column = scroll_column(10)

        if name == "hud":

            panel = ChatGptLandingPanel()

            panel.add_widget(
                AutoLabel(
                    text="[b]MARKET OVERVIEW[/b]",
                    font_size=sp(12)
                )
            )

            row = BoxLayout(
                size_hint_y=None,
                height=dp(36),
                spacing=dp(6)
            )

            self.sv["mkt_spin"] = Spinner(
                text=self.market,
                values=list(MARKETS),
                size_hint_x=None,
                width=dp(74)
            )

            self.sv["mkt_spin"].bind(
                text=lambda _, value: self.switch_market(value)
            )

            symbols = list(
                dict.fromkeys(
                    self.watchlist + [self.symbol]
                )
            )

            self.sv["sym_spin"] = Spinner(
                text=self.symbol,
                values=symbols
            )

            self.sv["sym_spin"].bind(
                text=lambda _, value: self.switch_symbol(value)
            )

            row.add_widget(
                self.sv["mkt_spin"]
            )

            row.add_widget(
                self.sv["sym_spin"]
            )

            panel.add_widget(row)

            self.sv["chart"] = HudChart(
                size_hint_y=None,
                height=dp(190)
            )

            panel.add_widget(
                self.sv["chart"]
            )

            self.sv["chart_tag"] = AutoLabel(
                text="[color=ffc45c]NO LIVE DATA[/color]",
                font_size=sp(10)
            )

            panel.add_widget(
                self.sv["chart_tag"]
            )

            column.add_widget(panel)

            safety = ChatGptLandingPanel()

            safety.add_widget(
                AutoLabel(
                    text="[b]RISK & SAFETY[/b]"
                )
            )

            actions = BoxLayout(
                size_hint_y=None,
                height=dp(42),
                spacing=dp(8)
            )

            buy_button = HudButton(
                text="BUY (CONFIRM)"
            )

            sell_button = HudButton(
                text="SELL (CONFIRM)"
            )

            buy_button.bind(
                on_release=lambda *_: self.request_order(BUY)
            )

            sell_button.bind(
                on_release=lambda *_: self.request_order(SELL)
            )

            actions.add_widget(buy_button)
            actions.add_widget(sell_button)

            safety.add_widget(actions)

            self.mic_btn = MicButton(
                text=self.mic_text,
                size_hint_y=None,
                height=dp(44)
            )

            self.mic_btn.bind(
                on_press=lambda *_: self.mic.start()
            )

            self.mic_btn.bind(
                on_release=lambda *_: self.mic.stop()
            )

            safety.add_widget(
                self.mic_btn
            )

            self.sv["activity_lbl"] = AutoLabel(
                text="System DISARMED.",
                font_size=sp(10)
            )

            safety.add_widget(
                self.sv["activity_lbl"]
            )

            column.add_widget(safety)

        elif name == "scan":

            panel = ChatGptLandingPanel()

            panel.add_widget(
                AutoLabel(
                    text="[b]MULTI-CHART SCANNER[/b]"
                )
            )

            button = HudButton(
                text="RUN LIVE SCAN",
                size_hint_y=None,
                height=dp(40)
            )

            button.bind(
                on_release=lambda *_: self.run_watchlist_scan()
            )

            panel.add_widget(button)

            self.sv["scan_out"] = AutoLabel(
                text="NO LIVE DATA",
                font_size=sp(11)
            )

            panel.add_widget(
                self.sv["scan_out"]
            )

            column.add_widget(panel)

        elif name == "agents":

            panel = ChatGptLandingPanel()

            panel.add_widget(
                AutoLabel(
                    text="[b]AGENT OPERATIONS CENTRE[/b]"
                )
            )

            search = TextInput(
                hint_text="Search agents...",
                multiline=False,
                size_hint_y=None,
                height=dp(38)
            )

            search.bind(
                text=self.filter_agents
            )

            panel.add_widget(search)

            self.sv["agent_sel_lbl"] = AutoLabel(
                text=self.selected_agent
            )

            panel.add_widget(
                self.sv["agent_sel_lbl"]
            )

            self.sv["agents_list"] = AutoLabel(
                text=self.format_agents_list(),
                font_size=sp(10)
            )

            panel.add_widget(
                self.sv["agents_list"]
            )

            column.add_widget(panel)

        elif name == "reply":

            panel = ChatGptLandingPanel()

            panel.add_widget(
                AutoLabel(
                    text="[b]REPLY WORKSPACE[/b]"
                )
            )

            self.reply_in = TextInput(
                hint_text="Paste client message...",
                size_hint_y=None,
                height=dp(90)
            )

            panel.add_widget(
                self.reply_in
            )

            button = HudButton(
                text="DRAFT REPLY",
                size_hint_y=None,
                height=dp(40)
            )

            button.bind(
                on_release=lambda *_: self.draft_reply()
            )

            panel.add_widget(button)

            self.sv["reply_out"] = AutoLabel(
                text="Ready."
            )

            panel.add_widget(
                self.sv["reply_out"]
            )

            column.add_widget(panel)

        elif name == "depth":

            panel = ChatGptLandingPanel()

            panel.add_widget(
                AutoLabel(
                    text="[b]MARKET DEPTH[/b]"
                )
            )

            self.sv["depth_out"] = AutoLabel(
                text="NO LIVE DEPTH DATA"
            )

            panel.add_widget(
                self.sv["depth_out"]
            )

            column.add_widget(panel)

        elif name == "config":

            panel = ChatGptLandingPanel()

            panel.add_widget(
                AutoLabel(
                    text="[b]CONFIGURATION[/b]"
                )
            )

            self.cfg_key_in = TextInput(
                hint_text="Runtime API key",
                password=True,
                multiline=False,
                size_hint_y=None,
                height=dp(40)
            )

            panel.add_widget(
                self.cfg_key_in
            )

            self.sv["voice_id_in"] = TextInput(
                text=self.ui["eleven_voice_id"],
                hint_text="ElevenLabs Voice ID",
                multiline=False,
                size_hint_y=None,
                height=dp(38)
            )

            panel.add_widget(
                self.sv["voice_id_in"]
            )

            save_button = HudButton(
                text="SAVE CONFIG",
                size_hint_y=None,
                height=dp(40)
            )

            save_button.bind(
                on_release=lambda *_: self.save_runtime_key()
            )

            panel.add_widget(save_button)

            test_button = HudButton(
                text="TEST VOICE",
                size_hint_y=None,
                height=dp(40)
            )

            test_button.bind(
                on_release=lambda *_: self.voice.say(
                    self.ui["speech_preview"]
                )
            )

            panel.add_widget(test_button)

            self.sv["cfg_status"] = AutoLabel(
                text="Configuration ready."
            )

            panel.add_widget(
                self.sv["cfg_status"]
            )

            column.add_widget(panel)

        return scroll

    # --------------------------------------------------------
    # NAVIGATION
    # --------------------------------------------------------

    def go_screen(self, name):

        if name not in self.sm.screen_names:
            return

        self.screen_name = name

        self.sm.current = name

        if hasattr(self.nav, "set_active"):

            self.nav.set_active(name)

    # --------------------------------------------------------
    # MARKET SWITCH
    # --------------------------------------------------------

    def switch_market(self, market):

        if market not in MARKETS:
            return

        if market == self.market:
            return

        self.market = market

        self.ui["market"] = market

        self.watchlist = list(
            FX_WATCHLIST
            if market == "FX"
            else WATCHLIST
        )

        self.symbol = (
            self.ui["fx_symbol"]
            if market == "FX"
            else self.ui["symbol"]
        )

        self.reset_market_data()

        self.select_books()

        self.save_ui()

        self.build_ui()

        self.status(
            "Market changed to %s." % market
        )

    def reset_market_data(self):

        with self.feed_lock:

            self.candles = []

            self.price = 0.0

            self.source = "NONE"

            self.last_candle_ts = 0.0

        self.live_unlocked = False

    # --------------------------------------------------------
    # SYMBOL SWITCH
    # --------------------------------------------------------

    def switch_symbol(self, symbol):

        symbol = safe_text(
            symbol
        ).strip().upper()

        if not symbol:
            return

        if symbol == self.symbol:
            return

        if symbol not in self.watchlist:
            self.status("Invalid watchlist symbol.")
            return

        self.symbol = symbol

        if self.market == "FX":
            self.ui["fx_symbol"] = symbol
        else:
            self.ui["symbol"] = symbol

        self.reset_market_data()

        try:

            self.ticks.set_symbol(
                symbol
            )

            if hasattr(self.stream, "set_symbol"):
                self.stream.set_symbol(symbol)

        except Exception as exc:

            self.status(
                "Stream update: " + safe_text(exc)
            )

        self.save_ui()

        self.status(
            "Selected %s. Waiting for feed." % symbol
        )

    # --------------------------------------------------------
    # AGENTS
    # --------------------------------------------------------

    def filter_agents(self, instance, query):

        self.agent_search = safe_text(
            query
        ).lower()

        matches = [
            name
            for name in ALL_NAMES
            if (
                self.agent_search in name.lower()
                or self.agent_search in role_of(name).lower()
            )
        ]

        if matches:

            self.selected_agent = matches[0]

        self.sv["agent_sel_lbl"].text = (
            self.selected_agent
        )

        self.sv["agents_list"].text = (
            self.format_agents_list()
        )

    def format_agents_list(self):

        query = getattr(
            self,
            "agent_search",
            ""
        )

        filtered = [

            name
            for name in ALL_NAMES

            if (
                not query
                or query in name.lower()
                or query in role_of(name).lower()
            )

        ]

        return "\n".join(

            "%02d. %s [%s]" % (
                index,
                name,
                role_of(name)
            )

            for index, name in enumerate(
                filtered[:25],
                start=1
            )

        ) or "No matching agents."

    # --------------------------------------------------------
    # MODE
    # --------------------------------------------------------

    def toggle_mode(self):

        if self.mode == "PAPER":

            self.mode = "LIVE"

            self.live_unlocked = False

            self.status(
                "LIVE MODE selected. Trading remains locked."
            )

        else:

            self.mode = "PAPER"

            self.live_unlocked = False

            self.status(
                "PAPER MODE selected."
            )

        self.select_books()

        self.tick(0)

    # --------------------------------------------------------
    # ARM / DISARM
    # --------------------------------------------------------

    def toggle_arm(self):

        if self.tamper:

            self.status(
                "Cannot ARM: integrity check failed."
            )

            return

        if self.risk.is_killed():

            self.risk.unkill()

            self.status(
                "System ARMED."
            )

        else:

            self.risk.kill(
                "disarmed by user"
            )

            self.live_unlocked = False

            self.status(
                "System DISARMED."
            )

        self.tick(0)

    # --------------------------------------------------------
    # LIVE LOCK
    # --------------------------------------------------------

    def toggle_live_lock(self):

        if self.mode != "LIVE":

            self.status(
                "Select LIVE MODE first."
            )

            return

        if not self.data_is_live():

            self.live_unlocked = False

            self.status(
                "LIVE LOCKED: Verified live feed required."
            )

            return

        self.status(
            "Live broker order execution is not enabled "
            "in this build."
        )

        self.live_unlocked = False

    # --------------------------------------------------------
    # ORDER CONFIRMATION
    # --------------------------------------------------------

    def request_order(self, side):

        if side not in (BUY, SELL):
            return

        if self.mode == "LIVE":

            self.status(
                "LIVE EXECUTION DISABLED: "
                "Broker order integration must be verified."
            )

            return

        if not self.data_is_live():

            self.status(
                "NO LIVE DATA: Order refused."
            )

            return

        if self.risk.is_killed():

            self.status(
                "DISARMED: Tap ARM first."
            )

            return

        box = BoxLayout(
            orientation="vertical",
            padding=dp(12),
            spacing=dp(8)
        )

        box.add_widget(
            AutoLabel(
                text=(
                    "Confirm PAPER %s %s?"
                    % (side, self.symbol)
                )
            )
        )

        row = BoxLayout(
            size_hint_y=None,
            height=dp(44),
            spacing=dp(8)
        )

        yes = HudButton(
            text="CONFIRM"
        )

        no = HudButton(
            text="CANCEL"
        )

        popup = Popup(
            title="PAPER ORDER",
            content=box,
            size_hint=(0.85, 0.42)
        )

        def confirm(*_):

            popup.dismiss()

            self.status(
                "Paper order requested: %s %s. "
                "Broker execution is not implemented here."
                % (side, self.symbol)
            )

        yes.bind(
            on_release=confirm
        )

        no.bind(
            on_release=lambda *_: popup.dismiss()
        )

        row.add_widget(yes)
        row.add_widget(no)

        box.add_widget(row)

        popup.open()

    # --------------------------------------------------------
    # WATCHLIST SCAN
    # --------------------------------------------------------

    def run_watchlist_scan(self):

        if not self.data_is_live():

            self.sv["scan_out"].text = (
                "[color=ffc45c]"
                "NO LIVE DATA"
                "[/color]"
            )

            return

        self.sv["scan_out"].text = (
            "Scanning verified market data..."
        )

        self.status(
            "Scanner requested. Full scanner integration "
            "requires the multi_scan module."
        )

    # --------------------------------------------------------
    # REPLY AGENT
    # --------------------------------------------------------

    def draft_reply(self):

        text = safe_text(
            self.reply_in.text
        ).strip()

        if not text:

            self.sv["reply_out"].text = (
                "Enter text first."
            )

            return

        self.sv["reply_out"].text = (
            "AI reply generation requires a configured "
            "ReplyAgent request."
        )

        self.status(
            "Reply draft request received."
        )

    # --------------------------------------------------------
    # SAVE CONFIG
    # --------------------------------------------------------

    def save_runtime_key(self):

        value = clean_secret(
            self.cfg_key_in.text
        )

        voice_id = safe_text(
            self.sv["voice_id_in"].text
        ).strip()

        if voice_id:

            self.ui["eleven_voice_id"] = voice_id

        self.save_ui()

        if value:

            self.status(
                "Key accepted for runtime configuration. "
                "Provider-specific storage is not configured."
            )

            self.cfg_key_in.text = ""

        else:

            self.status(
                "Configuration saved."
            )

        self.sv["cfg_status"].text = (
            "Voice ID: "
            + self.ui["eleven_voice_id"]
        )

    # --------------------------------------------------------
    # ERROR POPUP
    # --------------------------------------------------------

    def show_errors_popup(self):

        lines = [

            "[%s] (%s) %s" % (
                stamp,
                module,
                message
            )

            for stamp, module, message
            in self.errors[-20:]

        ]

        if not lines:
            lines = ["No errors recorded."]

        scroll = ScrollView()

        scroll.add_widget(
            AutoLabel(
                text=esc("\n".join(lines)),
                font_size=sp(11)
            )
        )

        Popup(
            title="ERROR LOG",
            content=scroll,
            size_hint=(0.9, 0.7)
        ).open()

    # --------------------------------------------------------
    # VOICE CALLBACKS
    # --------------------------------------------------------

    def mic_state_cb(self, state):

        self.mic_text = safe_text(
            state
        ) or "MIC READY"

        if hasattr(self, "mic_btn"):

            Clock.schedule_once(
                lambda dt: setattr(
                    self.mic_btn,
                    "text",
                    self.mic_text
                ),
                0
            )

    def mic_level_cb(self, level):

        level = safe_float(level)

        level = max(
            0.0,
            min(level, 1.0)
        )

        # Voice level is currently informational only.

    def mic_result_cb(self, text):

        text = safe_text(
            text
        ).strip()

        if text:

            self.status(
                "Heard: " + text
            )

    def mic_error_cb(self, error):

        self.status(
            "Mic error: "
            + safe_text(error)
        )

    # --------------------------------------------------------
    # MARKET FEED THREAD
    # --------------------------------------------------------

    def feed_worker(self):

        while not self.stop_event.is_set():

            try:

                market = self.market
                symbol = self.symbol

                if market == "FX":

                    candles = YahooFxFeed().candles(
                        symbol
                    )

                else:

                    candles = YahooFeed().candles(
                        symbol
                    )

                if not isinstance(candles, list):
                    candles = []

                last = (
                    candles[-1]
                    if candles
                    and isinstance(candles[-1], dict)
                    else {}
                )

                price = safe_float(
                    last.get("close")
                )

                if price > 0:

                    with self.feed_lock:

                        # Prevent old-symbol data from
                        # overwriting the current symbol.

                        if (
                            market == self.market
                            and symbol == self.symbol
                        ):

                            self.candles = candles

                            self.price = price

                            self.source = "YAHOO"

                            self.last_candle_ts = time.time()

                else:

                    with self.feed_lock:

                        if symbol == self.symbol:

                            self.source = "NONE"

                            self.price = 0.0

                            self.candles = []

                            self.last_candle_ts = 0.0

            except Exception as exc:

                self.status(
                    "Feed error: "
                    + redact(str(exc))
                )

                with self.feed_lock:

                    self.source = "NONE"

                    self.price = 0.0

                    self.candles = []

                    self.last_candle_ts = 0.0

            self.stop_event.wait(10)

    # --------------------------------------------------------
    # UI UPDATE LOOP
    # --------------------------------------------------------

    def tick(self, _dt):

        is_live = self.data_is_live()

        if not is_live:
            self.live_unlocked = False

        if "arm" in self.sv:

            self.sv["arm"].text = (
                "DISARMED"
                if self.risk.is_killed()
                else "ARMED"
            )

        if "mode_badge" in self.sv:

            self.sv["mode_badge"].text = (
                "%s MODE" % self.mode
            )

        if "live_lock" in self.sv:

            self.sv["live_lock"].text = (
                "LIVE LOCKED"
            )

        if "feed_badge" in self.sv:

            self.sv["feed_badge"].text = (

                "[b][color=00d68f]"
                "%s LIVE"
                "[/color][/b]" % self.source

                if is_live

                else
                "[b][color=ffc45c]"
                "NO LIVE DATA"
                "[/color][/b]"

            )

        if "chart_tag" in self.sv:

            if is_live:

                self.sv["chart_tag"].text = (
                    "[color=00d68f]"
                    "LIVE %s: %.4f"
                    "[/color]"
                    % (
                        self.symbol,
                        self.price
                    )
                )

                try:

                    self.sv["chart"].candles = (
                        self.candles
                    )

                except Exception:
                    pass

            else:

                self.sv["chart_tag"].text = (
                    "[color=ffc45c]"
                    "NO LIVE DATA · "
                    "Waiting for verified feed."
                    "[/color]"
                )

        if "depth_out" in self.sv:

            self.sv["depth_out"].text = (

                "LIVE PRICE: %.4f" % self.price

                if is_live

                else "NO LIVE DEPTH DATA"

            )

        return True

    # --------------------------------------------------------
    # CLEAN SHUTDOWN
    # --------------------------------------------------------

    def on_stop(self):

        try:

            self.stop_event.set()

        except Exception:
            pass

        try:

            if hasattr(self, "mic"):
                self.mic.stop()

        except Exception:
            pass

        try:

            if hasattr(self, "stream"):
                self.stream.stop()

        except Exception:
            pass

        try:

            if hasattr(self, "ticks"):
                self.ticks.stop()

        except Exception:
            pass

        try:

            if hasattr(self, "collector"):
                self.collector.stop()

        except Exception:
            pass

        try:

            ANIM.stop()

        except Exception:
            pass

        try:

            self.save_ui()

        except Exception:
            pass


# ============================================================
# APPLICATION ENTRY POINT
# ============================================================

if __name__ == "__main__":

    try:

        TDNApp().run()

    except Exception:

        traceback.print_exc()
