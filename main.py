import os
import datetime
from functools import partial
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.image import Image
from kivy.uix.screenmanager import Screen, ScreenManager, FadeTransition
from kivy.core.window import Window
from kivy.utils import get_color_from_hex
from kivy.metrics import dp
from kivy.config import Config
from kivy.clock import Clock
from kivy.animation import Animation
from kivy.uix.widget import Widget 
from kivy.graphics import Color, Rectangle, RoundedRectangle
from kivy.uix.gridlayout import GridLayout
from common_widget import BaseScreen, ImageButton 
from mmse_form import MmseScreen
from mmse_viewer import MmseResultViewerScreen
from mmse_menu import MmseMenuScreen
from diary_recorder import DiaryRecorderScreen
from diary_viewer import DiaryViewerScreen
from diary_menu import DiaryMenuScreen
from image_gallery import GalleryScreen
from calender import CalendarScreen
from reminder_manager import ReminderManager, RoutineScreen


Config.set('graphics', 'width', '1280')
Config.set('graphics', 'height', '800')
Config.set('graphics', 'resizable', True)

KOREAN_FONT = "font/NanumSquare_acEB.ttf"
from kivy.core.text import LabelBase
try:
    LabelBase.register(name='Korean', fn_regular=KOREAN_FONT)
except FileNotFoundError:
    print(f"'{KOREAN_FONT}' 폰트 파일을 찾을 수 없습니다. 기본 폰트로 실행됩니다.")
    KOREAN_FONT = 'Roboto'

COLOR_TITLE_BAR_BG = get_color_from_hex("#fef7ff")
COLOR_BUTTON_TEXT = get_color_from_hex("#65558F")
COLOR_CLOCK_BG = get_color_from_hex("#65558F")
COLOR_CLOCK_FG = get_color_from_hex("#fef7ff")

class TitleBar(BoxLayout):
    """앱 상단에 항상 표시될 타이틀 바"""
    def __init__(self, **kwargs):
        super().__init__(orientation='horizontal', size_hint_y=None, height=dp(68), padding=dp(10), spacing=dp(10), **kwargs)
        with self.canvas.before:
            Color(*COLOR_TITLE_BAR_BG)
            self.bg_rect = Rectangle(size=self.size, pos=self.pos)
        self.bind(pos=lambda i, p: setattr(self.bg_rect, 'pos', p), size=lambda i, s: setattr(self.bg_rect, 'size', s))
        
        self.menu_button = Button(size_hint_x=None, width=dp(48), background_normal='app_images/menu_icon.png', border=(0, 0, 0, 0))
        self.clock_label = Label(text="", size_hint_x=None, width=dp(83), font_size='18sp', color=COLOR_CLOCK_FG)
        with self.clock_label.canvas.before:
            Color(*COLOR_CLOCK_BG)
            self.clock_rect = RoundedRectangle(radius=[dp(20)])
        self.clock_label.bind(pos=lambda i, p: setattr(self.clock_rect, 'pos', p), size=lambda i, s: setattr(self.clock_rect, 'size', s))
        
        self.add_widget(self.menu_button)
        self.add_widget(Label())
        self.add_widget(self.clock_label)
        self.add_widget(Image(source='app_images/wifi_icon.png', size_hint_x=None, width=dp(48), fit_mode='contain'))
        self.add_widget(Image(source='app_images/battery_icon.png', size_hint_x=None, width=dp(48), fit_mode='contain'))
        self.add_widget(Image(source='app_images/user_icon.png', size_hint_x=None, width=dp(48), fit_mode='contain'))
        Clock.schedule_interval(self.update_time, 1)
        self.update_time(0)

    def update_time(self, dt):
        self.clock_label.text = datetime.datetime.now().strftime("%H:%M")

class SideMenu(BoxLayout):
    """슬라이드 메뉴 - 이제 상단 바를 덮지 않습니다."""
    def __init__(self, screen_manager, **kwargs):
        super().__init__(orientation='vertical', size_hint=(None, 1), width=dp(300), pos_hint={'x': -1}, **kwargs)
        self.screen_manager = screen_manager
        self.is_visible = False

        top_spacer = Widget(size_hint_y=None, height=dp(68))
        self.add_widget(top_spacer)

        menu_content = BoxLayout(orientation='vertical', padding=[dp(15), 0, dp(15), 0])
        with menu_content.canvas.before:
            Color(*COLOR_TITLE_BAR_BG)
            self.bg = Rectangle(pos=self.pos, size=self.size)
        menu_content.bind(pos=lambda i, p: setattr(self.bg, 'pos', p), 
                          size=lambda i, s: setattr(self.bg, 'size', s))

        buttons_info = {"문진표": "mmse_menu", "음성일기": "diary_menu", "사진첩": "gallery", "달력": "calender", "루틴": "routine", "홈":"home"}
        for text, screen_name in buttons_info.items():
            button = Button(text=text, font_name='Korean', font_size='20sp', 
                            color=COLOR_BUTTON_TEXT, size_hint_y=None, height=dp(60), 
                            background_color=(0, 0, 0, 0), 
                            on_press=partial(self.go_to_screen, screen_name))
            menu_content.add_widget(button)
        menu_content.add_widget(Widget())
        self.add_widget(menu_content)

    def go_to_screen(self, screen_name, instance):
        self.screen_manager.current = screen_name
        self.toggle_menu()

    def toggle_menu(self):
        anim = Animation(pos_hint={'x': 0 if not self.is_visible else -1}, duration=0.3, t='out_quad')
        anim.start(self)
        self.is_visible = not self.is_visible

class HomeScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.layout = FloatLayout()
        
        self.landscape_bg = 'app_images/background_icon.png'
        self.portrait_bg = 'app_images/background_portrait.png' 

        with self.layout.canvas.before:
            self.bg = Rectangle(pos=(0, 0), size=Window.size)

        self.landscape_layout = FloatLayout()
        
        buttons_data = [
            ('app_images/mmse_icon.png', '문진표', 0.16, 0.54, 'mmse_menu'), 
            ('app_images/diary_icons.png', '음성일기', 0.39, 0.54, 'diary_menu'), 
            ('app_images/gallery_icon.png', '사진첩', 0.61, 0.54, 'gallery'), 
            ('app_images/calender_icon.png', '달력', 0.84, 0.54, 'calender')
        ]
        
        # 1. 버튼별 크기를 정의하는 딕셔너리(사전)를 만듭니다.
        #    여기서 각 버튼의 (가로, 세로) 크기를 dp 단위로 지정할 수 있습니다.
        button_sizes = {
            'mmse_menu': (dp(350), dp(400)),
            'diary_menu': (dp(350), dp(400)), # '음성일기' 버튼만 다른 크기로 지정 (dp(140), dp(190))
            'gallery': (dp(350), dp(400)),
            'calender': (dp(350), dp(400))
        }

        for img, text, rel_x, rel_y, screen_name in buttons_data:
            # 2. 위에서 만든 딕셔너리에서 현재 버튼(screen_name)에 맞는 크기를 가져옵니다.
            button_size = button_sizes[screen_name]
            
            button = ImageButton(
                image_source=img, 
                button_text=text,
                size_hint=(None, None), 
                size=button_size, 
                pos_hint={'center_x': rel_x, 'center_y': rel_y}, 
                on_press=partial(self.switch_screen, screen_name)
            )
            self.landscape_layout.add_widget(button)

        self.portrait_layout = GridLayout(
            cols=2,
            spacing=dp(30),
            padding=dp(20)
        )
        
        # 이 부분은 원래 코드 그대로 두었습니다.
        for img, text, _, _, screen_name in buttons_data:
            button = ImageButton(
                image_source=img,
                button_text=text,
                on_press=partial(self.switch_screen, screen_name),
                size_hint=(0.99, 0.99), 
                pos_hint={'center_x': 0.5, 'center_y': 0.5}
            )

            container = FloatLayout()
            container.add_widget(button)
            self.portrait_layout.add_widget(container)


        self.title_label = Label(text="『해온』", font_name='Korean', font_size='30sp', bold=True, color=get_color_from_hex("#F8CE37"), pos_hint={'center_x': 0.5, 'center_y': 0.1})
        self.layout.add_widget(self.title_label)
        self.add_widget(self.layout)

        Window.bind(on_resize=self.update_layout)
        self.update_layout()

    def update_layout(self, *args):
        self.bg.size = Window.size

        if self.landscape_layout.parent: self.layout.remove_widget(self.landscape_layout)
        if self.portrait_layout.parent: self.layout.remove_widget(self.portrait_layout)
        if self.title_label.parent: self.layout.remove_widget(self.title_label)

        if Window.height > Window.width:
            self.bg.source = self.portrait_bg
            self.layout.add_widget(self.portrait_layout)
            self.portrait_layout.size_hint = (0.8, 0.6) 
            self.portrait_layout.pos_hint = {'center_x': 0.5, 'center_y': 0.55}
        else:
            self.bg.source = self.landscape_bg
            self.layout.add_widget(self.landscape_layout)

        self.layout.add_widget(self.title_label)
    
    def switch_screen(self, screen_name, instance):
        self.manager.current = screen_name

class MainApp(App):
    def build(self):
        root = FloatLayout()
        main_layout = BoxLayout(orientation='vertical')
        title_bar = TitleBar()
        sm = ScreenManager(transition=FadeTransition())
        main_layout.add_widget(title_bar)
        main_layout.add_widget(sm)

        sm.add_widget(HomeScreen(name='home'))
        sm.add_widget(MmseMenuScreen(name='mmse_menu'))
        sm.add_widget(MmseScreen(name='mmse'))
        sm.add_widget(MmseResultViewerScreen(name='mmse_viewer'))
        sm.add_widget(GalleryScreen(name='gallery'))
        sm.add_widget(DiaryMenuScreen(name='diary_menu'))
        sm.add_widget(DiaryViewerScreen(name='diary_viewer'))
        sm.add_widget(DiaryRecorderScreen(name='diary_recorder'))
        sm.add_widget(CalendarScreen(name='calender'))
        sm.add_widget(RoutineScreen(name='routine'))  

        
        side_menu = SideMenu(screen_manager=sm)
        title_bar.menu_button.bind(on_press=lambda x: side_menu.toggle_menu())
        
        root.add_widget(main_layout)
        root.add_widget(side_menu)
        
        sm.current = 'home'
        return root
    def on_start(self):
        try:
            self.reminders= ReminderManager()
        except Exception as e:
            print(f"[Reminder] Failed to start ReminderManager: {e}")

if __name__ == '__main__':
    MainApp().run()