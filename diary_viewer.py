import os
from functools import partial
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.metrics import dp
from kivy.graphics import Color, Rectangle  
from kivy.utils import get_color_from_hex
from common_widget import BaseScreen, KOREAN_FONT

DIARY_DIR = "diaries"

class DiaryViewerScreen(BaseScreen):
    def __init__(self, **kwargs):
        super().__init__(screen_title="일기 목록", **kwargs)
        with self.canvas.before:
            Color(rgb=get_color_from_hex("#FFFFFF"))
            self.bg_rect = Rectangle(size=self.size, pos=self.pos)
            self.bind(pos=self.update_rect, size=self.update_rect)
        
        main_layout = BoxLayout(orientation='horizontal', spacing=dp(10))
        
        list_scroll_view = ScrollView(
            size_hint_x=None, 
            width=dp(250)
        )

        self.diary_list_layout = GridLayout(
            cols=1, 
            spacing=dp(5), 
            size_hint_y=None
        )
        self.diary_list_layout.bind(minimum_height=self.diary_list_layout.setter('height'))
        
        list_scroll_view.add_widget(self.diary_list_layout)
        
        self.diary_content = TextInput(
            text="왼쪽 목록에서 일기를 선택해주세요.",
            font_name=KOREAN_FONT,
            font_size='18sp',
            readonly=True,
            background_color=get_color_from_hex("#FFFFFF"),
            foreground_color=(0.1, 0.1, 0.1, 1)
        )
        
        main_layout.add_widget(list_scroll_view)
        main_layout.add_widget(self.diary_content)
        
        self.content_area.add_widget(main_layout)

    def update_rect(self, instance, value):
        """ This method is called when the screen is resized to update the background. """
        self.bg_rect.pos = instance.pos
        self.bg_rect.size = instance.size


    def on_enter(self, *args):
        """
        This Kivy event is the perfect place to load the file list.
        It runs every time the user navigates to this screen, ensuring
        the list is always up-to-date.
        """
        self.populate_diary_list()

    def populate_diary_list(self):
        """Scans the diary directory and creates a button for each file."""
        self.diary_list_layout.clear_widgets()
        
        if not os.path.exists(DIARY_DIR):
            os.makedirs(DIARY_DIR)

        try:
            files = [f for f in os.listdir(DIARY_DIR) if f.lower().endswith(".txt")]
            files.sort(reverse=True)

            if not files:
                self.diary_list_layout.add_widget(Label(text="저장된 일기가 없습니다.", font_name=KOREAN_FONT))
            else:
                for filename in files:
                    btn = Button(
                        text=filename.replace(".txt", ""),
                        font_name=KOREAN_FONT,
                        size_hint_y=None,
                        height=dp(50),
                        background_normal='',
                        background_color=get_color_from_hex("#8C72A4"),
                        on_press=partial(self.load_diary_content, filename)
                    )
                    self.diary_list_layout.add_widget(btn)

        except Exception as e:
            print(f"Error reading diary directory: {e}")
            self.diary_list_layout.add_widget(Label(text=f"오류 발생: {e}"))

    def load_diary_content(self, filename, button_instance):
        """Reads a diary file and displays its content in the TextInput."""
        path = os.path.join(DIARY_DIR, filename)
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
            self.diary_content.text = content
        except Exception as e:
            self.diary_content.text = f"파일을 불러오는 데 실패했습니다.\n\n오류: {e}"