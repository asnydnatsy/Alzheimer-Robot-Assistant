import threading
import time
import datetime
import os
import json
import random
from functools import partial
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
from kivy.uix.tabbedpanel import TabbedPanel, TabbedPanelItem
from kivy.clock import Clock, mainthread
from kivy.metrics import dp
from kivy.utils import get_color_from_hex
from kivy.graphics import Color, Rectangle
from kivy.uix.anchorlayout import AnchorLayout
import pygame
import speech_recognition as sr
from gtts import gTTS
import google.generativeai as genai
from common_widget import BaseScreen, KOREAN_FONT, ImageButton

try:
    GOOGLE_API_KEY = os.getenv('GOOGLE_API_KEY')
    if not GOOGLE_API_KEY:
        raise ValueError("GOOGLE_API_KEY not found. Please set it in your system environment variables.")
    genai.configure(api_key=GOOGLE_API_KEY)
    print("Google AI (Gemini) configured successfully for MMSE test.")
    GEMINI_IS_AVAILABLE = True
except Exception as e:
    print(f"[AI CONFIG ERROR] {e}")
    print("Warning: Gemini AI is not available. The test will use default questions.")
    GEMINI_IS_AVAILABLE = False

BG_COLOR = get_color_from_hex("#F0EAF8")
FRAME_COLOR = get_color_from_hex("#FFFFFF")
TEXT_COLOR = get_color_from_hex("#4C3F63")
ACCENT_COLOR = get_color_from_hex("#D4CCE8")
BUTTON_FONT = {'font_name': KOREAN_FONT, 'font_size': '18sp'}

SKIP_NAME_STEP = True

DIAGNOSIS_COLORS = {
    "정상": "388E3C",
    "주의": "FBC02D",
    "위험": "F57C00",
    "고위험": "D32F2F",
    "판단 불가": "616161"
}

def get_diagnosis(wrong_answers, max_score):
    if max_score == 0:
        return "판단 불가"
    error_rate = wrong_answers / max_score
    if error_rate < 0.25:
        return "정상"
    elif error_rate < 0.4:
        return "주의"
    elif error_rate < 0.6:
        return "위험"
    else:
        return "고위험"

def speak(text):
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

def get_ai_test_materials():
    """Calls Gemini to get test materials with robust JSON parsing."""
    if not GEMINI_IS_AVAILABLE: return None
    
    model = genai.GenerativeModel('gemini-2.0-flash-001', generation_config={"temperature": 0.9})
    prompt = """
    한국어 인지기능 검사(MMSE)에 사용할 문항을 생성해줘. 매번 새롭고 다양한 결과를 제공해야 해.
    응답은 반드시 아래 JSON 형식만 포함해야 하며, 다른 설명이나 텍스트를 절대로 추가하지 마.

    - "words" 키에는 기억력 테스트에 사용할, 서로 연관성이 없는 3개의 구체적인 한국어 명사를 배열로 넣어줘.
    - "sentence" 키에는 따라 말하기 테스트에 사용할, 7~10음절 길이의 간단하고 발음하기 쉬운 한국어 문장을 넣어줘.
    
    The response MUST be ONLY the JSON object inside a '```json' markdown block.
    
    Example response format:
    ```json
    {
        "words": ["냉장고", "가로등", "코뿔소"],
        "sentence": "저녁 노을이 아름답게 물든다"
    }
    ```
    """
    try:
        print("Requesting test materials from Gemini AI...")
        response = model.generate_content(prompt)
        response_text = response.text
        print(f"--- Full Response from AI ---\n{response_text}\n-----------------------------")

        json_string = ""
        if '```json' in response_text:
            start_index = response_text.find('```json') + len('```json')
            end_index = response_text.rfind('```')
            if end_index > start_index:
                json_string = response_text[start_index:end_index].strip()
        else:
            start_index = response_text.find('{')
            end_index = response_text.rfind('}')
            if start_index != -1 and end_index != -1 and end_index > start_index:
                json_string = response_text[start_index:end_index + 1].strip()

        if not json_string:
            print("[Gemini AI Error] No JSON object could be extracted from the response.")
            return None

        materials = json.loads(json_string)
        
        if 'words' in materials and 'sentence' in materials and isinstance(materials['words'], list) and len(materials['words']) == 3:
            print(f"AI generated materials successfully parsed: {materials}")
            return materials
        else:
            print("[Gemini AI Error] AI response was malformed or incomplete after parsing.")
            return None
            
    except json.JSONDecodeError as e:
        print(f"[Gemini AI Error] Failed to parse JSON: {e}. The extracted string that caused the error was:\n---\n{json_string}\n---")
        return None
    except Exception as e:
        print(f"[Gemini AI Error] An unexpected error occurred during the AI call: {e}")
        return None

class MmseScreen(BaseScreen):
    def __init__(self, **kwargs):
        super().__init__(screen_title="문진표", **kwargs)
        with self.canvas.before:
            Color(rgb=get_color_from_hex("#FFFFFF"))
            self.bg_rect = Rectangle(size=self.size, pos=self.pos)
            self.bind(pos=self.update_rect, size=self.update_rect)
        if not pygame.mixer.get_init():
            pygame.mixer.init()
        self.recognizer = sr.Recognizer()
        self.recognizer.energy_threshold = 300
        self.recognizer.dynamic_energy_threshold = True
        self.recognizer.pause_threshold = 0.8
        self.stop_test = threading.Event()
        self.user_name = "사용자"
        self.test_thread = None
        self.view_switcher = BoxLayout(orientation='vertical', padding=dp(20), spacing=dp(20))
        self.content_area.add_widget(self.view_switcher)

    def update_rect(self, instance, value):
        self.bg_rect.pos = instance.pos
        self.bg_rect.size = instance.size

    def on_enter(self, *args):
        self.stop_test.clear()
        if not pygame.mixer.get_init():
            pygame.mixer.init()
        self.show_warning_popup()

    def on_leave(self, *args):
        self.stop_test.set()
        if self.test_thread and self.test_thread.is_alive():
            try:
                self.test_thread.join(timeout=0.5)
            except Exception as e:
                print(f"Error joining test thread: {e}")
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()

    def show_warning_popup(self, *args):
        content = BoxLayout(orientation='vertical', padding=dp(20), spacing=dp(10))
        msg = "AI가 제공하는 결과는 참고용입니다.\n정확한 진단은 의사와 상담하세요."
        content.add_widget(Label(text=msg, font_name=KOREAN_FONT, font_size='20sp'))
        ok_button = Button(text="확인", size_hint_y=None, height=dp(50), **BUTTON_FONT)
        content.add_widget(ok_button)
        popup = Popup(title=' ', content=content, size_hint=(None, None), size=(dp(500), dp(220)))
        ok_button.bind(on_release=popup.dismiss)

        # 🟡 이름 인식 단계 스킵 제어
        if SKIP_NAME_STEP:
            popup.bind(on_dismiss=lambda *_: self.show_test_view())
        else:
            popup.bind(on_dismiss=self.show_name_input_view)

        popup.open()


    def show_name_input_view(self, *args):
        self.view_switcher.clear_widgets()
        self.prompt_label = Label(text="검사를 시작하기 전에,\n음성으로 성함을 알려주세요.", font_name=KOREAN_FONT, font_size='25sp', bold=True, color=TEXT_COLOR, halign='center')
        self.status_label = Label(text="", font_name=KOREAN_FONT, font_size='18sp', color=TEXT_COLOR)
        name_button = Button(text="이름 말하기", size_hint=(None, None), size=(dp(300), dp(60)), pos_hint={'center_x': 0.5}, background_color=ACCENT_COLOR, **BUTTON_FONT)
        name_button.bind(on_release=self.start_listening_for_name)
        self.view_switcher.add_widget(BoxLayout(size_hint_y=2))
        self.view_switcher.add_widget(self.prompt_label)
        self.view_switcher.add_widget(self.status_label)
        self.view_switcher.add_widget(name_button)
        self.view_switcher.add_widget(BoxLayout(size_hint_y=5))

    def show_test_view(self):
        self.view_switcher.clear_widgets()
        self.view_switcher.add_widget(BoxLayout(size_hint_y=0.5)) 

        self.question_label = Label(text=f"{self.user_name}님, 안녕하세요.\n이 검사는 인지기능을 평가하기 위한 간단한 질문들로 구성되어 있습니다.\n\n준비가 되셨으면 아래 '검사 시작' 버튼을 눌러주세요.",
                                    font_name=KOREAN_FONT, font_size='25sp', bold=True, color=TEXT_COLOR, halign='center', valign='middle', size_hint_y=4)
        self.view_switcher.add_widget(self.question_label)
        status_layout = BoxLayout(orientation='vertical', size_hint_y=5) # Reduced size_hint_y
        self.status_label = Label(text="대기 중...", font_name=KOREAN_FONT, font_size='18sp', color=TEXT_COLOR)
        status_layout.add_widget(self.status_label)
        self.view_switcher.add_widget(status_layout)
        button_layout = BoxLayout(size_hint=(0.5, None), height=dp(60), pos_hint={'center_x': 0.5}, spacing=dp(20))
        self.start_btn = Button(text="검사 시작", on_release=self.initiate_test_sequence, background_color=ACCENT_COLOR, **BUTTON_FONT)
        self.stop_btn = Button(text="중단하기", on_release=self.stop_test_now, background_color=get_color_from_hex("#D35454"), **BUTTON_FONT)
        button_layout.add_widget(self.start_btn)
        self.view_switcher.add_widget(button_layout)
        self.view_switcher.add_widget(BoxLayout(size_hint_y=9))

    @mainthread
    def show_results_view(self, results_data):
        self.view_switcher.clear_widgets()
        user_name, total_correct, total_wrong, max_score, diagnosis, answered_list, is_interim = results_data
        self.view_switcher.add_widget(BoxLayout(size_hint_y=0.2)) 
        title_text = f"{user_name}님의 {'중간' if is_interim else '상세'} 검사 결과"
        self.view_switcher.add_widget(Label(text=title_text, font_name=KOREAN_FONT, size_hint_y=None, height=dp(50), font_size='28sp', bold=True, color=TEXT_COLOR))
        
        diagnosis_color_hex = DIAGNOSIS_COLORS.get(diagnosis, "616161")
        
        diagnosis_label = Label(
            text=f"[b]{diagnosis}[/b]",
            font_name=KOREAN_FONT,
            font_size='36sp',
            markup=True,
            color=get_color_from_hex(diagnosis_color_hex),
            size_hint_y=None,
            height=dp(80),
            halign='center'
        )
        self.view_switcher.add_widget(diagnosis_label)

        score_summary_text = f"총점: {max_score}점  |  정답: {total_correct}점  |  오답: {total_wrong}점"
        summary_label = Label(
            text=score_summary_text,
            font_name=KOREAN_FONT,
            size_hint_y=None,
            height=dp(40),
            font_size='20sp'
        )
        self.view_switcher.add_widget(summary_label)
        self.view_switcher.add_widget(BoxLayout(size_hint_y=0.1)) # Spacer
        retry_btn = Button(text="다시하기", size_hint=(None, None), size=(dp(180), dp(50)), pos_hint={'center_x': 0.5}, **BUTTON_FONT)
        retry_btn.bind(on_release=self.on_enter)
        self.view_switcher.add_widget(retry_btn)
        self.view_switcher.add_widget(BoxLayout(size_hint_y=0.1)) # Spacer
        tab_panel = TabbedPanel(do_default_tab=False, tab_pos='top_left', size_hint_y=5)
        
        incorrect_tab = TabbedPanelItem(text=f"오답 목록 ({total_wrong}개)", font_name=KOREAN_FONT)
        incorrect_anchor = AnchorLayout(anchor_x='center')
        incorrect_scroll = ScrollView(size_hint_x=0.9)
        incorrect_grid = GridLayout(cols=1, spacing=dp(15), size_hint_y=None, padding=(dp(10), dp(10)))
        incorrect_grid.bind(minimum_height=incorrect_grid.setter('height'))
  
        correct_tab = TabbedPanelItem(text=f"정답 목록 ({total_correct}개)", font_name=KOREAN_FONT)
        correct_anchor = AnchorLayout(anchor_x='center')
        correct_scroll = ScrollView(size_hint_x=0.9) 
        correct_grid = GridLayout(cols=1, spacing=dp(15), size_hint_y=None, padding=(dp(10), dp(10)))
        correct_grid.bind(minimum_height=correct_grid.setter('height'))
        
        for q_text, user_ans, result, correct_ans in answered_list:
            correct_ans_str = ", ".join(correct_ans) if isinstance(correct_ans, list) else str(correct_ans)
            entry_text = f"[b]Q:[/b] {q_text}\n→ 내 답변: {user_ans if user_ans else '응답 없음'}"
            
            if result == "오답":
                entry_text += f"\n[color=388E3C]정답 예시: {correct_ans_str}[/color]"
                label = Label(text=entry_text, markup=True, font_name=KOREAN_FONT, font_size='16sp',
                              size_hint_y=None, height=70, color=get_color_from_hex("#D32F2F"), halign='left', valign='center', padding=(dp(10), dp(10)))
                label.bind(width=lambda instance, value: setattr(instance, 'text_size', (value, None)))
                label.bind(texture_size=lambda instance, value: setattr(instance, 'height', value[1]))
                incorrect_grid.add_widget(label)
            else:
                label = Label(text=entry_text, markup=True, font_name=KOREAN_FONT, font_size='16sp',
                              size_hint_y=None,height=70, halign='left', valign='center', padding=(dp(10), dp(10)))
                label.bind(width=lambda instance, value: setattr(instance, 'text_size', (value, None)))
                label.bind(texture_size=lambda instance, value: setattr(instance, 'height', value[1]))
                correct_grid.add_widget(label)

        incorrect_scroll.add_widget(incorrect_grid)
        incorrect_anchor.add_widget(incorrect_scroll)
        incorrect_tab.add_widget(incorrect_anchor)
        
        correct_scroll.add_widget(correct_grid)
        correct_anchor.add_widget(correct_scroll)
        correct_tab.add_widget(correct_anchor)

        tab_panel.add_widget(incorrect_tab)
        tab_panel.add_widget(correct_tab)
        
        self.view_switcher.add_widget(tab_panel)
        self.view_switcher.add_widget(BoxLayout(size_hint_y=1))

    def start_listening_for_name(self, instance):
        instance.disabled = True
        self.update_status_on_main_thread("마이크를 준비하고 있습니다...")
        threading.Thread(target=self._listen_for_name_worker, daemon=True).start()

    def _listen_for_name_worker(self):
        user_name_detected = ""
        try:
            with sr.Microphone() as source:
                self.recognizer.adjust_for_ambient_noise(source, duration=1)
                self.update_prompt_on_main_thread("듣고 있습니다...")
                speak("성함을 말씀해주세요.")
                audio = self.recognizer.listen(source, timeout=5, phrase_time_limit=7)
                user_name_detected = self.recognizer.recognize_google(audio, language='ko-KR')
        except sr.UnknownValueError:
            self.update_status_on_main_thread("음성을 인식하지 못해 기본 이름으로 설정합니다.")
        except sr.WaitTimeoutError:
            self.update_status_on_main_thread("시간이 초과되어 기본 이름으로 설정합니다.")
        except OSError:
            self.update_prompt_on_main_thread("오류: 마이크를 찾을 수 없습니다.")
            speak("마이크를 찾을 수 없습니다. 연결 상태를 확인해주세요.")
            time.sleep(4)
            self.go_back_home()
            return
        except Exception as e:
            print(f"Name listening error: {e}")
            self.update_status_on_main_thread("알 수 없는 오류 발생")
        self.user_name = user_name_detected if user_name_detected else "사용자"
        Clock.schedule_once(self._proceed_after_name)

    @mainthread
    def _proceed_after_name(self, dt):
        self.update_prompt_on_main_thread(f"인식된 이름: {self.user_name}님")
        speak(f"{self.user_name}님, 잠시 후 검사를 시작합니다.")
        Clock.schedule_once(lambda dt: self.show_test_view(), 3)

    @mainthread
    def update_prompt_on_main_thread(self, text):
        if hasattr(self, 'prompt_label'):
            self.prompt_label.text = text

    def initiate_test_sequence(self, instance):
        instance.disabled = True
        self.update_status_on_main_thread("AI가 검사 문항을 생성 중입니다...")
        threading.Thread(target=self._fetch_ai_materials_worker, daemon=True).start()

    def _fetch_ai_materials_worker(self):
        ai_materials = get_ai_test_materials()
        Clock.schedule_once(lambda dt: self._on_ai_materials_fetched(ai_materials))

    @mainthread
    def _on_ai_materials_fetched(self, ai_materials):
        button_container = self.start_btn.parent
        if button_container:
            if self.start_btn in button_container.children:
                button_container.remove_widget(self.start_btn)
            if self.stop_btn not in button_container.children:
                button_container.add_widget(self.stop_btn)
        self.test_thread = threading.Thread(
            target=self._run_test_worker,
            args=(ai_materials,),
            daemon=True
        )
        self.test_thread.start()

    def stop_test_now(self, instance):
        button_container = instance.parent
        if not button_container:
            return
        self.stop_test.set()
        self.update_status_on_main_thread("검사를 중단했습니다.")
        if instance in button_container.children:
            button_container.remove_widget(instance)
        if self.start_btn not in button_container.children:
            button_container.add_widget(self.start_btn)
        self.start_btn.disabled = False

    def _run_test_worker(self, ai_materials):
        try:
            if ai_materials:
                selected_words, repetition_sentence = ai_materials['words'], ai_materials['sentence']
                self.update_status_on_main_thread("AI 문항으로 검사를 시작합니다.")
            else:
                self.update_status_on_main_thread("AI 문항 생성 실패, 기본 문항으로 시작합니다.")
                time.sleep(1)
                selected_words = random.sample(["비행기", "연필", "시계", "강아지", "의자"], 3)
                repetition_sentence = "동양미래엑스포"

            today = datetime.datetime.now()
            test_questions = [
                {'q': '올해는 몇 년도입니까?', 'a': str(today.year), 'points': 1},
                {'q': '지금은 몇 월입니까?', 'a': str(today.month), 'points': 1},
                {'q': '오늘은 무슨 요일입니까?', 'a': ["월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일"][today.weekday()], 'points': 1},
                {'q': '지금은 무슨 계절입니까?', 'a': "봄" if today.month in [3, 4, 5] else "여름" if today.month in [6, 7, 8] else "가을" if today.month in [9, 10, 11] else "겨울", 'points': 1},
                {'q': f'{self.user_name}님께서 지금 계신 국가는 어디입니까?', 'a': ['대한민국', '코리아', '한국', '남한'], 'points': 1},
                {'q': f"제가 세 가지 단어 '{', '.join(selected_words)}'를 말씀드리겠습니다. 잘 듣고 따라해 주세요.", 'display_q': '제가 세 가지 단어를 말씀드리겠습니다.\n잘 듣고 따라해 주세요.', 'speak_q': f"제가 세 가지 단어를 말씀드리겠습니다. 잘 듣고 따라해 주세요. {', '.join(selected_words)}", 'a': selected_words, 'type': 'memory_register', 'points': 1},
                {'q': '100에서 7을 빼면 얼마입니까?', 'a': '93', 'points': 1},
                {'q': '93에서 7을 또 빼면 얼마입니까?', 'a': '86', 'points': 1},
                {'q': '아까 제가 말씀드렸던 세 가지 단어를 다시 말해보세요.', 'a': selected_words, 'type': 'memory_recall', 'points': 3},
                {'q': f"제가 말하는 문장 '{repetition_sentence}'을(를) 똑같이 따라해 주세요.", 'display_q': '제가 말하는 문장을 똑같이 따라해 주세요.', 'speak_q': f"제가 말하는 문장을 똑같이 따라해 주세요. {repetition_sentence}", 'a': repetition_sentence.replace(" ", ""), 'points': 1},
                {'q': '옷은 왜 빨아서 입어야 할까요?', 'a': ['깨끗', '더러워', '청결', '위생', '냄새', '병균', '세균', '땀'], 'points': 1},
                {'q': '길에서 남의 주민등록증을 주웠을 때, 어떻게 주인에게 돌려줄 수 있을까요?', 'a': ['경찰', '우체통', '우체국', '주민센터', '파출소', '분실물센터'], 'points': 1},
            ]
            total_correct, total_wrong, max_score, answered = 0, 0, 0, []
            with sr.Microphone() as source:
                self.update_status_on_main_thread("마이크 설정 중...")
                self.recognizer.adjust_for_ambient_noise(source, duration=2)
                for q in test_questions:
                    if self.stop_test.is_set(): break
                    self.update_question_on_main_thread(q.get('display_q', q['q']))
                    speak(q.get('speak_q', q['q']))
                    if self.stop_test.is_set(): break
                    self.update_status_on_main_thread("듣고 있습니다...")
                    answer = self.listen_from_source(source)
                    if self.stop_test.is_set(): break
                    self.update_status_on_main_thread(f"사용자 답변: {answer if answer else '응답 없음'}")
                    time.sleep(2)
                    is_correct = False
                    normalized_answer = answer.replace(" ", "") if answer else ""
                    points_for_q = q.get('points', 1)
                    if q.get('type') == 'memory_recall':
                        correct_words_count = sum(1 for word in q['a'] if word in normalized_answer)
                        total_correct += correct_words_count
                        total_wrong += len(q['a']) - correct_words_count
                        is_correct = (correct_words_count == len(q['a']))
                    else:
                        correct_flag = False
                        if isinstance(q['a'], str) and q['a'] in normalized_answer: correct_flag = True
                        elif isinstance(q['a'], list) and any(kw.replace(" ", "") in normalized_answer for kw in q['a']): correct_flag = True
                        if correct_flag:
                            total_correct += points_for_q
                            is_correct = True
                        else:
                            total_wrong += points_for_q
                    max_score += points_for_q
                    answered.append((q['q'], answer, "정답" if is_correct else "오답", q['a']))
                    self.update_status_on_main_thread("기록되었습니다.")
                    time.sleep(1.5)
        except OSError:
            self.update_question_on_main_thread("오류 발생")
            self.update_status_on_main_thread("마이크를 찾을 수 없습니다.\n잠시 후 메인 화면으로 돌아갑니다.")
            speak("마이크를 찾을 수 없습니다. 연결 상태를 확인해주세요.")
            time.sleep(4)
            self.go_back_home()
            return
        except Exception as e:
            print(f"An error occurred in the test worker: {e}")
            self.update_question_on_main_thread("알 수 없는 오류 발생")
            self.update_status_on_main_thread("오류가 발생하여 검사를 중단합니다.")
            speak("알 수 없는 오류가 발생했습니다.")
            self.stop_test.set()

        was_stopped = self.stop_test.is_set()
        
        diagnosis = get_diagnosis(total_wrong, max_score)
        if max_score == 0:
            total_correct = 0

        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        os.makedirs("MESD_result", exist_ok=True)
        result_filename = os.path.join("MESD_result", f"result_{self.user_name}_{timestamp}.txt")
        with open(result_filename, 'w', encoding='utf-8') as f:
            f.write(f"[{self.user_name}님의 MMSE-K 검사 결과 ({'중단됨' if was_stopped else '완료'})]\n")
            f.write(f"총점: {max_score}, 정답: {total_correct}, 오답: {total_wrong}, 진단: {diagnosis}\n\n[상세 내역]\n")
            for q_text, user_ans, result, correct_ans in answered:
                f.write(f"Q: {q_text}\n")
                f.write(f"A: {user_ans if user_ans else '응답 없음'} ({result})\n\n")
        
        results_data = (self.user_name, total_correct, total_wrong, max_score, diagnosis, answered, was_stopped)
        Clock.schedule_once(lambda dt: self.show_results_view(results_data))

    def listen_from_source(self, source):
        try:
            audio = self.recognizer.listen(source, timeout=5, phrase_time_limit=7)
            return self.recognizer.recognize_google(audio, language='ko-KR')
        except (sr.UnknownValueError, sr.RequestError, sr.WaitTimeoutError) as e:
            print(f"Listening error: {e}")
            return ""

    def update_status_on_main_thread(self, text):
        Clock.schedule_once(partial(self._update_status, text))

    def update_question_on_main_thread(self, text):
        if hasattr(self, 'question_label'):
            Clock.schedule_once(lambda dt: setattr(self.question_label, 'text', text))

    @mainthread
    def _update_status(self, text, *args):
        if hasattr(self, 'status_label'):
            self.status_label.text = text
