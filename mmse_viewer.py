import os
import glob
import datetime
import re
from kivy.uix.screenmanager import ScreenManager, Screen
from functools import partial
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.anchorlayout import AnchorLayout
from kivy.clock import Clock, mainthread
from kivy.metrics import dp
from kivy.utils import get_color_from_hex
from kivy.graphics import Color, Rectangle, PushMatrix, PopMatrix, Rotate, Translate
from kivy.uix.widget import Widget
from kivy.core.text import Label as CoreLabel
from kivy_garden.graph import Graph, LinePlot
from common_widget import BaseScreen, KOREAN_FONT

# ---------- UI 색상 ----------
BG_COLOR    = get_color_from_hex("#F0EAF8")
FRAME_COLOR = get_color_from_hex("#FFFFFF")
TEXT_COLOR  = get_color_from_hex("#4C3F63")
ACCENT_COLOR= get_color_from_hex("#D4CCE8")
BUTTON_FONT = {"font_name": KOREAN_FONT, "font_size": "18sp"}

DIAGNOSIS_COLORS = {
    "정상": "388E3C",
    "주의": "FBC02D",
    "위험": "F57C00",
    "고위험": "D32F2F",
    "판단 불가": "616161",
}

# ---------- 진단 단계 맵 ----------
DIAGNOSIS_SCORE_MAP = {"판단 불가": 0, "정상": 1, "주의": 2, "위험": 3, "고위험": 4}
STAGE_LABELS = {0: "판단불가", 1: "정상", 2: "주의", 3: "위험", 4: "고위험"}

# ---------- 설정 ----------
RESULT_SEARCH_MAX = 1000
GRAPH_DISPLAY_DAYS = 7  # 최근 7일(캘린더 기준)

class RotatedLabel(Label):
    def __init__(self, angle=0, **kwargs):
        self.angle = angle
        super().__init__(**kwargs)
        self.bind(size=self._trigger_update_graphics,
                  pos=self._trigger_update_graphics,
                  text=self._trigger_update_graphics,
                  font_size=self._trigger_update_graphics,
                  font_name=self._trigger_update_graphics,
                  color=self._trigger_update_graphics,
                  markup=self._trigger_update_graphics)
        self._update_event = None

    def _trigger_update_graphics(self, *args):
        if self._update_event:
            self._update_event.cancel()
        self._update_event = Clock.schedule_once(self.update_graphics_rotation, 0)

    def update_graphics_rotation(self, dt):
        self.canvas.clear()
        with self.canvas:
            PushMatrix()
            self.texture_update()
            if not self.texture or not all(isinstance(x, (int, float)) for x in self.texture_size):
                PopMatrix()
                return
            text_width, text_height = self.texture_size
            if text_width <= 1 or text_height <= 1:
                PopMatrix()
                return
            widget_center_x = self.pos[0] + self.width / 2
            widget_center_y = self.pos[1] + self.height / 2
            Translate(widget_center_x, widget_center_y, 0)
            Rotate(angle=self.angle, axis=(0, 0, 1))
            Translate(-text_width / 2, -text_height / 2, 0)
            Color(rgba=self.color)
            Rectangle(texture=self.texture, size=self.texture_size, pos=(0, 0))
            PopMatrix()

class MmseResultViewerScreen(BaseScreen):
    def __init__(self, **kwargs):
        super().__init__(screen_title="", **kwargs)

        with self.canvas.before:
            Color(rgba=BG_COLOR)
            self.bg_rect = Rectangle(size=self.size, pos=self.pos)
            self.bind(pos=self._update_rect, size=self._update_rect)

        self.root_layout = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        self.content_area.add_widget(self.root_layout)

        self.internal_screen_manager = ScreenManager()
        self.root_layout.add_widget(self.internal_screen_manager)

        self._setup_list_view()
        self._setup_detail_view()
        self.internal_screen_manager.current = "list_view"

        # 그래프 상태
        self.graph = None
        self.plot = None
        self.graph_container = None
        self.graph_data_for_plot = []  # (x=0~6, y=0~4)
        self.plot_color = get_color_from_hex("#875ab4")

        # 네비게이션
        self.week_nav_layout = None
        self.prev_week_button = None
        self.latest_window_button = None

        # 데이터 캐시
        self.all_mmse_results = []
        self.daily_latest_scores = {}  # {date: stage}

        # 최근 7일 기준 창 (latest anchor). 최초 진입 시 최신 데이터 기준으로 자동 설정
        self.current_graph_start_date = None
        self.user_moved_window = False

        # x축 날짜 라벨 컨테이너 참조
        self.date_labels_layout = None
        self.window_dates_cache = []  # 렌더 중 사용: 화면에 표시한 7개 날짜 문자열
        self.current_detail_content = ""

    def _setup_list_view(self):
        self.list_view_screen = Screen(name="list_view")
        self.results_layout = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        self.list_view_screen.add_widget(self.results_layout)
        self.internal_screen_manager.add_widget(self.list_view_screen)

    def _setup_detail_view(self):
        self.detail_view_screen = Screen(name="detail_view")
        detail_layout = BoxLayout(orientation="vertical", padding=dp(20), spacing=dp(10))
        detail_layout.add_widget(
            Label(text="MMSE 상세 결과", font_name=KOREAN_FONT, font_size="28sp",
                  color=TEXT_COLOR, size_hint_y=None, height=dp(60),
                  halign="center", valign="middle")
        )
        self.detail_label = Label(
            text="상세 결과가 여기에 표시됩니다.",
            font_name=KOREAN_FONT, font_size="16sp",
            color=TEXT_COLOR, halign="left", valign="top",
            size_hint_y=None, text_size=(self.width - dp(40), None),
            markup=True
        )
        self.detail_label.bind(width=lambda i, v: setattr(self.detail_label, 'text_size', (self.detail_view_screen.width - dp(40), None)))
        self.detail_label.bind(texture_size=lambda i, v: setattr(i, 'height', max(dp(50), v[1])))
        scroll_view = ScrollView(size_hint=(1, 1))
        scroll_view.add_widget(self.detail_label)
        detail_layout.add_widget(scroll_view)
        back_button = Button(
            text="이전 화면으로",
            size_hint_y=None, height=dp(50),
            background_color=get_color_from_hex("#855E9B"),
            on_release=self._go_to_list_view,
            **BUTTON_FONT
        )
        detail_layout.add_widget(back_button)
        self.detail_view_screen.add_widget(detail_layout)
        self.internal_screen_manager.add_widget(self.detail_view_screen)

    # ---------- lifecycle ----------
    def on_enter(self, *args):
        self.internal_screen_manager.current = "list_view"
        self._load_and_process_all_results()
        self._build_ui_and_load_results()

    def _update_rect(self, instance, value):
        self.bg_rect.pos = instance.pos
        self.bg_rect.size = instance.size

    def _go_to_detail_view(self, content_text, *args):
        self.current_detail_content = content_text
        self.detail_label.text = self.current_detail_content
        Clock.schedule_once(lambda dt: setattr(self.detail_label, 'text_size', (self.detail_view_screen.width - dp(40), None)), 0)
        self.internal_screen_manager.current = "detail_view"

    def _go_to_list_view(self, *args):
        self.internal_screen_manager.current = "list_view"

    # ---------- plot ----------
    @mainthread
    def _add_line_plot(self, dt=0):
        if not self.graph or not self.graph_data_for_plot:
            return
        if self.plot in getattr(self.graph, "plots", []):
            try:
                self.graph.remove_plot(self.plot)
            except Exception:
                pass
        self.plot = LinePlot(color=self.plot_color, line_width=dp(2))
        self.plot.points = [(float(x), float(y)) for (x, y) in self.graph_data_for_plot]
        self.graph.add_plot(self.plot)

    # ---------- 데이터 로드/전처리 ----------
    def _load_and_process_all_results(self):
        self.all_mmse_results = self._parse_all_mmse_files()
        by_date = {}
        for r in self.all_mmse_results:
            d = r["timestamp"].date()
            by_date.setdefault(d, []).append(r)
        self.daily_latest_scores = {}
        for d, lst in by_date.items():
            latest = max(lst, key=lambda x: x["timestamp"])
            self.daily_latest_scores[d] = DIAGNOSIS_SCORE_MAP.get(latest["diagnosis"], 0)

    # ---------- UI 빌드 ----------
    def _build_ui_and_load_results(self):
        self.results_layout.clear_widgets()

        # 타이틀
        self.results_layout.add_widget(
            Label(
                text=f"MMSE 검사 결과 추이 (최근 {GRAPH_DISPLAY_DAYS}일)",
                font_name=KOREAN_FONT, font_size="24sp",
                color=TEXT_COLOR, size_hint_y=None, height=dp(60),
                halign="center", valign="middle"
            )
        )

        # 상단 툴바(이전 7일 / 최근 7일 / MESD 결과 목록)
        self.week_nav_layout = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(10), padding=dp(5))
        self.prev_week_button = Button(
            text="이전 7일",
            on_release=partial(self._navigate_week, -1),
            background_color=get_color_from_hex("#844FA2E4"), **BUTTON_FONT
        )
        self.latest_window_button = Button(
            text="최근 7일",
            on_release=self._go_to_latest_7days,
            background_color=get_color_from_hex("#844FA2E4"), **BUTTON_FONT
        )

        self.week_nav_layout.add_widget(self.prev_week_button)
        self.week_nav_layout.add_widget(self.latest_window_button)
        self.results_layout.add_widget(self.week_nav_layout)

        # -------- 7일 윈도우 계산 (실제 저장 날짜 기준) --------
        self.graph_data_for_plot = []
        days_with_data = sorted(self.daily_latest_scores.keys())
        latest_date = days_with_data[-1] if days_with_data else datetime.date.today()
        if not self.user_moved_window or self.current_graph_start_date is None:
            start = latest_date - datetime.timedelta(days=GRAPH_DISPLAY_DAYS - 1)
            self.current_graph_start_date = start
        else:
            start = self.current_graph_start_date
        end = start + datetime.timedelta(days=GRAPH_DISPLAY_DAYS - 1)

        # 캐리-포워드
        last_stage = DIAGNOSIS_SCORE_MAP["판단 불가"]
        prev_days = [d for d in days_with_data if d < start]
        if prev_days:
            last_stage = self.daily_latest_scores[prev_days[-1]]
        else:
            in_window = [d for d in days_with_data if start <= d <= end]
            if in_window:
                last_stage = self.daily_latest_scores[in_window[0]]

        self.window_dates_cache = []
        for i in range(GRAPH_DISPLAY_DAYS):
            day = start + datetime.timedelta(days=i)
            stage = self.daily_latest_scores.get(day, last_stage)
            last_stage = stage
            self.graph_data_for_plot.append((float(i), float(stage)))
            self.window_dates_cache.append(day.strftime("%Y-%m-%d"))

        # ---------- 그래프 + 커스텀 X축 날짜 라벨 ----------
        if not self.graph_container:
            self.graph_container = BoxLayout(orientation="vertical",
                                             size_hint_y=None, height=dp(460),
                                             spacing=dp(6), padding=[dp(40)] * 3 + [dp(10)])
            with self.graph_container.canvas.before:
                Color(rgba=FRAME_COLOR)
                self.graph_bg_rect = Rectangle(pos=self.graph_container.pos, size=self.graph_container.size)
                self.graph_container.bind(pos=self._update_graph_bg_rect, size=self._update_graph_bg_rect)
        if self.graph_container.parent:
            self.graph_container.parent.remove_widget(self.graph_container)
        self.results_layout.add_widget(self.graph_container)

        graph_holder = AnchorLayout(size_hint=(1, 1))
        self.graph = Graph(
            size_hint=(1, 1),
            xlabel=" ",
            ylabel="진단 단계",
            x_ticks_minor=0, x_ticks_major=1,
            y_ticks_major=1,
            y_grid_label=True,
            x_grid_label=False,
            padding=dp(8),
            xmin=0, xmax=GRAPH_DISPLAY_DAYS - 1,
            ymin=0, ymax=4,
            x_grid=True, y_grid=True,
            _with_stencilbuffer=False,
            label_options={"color": TEXT_COLOR, "font_name": KOREAN_FONT},
            border_color=TEXT_COLOR, tick_color=TEXT_COLOR,
        )
        graph_holder.add_widget(self.graph)

        self.date_labels_layout = GridLayout(cols=GRAPH_DISPLAY_DAYS,
                                             size_hint_y=None, height=dp(80),
                                             spacing=dp(0), padding=[dp(6), 0, dp(6), 0])
        for date_text in self.window_dates_cache:
            lbl = RotatedLabel(text=date_text, angle=60,
                               font_name=KOREAN_FONT, font_size="12sp",
                               color=TEXT_COLOR, size_hint_y=None, height=dp(60),
                               halign="center", valign="middle")
            lbl.text_size = (None, None)
            self.date_labels_layout.add_widget(lbl)

        self.graph_container.clear_widgets()
        self.graph_container.add_widget(graph_holder)
        self.graph_container.add_widget(self.date_labels_layout)

        if self.graph_data_for_plot:
            Clock.schedule_once(self._add_line_plot, 0.05)

        # 전체 목록
        scroll = ScrollView(size_hint=(1, 1), do_scroll_x=False)
        grid = GridLayout(cols=1, spacing=dp(8), size_hint_y=None)
        grid.bind(minimum_height=grid.setter("height"))

        if not self.all_mmse_results:
            grid.add_widget(
                Label(text="저장된 결과 파일이 없습니다.",
                      font_name=KOREAN_FONT, font_size="18sp",
                      color=TEXT_COLOR, size_hint_y=None, height=dp(38))
            )
        else:
            for res in self.all_mmse_results:
                color_hex = DIAGNOSIS_COLORS.get(res["diagnosis"], "616161")
                item = FloatLayout(size_hint_y=None, height=dp(92))
                with item.canvas.before:
                    Color(rgba=FRAME_COLOR)
                    Rectangle(size=item.size, pos=item.pos)
                    Color(rgba=get_color_from_hex(f"#{color_hex}"))
                    Rectangle(size=(dp(5), item.height), pos=item.pos)

                info = Label(
                    text=(
                        f"[b]{res['user_name']}님 검사 ({res['status']})[/b]\n"
                        f"일시: {res['display_date']}\n"
                        f"총점: {res['total_score']} | 정답: {res['correct_answers']} "
                        f"| 오답: {res['wrong_answers']} | "
                        f"진단: [color={color_hex}]{res['diagnosis']}[/color]"
                    ),
                    markup=True, font_name=KOREAN_FONT, font_size="16sp",
                    color=TEXT_COLOR, halign="left", valign="center",
                    padding=(dp(14), dp(4)),
                    text_size=(item.width - dp(80), None),
                )
                info.bind(width=lambda i, v: setattr(i, "text_size", (v - dp(80), None)))
                info.bind(texture_size=lambda i, v: setattr(i, "height", max(dp(92), v[1])))
                info.pos_hint = {"x": 0.0, "center_y": 0.5}

        scroll.add_widget(grid)
        self.results_layout.add_widget(scroll)

        self.mesd_list_button = Button(
            text="MESD 결과 목록",
            on_release=self.show_mesd_list_popup,
            background_color=get_color_from_hex("#8644AD"),
            size_hint_y=None, height=dp(50),
            **BUTTON_FONT
        )
        self.results_layout.add_widget(self.mesd_list_button)


        # 버튼 상태 갱신
        earliest = min(days_with_data) if days_with_data else None
        if earliest:
            earliest_start = earliest - datetime.timedelta(days=GRAPH_DISPLAY_DAYS - 1)
            self.prev_week_button.disabled = (self.current_graph_start_date <= earliest_start)
        else:
            self.prev_week_button.disabled = True
        end_for_state = self.current_graph_start_date + datetime.timedelta(days=GRAPH_DISPLAY_DAYS - 1)
        self.latest_window_button.disabled = (end_for_state >= latest_date)

    # ---------- MESD 결과 목록 팝업 ----------
    def show_mesd_list_popup(self, *args):
            mesd_items = self._parse_mesd_files() 
            layout = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(10))

            with layout.canvas.before:
                Color(rgba=get_color_from_hex("#FFFFFF")) 
                self.popup_bg_rect = Rectangle(pos=layout.pos, size=layout.size)
                layout.bind(pos=self._update_popup_bg_rect, size=self._update_popup_bg_rect)

            title = Label(text="MESD 결과 목록", font_name=KOREAN_FONT, font_size="20sp",
                        color=TEXT_COLOR, size_hint_y=None, height=dp(50))
            layout.add_widget(title)

            scroll = ScrollView(size_hint=(1, 1))
            grid = GridLayout(cols=1, spacing=dp(8), size_hint_y=None, padding=[0, dp(4), 0, dp(4)])
            grid.bind(minimum_height=grid.setter("height"))

            if not mesd_items:
                grid.add_widget(Label(text="MESD 결과 파일을 찾지 못했습니다.",
                                    font_name=KOREAN_FONT, font_size="16sp",
                                    color=TEXT_COLOR, size_hint_y=None, height=dp(36)))
            else:
                for item in mesd_items:
                    row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(56), spacing=dp(8))
                    with row.canvas.before:
                        Color(rgba=FRAME_COLOR)
                        Rectangle(size=row.size, pos=row.pos)
                    row.bind(size=lambda inst, val: None)

                    info = Label(
                        text=f"[b]{item['display_date']}[/b]  |  {item['filename']}",
                        markup=True,
                        font_name=KOREAN_FONT, font_size="15sp",
                        color=TEXT_COLOR, halign="left", valign="middle"
                    )
                    open_btn = Button(text="열기", size_hint=(None, None), size=(dp(60), dp(36)),
                                    background_color=ACCENT_COLOR, **BUTTON_FONT)
                    # 열기 -> 상세 화면
                    def _open_detail(_btn, content=item["content"]):
                        self._go_to_detail_view(content)
                        popup.dismiss()
                    open_btn.bind(on_release=_open_detail)

                    row.add_widget(info)
                    row.add_widget(open_btn)
                    grid.add_widget(row)

            scroll.add_widget(grid)
            layout.add_widget(scroll)
            
            # Modified "닫기" button
            close_btn = Button(
                text="닫기", 
                size_hint_y=None, 
                height=dp(44),
                # Use a brighter color, e.g., a lighter version of ACCENT_COLOR or a distinct bright color
                background_color=get_color_from_hex("#BA9ACD"), # Example: a lighter purple
                # For a more prominent look, you might want to adjust other properties too
                **BUTTON_FONT
            )
            layout.add_widget(close_btn)

            popup = Popup(title="MESD 결과 목록", content=layout, size_hint=(0.9, 0.9))
            close_btn.bind(on_release=popup.dismiss)
            popup.open()
    
    def _update_popup_bg_rect(self, instance, value):
        if hasattr(self, 'popup_bg_rect') and self.popup_bg_rect:
            self.popup_bg_rect.pos = instance.pos
            self.popup_bg_rect.size = instance.size

    def _parse_mesd_files(self):
        """
        MESD_result 디렉토리(또는 경로에 'MESD' 포함) 아래의 txt 파일을 찾아
        날짜/시간과 파일명/내용을 반환.
        """
        items = []
        candidates = []
        for base in self._candidate_result_dirs():
            if os.path.isdir(base) and ("MESD" in os.path.basename(base).upper() or "MESD" in base.upper()):
                candidates.append(base)

        # 보조: 일반 후보들 중 하위에 MESD_result가 있을 수 있으므로 재귀 수집
        for base in self._candidate_result_dirs():
            if os.path.isdir(base):
                for path in glob.glob(os.path.join(base, "**", "*.txt"), recursive=True):
                    if "MESD" in path.upper():
                        candidates.append(os.path.dirname(path))

        seen_dirs = set(os.path.abspath(p) for p in candidates)
        files = []
        for d in seen_dirs:
            files.extend(glob.glob(os.path.join(d, "**", "*.txt"), recursive=True))

        # 최신순 상한
        files = sorted(set(files), key=lambda p: os.path.getmtime(p), reverse=True)[:RESULT_SEARCH_MAX]

        for file_path in files:
            try:
                filename = os.path.basename(file_path)

                # 파일명에서 시간 추출: *_YYYYMMDD_HHMMSS.txt
                filename_ts = None
                m = re.search(r'_(\d{8})_(\d{6})\.txt$', filename)
                if m:
                    try:
                        filename_ts = datetime.datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
                    except ValueError:
                        filename_ts = None

                mtime = datetime.datetime.fromtimestamp(os.path.getmtime(file_path))
                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read()

                # 본문 날짜 추출 시도
                ts = filename_ts if filename_ts else mtime
                date_m = re.search(r"(?:일시|검사일|date)[:：]\s*([\d\-\.:/\s]+)", content)
                if date_m:
                    raw = date_m.group(1).strip().replace("/", "-").replace(".", "-")
                    try:
                        if re.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$", raw):
                            ts = datetime.datetime.strptime(raw, "%Y-%m-%d %H:%M:%S")
                        elif re.match(r"^\d{4}-\d{2}-\d{2}$", raw):
                            ts = datetime.datetime.strptime(raw, "%Y-%m-%d")
                        elif re.match(r"^\d{8}$", raw):
                            ts = datetime.datetime.strptime(raw, "%Y%m%d")
                        elif re.match(r"^\d{14}$", raw):
                            ts = datetime.datetime.strptime(raw, "%Y%m%d%H%M%S")
                    except Exception:
                        ts = filename_ts if filename_ts else mtime

                items.append({
                    "filename": filename,
                    "display_date": ts.strftime("%Y-%m-%d %H:%M:%S"),
                    "timestamp": ts,
                    "content": content
                })
            except Exception as e:
                print(f"[WARN] MESD 파일 읽기 오류: {file_path} -> {e}")

        items.sort(key=lambda r: r["timestamp"], reverse=True)
        return items

    # ---------- 네비게이션 ----------
    def _navigate_week(self, direction, *args):
        if direction != -1:
            return
        days_with_data = sorted(self.daily_latest_scores.keys())
        if days_with_data:
            earliest = days_with_data[0]
            earliest_start = earliest - datetime.timedelta(days=GRAPH_DISPLAY_DAYS - 1)
            base_start = self.current_graph_start_date or earliest_start
            next_start = base_start - datetime.timedelta(days=GRAPH_DISPLAY_DAYS)
            self.current_graph_start_date = max(next_start, earliest_start)
            self.user_moved_window = True
            self._build_ui_and_load_results()
        else:
            base = self.current_graph_start_date or (datetime.date.today() - datetime.timedelta(days=GRAPH_DISPLAY_DAYS - 1))
            self.current_graph_start_date = base - datetime.timedelta(days=GRAPH_DISPLAY_DAYS)
            self.user_moved_window = True
            self._build_ui_and_load_results()

    def _go_to_latest_7days(self, *args):
        days_with_data = sorted(self.daily_latest_scores.keys())
        latest_date = days_with_data[-1] if days_with_data else datetime.date.today()
        self.current_graph_start_date = latest_date - datetime.timedelta(days=GRAPH_DISPLAY_DAYS - 1)
        self.user_moved_window = True
        self._build_ui_and_load_results()

    # ---------- 그래프 배경 ----------
    def _update_graph_bg_rect(self, instance, value):
        self.graph_bg_rect.pos = instance.pos
        self.graph_bg_rect.size = instance.size

    # ---------- 파일 경로 후보 ----------
    def _candidate_result_dirs(self):
        cwd = os.getcwd()
        here = os.path.dirname(os.path.abspath(__file__))
        return [
            os.path.join(cwd, "mmse_results"),
            os.path.join(here, "mmse_results"),
            os.path.join(cwd, "results", "mmse"),
            os.path.join(cwd, "results"),
            os.path.join(here, "results", "mmse"),
            os.path.join(here, "results"),
            os.path.join(cwd, "MESD_result"),
            os.path.join(here, "MESD_result"),
        ]

    # ---------- 결과 파싱 ----------
    def _parse_all_mmse_files(self):
        results = []
        files = []
        for base in self._candidate_result_dirs():
            if os.path.isdir(base):
                files.extend(glob.glob(os.path.join(base, "**", "*.txt"), recursive=True))
        files = sorted(files, key=lambda p: os.path.getmtime(p), reverse=True)[:RESULT_SEARCH_MAX]

        for file_path in files:
            try:
                filename = os.path.basename(file_path)
                filename_ts = None
                m = re.search(r'_(\d{8})_(\d{6})\.txt$', filename)
                if m:
                    try:
                        filename_ts = datetime.datetime.strptime(m.group(1) + m.group(2), '%Y%m%d%H%M%S')
                    except ValueError:
                        filename_ts = None
                mtime = datetime.datetime.fromtimestamp(os.path.getmtime(file_path))
                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read()

                # MMSE 관련성 체크
                if not re.search(r"MMSE|미니멘탈|진단|총점", content, re.IGNORECASE):
                    continue

                name_m   = re.search(r"(?:이름|성명)[:：]\s*(\S+)", content)
                diag_m   = re.search(r"(?:진단)[:：]\s*([^\s\n]+)", content)
                score_m  = re.search(r"(?:총점|총 점수)[:：]\s*(\d+)", content)
                correct_m= re.search(r"(?:정답|맞은 문항)[:：]\s*(\d+)", content)
                wrong_m  = re.search(r"(?:오답|틀린 문항)[:：]\s*(\d+)", content)
                status_m = re.search(r"(?:상태|status)[:：]\s*([^\s\n]+)", content)
                date_m   = re.search(r"(?:일시|검사일|date)[:：]\s*([\d\-\.:/\s]+)", content)

                ts = filename_ts if filename_ts else mtime
                if date_m:
                    raw = date_m.group(1).strip().replace("/", "-").replace(".", "-")
                    try:
                        if re.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$", raw):
                            ts = datetime.datetime.strptime(raw, "%Y-%m-%d %H:%M:%S")
                        elif re.match(r"^\d{4}-\d{2}-\d{2}$", raw):
                            ts = datetime.datetime.strptime(raw, "%Y-%m-%d")
                        elif re.match(r"^\d{8}$", raw):
                            ts = datetime.datetime.strptime(raw, "%Y%m%d")
                        elif re.match(r"^\d{14}$", raw):
                            ts = datetime.datetime.strptime(raw, "%Y%m%d%H%M%S")
                    except Exception:
                        ts = filename_ts if filename_ts else mtime

                diag_text = (diag_m.group(1) if diag_m else "판단 불가").strip()
                if diag_text == "판단불가":
                    diag_text = "판단 불가"

                results.append({
                    "user_name": (name_m.group(1) if name_m else "이름없음"),
                    "diagnosis": diag_text,
                    "total_score": int(score_m.group(1)) if score_m else 0,
                    "correct_answers": int(correct_m.group(1)) if correct_m else 0,
                    "wrong_answers": int(wrong_m.group(1)) if wrong_m else 0,
                    "status": (status_m.group(1) if status_m else "완료"),
                    "display_date": ts.strftime("%Y-%m-%d %H:%M:%S"),
                    "timestamp": ts,
                    "full_content": content,
                })
            except Exception as e:
                print(f"[WARN] 파일 읽기 오류: {file_path} -> {e}")

        results.sort(key=lambda r: r["timestamp"], reverse=True)
        return results
