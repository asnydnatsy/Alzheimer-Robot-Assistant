from kivy.uix.boxlayout import BoxLayout
from kivy.metrics import dp
from kivy.graphics import Color, Rectangle
from kivy.utils import get_color_from_hex


from common_widget import BaseScreen, ImageButton

class DiaryMenuScreen(BaseScreen):
    def __init__(self, **kwargs):
        super().__init__(screen_title="음성일기", **kwargs)
        
        with self.canvas.before:
            Color(rgb=get_color_from_hex("#FFFFFF"))
            self.bg_rect = Rectangle(size=self.size, pos=self.pos)
            self.bind(pos=self.update_rect, size=self.update_rect)
        
        layout = BoxLayout(
            orientation='horizontal', 
            spacing=dp(50), 
            padding=dp(100),
            pos_hint={'center_x': 0.5, 'center_y': 0.5}
        )
        
        btn_viewer = ImageButton(
            image_source='app_images/목록_icon.png',
            button_text="일기 목록 보기",
            on_press=lambda x: setattr(self.manager, 'current', 'diary_viewer')
        )
        
        btn_recorder = ImageButton(
            image_source='app_images/작성_icon.png',
            button_text="일기 작성하기",
            on_press=lambda x: setattr(self.manager, 'current', 'diary_recorder')
        )
        
        layout.add_widget(btn_viewer)
        layout.add_widget(btn_recorder)
        
        self.content_area.add_widget(layout)
    
    def update_rect(self, instance, value):
        """ This method is called when the screen is resized to update the background. """
        self.bg_rect.pos = instance.pos
        self.bg_rect.size = instance.size