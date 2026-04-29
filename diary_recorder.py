import os
import datetime
from functools import partial
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.scrollview import ScrollView
from kivy.clock import Clock, mainthread
from kivy.metrics import dp
from kivy.utils import get_color_from_hex
import time
import datetime
import pygame
import threading
import speech_recognition as sr
from gtts import gTTS
import google.generativeai as genai
from common_widget import BaseScreen, KOREAN_FONT
from kivy.graphics import Color, Rectangle, RoundedRectangle, Line

# [수정] 다양한 문장을 무작위로 선택하기 위해 'random' 라이브러리를 추가합니다.
import random

DIARY_DIR = "diaries"
os.makedirs(DIARY_DIR, exist_ok=True)

def speak(text):
    """Converts text to speech and plays it."""
    filename = "temp_voice.mp3"
    try:
        tts = gTTS(text=text, lang='ko')
        tts.save(filename)
        pygame.mixer.music.load(filename)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            time.sleep(0.1)
    except Exception as e:
        print("[TTS 오류]", e)
    finally:
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()
            pygame.mixer.music.unload()
        time.sleep(0.2)
        if os.path.exists(filename):
            try:
                os.remove(filename)
            except Exception as e:
                print(f"Error removing temp file: {e}")

try:
    GOOGLE_API_KEY = os.getenv('GOOGLE_API_KEY')
    if not GOOGLE_API_KEY:
        raise ValueError("GOOGLE_API_KEY not found. Please set it in your system environment variables.")
    genai.configure(api_key=GOOGLE_API_KEY)
    print("Google AI (Gemini) configured successfully for DIARY.")
    GEMINI_IS_AVAILABLE = True
except Exception as e:
    print(f"[AI CONFIG ERROR] {e}")
    print("Warning: Gemini AI is not available. The test will use default questions.")
    GEMINI_IS_AVAILABLE = False

def get_diary_summary(diary_text):
    """Generates a simple, one-sentence summary using Gemini AI."""
    if not GEMINI_IS_AVAILABLE:
        return "AI 요약을 생성할 수 없습니다."
    model = genai.GenerativeModel('gemini-2.0-flash-001')
    prompt = f"다음 일기 내용을 평가나 감정 표현 없이, 객관적인 사실만을 바탕으로 한 개의 문장으로 요약해주세요.\n\n[일기 내용]\n\"{diary_text}\""
    try:
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception as e:
        print(f"[Gemini AI 오류] {e}")
        return "AI 요약 생성 중 오류가 발생했습니다."

class DiaryRecorderScreen(BaseScreen):
    # --- 이하 클래스 코드는 동일하게 유지 ---
    def __init__(self, **kwargs):
        super().__init__(screen_title="", **kwargs)
        with self.canvas.before:
            Color(rgb=get_color_from_hex("#F0F0F0"))
            self.bg_rect = Rectangle(size=self.size, pos=self.pos)
        self.bind(pos=self.update_rect, size=self.update_rect)

        padding_container = FloatLayout(size_hint=(0.9, 1.05), pos_hint={'center_x': 0.5, 'center_y': 0.5})
        with padding_container.canvas.before:
            Color(rgb=(1, 1, 1))
            self.card_rect = RoundedRectangle(radius=[(dp(20), dp(20))])
        padding_container.bind(pos=self.update_card_rect, size=self.update_card_rect)
        self.content_area.add_widget(padding_container)

        self.inner_layout = BoxLayout(orientation='vertical', padding=dp(40), spacing=dp(20))
        padding_container.add_widget(self.inner_layout)
        
        self.recognizer = sr.Recognizer()
        self.mic = sr.Microphone()
        self.stop_event = threading.Event()
        self.partial_results = []
        self.background_thread = None
        self.reset_job = None
        self.ai_conversation_history = []
        self.stop_conversation_event = threading.Event()
        
        self.build_standard_view()

    def build_standard_view(self):
        self.inner_layout.clear_widgets()
        self.stop_conversation_event.set()
        
        title = Label(text="나의 음성 일기", font_name=KOREAN_FONT, font_size='40sp', bold=True, color=get_color_from_hex("#7b509c"), size_hint_y=None, height=dp(50))
        self.inner_layout.add_widget(title)
        button_layout = BoxLayout(size_hint_y=None, height=dp(120), orientation='vertical', spacing=dp(20), pos_hint={'center_x': 0.5})
        record_button_row = BoxLayout(spacing=dp(20))
        self.record_btn = Button(text="녹음 시작", font_name=KOREAN_FONT, font_size='20sp', background_color=get_color_from_hex("#7b509c"), background_normal='', on_press=self.start_recording_thread)
        self.stop_btn = Button(text="중지 및 저장", font_name=KOREAN_FONT, font_size='20sp', background_color=get_color_from_hex("#e780a4"), background_normal='', on_press=self.stop_and_save_thread, disabled=True)
        record_button_row.add_widget(self.record_btn)
        record_button_row.add_widget(self.stop_btn)
        
        self.ai_chat_button = Button(text="무엇을 말할지 모르겠나요? AI와 대화하기", font_name=KOREAN_FONT, font_size='18sp', background_color=get_color_from_hex("#9b78b6"), background_normal='', on_press=self.show_pre_conversation_view)
        
        button_layout.add_widget(record_button_row)
        button_layout.add_widget(self.ai_chat_button)
        self.inner_layout.add_widget(button_layout)
        
        status_container = BoxLayout(padding=(dp(15), dp(14)), size_hint_y=None, height=dp(50))
        with status_container.canvas.before:
            Color(rgb=get_color_from_hex("#F2EBF9"))
            self.status_bg_rect = RoundedRectangle(radius=[(dp(15), dp(15))])
        status_container.bind(pos=self.update_status_bg_rect, size=self.update_status_bg_rect)
        self.status_label = Label(text="버튼을 눌러 녹음을 시작하세요.", font_name=KOREAN_FONT, font_size='18sp', color=get_color_from_hex("#7b509c"))
        status_container.add_widget(self.status_label)
        self.inner_layout.add_widget(status_container)

        self.result_box = TextInput(readonly=True, font_name=KOREAN_FONT, font_size='16sp', background_color=(0,0,0,0), foreground_color=get_color_from_hex("#333333"), padding=(dp(10), dp(15)))
        with self.result_box.canvas.before:
            Color(rgb=get_color_from_hex("#7b509c"))
            self.result_box_border = Line(rounded_rectangle=(0,0,0,0, dp(15)), width=1.5)
        self.result_box.bind(pos=self.update_result_box_border, size=self.update_result_box_border)
        self.inner_layout.add_widget(self.result_box)

        self.ai_summary_frame = BoxLayout(orientation='vertical', size_hint_y=None, height=dp(100), spacing=dp(5))
        self.ai_title_label = Label(text=" AI의 하루 정리", font_name=KOREAN_FONT, bold=True, font_size='18sp', color=get_color_from_hex("#e780a4"))
        self.ai_summary_label = Label(text="", font_name=KOREAN_FONT, color=get_color_from_hex("#333333"))
        self.ai_summary_frame.add_widget(self.ai_title_label)
        self.ai_summary_frame.add_widget(self.ai_summary_label)


        self.reset_ui()

    def show_pre_conversation_view(self, instance):
        self.inner_layout.clear_widgets()
        
        title = Label(text="AI와 대화 준비", font_name=KOREAN_FONT, font_size='40sp', bold=True, color=get_color_from_hex("#7b509c"), size_hint_y=None, height=dp(50))
        instruction = Label(text="아래 '대화 시작' 버튼을 누르면\nAI와의 대화가 시작됩니다.", font_name=KOREAN_FONT, font_size='20sp', color=get_color_from_hex("#333333"), halign='center', size_hint_y=None, height=dp(100))
        start_button = Button(text="대화 시작", font_name=KOREAN_FONT, font_size='20sp', size_hint=(None, None), size=(dp(200), dp(55)), pos_hint={'center_x': 0.5}, background_color=get_color_from_hex("#7b509c"), background_normal='')
        start_button.bind(on_press=self.start_ai_conversation_sequence)
        back_button = Button(text="돌아가기", font_name=KOREAN_FONT, on_press=lambda x: self.build_standard_view(), size_hint_y=None, height=dp(40), background_color=(0,0,0,0), color=get_color_from_hex("#555555"))

        self.inner_layout.add_widget(title)
        self.inner_layout.add_widget(BoxLayout(size_hint_y=0.5))
        self.inner_layout.add_widget(instruction)
        self.inner_layout.add_widget(start_button)
        self.inner_layout.add_widget(BoxLayout(size_hint_y=0.5))
        self.inner_layout.add_widget(back_button)

    def build_conversation_view(self):
        self.inner_layout.clear_widgets()
        title = Label(text="AI와 대화하기", font_name=KOREAN_FONT, font_size='40sp', bold=True, color=get_color_from_hex("#7b509c"), size_hint_y=None, height=dp(50))
        self.scroll_view = ScrollView(size_hint_y=5)
        self.chat_grid = BoxLayout(orientation='vertical', spacing=dp(15), size_hint_y=None, padding=(dp(10), dp(10)))
        self.chat_grid.bind(minimum_height=self.chat_grid.setter('height'))
        self.scroll_view.add_widget(self.chat_grid)
        self.status_label = Label(text="대화를 시작합니다...", font_name=KOREAN_FONT, size_hint_y=0.2, color=get_color_from_hex("#333333"))
        self.end_chat_button = Button(text="대화 종료 및 일기 저장", font_name=KOREAN_FONT, font_size='20sp', size_hint_y=None, height=dp(60), on_press=self.finish_and_save_conversation, background_color=get_color_from_hex("#e780a4"), background_normal='')
        self.inner_layout.add_widget(title)
        self.inner_layout.add_widget(self.scroll_view)
        self.inner_layout.add_widget(self.status_label)
        self.inner_layout.add_widget(self.end_chat_button)

    def on_enter(self, *args):
        self.build_standard_view()

    def on_leave(self, *args):
        self.stop_event.set()
        self.stop_conversation_event.set()
        if self.background_thread:
            self.background_thread(wait_for_stop=False)
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()

    def reset_ui(self):
        if self.reset_job:
            self.reset_job.cancel()
        self.stop_event.clear()
        self.partial_results = []
        if hasattr(self, 'status_label'):
            self.status_label.text = "버튼을 눌러 녹음을 시작하세요."
        if hasattr(self, 'result_box'):
            self.result_box.text = ""
        if hasattr(self, 'record_btn'):
            self.record_btn.disabled = False
        if hasattr(self, 'stop_btn'):
            self.stop_btn.disabled = True
        if self.ai_summary_frame.parent:
            self.ai_summary_frame.parent.remove_widget(self.ai_summary_frame)

    def start_ai_conversation_sequence(self, instance):
        if not GEMINI_IS_AVAILABLE:
            speak("AI 대화 기능을 사용하려면 API 키 설정이 필요합니다.")
            return
        self.build_conversation_view()
        self.stop_conversation_event.clear()
        self.ai_conversation_history = []
        threading.Thread(target=self._ai_conversation_worker, daemon=True).start()

    @mainthread
    def add_chat_message(self, sender, text, sender_color):
        message_label = Label(text=f"[b]{sender}:[/b] {text}", font_name=KOREAN_FONT, font_size='18sp', color=sender_color, markup=True, size_hint_y=None, halign='left', valign='top')
        message_label.bind(width=lambda *x: message_label.setter('text_size')(message_label, (message_label.width, None)))
        message_label.bind(texture_size=lambda *x: message_label.setter('height')(message_label, message_label.texture_size[1]))
        self.chat_grid.add_widget(message_label)
        Clock.schedule_once(lambda dt: setattr(self.scroll_view, 'scroll_y', 0), 0.1)


    def _ai_conversation_worker(self):
        try:
            # [수정 1] AI의 역할을 '다정한 손주/손녀'로 구체화하여 말투를 더 따뜻하게 만듭니다.
            system_prompt = """
            너의 이름은 '해온'이고, 사용자님과 대화하며 그날의 일기를 만드는 것을 돕는 다정한 AI 손주 혹은 손녀같은 친근한 이웃이야.
            항상 사용자님을 존중하되, 딱딱한 존댓말보다는 "~하셨어요?", "~셨군요" 같이 친근하고 부드러운 말투를 사용해줘.
            사용자님의 답변에는 "아, 정말요?", "우와, 재밌으셨겠어요!", "그러셨구나~" 같은 긍정적인 추임새로 공감해줘.
            너의 답변은 항상 짧게(1~2문장) 유지하고, 대화가 끊기지 않도록 부드럽게 관련된 질문으로 마무리해줘.
            절대 조언하거나 가르치려 하지 말고, 오직 따뜻한 마음으로 들어주는 역할에만 집중해줘. 모든 대화는 한국어로 진행해.
            """
            model = genai.GenerativeModel('gemini-2.0-flash-001', system_instruction=system_prompt)
            chat_session = model.start_chat(history=[])

            # [수정 2] 매번 똑같은 인사를 하지 않도록, 다양한 시작 멘트를 준비하고 무작위로 선택합니다.
            greetings = [
                "안녕하세요! 오늘 하루는 어떠셨어요?",
                "안녕하세요! 오늘 뭔가 재미있는 일이라도 있으셨나요?",
                "좋은 하루 보내셨어요? 오늘 이야기도 들려주세요.",
                "안녕하세요, 해온이에요. 오늘 하루, 어떤 기억이 남으셨어요?",
                "오늘 하루도 정말 수고많았어요. 어떤 하루를 보냈는지 공유해줄래요?"
            ]
            ai_response_text = random.choice(greetings)
            
            question_count = 0
            # [설명] 대화의 길이를 여기서 조절할 수 있습니다. 6번의 질문 후 대화를 마무리합니다.
            max_questions = 5

            while not self.stop_conversation_event.is_set() and question_count < max_questions:
                self.ai_conversation_history.append({'role': 'model', 'parts': [ai_response_text]})
                self.add_chat_message('해온 AI', ai_response_text, get_color_from_hex("#7b509c"))
                speak(ai_response_text)
                
                if self.stop_conversation_event.is_set(): break
                
                user_answer = ""
                no_response_count = 0
                max_retries = 2
                
                while no_response_count < max_retries:
                    self.update_status("사용자님의 말씀을 귀 기울여 듣고 있어요...")
                    answer_attempt = self._listen_for_answer()
                    if answer_attempt:
                        user_answer = answer_attempt
                        break
                    else:
                        no_response_count += 1
                        if no_response_count < max_retries:
                            # [수정 3] 잘 못 들었을 때의 말투도 더 부드럽고 다양하게 표현합니다.
                            retry_messages = [
                                "죄송해요, 제가 잠시 한눈을 팔았나 봐요. 다시 한번 말씀해주시겠어요?",
                                "사용자님, 죄송한데 주변이 조금 시끄러웠는지 잘 못 들었어요. 한번만 더요!",
                                "죄송해요, 잘 듣지 못했어요. 조금만 더 가까이에서 말씀해주시겠어요?",
                                "사용자님의 목소리를 한번 더 듣고싶은데, 다시 한번 말씀해주시겠어요?"
                            ]
                            retry_message = random.choice(retry_messages)
                            self.update_status(retry_message)
                            speak(retry_message)
                
                if not user_answer:
                    self.update_status("응답이 없어 대화를 종료합니다.")
                    speak("응답이 없으셔서 대화를 종료할게요.")
                    time.sleep(2)
                    self.stop_conversation_event.set()
                    break

                self.add_chat_message('나', user_answer, get_color_from_hex("#333333"))
                self.ai_conversation_history.append({'role': 'user', 'parts': [user_answer]})
                
                question_count += 1
                if question_count >= max_questions:
                    # [수정 4] 대화를 마무리하는 멘트를 더 따뜻하고 감사하는 표현으로 변경합니다.
                    self.update_status("오늘 나눈 대화로 일기를 정리해 드릴게요.")
                    speak("오늘 이야기 나눠주셔서 정말 감사해요. 이 대화를 바탕으로 제가 일기를 예쁘게 정리해 드릴게요. 조금만 기다려주세요.")
                    time.sleep(2)
                    break

                self.update_status("AI가 사용자님의 말씀을 생각하고 있어요...")
                response = chat_session.send_message(user_answer)
                ai_response_text = response.text

            if len(self.ai_conversation_history) < 2:
                self.update_status("대화 내용이 없어 저장하지 않습니다.")
                speak("대화 내용이 부족하여 일기를 저장하지 않았습니다.")
                Clock.schedule_once(lambda dt: self.build_standard_view(), 3)
                return

            self.update_status("대화를 바탕으로 일기를 작성하고 있습니다...")
            summary_prompt = "지금까지 나눈 대화 전체를 바탕으로, 사용자님의 시점에서 따뜻한 느낌의 첫 사람 일기를 작성해줘. 3~5 문장 정도의 길이로, 그날 있었던 일과 감정을 부풀리지말고 잘 담아줘. 다른 설명 없이 오직 한국어 일기 내용만 작성해줘."
            summary_model = genai.GenerativeModel('gemini-2.0-flash-001')
            final_response = summary_model.generate_content(
                self.ai_conversation_history + [{'role': 'user', 'parts': [summary_prompt]}]
            )
            final_diary_entry = final_response.text.strip()
            
            self._display_final_summary_and_save(final_diary_entry)
            
        except Exception as e:
            print(f"[AI CONVERSATION ERROR] {e}")
            self.update_status("오류가 발생했습니다. 다시 시도해주세요.")
            speak("죄송합니다. 대화 중 오류가 발생했어요.")
            Clock.schedule_once(lambda dt: self.build_standard_view(), 3)
    
    def _listen_for_answer(self):
        with self.mic as source:
            try:
                self.recognizer.adjust_for_ambient_noise(source, duration=0.5)
                audio = self.recognizer.listen(source, timeout=7, phrase_time_limit=15)
                return self.recognizer.recognize_google(audio, language='ko-KR')
            except sr.WaitTimeoutError:
                print("Listening timed out while waiting for phrase to start")
                return ""
            except sr.UnknownValueError:
                print("Could not understand audio")
                return ""
            except Exception as e:
                print(f"Listening error: {e}")
                return ""

    def finish_and_save_conversation(self, instance):
        self.update_status("대화를 종료하고 있습니다...")
        self.end_chat_button.disabled = True
        self.stop_conversation_event.set()

    @mainthread
    def _display_final_summary_and_save(self, summary_text):
        self.inner_layout.clear_widgets()
        title = Label(text="AI 일기 요약", font_name=KOREAN_FONT, font_size='40sp', bold=True, color=get_color_from_hex("#7b509c"), size_hint_y=None, height=dp(50))
        summary_scroll = ScrollView(size_hint_y=1)
        summary_label = Label(text=summary_text, font_name=KOREAN_FONT, font_size='18sp', color=get_color_from_hex("#333333"), size_hint_y=None, halign='left', valign='top', padding=(dp(10), dp(10)))
        summary_label.bind(width=lambda *x: summary_label.setter('text_size')(summary_label, (summary_label.width, None)))
        summary_label.bind(texture_size=lambda *x: summary_label.setter('height')(summary_label, summary_label.texture_size[1]))
        summary_scroll.add_widget(summary_label)
        back_button = Button(text="돌아가기", font_name=KOREAN_FONT, font_size='20sp', size_hint_y=None, height=dp(60), on_press=lambda x: self.build_standard_view(), background_color=get_color_from_hex("#7b509c"), background_normal='')
        self.inner_layout.add_widget(title)
        self.inner_layout.add_widget(summary_scroll)
        self.inner_layout.add_widget(back_button)
        threading.Thread(target=self._save_and_speak_summary, args=(summary_text,), daemon=True).start()

    def _save_and_speak_summary(self, text_content):
        now = datetime.datetime.now()
        filename = f"AI대화일기_{now.strftime('%y%m%d_%H%M')}.txt"
        path = os.path.join(DIARY_DIR, filename)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text_content)
        print(f"저장 완료: {filename}")
        speak("일기가 저장되었습니다. 작성된 내용을 읽어드릴게요.")
        time.sleep(1)
        speak(text_content)
        
    
    @mainthread
    def update_status(self, text):
        if hasattr(self, 'status_label') and self.status_label:
            self.status_label.text = text
    
    def update_rect(self, instance, value):
        self.bg_rect.pos = instance.pos
        self.bg_rect.size = instance.size

    def update_card_rect(self, instance, value):
        self.card_rect.pos = instance.pos
        self.card_rect.size = instance.size
        
    def update_status_bg_rect(self, instance, value):
        self.status_bg_rect.pos = instance.pos
        self.status_bg_rect.size = instance.size

    def update_result_box_border(self, instance, value):
        self.result_box_border.rounded_rectangle = (instance.x, instance.y, instance.width, instance.height, dp(15))
        
    def _display_ai_summary(self, summary_text):
        self.ai_summary_label.text = summary_text
        if not self.ai_summary_frame.parent:
            self.inner_layout.add_widget(self.ai_summary_frame, index=2)

    def update_textbox(self, text):
        self.result_box.text += text

    def _background_callback(self, recognizer, audio):
        if self.stop_event.is_set():
            return
        try:
            text = recognizer.recognize_google(audio, language="ko-KR")
            self.partial_results.append(text)
            Clock.schedule_once(lambda dt: self.update_textbox(f"{text} "))
        except sr.UnknownValueError:
            pass
        except Exception as e:
            print(f"[인식 오류] {e}")

    def start_recording_thread(self, instance):
        threading.Thread(target=self._start_recording_worker, daemon=True).start()

    def _start_recording_worker(self):
        self.reset_ui()
        Clock.schedule_once(lambda dt: setattr(self.status_label, 'text', "마이크 보정 중..."))
        with self.mic as source:
            self.recognizer.adjust_for_ambient_noise(source, duration=1)
        speak("음성일기를 시작합니다. 끝나면 중지 버튼을 눌러 주세요.")
        Clock.schedule_once(lambda dt: setattr(self.record_btn, 'disabled', True))
        Clock.schedule_once(lambda dt: setattr(self.stop_btn, 'disabled', False))
        Clock.schedule_once(lambda dt: setattr(self.status_label, 'text', "녹음 중입니다..."))
        self.background_thread = self.recognizer.listen_in_background(
            self.mic, self._background_callback, phrase_time_limit=5
        )

    def stop_and_save_thread(self, instance):
        threading.Thread(target=self._stop_and_save_worker, daemon=True).start()
    
    def _stop_and_save_worker(self):
        self.stop_event.set()
        if self.background_thread:
            self.background_thread(wait_for_stop=False)
        Clock.schedule_once(lambda dt: setattr(self.status_label, 'text', "녹음 중지됨. 내용을 정리 중입니다..."))
        full_text = " ".join(self.partial_results).strip()

        if not full_text:
            Clock.schedule_once(lambda dt: setattr(self.status_label, 'text', "인식된 내용이 없습니다."))
            speak("음성을 인식하지 못했습니다.")
            self.reset_job = Clock.schedule_once(lambda dt: self.reset_ui(), 5)
            return

        Clock.schedule_once(lambda dt: setattr(self.status_label, 'text', "AI가 일기를 요약 중입니다..."))
        summary = get_diary_summary(full_text)
        Clock.schedule_once(lambda dt: self._display_ai_summary(summary))
        now = datetime.datetime.now()
        filename = f"음성일기_{now.strftime('%y%m%d_%H%M')}.txt"
        path = os.path.join(DIARY_DIR, filename)
        with open(path, "w", encoding="utf-8") as f:
            f.write("--- 일기 원문 ---\n")
            f.write(full_text)
            f.write("\n\n--- AI의 하루 정리 ---\n")
            f.write(summary)
        Clock.schedule_once(lambda dt: setattr(self.status_label, 'text', f"저장 및 요약 완료: {filename}"))
        Clock.schedule_once(lambda dt: speak(summary), 0.5)
        self.reset_job = Clock.schedule_once(lambda dt: self.reset_ui(), 30)