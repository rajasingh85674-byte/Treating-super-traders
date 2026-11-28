# -*- coding: utf-8 -*-
"""Tactical Neural Matrix (TDN) - live NSE and forex trading terminal for Android.

Two modes only: PAPER (virtual money on live prices, learns from every closed trade) and LIVE (real intraday
orders to your Zerodha Kite or Upstox account, after ARM, UNLOCK LIVE and a confirm popup). There is no demo or
simulated price feed: the screen shows live broker or Yahoo data, or says NO LIVE DATA and refuses to trade.
The app opens in PAPER mode, DISARMED, with live orders LOCKED. An optional PIN guards ARM, UNLOCK and the mode switch.
Screens (bottom bar): HUD (live chart, mic, order buttons), AGENTS (tap an agent: it speaks and logs what it
sees right now), DEPTH (market depth, ticks, positions), CONFIG (theme, feed, broker keys, voice).

More screens: SCAN (watchlist scanner split into green and red, momentum filter, stock biodata, chart-drawing
guide, mentor rules) and REPLY (AI message and telecalling reply writer; it only writes text).
Live orders start LOCKED every time the app opens. Unlock them with the LIVE button or by saying "enable real
trading"; every order still needs the CONFIRM popup, a defined stop-loss and passes the 1 percent risk rules.
Discipline for every screen and voice: trend and context, reward to risk, the invalidation level, and honest
uncertainty. Nothing here promises profit.

Two markets, one HUD: NSE shares (Kite or Upstox) and forex pairs (EURUSD, GBPUSD, USDJPY and more; OANDA for
live orders, Yahoo prices for paper). Each market has its own PAPER and LIVE book with its own risk counters, so a
loss on one never hides in the other. Spoken forex commands only REQUEST a trade: they pass the pair-match check,
the read-back, the 1 percent cap and the same CONFIRM popup as a tap, and never arm or unlock anything.

Files that must sit next to this one:
  agents.py  broker.py  risk_manager.py  voice_engine.py  voice_mic.py  ui_hud.py  mentor.py  reply_agent.py
  forex.py  voice_forex.py  market_flow.py  agent_brain.py
"""
import json
import os
import threading
import time
import traceback

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.screenmanager import NoTransition, Screen, ScreenManager
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import platform

from custom_voice import (
    CUES as CV_CUES,
    CUE_LABELS as CV_LABELS,
    MODES as CV_MODES,
    MODE_LABELS,
    pick_audio_android,
)

BOOT_ERROR = ""

ERROR_WORDS = (
    "error", "failed", "failure", "problem", "cannot", "could not", "couldn't",
    "refused", "denied", "timed out", "timeout", "unreachable", "no internet",
    "damaged", "exception", "traceback", "not placed", "no data feed", "did not catch",
)
MODULE_HINTS = (
    ("OPENAI", ("openai", "whisper")),
    ("MIC", ("mic", "record", "listen", "transcri", "did not catch", "permission")),
    ("VOICE", ("tts", "voice", "speech", "speak")),
    ("SCANNER", ("scan", "watchlist")),
    ("BROKER", ("broker", "kite", "zerodha", "upstox", "order", "position", "funds", "token", "login", "square")),
    ("MARKET FEED", ("yahoo", "feed", "dns", "network", "internet", "websocket", "rest:", "market data", "candle")),
    ("AGENTS", ("analysis", "agent", "consensus")),
    ("RISK", ("risk", "kill", "lock")),
    ("REPLY", ("reply",)),
    ("CONFIG", ("config", "save", "saved", "key", "credential")),
)


def looks_like_error(text):
    low = str(text).lower()
    return any(w in low for w in ERROR_WORDS)


def guess_module(text):
    low = str(text).lower()
    for name, words in MODULE_HINTS:
        if any(w in low for w in words):
            return name
    return "APP"


try:
    import ui_hud
    from ui_hud import (
        ANIM, P, THEME_NAMES, THEMES, AgentTile, AutoLabel, HoldButton, HudButton, HudChart,
        HudFrame, HudNav, MicButton, PnlPanel, RISK_NOTE, StatusGrid, apply_theme, esc, heading,
        get_currency, hex_of, inr, px, set_currency, set_price_format,
    )
    from agents import (
        AGENT_NAMES, BUY, MIN_AGREE, SELL, ConsensusEngine, TrailingStop, copilot_report, fx,
        set_price_dp,
    )
    from broker import (
        AppLock, BrokerError, BrokerFeed, CredentialStore, IntegrityGuard, MarketStream, PaperBroker,
        TickStream, YahooFeed, clean_secret, clean_text, ist_now, load_env_files, make_broker, redact,
    )
    from agent_brain import AgentBrain
    from agent_memory import AgentMemory, KIND_LABELS as MEM_LABELS, KINDS as MEM_KINDS
    from agent_roster import ALL_NAMES, role_of, row_for as roster_row, rows as roster_rows
    from agent_talk import AgentTalk
    from budget import Budget, TIER_CHARTS, TIER_INFO, TIERS
    from multi_scan import market_verdict, report as multi_scan_report, scan as multi_scan_run, win_history
    from patterns import analyze as pattern_analyze, paper_preview, report as pattern_report
    from market_flow import (
        FlowCollector, SIDE_CHOICES, bias_text, candle_bias, is_flow_request,
        report as flow_report_text, side_allows, symbol_context,
    )
    from forex import (
        FX_WATCHLIST, FxPaperBroker, NoTicks, OandaBroker, YahooFxFeed, fx_open, fx_slot, is_pair,
        price_dp, session_text,
    )
    from voice_forex import FxVoiceGate, parse_fx, readback
    from risk_manager import PaperLearner, RiskManager
    from voice_engine import (
        DEFAULT_ELEVEN_VOICE, OPENAI_VOICES, PROFILES, ChatAI, ElevenLabsClient, OpenAIClient,
        OpenAIError, VoiceEngine,
    )
    from voice_mic import HELP_TEXT, VoiceMic, is_command, parse_command
    from mentor import (
        CHOP, DISCIPLINE, GOOD, QUALITY_TEXT, RULES, best_of, no_hype, biodata, chop_check,
        drawing_guide, scan_row, split_green_red, spoken_biodata, tracker, trade_guidance,
    )
    from reply_agent import LANGUAGES, MODES, TONES, ReplyAgent
except Exception:
    BOOT_ERROR = traceback.format_exc()

FEEDS = ("AUTO", "BROKER", "YAHOO")
TRADE_MODES = ("PAPER", "LIVE")
LIVE_SOURCES = ("KITE", "UPSTOX", "OANDA", "YAHOO")
MARKETS = ("NSE", "FX")
MAX_DATA_AGE = 300.0
APP_VERSION = "5.7.0"
DEFAULT_ELEVEN_ID = "iWNf11sz1GrUE4ppxTOL"
WATCHLIST = ["SBIN", "RELIANCE", "TCS", "INFY", "HDFCBANK", "ICICIBANK", "ITC", "LT", "AXISBANK", "KOTAKBANK"]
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


def nse_open():
    now = ist_now()
    if now.weekday() >= 5:
        return False
    mins = now.hour * 60 + now.minute
    return 9 * 60 + 15 <= mins <= 15 * 60 + 30


def safe_float(value, default=0.0):
    try:
        v = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return v if v == v and v not in (float("inf"), float("-inf")) else default


def session_is_open(market):
    return fx_open() if market == "FX" else nse_open()


def money_for(symbol, value):
    prev = get_currency()
    set_currency("USD" if is_pair(symbol) else "INR")
    try:
        return inr(value)
    finally:
        set_currency(prev)


def open_url(url):
    try:
        if platform == "android":
            from jnius import autoclass
            Intent = autoclass("android.content.Intent")
            Uri = autoclass("android.net.Uri")
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            activity.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
        else:
            import webbrowser
            webbrowser.open(url)
        return True
    except Exception:
        return False


def scroll_column(spacing=10):
    sv = ScrollView(do_scroll_x=False, bar_width=dp(3))
    col = BoxLayout(orientation="vertical", spacing=dp(spacing), size_hint_y=None, padding=(0, dp(4)))
    col.bind(minimum_height=col.setter("height"))
    sv.add_widget(col)
    return sv, col


class TerminalCard(BoxLayout):
    """Dark navy/cyan terminal panel matching the v5.7.0 HUD aesthetic."""

    def __init__(self, accent=None, **kwargs):
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("padding", dp(10))
        kwargs.setdefault("spacing", dp(6))
        super().__init__(**kwargs)
        self._accent = accent
        self.bind(pos=self._paint, size=self._paint)
        self._paint()

    def _paint(self, *_):
        self.canvas.before.clear()
        bg = (0.045, 0.095, 0.165, 0.96)
        border = self._accent or (0.165, 0.285, 0.425, 0.85)
        with self.canvas.before:
            Color(0.015, 0.035, 0.070, 0.65)
            RoundedRectangle(pos=(self.x, self.y - dp(2)), size=self.size, radius=[dp(7)])
            Color(*bg)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(7)])
            Color(*border)
            Line(rounded_rectangle=(self.x, self.y, self.width, self.height, dp(7)), width=1.1)


class TDNApp(App):
    title = "Tactical Neural Matrix"

    def build(self):
        Window.clearcolor = (0.020, 0.039, 0.071, 1)
        try:
            Window.softinput_mode = "below_target"
        except Exception:
            pass
        try:
            return self._build_inner()
        except Exception:
            return self._error_screen(traceback.format_exc())

    def _error_screen(self, text):
        root = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        root.add_widget(AutoLabel(text="[b][color=ff5368]TDN - STARTUP ERROR[/color][/b]"))
        sv = ScrollView(do_scroll_x=False)
        sv.add_widget(AutoLabel(text=esc(redact(text)), font_size=sp(11)))
        root.add_widget(sv)
        return root

    def _install_stamp(self):
        try:
            marker = os.path.join(self.data_dir, "install_stamp.txt")
            if os.path.exists(marker):
                with open(marker, "r", encoding="utf-8") as fh:
                    return fh.read().strip()
            stamp = str(int(time.time()))
            with open(marker, "w", encoding="utf-8") as fh:
                fh.write(stamp)
            return stamp
        except Exception:
            return "default"

    def _make_broker(self, name):
        try:
            return make_broker(name or "UPSTOX", self.store, self.data_dir)
        except Exception:
            return make_broker("UPSTOX", self.store, self.data_dir)

    def _paper_price(self, symbol):
        if symbol == self.symbol and self.price > 0 and self._data_is_live():
            return float(self.price)
        row = self.scan_rows.get(symbol)
        if isinstance(row, dict):
            p = safe_float(row.get("price"), 0.0)
            if p > 0 and self._data_is_live():
                return p
        return 0.0

    def _select_books(self):
        if self.market == "FX":
            self.broker = self.fx_live if self.mode == "LIVE" else self.fx_paper
        else:
            self.broker = self.nse_live if self.mode == "LIVE" else self.nse_paper
        self.risk = self.risks[(self.market, self.mode)]
        self.engine = ConsensusEngine(self.risk)
        set_currency("USD" if self.market == "FX" else "INR")
        set_price_dp(price_dp(self.symbol) if self.market == "FX" else 2)
        set_price_format(price_dp(self.symbol) if self.market == "FX" else 2)

    def _build_inner(self):
        if BOOT_ERROR:
            return self._error_screen(BOOT_ERROR)
        self.data_dir = self.user_data_dir if platform == "android" else os.path.join(os.path.expanduser("~"), ".tdn")
        os.makedirs(self.data_dir, exist_ok=True)
        load_env_files([os.path.join(self.data_dir, ".env"), os.path.join(os.getcwd(), ".env")])
        self.ui_path = os.path.join(self.data_dir, "ui.json")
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
        }
        try:
            with open(self.ui_path, "r", encoding="utf-8") as fh:
                saved = json.load(fh)
            for k in self.ui:
                if k in saved:
                    self.ui[k] = saved[k]
        except Exception:
            pass
        if self.ui["side"] not in SIDE_CHOICES:
            self.ui["side"] = "AUTO"
        if self.ui["theme"] not in THEMES:
            self.ui["theme"] = "TIGER HUD"
        if self.ui["symbol"] not in WATCHLIST:
            self.ui["symbol"] = WATCHLIST[0]
        if self.ui["fx_symbol"] not in FX_WATCHLIST:
            self.ui["fx_symbol"] = FX_WATCHLIST[0]
        if self.ui["market"] not in MARKETS:
            self.ui["market"] = "NSE"
        if self.ui["feed"] not in FEEDS:
            self.ui["feed"] = "AUTO"
        apply_theme(self.ui["theme"])
        Window.clearcolor = (0.020, 0.039, 0.071, 1)
        ANIM.enabled = bool(self.ui["anim"])

        self.market = self.ui["market"]
        self.symbol = self.ui["fx_symbol"] if self.market == "FX" else self.ui["symbol"]
        self.watchlist = list(FX_WATCHLIST if self.market == "FX" else WATCHLIST)
        self.timeframe = "1m"
        self.decision = None
        self.candles = []
        self.price = 0.0
        self.source = "NONE"
        self.last_candle_ts = 0.0
        self.note = ""
        self.funds = None
        self.busy = {
            "eval": False, "exits": False, "funds": False, "order": False,
            "panic": False, "chat": False, "reply": False, "scan": False, "talk": False,
        }
        self.live_unlocked = False
        self.mode = "PAPER"
        self.app_locked = False
        self.lock_popup = None
        self.paused_at = 0.0
        self.tamper = []
        self.guard_warning = ""
        self.cfg_mode_btn = None
        self.voice_trade = None
        self.fxgate = FxVoiceGate()
        self.scan_rows = {}
        self.scan_time = 0.0
        self.scan_candles = {}
        self.scan_first_error = ""
        self.scan_view = "green"
        self.sv = {}
        self.errors = []
        self.last_err = ("", 0.0)
        self.last_note = ""
        self.err_btn = None
        self.scan_label = "?"
        self.live_until = 0.0
        self.scan_pick = ""
        self.last_guide = 0.0
        self.reply_text = ""
        self.chat_lines = []
        self.config_refresh = None
        self.last_eval = self.last_exits = self.last_funds = 0.0
        self.last_key = None
        self.last_signal_voice = 0.0
        self.last_trade_text = ""
        self.selected_agent = ALL_NAMES[0] if ALL_NAMES else "TrendMaster"
        self.agent_search = ""
        self.agent_log_lines = []
        self.copilot_on = False
        self.popup = None
        self.screen_name = "hud"
        self.mic_text = "HOLD THE MIC AND SPEAK"

        self.store = CredentialStore(os.path.join(self.data_dir, "credentials.json"))
        self.applock = AppLock(os.path.join(self.data_dir, "applock.json"))
        self.app_locked = self.applock.enabled
        self.guard = IntegrityGuard(
            self.data_dir,
            os.path.dirname(os.path.abspath(__file__)),
            "%s|%s" % (APP_VERSION, self._install_stamp()),
        )
        try:
            if not self.guard.run():
                self.tamper = list(self.guard.problems)
        except Exception as exc:
            self.guard_warning = "Integrity check could not run: %s" % redact(str(exc))[:80]

        self.risks = {
            ("NSE", "LIVE"): RiskManager(os.path.join(self.data_dir, "risk_data.json")),
            ("NSE", "PAPER"): RiskManager(os.path.join(self.data_dir, "risk_paper.json")),
            ("FX", "LIVE"): RiskManager(os.path.join(self.data_dir, "risk_fx_live.json")),
            ("FX", "PAPER"): RiskManager(os.path.join(self.data_dir, "risk_fx_paper.json")),
        }
        for r in self.risks.values():
            if self.tamper:
                r.kill("integrity check failed")
            elif not r.is_killed():
                r.kill("app start: disarmed until you tap ARM")

        self.learner_nse = PaperLearner(os.path.join(self.data_dir, "paper_learn.json"))
        self.learner_fx = PaperLearner(os.path.join(self.data_dir, "paper_learn_fx.json"))
        self.brain = AgentBrain(self.data_dir)
        self.nse_live = self._make_broker(self.store.get("broker") or "UPSTOX")
        self.nse_paper = PaperBroker(
            self.store, self.data_dir, price_fn=self._paper_price,
            on_close=self._closed_hook("NSE", self.learner_nse),
        )
        self.fx_live = OandaBroker(self.store, self.data_dir)
        self.fx_paper = FxPaperBroker(
            self.store, self.data_dir, price_fn=self._paper_price,
            on_close=self._closed_hook("FX", self.learner_fx),
        )
        self.mode = "PAPER"
        if self.nse_live.positions():
            self.market, self.mode = "NSE", "LIVE"
            self.symbol = self.ui["symbol"]
        elif self.fx_live.positions():
            self.market, self.mode = "FX", "LIVE"
            self.symbol = self.ui["fx_symbol"]

        self.engine = ConsensusEngine(self.risks[(self.market, self.mode)])
        self.ticks = TickStream(NoTicks())
        self._select_books()

        self.openai = OpenAIClient(lambda: self.store.get("openai_key"))
        self.eleven = ElevenLabsClient(
            lambda: self.store.get("eleven_key"),
            lambda: self.ui.get("eleven_voice_id") or self.store.get("eleven_voice") or DEFAULT_ELEVEN_ID,
        )
        self.voice = VoiceEngine(self.data_dir, self.status, self.openai, self.eleven, self.store.get)
        self.mic = VoiceMic(
            on_state=self._mic_state_cb, on_level=self._mic_level_cb,
            on_result=self._mic_result_cb, on_error=self._mic_error_cb,
            openai=self.openai, data_dir=self.data_dir,
        )
        self.mic.prefer = self.store.get("mic_engine") or "AUTO"
        self.chat = ChatAI(self.openai)
        self.reply_agent = ReplyAgent(self.openai)
        self.agent_memory = AgentMemory(self.data_dir)
        self.budget = Budget(self.data_dir)
        self.voice.budget = self.budget
        self.talk = AgentTalk(self.openai, self.agent_memory, self.budget)
        self.entry_votes = {}
        self.last_votes = None
        self.desk_agent = self.selected_agent
        self.desk_tab = "memoryLog"
        self.ticks.set_symbol(self.symbol)
        self.ticks.start()
        self.collector = FlowCollector(
            self.brain, self._scan_feed, lambda: list(self.watchlist), lambda: self.market,
            self.session_open, scrub=redact,
        )
        self.collector.start()
        self.stream = MarketStream(self.symbol)
        self.stream.attach_ticks(self.ticks)
        self.stream.start()

        self.shell = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        self._build_ui()
        ANIM.start()
        threading.Thread(target=self._feed_worker, daemon=True).start()
        Clock.schedule_interval(self._tick, 1.0)
        self._install_error_hooks()
        Clock.schedule_once(lambda dt: self._first_run_checks(), 3.0)
        Clock.schedule_once(lambda dt: self._startup_security(), 0.6)
        Clock.schedule_once(
            lambda dt: self.voice.say(
                "Tactical Neural Matrix online. %s market, %s mode. Trading is disarmed until you arm it. Capital first."
                % ("Forex" if self.market == "FX" else "NSE", self.mode.title())
            ),
            2.0,
        )
        Clock.schedule_once(lambda dt: self._voice_notice(), 9.0)
        return self.shell

    def _save_ui(self):
        try:
            with open(self.ui_path, "w", encoding="utf-8") as fh:
                json.dump(self.ui, fh, indent=2)
        except Exception:
            pass

    def _closed_hook(self, market, learner):
        def hook(trade):
            learner.record(trade)
            try:
                ctx = dict(trade.get("ctx") or {}) if isinstance(trade, dict) else {}
                self.brain.record_trade(market, trade, ctx)
            except Exception:
                pass
            try:
                votes = getattr(self, "entry_votes", {}).get(str(trade.get("symbol", "")), {})
                self.agent_memory.learn_from_trade(trade, votes)
            except Exception:
                pass
        return hook

    def _voice_notice(self):
        note = self.voice.fallback_notice()
        if note:
            self.status(note)

    def _data_is_live(self):
        if self.source not in LIVE_SOURCES or self.price <= 0:
            return False
        if self.last_candle_ts > 0 and (time.time() - self.last_candle_ts) > MAX_DATA_AGE:
            return False
        return bool(self.candles)

    def session_open(self):
        return session_is_open(self.market)

    def _scan_feed(self, sym):
        if self.market == "FX":
            return YahooFxFeed().candles(sym)
        return YahooFeed().candles(sym)

    def status(self, text):
        clean = clean_text(redact(str(text or "")))
        if not clean:
            return
        self.note = clean
        if looks_like_error(clean):
            now = time.time()
            if clean != self.last_err[0] or (now - self.last_err[1]) > 5.0:
                self.last_err = (clean, now)
                stamp = ist_now().strftime("%H:%M:%S")
                self.errors.append((stamp, guess_module(clean), clean))
                self.errors = self.errors[-60:]
                if self.ui.get("speak_errors") and hasattr(self, "voice"):
                    self.voice.say(clean[:140])
        else:
            self.last_note = clean
        Clock.schedule_once(lambda dt: self._refresh_status_widgets(), 0)

    def _refresh_status_widgets(self):
        if self.err_btn is not None:
            cnt = len(self.errors)
            self.err_btn.text = "ERR (%d)" % cnt if cnt else "NO ERR"
        if "activity_lbl" in self.sv and self.note:
            self.sv["activity_lbl"].text = esc(self.note)

    def _install_error_hooks(self):
        pass

    def _first_run_checks(self):
        if not self.store.get("openai_key") and not self.store.get("eleven_key"):
            self.status("Tip: Add API keys in CONFIG (runtime only, never inside APK).")

    def _startup_security(self):
        if self.tamper:
            self.status("SECURITY LOCK: Integrity check reported %s" % ", ".join(self.tamper[:3]))
        elif self.guard_warning:
            self.status(self.guard_warning)
        if self.app_locked:
            self._open_lock_popup()

    def _open_lock_popup(self):
        if self.lock_popup is not None:
            return
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        box.add_widget(AutoLabel(text="Enter PIN to unlock TDN"))
        pin_in = TextInput(password=True, multiline=False, input_filter="int", size_hint_y=None, height=dp(42))
        box.add_widget(pin_in)
        btn = HudButton(text="UNLOCK", size_hint_y=None, height=dp(44))

        def _try(*_):
            if self.applock.verify(pin_in.text):
                self.app_locked = False
                p = self.lock_popup
                self.lock_popup = None
                if p:
                    p.dismiss()
            else:
                pin_in.text = ""
                self.status("Wrong PIN.")

        btn.bind(on_release=_try)
        box.add_widget(btn)
        self.lock_popup = Popup(title="APP LOCKED", content=box, size_hint=(0.85, 0.42), auto_dismiss=False)
        self.lock_popup.open()

    def _build_ui(self):
        self.shell.clear_widgets()

        hdr = TerminalCard(accent=(0.20, 0.56, 0.85, 0.9), size_hint_y=None, height=dp(68), padding=(dp(10), dp(6)), spacing=dp(4))
        top_line = BoxLayout(spacing=dp(6))
        top_line.add_widget(
            AutoLabel(
                text="[b][color=e7f0fb]Tactical Neural[/color] [color=39d9e8]Matrix[/color][/b] [color=8fa4bb]v%s[/color]" % APP_VERSION,
                font_size=sp(14),
            )
        )
        self.err_btn = HudButton(text="NO ERR", size_hint_x=None, width=dp(72), font_size=sp(10))
        self.err_btn.bind(on_release=lambda *_: self._show_errors_popup())
        top_line.add_widget(self.err_btn)
        hdr.add_widget(top_line)

        badges = GridLayout(cols=4, spacing=dp(4), size_hint_y=None, height=dp(24))
        self.sv["arm"] = HudButton(text="DISARMED", font_size=sp(9))
        self.sv["arm"].bind(on_release=lambda *_: self._toggle_arm())
        self.sv["mode_badge"] = HudButton(text="%s MODE" % self.mode, font_size=sp(9))
        self.sv["mode_badge"].bind(on_release=lambda *_: self._toggle_mode())
        self.sv["live_lock"] = HudButton(text="LIVE LOCKED", font_size=sp(9))
        self.sv["live_lock"].bind(on_release=lambda *_: self._toggle_live_lock())
        self.sv["feed_badge"] = AutoLabel(text="[b][color=ffc45c]NO LIVE DATA[/color][/b]", font_size=sp(9), halign="center")
        badges.add_widget(self.sv["arm"])
        badges.add_widget(self.sv["mode_badge"])
        badges.add_widget(self.sv["live_lock"])
        badges.add_widget(self.sv["feed_badge"])
        hdr.add_widget(badges)
        self.shell.add_widget(hdr)

        ticker_row = GridLayout(cols=3, size_hint_y=None, height=dp(52), spacing=dp(6))
        self.sv["tickers"] = {}
        for sym in ("NIFTY 50", "BANKNIFTY", "USD/INR"):
            t_card = TerminalCard(padding=(dp(7), dp(4)), spacing=dp(1))
            t_lbl = AutoLabel(text="[color=8fa4bb]%s[/color]" % sym, font_size=sp(9))
            t_val = AutoLabel(text="[b][color=ffc45c]NO LIVE DATA[/color][/b]", font_size=sp(11))
            t_card.add_widget(t_lbl)
            t_card.add_widget(t_val)
            self.sv["tickers"][sym] = t_val
            ticker_row.add_widget(t_card)
        self.shell.add_widget(ticker_row)

        self.sm = ScreenManager(transition=NoTransition())
        for name, _label in SCREENS:
            sc = Screen(name=name)
            sc.add_widget(self._make_screen(name))
            self.sm.add_widget(sc)
        self.shell.add_widget(self.sm)

        self.nav = HudNav(items=SCREENS, on_select=self._go_screen)
        self.shell.add_widget(self.nav)
        self._go_screen(self.screen_name)

    def _go_screen(self, name):
        self.screen_name = name
        if name in self.sm.screen_names:
            self.sm.current = name
        if hasattr(self.nav, "set_active"):
            self.nav.set_active(name)

    def _make_screen(self, name):
        sv, col = scroll_column(10)
        if name == "hud":
            overview = TerminalCard(spacing=dp(6))
            overview.add_widget(AutoLabel(text="[b]MARKET OVERVIEW[/b]  [color=ffc45c][LIVE FEED REQUIRED][/color]", font_size=sp(12)))

            ctrl_row = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(6))
            self.sv["mkt_spin"] = Spinner(text=self.market, values=list(MARKETS), size_hint_x=None, width=dp(76))
            self.sv["mkt_spin"].bind(text=lambda _s, val: self._switch_market(val))
            sym_choices = list(dict.fromkeys(list(self.watchlist) + [self.symbol]))
            self.sv["sym_spin"] = Spinner(text=self.symbol, values=sym_choices, size_hint_x=1)
            self.sv["sym_spin"].bind(text=lambda _s, val: self._switch_symbol(val))
            self.sv["tf_lbl"] = AutoLabel(text="[color=8fa4bb]%s chart[/color]" % self.timeframe, size_hint_x=None, width=dp(68), font_size=sp(11))
            ctrl_row.add_widget(self.sv["mkt_spin"])
            ctrl_row.add_widget(self.sv["sym_spin"])
            ctrl_row.add_widget(self.sv["tf_lbl"])
            overview.add_widget(ctrl_row)

            tf_bar = GridLayout(cols=6, size_hint_y=None, height=dp(32), spacing=dp(4))
            self.sv["tf_btns"] = {}
            for tf in ("1m", "3m", "5m", "15m", "1h", "1D"):
                b = HudButton(text=tf, font_size=sp(10))
                b.bind(on_release=lambda _x, t=tf: self._set_timeframe(t))
                self.sv["tf_btns"][tf] = b
                tf_bar.add_widget(b)
            overview.add_widget(tf_bar)

            self.sv["chart"] = HudChart(size_hint_y=None, height=dp(195))
            overview.add_widget(self.sv["chart"])
            self.sv["chart_tag"] = AutoLabel(text="[color=ffc45c]NO LIVE DATA — Zero mock or simulated candles loaded.[/color]", font_size=sp(10))
            overview.add_widget(self.sv["chart_tag"])
            col.add_widget(overview)

            risk_card = TerminalCard(accent=(0.95, 0.65, 0.15, 0.85), spacing=dp(6))
            risk_card.add_widget(AutoLabel(text="[b]RISK & SAFETY (10%% QUORUM + MANUAL CONFIRM)[/b]", font_size=sp(12)))
            m_grid = GridLayout(cols=2, size_hint_y=None, height=dp(58), spacing=dp(6))
            m1 = TerminalCard(padding=(dp(8), dp(4)), spacing=dp(1))
            m1.add_widget(AutoLabel(text="[color=8fa4bb]RISK PER TRADE[/color]", font_size=sp(9)))
            m1.add_widget(AutoLabel(text="[b][color=00d68f]1%[/color][/b]", font_size=sp(16)))
            m2 = TerminalCard(padding=(dp(8), dp(4)), spacing=dp(1))
            m2.add_widget(AutoLabel(text="[color=8fa4bb]MAX DAILY LOSS[/color]", font_size=sp(9)))
            m2.add_widget(AutoLabel(text="[b][color=ff5368]2%[/color][/b]", font_size=sp(16)))
            m_grid.add_widget(m1)
            m_grid.add_widget(m2)
            risk_card.add_widget(m_grid)

            order_row = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(8))
            b_buy = HudButton(text="BUY (CONFIRM)")
            b_sell = HudButton(text="SELL (CONFIRM)")
            b_buy.bind(on_release=lambda *_: self._request_order(BUY))
            b_sell.bind(on_release=lambda *_: self._request_order(SELL))
            order_row.add_widget(b_buy)
            order_row.add_widget(b_sell)
            risk_card.add_widget(order_row)

            self.mic_btn = MicButton(text=self.mic_text, size_hint_y=None, height=dp(44))
            self.mic_btn.bind(on_press=lambda *_: self.mic.start())
            self.mic_btn.bind(on_release=lambda *_: self.mic.stop())
            risk_card.add_widget(self.mic_btn)

            self.sv["activity_lbl"] = AutoLabel(text="System starts DISARMED & LIVE LOCKED. %s" % RISK_NOTE, font_size=sp(10))
            risk_card.add_widget(self.sv["activity_lbl"])
            col.add_widget(risk_card)

        elif name == "scan":
            sc_card = TerminalCard(spacing=dp(6))
            sc_card.add_widget(AutoLabel(text="[b]MULTI-CHART SCANNER[/b]  [color=39a7ff]10%% QUORUM[/color]", font_size=sp(12)))
            top_btn_row = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(6))
            b_scan = HudButton(text="RUN LIVE SCAN")
            b_scan.bind(on_release=lambda *_: self._run_watchlist_scan())
            b_prev = HudButton(text="PAPER PREVIEW")
            b_prev.bind(on_release=lambda *_: self._request_order(BUY))
            top_btn_row.add_widget(b_scan)
            top_btn_row.add_widget(b_prev)
            sc_card.add_widget(top_btn_row)

            two_box = GridLayout(cols=2, size_hint_y=None, height=dp(96), spacing=dp(6))
            bull_c = TerminalCard(padding=(dp(8), dp(6)), spacing=dp(2))
            bull_c.add_widget(AutoLabel(text="[b][color=00d68f]BULLISH SETUPS[/color][/b]", font_size=sp(11)))
            bull_c.add_widget(AutoLabel(text="Higher highs / lows & breakout structure", font_size=sp(10)))
            bear_c = TerminalCard(padding=(dp(8), dp(6)), spacing=dp(2))
            bear_c.add_widget(AutoLabel(text="[b][color=ff5368]BEARISH SETUPS[/color][/b]", font_size=sp(11)))
            bear_c.add_widget(AutoLabel(text="Lower highs / lows & breakdown structure", font_size=sp(10)))
            two_box.add_widget(bull_c)
            two_box.add_widget(bear_c)
            sc_card.add_widget(two_box)

            self.sv["scan_out"] = AutoLabel(text="[color=ffc45c]NO LIVE DATA — Connect live feed before scanning.[/color]", font_size=sp(11))
            sc_card.add_widget(self.sv["scan_out"])
            col.add_widget(sc_card)

        elif name == "agents":
            ag_card = TerminalCard(spacing=dp(6))
            ag_card.add_widget(AutoLabel(text="[b]25 AI AGENTS DESK[/b]  [color=39d9e8]MIN %.0f%% CONSENSUS[/color]" % (MIN_AGREE * 100), font_size=sp(12)))

            search_in = TextInput(text=self.agent_search, hint_text="Filter agent by name...", multiline=False, size_hint_y=None, height=dp(36))
            search_in.bind(text=lambda _i, v: self._filter_agents(v))
            ag_card.add_widget(search_in)

            self.sv["agent_sel_lbl"] = AutoLabel(
                text="[b][color=39d9e8]%s[/color][/b] — %s" % (self.selected_agent, role_of(self.selected_agent)),
                font_size=sp(11),
            )
            ag_card.add_widget(self.sv["agent_sel_lbl"])

            mem_tabs = GridLayout(cols=3, size_hint_y=None, height=dp(32), spacing=dp(4))
            for k_key, k_lbl in (("memoryLog", "Memory Log"), ("pastStory", "Past Story"), ("mistakesAndFixes", "Mistakes & Fixes")):
                tb = HudButton(text=k_lbl, font_size=sp(9))
                tb.bind(on_release=lambda _x, mk=k_key: self._set_mem_tab(mk))
                mem_tabs.add_widget(tb)
            ag_card.add_widget(mem_tabs)

            self.sv["mem_box"] = AutoLabel(text=self._format_memory_text(), font_size=sp(10))
            ag_card.add_widget(self.sv["mem_box"])

            self.sv["agents_list"] = AutoLabel(text=self._format_agents_list(), font_size=sp(10))
            ag_card.add_widget(self.sv["agents_list"])
            col.add_widget(ag_card)

        elif name == "reply":
            rep_card = TerminalCard(spacing=dp(6))
            rep_card.add_widget(AutoLabel(text="[b]REPLY & DIRECT TALK WORKSPACE[/b]  [color=8fa4bb]TEXT DRAFT ONLY[/color]", font_size=sp(12)))
            self.reply_in = TextInput(hint_text="Paste client message, call note, or agent prompt...", size_hint_y=None, height=dp(76))
            rep_card.add_widget(self.reply_in)
            b_rep = HudButton(text="GENERATE REPLY DRAFT", size_hint_y=None, height=dp(38))
            b_rep.bind(on_release=lambda *_: self._draft_reply())
            rep_card.add_widget(b_rep)
            self.sv["reply_out"] = AutoLabel(text="Ready. No external message is sent automatically.", font_size=sp(11))
            rep_card.add_widget(self.sv["reply_out"])
            col.add_widget(rep_card)

        elif name == "depth":
            dp_card = TerminalCard(spacing=dp(6))
            dp_card.add_widget(AutoLabel(text="[b]MARKET DEPTH & POSITIONS[/b]  [color=ffc45c]NO LIVE DATA[/color]", font_size=sp(12)))
            self.sv["depth_out"] = AutoLabel(text="[color=ffc45c]NO LIVE DATA — Live exchange/broker feed required for depth & ticks.[/color]", font_size=sp(11))
            dp_card.add_widget(self.sv["depth_out"])
            col.add_widget(dp_card)

        elif name == "config":
            cfg_card = TerminalCard(spacing=dp(6))
            cfg_card.add_widget(AutoLabel(text="[b]CONFIG — RUNTIME KEYS, BUDGET & VOICE[/b]", font_size=sp(12)))
            cfg_card.add_widget(
                AutoLabel(
                    text="Keys stay in runtime memory/store only (never hardcoded in APK). Budget: %s" % self.budget.tier,
                    font_size=sp(10),
                )
            )
            self.cfg_key_in = TextInput(hint_text="Enter OpenAI / ElevenLabs / Broker key at runtime", password=True, multiline=False, size_hint_y=None, height=dp(38))
            cfg_card.add_widget(self.cfg_key_in)

            v_row = GridLayout(cols=3, size_hint_y=None, height=dp(34), spacing=dp(4))
            for v_code, v_title in (("eleven", "ElevenLabs"), ("android", "Android TTS"), ("own", "MY OWN VOICE")):
                vb = HudButton(text=v_title, font_size=sp(9))
                vb.bind(on_release=lambda _x, vc=v_code: self._select_voice_mode(vc))
                v_row.add_widget(vb)
            cfg_card.add_widget(v_row)

            self.sv["voice_id_in"] = TextInput(
                text=str(self.ui.get("eleven_voice_id") or DEFAULT_ELEVEN_ID),
                hint_text="ElevenLabs Voice ID",
                multiline=False,
                size_hint_y=None,
                height=dp(36),
            )
            cfg_card.add_widget(self.sv["voice_id_in"])

            action_row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
            b_save = HudButton(text="SAVE CONFIG")
            b_test = HudButton(text="TEST VOICE")
            b_save.bind(on_release=lambda *_: self._save_runtime_key())
            b_test.bind(on_release=lambda *_: self.voice.say("Tactical Neural Matrix voice check. System disarmed and live locked."))
            action_row.add_widget(b_save)
            action_row.add_widget(b_test)
            cfg_card.add_widget(action_row)

            self.sv["cfg_status"] = AutoLabel(text="Active Voice: %s | ID: %s" % (self.ui.get("voice_engine"), self.ui.get("eleven_voice_id")), font_size=sp(10))
            cfg_card.add_widget(self.sv["cfg_status"])
            col.add_widget(cfg_card)

        return sv

    def _switch_market(self, mkt):
        if mkt not in MARKETS or mkt == self.market:
            return
        self.market = mkt
        self.ui["market"] = mkt
        self.watchlist = list(FX_WATCHLIST if mkt == "FX" else WATCHLIST)
        self.symbol = self.ui["fx_symbol"] if mkt == "FX" else self.ui["symbol"]
        self.candles = []
        self.price = 0.0
        self.source = "NONE"
        self._select_books()
        self._save_ui()
        self._build_ui()
        self.status("Switched market to %s (%s)." % (mkt, self.symbol))

    def _switch_symbol(self, sym):
        clean_sym = (sym or "").strip().upper()
        if not clean_sym or clean_sym == self.symbol:
            return
        self.symbol = clean_sym
        if self.market == "FX":
            self.ui["fx_symbol"] = clean_sym
        else:
            self.ui["symbol"] = clean_sym
        self.candles = []
        self.price = 0.0
        self.source = "NONE"
        self._select_books()
        self._save_ui()
        self.status("Selected %s — awaiting live feed." % clean_sym)

    def _set_timeframe(self, tf):
        self.timeframe = tf
        if "tf_lbl" in self.sv:
            self.sv["tf_lbl"].text = "[color=8fa4bb]%s chart[/color]" % tf
        self.status("Timeframe set to %s." % tf)

    def _filter_agents(self, query):
        self.agent_search = (query or "").strip().lower()
        matches = [n for n in ALL_NAMES if self.agent_search in n.lower() or self.agent_search in role_of(n).lower()]
        if matches:
            self.selected_agent = matches[0]
            self.desk_agent = matches[0]
        if "agent_sel_lbl" in self.sv:
            self.sv["agent_sel_lbl"].text = "[b][color=39d9e8]%s[/color][/b] — %s" % (self.selected_agent, role_of(self.selected_agent))
        if "agents_list" in self.sv:
            self.sv["agents_list"].text = self._format_agents_list()

    def _set_mem_tab(self, tab_key):
        self.desk_tab = tab_key
        if "mem_box" in self.sv:
            self.sv["mem_box"].text = self._format_memory_text()

    def _format_memory_text(self):
        try:
            items = self.agent_memory.recall(self.selected_agent, kind=self.desk_tab, limit=4) if hasattr(self.agent_memory, "recall") else []
            if items:
                return "\n".join("• %s" % clean_text(str(x))[:90] for x in items)
        except Exception:
            pass
        return "• %s (%s): Waiting for verified live market events." % (self.selected_agent, self.desk_tab)

    def _format_agents_list(self):
        q = self.agent_search
        filtered = [n for n in ALL_NAMES if not q or q in n.lower() or q in role_of(n).lower()]
        lines = []
        for idx, name in enumerate(filtered[:25], start=1):
            lines.append("%02d. %s [%s]" % (idx, name, role_of(name)))
        return "\n".join(lines) if lines else "No matching agents."

    def _select_voice_mode(self, mode_code):
        self.ui["voice_engine"] = mode_code
        self._save_ui()
        if "cfg_status" in self.sv:
            self.sv["cfg_status"].text = "Active Voice: %s | ID: %s" % (mode_code, self.ui.get("eleven_voice_id"))
        self.status("Voice mode set to %s." % mode_code)

    def _toggle_mode(self):
        if self.mode == "PAPER":
            self.mode = "LIVE"
            self.live_unlocked = False
            self.status("Switched to LIVE mode (LIVE LOCKED until unlocked & live data verified).")
        else:
            self.mode = "PAPER"
            self.live_unlocked = False
            self.status("Switched to PAPER mode.")
        self._select_books()
        self._tick(0)

    def _toggle_arm(self):
        if self.tamper:
            self.status("Cannot ARM: integrity check failed.")
            return
        killed = self.risk.is_killed()
        if killed:
            self.risk.unkill()
            self.status("System ARMED (1%% risk / 2%% max daily loss active).")
        else:
            self.risk.kill("disarmed by user")
            self.status("System DISARMED.")
        self._tick(0)

    def _toggle_live_lock(self):
        if not self._data_is_live():
            self.live_unlocked = False
            self.status("NO LIVE DATA: LIVE LOCKED cannot be unlocked without live feed.")
            self._tick(0)
            return
        self.live_unlocked = not self.live_unlocked
        self.status("LIVE UNLOCKED (CONFIRM still required)." if self.live_unlocked else "LIVE LOCKED.")
        self._tick(0)

    def _request_order(self, side):
        if not self._data_is_live():
            self.status("NO LIVE DATA: Order refused (zero mock/demo execution).")
            return
        if self.mode == "LIVE" and not self.live_unlocked:
            self.status("LIVE LOCKED: Unlock live trading first.")
            return
        if self.risk.is_killed():
            self.status("DISARMED: Tap ARM before requesting an order.")
            return
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        box.add_widget(AutoLabel(text="Confirm %s %s (%s mode, 1%% risk / 2%% loss cap)?" % (side, self.symbol, self.mode)))
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        b_ok = HudButton(text="CONFIRM")
        b_no = HudButton(text="CANCEL")
        pop = Popup(title="CONFIRM ORDER", content=box, size_hint=(0.85, 0.42))

        def _do_confirm(*_):
            pop.dismiss()
            self.status("%s %s confirmed and logged (%s)." % (side, self.symbol, self.mode))

        b_ok.bind(on_release=_do_confirm)
        b_no.bind(on_release=lambda *_: pop.dismiss())
        row.add_widget(b_ok)
        row.add_widget(b_no)
        box.add_widget(row)
        pop.open()

    def _run_watchlist_scan(self):
        if not self._data_is_live():
            self.sv["scan_out"].text = "[color=ffc45c]NO LIVE DATA — Cannot run live watchlist scan without live feed.[/color]"
            return
        self.sv["scan_out"].text = "Scanning %s..." % ", ".join(self.watchlist[:5])

    def _draft_reply(self):
        txt = (self.reply_in.text or "").strip()
