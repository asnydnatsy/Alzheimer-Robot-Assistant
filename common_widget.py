from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.graphics import Color, Rectangle
from kivy.utils import get_color_from_hex
from kivy.metrics import dp
from kivy.uix.image import Image        
from kivy.uix.behaviors import ButtonBehavior 


KOREAN_FONT = "font/NanumSquare_acEB.ttf" 
COLOR_TITLE_BAR_BG = get_color_from_hex("#fef7ff")
COLOR_BUTTON_TEXT = get_color_from_hex("#65558F")


class ImageButton(ButtonBehavior, BoxLayout):
    """A custom button that contains an Image and a Label."""
    def __init__(self, image_source, button_text, **kwargs):
        super().__init__(**kwargs)
        

        self.orientation = 'vertical'
        self.spacing = dp(5)
    
        
        self.add_widget(Image(source=image_source, fit_mode='contain'))
        

        self.add_widget(Label(
            text=button_text,
            font_name=KOREAN_FONT,
            font_size='30sp',
            color=COLOR_BUTTON_TEXT,
            bold=True,
            size_hint_y=None,
            height=dp(40)
        ))

class BaseScreen(Screen):
    """뒤로가기 버튼과 제목이 있는 서브 화면의 기본 틀"""
    def __init__(self, screen_title, **kwargs):
        super().__init__(**kwargs)
        layout = BoxLayout(orientation='vertical')
        

        title_bar = BoxLayout(orientation='horizontal', size_hint_y=None, height=dp(68), padding=dp(10), spacing=dp(10))
        with title_bar.canvas.before:
            Color(rgba=COLOR_TITLE_BAR_BG)
            self.title_bg = Rectangle(size=title_bar.size, pos=title_bar.pos)
        title_bar.bind(pos=lambda i,p: setattr(self.title_bg, 'pos', p), size=lambda i,s: setattr(self.title_bg, 'size', s))
        
        back_btn = Button(text='← 뒤로가기', font_name=KOREAN_FONT, font_size='25sp', color=COLOR_BUTTON_TEXT, size_hint_x=None, width=dp(150), background_color=(0, 0, 0, 0), on_press=self.go_back)
        title = Label(text=screen_title, font_name=KOREAN_FONT, font_size='24sp', color=get_color_from_hex("#333333"), bold=True)
        
        title_bar.add_widget(back_btn)
        title_bar.add_widget(title)
        title_bar.add_widget(BoxLayout(size_hint_x=None, width=dp(150)))
        
        self.content_area = BoxLayout(padding=dp(20))
        
        layout.add_widget(title_bar)
        layout.add_widget(self.content_area)
        self.add_widget(layout)

    def go_back(self, instance):
        if self.name == 'mmse_menu':
            self.manager.current = 'home'
        elif self.name in ['mmse_viewer', 'mmse_form']:
            self.manager.current = 'mmse_menu'
        elif self.name == 'diary_menu':
            self.manager.current = 'home'
        elif self.name in ['diary_recorder', 'diary_viewer']:
            self.manager.current = 'diary_menu'
        else:
            self.manager.current = 'home'

