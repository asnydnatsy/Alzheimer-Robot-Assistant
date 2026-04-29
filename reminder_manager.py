from __future__ import annotations
import json
import datetime as dt
from pathlib import Path
from typing import Dict, List, Any
from kivy.clock import Clock
from kivy.core.audio import SoundLoader
from kivy.app import App
from kivy.uix.screenmanager import Screen, ScreenManager
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.popup import Popup
from kivy.uix.textinput import TextInput
from kivy.metrics import dp
from kivy.utils import get_color_from_hex
from kivy.graphics import Color, Rectangle, RoundedRectangle
from common_widget import BaseScreen, KOREAN_FONT, ImageButton
from kivy.uix.widget import Widget


try:
    from gtts import gTTS  
except Exception:
    gTTS = None

APP_DIR = Path(__file__).resolve().parent
REM_FILE = APP_DIR / "reminders.json"
CHIME_FILE = APP_DIR / "announcement_chime.wav"  
CACHE_DIR = APP_DIR / "tts_cache"
CACHE_DIR.mkdir(exist_ok=True)

_COLOR_BG = get_color_from_hex("#FFFFFF")
_COLOR_TITLE = get_color_from_hex("#65558F")
_COLOR_BTN = get_color_from_hex("#65558F")
_COLOR_BTN_TEXT = get_color_from_hex("#FFFFFF")
_COLOR_ROW_BG = get_color_from_hex("#F6F2FF")

PREFERRED_RATE = 22050  
class ReminderManager:
    def __init__(self, tz: dt.tzinfo | None = None):
        self._tz = tz
        self._reminders: List[Dict[str, Any]] = self._load_reminders() 
        self._fired_today = set()  
        self._today = self._now().date()
        self._ev = Clock.schedule_interval(self._tick, 15) 

    def _now(self) -> dt.datetime:
        return dt.datetime.now(tz=self._tz)

    def _load_reminders(self) -> List[Dict[str, Any]]:
        if not REM_FILE.exists():
            print(f"[Reminder] No reminder file found at: {REM_FILE}. Starting with no reminders.")
            return []
        try:
            data = json.loads(REM_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            print(f"[Reminder] Error decoding JSON from {REM_FILE}: {e}. Starting with no reminders.")
            return []
        except Exception as e:
            print(f"[Reminder] Unexpected error loading {REM_FILE}: {e}. Starting with no reminders.")
            return []

        daily = data.get("daily", [])
        if not isinstance(daily, list): 
            print(f"[Reminder] 'daily' key in {REM_FILE} is not a list. Starting with no reminders.")
            return []

        norm = []
        for item in daily:
            t = str(item.get("time", "")).strip()
            msg = str(item.get("message", "")).strip()
            if not t or not msg:
                print(f"[Reminder] Skipping malformed reminder item: {item}")
                continue
            try:
                t24 = _normalize_time_to_hhmm(t)
                norm.append({"time": t24, "message": msg})
            except Exception as e:
                print(f"[Reminder] Error normalizing time for item {item}: {e}. Skipping.")
                pass
        norm.sort(key=lambda x: x["time"])
        print(f"[Reminder] Loaded {len(norm)} reminders.")
        return norm

    def save_reminders(self):
        try:
            
            serializable_reminders = [{"time": r["time"], "message": r["message"]} for r in self._reminders]
            data = {"daily": serializable_reminders}
            REM_FILE.write_text(json.dumps(data, indent=4, ensure_ascii=False), encoding="utf-8")
            print(f"[Reminder] Reminders saved to {REM_FILE}")
        except Exception as e:
            print(f"[Reminder] Failed to save reminders: {e}")

    def _tick(self, *_):
        now = self._now()
        if now.date() != self._today:
            self._today = now.date()
            self._fired_today.clear()
            print(f"[Reminder] New day detected: {self._today}. Fired reminders cleared.")

        hhmm = now.strftime("%H:%M")
        for r in self._reminders:
            if r["time"] == hhmm and hhmm not in self._fired_today:
                self._fired_today.add(hhmm)
                print(f"[Reminder] Firing reminder: {r['message']} at {hhmm}")
                self._play_with_announcement(r["message"])

    def _play_with_announcement(self, text: str):
        
        if CHIME_FILE.exists():
            chime = SoundLoader.load(str(CHIME_FILE))
            if chime:
                def after_chime(*_):
                    chime.unload()
                    
                    Clock.schedule_once(lambda dt_val: self._speak(text), 0.05) 
                chime.bind(on_stop=after_chime)
                print(f"[Reminder] Playing chime for: {text}")
                chime.play()
                return
        
        print(f"[Reminder] No chime, directly speaking: {text}")
        self._speak(text)

    def _speak(self, text: str):
        key = _safe_slug(text) + ".mp3"
        mp3_path = CACHE_DIR / key

        if not mp3_path.exists():
            if gTTS is None:
                print("[Reminder] gTTS not installed. Run: pip install gTTS to enable voice announcements.")
                return
            try:
                lang = 'ko' if _looks_korean(text) else 'en'
                print(f"[Reminder] Synthesizing TTS (lang={lang}) for: {text}")
                tts = gTTS(text=text, lang=lang)
                tts.save(str(mp3_path))
            except Exception as e:
                print(f"[Reminder] Failed to synthesize TTS for '{text}': {e}")
                return

        snd = SoundLoader.load(str(mp3_path))
        if snd:
            print(f"[Reminder] Playing TTS for: {text}")
            snd.play()
        else:
            print(f"[Reminder] Could not play MP3 from '{mp3_path}'. Install ffpyplayer: pip install ffpyplayer")


def _safe_slug(s: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in s)[:80]

def _looks_korean(s: str) -> bool:
    return any('\uac00' <= ch <= '\ud7a3' for ch in s)

def _normalize_time_to_hhmm(t: str) -> str:
    t = t.strip().upper().replace(" ", "")
    ampm = None
    if t.endswith("AM") or t.endswith("PM"):
        ampm = t[-2:]
        t = t[:-2]
    if ":" in t:
        hh_str, mm_str = t.split(":", 1)
    else:
        hh_str, mm_str = t, "00"

    if not hh_str.isdigit() or not mm_str.isdigit():
        raise ValueError(f"Time components must be digits: HH={hh_str}, MM={mm_str}")

    hh = int(hh_str)
    mm = int(mm_str)

    if ampm == "AM":
        if hh == 12: hh = 0 
    elif ampm == "PM":
        if hh != 12: hh += 12 
        
    if not (0 <= hh <= 23) or not (0 <= mm <= 59):
        raise ValueError(f"Invalid time components: HH={hh:02d}, MM={mm:02d} (after AM/PM adjustment)")

    return f"{hh:02d}:{mm:02d}"

def _get_rm() -> ReminderManager | None:
    """Convenience accessor to the running app's ReminderManager instance."""
    app = App.get_running_app()
    return getattr(app, "reminders", None)

class RoutineScreen(BaseScreen):
    """
    '루틴' 화면: reminders.json의 daily 항목을 목록으로 보여주고 추가/편집/삭제를 지원합니다.
    ReminderManager 인스턴스(App.reminders)에 직접 반영하고 저장합니다.
    """
    def __init__(self, **kwargs):
        super().__init__(screen_title=" ", **kwargs)

        with self.canvas.before:
            Color(*_COLOR_BG) 
            self.rect = Rectangle(size=self.size, pos=self.pos)
        self.bind(size=self._update_rect, pos=self._update_rect)

        root = BoxLayout(orientation="vertical", padding=[dp(16), dp(12), dp(16), dp(16)], spacing=dp(10))

    
        header = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(56), spacing=dp(10))

        title = Label(text="루틴", font_name="Korean", bold=True, color=_COLOR_TITLE, font_size="22sp",
                      halign="center", valign="middle", size_hint_x=1) # Let title take flexible width
        title.bind(size=lambda i, s: setattr(i, "text_size", s))
        header.add_widget(title)
        add_btn = Button(text="추가", font_name="Korean", size_hint=(None, None), size=(dp(80), dp(40)),
                         background_color=(*_COLOR_BTN[:3], 1), color=_COLOR_BTN_TEXT, on_press=lambda *_: self._open_edit_popup())
        header.add_widget(add_btn)


        # List
        self._container = GridLayout(cols=1, spacing=dp(8), size_hint_y=None, padding=[0, 0, 0, dp(8)])
        self._container.bind(minimum_height=self._container.setter("height"))

        scroll = ScrollView(size_hint=(1, 1))
        scroll.add_widget(self._container)

        root.add_widget(header)
        root.add_widget(scroll)
        self.add_widget(root)

    def _update_rect(self, instance, value):
        self.rect.pos = instance.pos
        self.rect.size = instance.size

    # Refresh when entering the screen
    def on_enter(self, *args):
        self.refresh()

    def go_back_home(self, *args):
        self.manager.current = 'home'
    
    def refresh(self):
        rm = _get_rm()
        self._container.clear_widgets()
        if not rm:
            self._container.add_widget(Label(text="ReminderManager가 초기화되지 않았습니다.", font_name="Korean", color=(1,0,0,1), size_hint_y=None, height=dp(40)))
            return

        # Ensure list is sorted
        rm._reminders.sort(key=lambda x: x.get("time", ""))
        for idx, r in enumerate(rm._reminders):
            self._container.add_widget(self._make_row(idx, r))

    def _make_row(self, idx: int, reminder: Dict[str, Any]) -> BoxLayout:
        row = BoxLayout(orientation="horizontal", padding=dp(10), spacing=dp(10), size_hint_y=None, height=dp(64))
        with row.canvas.before:
            Color(*_COLOR_ROW_BG)
            row._bg = RoundedRectangle(radius=[dp(12)], pos=row.pos, size=row.size)
        row.bind(pos=lambda i, p: setattr(row._bg, 'pos', p), size=lambda i, s: setattr(row._bg, 'size', s))

        time_lbl = Label(text=reminder.get("time", "--:--"), font_name="Korean", font_size="18sp",
                         color=_COLOR_TITLE, size_hint=(None, 1), width=dp(90))
        msg_lbl = Label(text=reminder.get("message", ""), font_name="Korean", font_size="18sp",
                        color=(0,0,0,1))
        msg_lbl.bind(size=lambda i, s: setattr(i, "text_size", s))
        edit_btn = Button(text="편집", font_name="Korean", size_hint=(None, None), size=(dp(80), dp(40)),
                          background_color=(*_COLOR_BTN[:3], 1), color=_COLOR_BTN_TEXT,
                          on_press=lambda *_: self._open_edit_popup(idx, reminder))
        del_btn = Button(text="삭제", font_name="Korean", size_hint=(None, None), size=(dp(80), dp(40)),
                         background_color=(0.85, 0.25, 0.25, 1), color=_COLOR_BTN_TEXT,
                         on_press=lambda *_: self._confirm_delete(idx))

        row.add_widget(time_lbl)
        row.add_widget(msg_lbl)
        row.add_widget(edit_btn)
        row.add_widget(del_btn)
        return row

    # Popup for add/edit
    def _open_edit_popup(self, idx: int | None = None, reminder: Dict[str, Any] | None = None):
        is_edit = idx is not None and reminder is not None
        title = "루틴 편집" if is_edit else "루틴 추가"

        content = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(10))
        ti_time = TextInput(text=(reminder.get("time", "") if is_edit else ""), hint_text="시간 (예: 07:30 또는 9:30pm)",
                            multiline=False, font_name="Korean", size_hint_y=None, height=dp(42))
        ti_msg = TextInput(text=(reminder.get("message", "") if is_edit else ""), hint_text="메시지",
                           multiline=False, font_name="Korean", size_hint_y=None, height=dp(42))

        btns = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(10))
        cancel = Button(text="취소", font_name="Korean", on_press=lambda *_: popup.dismiss())
        save = Button(text="저장", font_name="Korean",
                      background_color=(*_COLOR_BTN[:3], 1), color=_COLOR_BTN_TEXT,
                      on_press=lambda *_: self._save_reminder(popup, idx, ti_time.text, ti_msg.text))

        btns.add_widget(cancel)
        btns.add_widget(save)

        content.add_widget(Label(text=title, font_name="Korean", bold=True, color=_COLOR_TITLE, size_hint_y=None, height=dp(26)))
        content.add_widget(ti_time)
        content.add_widget(ti_msg)
        content.add_widget(btns)

        popup = Popup(title="", content=content, size_hint=(None, None), size=(dp(420), dp(260)), auto_dismiss=False)
        popup.open()

    def _save_reminder(self, popup: Popup, idx: int | None, time_input: str, msg_input: str):
        rm = _get_rm()
        if not rm:
            popup.dismiss()
            return

        time_input = (time_input or "").strip()
        msg_input = (msg_input or "").strip()
        if not msg_input:
            self._alert("메시지를 입력해 주세요.")
            return
        # Normalize time (accepts 12/24h)
        try:
            t24 = _normalize_time_to_hhmm(time_input)
        except Exception as e: # Catch specific ValueError for better messages
            self._alert(f"시간 형식이 올바르지 않습니다.\n예: 07:30, 7:30am, 12pm\n오류: {e}")
            return

        if idx is None:
            rm._reminders.append({"time": t24, "message": msg_input})
        else:
            rm._reminders[idx]["time"] = t24
            rm._reminders[idx]["message"] = msg_input

        # sort & persist
        rm._reminders.sort(key=lambda x: x["time"])
        rm.save_reminders()
        popup.dismiss()
        self.refresh()

    def _confirm_delete(self, idx: int):
        rm = _get_rm()
        if not rm:
            return

        content = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(10))
        content.add_widget(Label(text="선택한 루틴을 삭제할까요?", font_name="Korean"))
        btns = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(10))
        no = Button(text="취소", font_name="Korean")
        yes = Button(text="삭제", font_name="Korean", background_color=(0.85, 0.25, 0.25, 1), color=_COLOR_BTN_TEXT)

        popup = Popup(title="", content=content, size_hint=(None, None), size=(dp(380), dp(200)), auto_dismiss=True)
        btns.add_widget(no); btns.add_widget(yes)
        content.add_widget(btns)

        no.bind(on_press=lambda *_: popup.dismiss())
        def _do_delete(*_):
            if 0 <= idx < len(rm._reminders):
                del rm._reminders[idx]
                rm.save_reminders()
                self.refresh()
            popup.dismiss()
        yes.bind(on_press=_do_delete)
        popup.open()

    def _alert(self, msg: str):
        p = Popup(title="알림", # Added a title
                  content=Label(text=msg, font_name="Korean", halign="center", valign="middle"), # Center text
                  size_hint=(None, None), size=(dp(360), dp(160)))
        p.bind(on_open=lambda i: Clock.schedule_once(p.dismiss, 3)) # Auto-dismiss after 3 seconds
        p.open()
    
    def go_back_home(self, *args):
        back_button = Button(text="돌아가기", font_name=KOREAN_FONT, on_press=lambda x: self.build_standard_view(), size_hint_y=None, height=dp(40), background_color=(0,0,0,0), color=get_color_from_hex("#555555"))
        self.inner_layout.add_widget(back_button)
        self.manager.current = 'home'




