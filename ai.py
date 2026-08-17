import io
import re
import time
import base64
import signal
import threading
import traceback
import numpy as np

from groq import Groq, RateLimitError as GroqRateLimitError
from openai import OpenAI, RateLimitError as OpenAIRateLimitError
from google import genai

from config import (
    AI_PROVIDERS, GROQ_API_KEY, WHISPER_MODEL,
    SAMPLE_RATE, QUESTION_WORDS, SYSTEM_PROMPT
)


def _is_rate_limit(err):
    err_str = str(err).lower()
    return ("rate limit" in err_str or "rate_limit" in err_str
            or "429" in err_str or "too many requests" in err_str
            or "quota" in err_str or "resource_exhausted" in err_str
            or "overloaded" in err_str or "capacity" in err_str
            or "limit reached" in err_str
            or "503" in err_str or "queue is full" in err_str
            or "server busy" in err_str or "overloaded with requests" in err_str)


def _parse_retry_after(error_msg):
    m = re.search(r'Please try again in (\d+)m([\d.]+)s', str(error_msg))
    if m:
        return int(m.group(1)) * 60 + float(m.group(2))
    m = re.search(r'Please try again in ([\d.]+)s', str(error_msg))
    if m:
        return float(m.group(1))
    m = re.search(r'retry after (\d+)', str(error_msg).lower())
    if m:
        return float(m.group(1))
    return 30


def _is_permanent(err):
    s = str(err).lower()
    return ("exceeded your current quota" in s
            or "resource_exhausted" in s
            or "quota exhaustive" in s
            or "no valid" in s and "key" in s
            or "invalid api key" in s
            or "authentication_error" in s)


class _ProviderClient:
    def __init__(self, cfg):
        self.type = cfg["type"]
        self.api_key = cfg["api_key"]
        self.chat_model = cfg["chat_model"]
        self.vision_model = cfg["vision_model"]
        self.client = None

        if self.type == "groq":
            self.client = Groq(api_key=self.api_key, timeout=60.0, max_retries=1)
        elif self.type == "openai":
            self.client = OpenAI(api_key=self.api_key, timeout=60.0, max_retries=1)
        elif self.type == "gemini":
            self.client = genai.Client(api_key=self.api_key)


class MeetingAI:
    def __init__(self):
        if not AI_PROVIDERS:
            raise ValueError(
                "No API keys configured. Set GROQ_API_KEY, "
                "OPENAI_API_KEY, or GEMINI_API_KEY in .env"
            )

        self._providers = [_ProviderClient(cfg) for cfg in AI_PROVIDERS]
        self._index = 0
        self._dead = [False] * len(self._providers)
        self._lock = threading.Lock()

        self.transcript = []
        self.conversation_history = []
        self.last_auto_answered_q = ""
        self.resume_text = ""
        self.jd_text = ""
        self.profile_text = ""
        self.code_context = ""

    def _current(self):
        with self._lock:
            if self._dead[self._index]:
                for i in range(len(self._providers)):
                    self._index = (self._index + 1) % len(self._providers)
                    if not self._dead[self._index]:
                        break
            return self._providers[self._index]

    def _kill(self):
        with self._lock:
            self._dead[self._index] = True
            start = self._index
            for _ in range(len(self._providers)):
                self._index = (self._index + 1) % len(self._providers)
                if not self._dead[self._index]:
                    break
            p = self._providers[self._index]
            print(f"Switched to {p.type.upper()} (#{self._index + 1}/{len(self._providers)})")
            return p

    def _active_count(self):
        with self._lock:
            return sum(1 for d in self._dead if not d)

    def _rotate(self):
        with self._lock:
            start = self._index
            for _ in range(len(self._providers)):
                self._index = (self._index + 1) % len(self._providers)
                if not self._dead[self._index]:
                    break
        p = self._providers[self._index]
        print(f"Switched to {p.type.upper()} (#{self._index + 1}/{len(self._providers)})")
        return self._providers[self._index]

    def set_resume(self, text):
        self.resume_text = text[:1500]
        print(f"Resume loaded: {len(self.resume_text)} chars")

    def set_jd(self, text):
        self.jd_text = text[:1500]
        print(f"JD loaded: {len(self.jd_text)} chars")

    def set_profile(self, text):
        self.profile_text = text[:200]

    def set_code_context(self, text):
        self.code_context = text[:1500]

    def transcribe_audio(self, audio_data: np.ndarray) -> str:
        buffer = io.BytesIO()
        import soundfile as sf

        audio_data = audio_data.flatten()
        max_val = np.abs(audio_data).max()
        if max_val > 0:
            audio_data = audio_data / max_val * 0.9

        sf.write(buffer, audio_data, SAMPLE_RATE, format='wav')
        buffer.seek(0)

        tried = 0
        total = len(self._providers)

        while tried < total:
            tried += 1
            provider = self._current()

            if provider.type == "gemini":
                self._rotate()
                continue

            try:
                buffer.seek(0)
                audio_bytes = buffer.read()

                if provider.type == "groq":
                    response = provider.client.audio.transcriptions.create(
                        file=("audio.wav", audio_bytes),
                        model=WHISPER_MODEL,
                        response_format="text",
                        language="en"
                    )
                else:
                    response = provider.client.audio.transcriptions.create(
                        file=("audio.wav", audio_bytes),
                        model="whisper-1",
                        response_format="text",
                        language="en"
                    )

                if response and response.strip():
                    return response.strip()
                return ""

            except Exception as e:
                if _is_permanent(e):
                    print(f"{provider.type.upper()} permanently exhausted - excluded.")
                    if self._active_count() > 1:
                        self._kill()
                        time.sleep(1)
                        continue
                    print(f"Only one working provider left ({provider.type.upper()}), keeping it. Will wait for it to recover.")
                    time.sleep(20)
                    continue
                elif _is_rate_limit(e):
                    retry_after = _parse_retry_after(e)
                    print(f"Rate limited on {provider.type.upper()}.")
                    if tried < total:
                        self._rotate()
                        time.sleep(1)
                    else:
                        print(f"All providers rate limited. Waiting {retry_after:.0f}s...")
                        time.sleep(retry_after)
                        return ""
                else:
                    print(f"Transcription error on {provider.type.upper()}: {e}")
                    if tried < total:
                        self._rotate()
                        time.sleep(1)
                    else:
                        return ""

        return ""

    def add_to_transcript(self, text: str):
        with self._lock:
            if text:
                timestamp = time.strftime("%H:%M:%S")
                entry = f"[{timestamp}] {text}"
                self.transcript.append(entry)
                print(f"Transcript: {text}")

    def get_transcript_text(self) -> str:
        return "\n".join(self.transcript[-200:])

    def is_question(self, text: str) -> bool:
        text = text.strip()
        if not text or len(text) < 5:
            return False
        if text.rstrip().endswith("?"):
            return True
        words = text.split()
        if not words:
            return False
        first = words[0].lower().strip(",.!?")
        if first in QUESTION_WORDS:
            return True
        if text.lower().startswith("tell me") or text.lower().startswith("can you"):
            return True
        lowered = text.lower()
        code_keywords = ["write a", "write the", "implement ", "create a", "create the",
                         "build a", "build the", "code a", "code the", "solve this",
                         "solve the", "solve a", "fix the", "fix this", "debug the",
                         "debug this", "optimize the", "optimize this",
                         "explain", "describe", "define", "what is", "what are",
                         "how do", "how does", "why do", "why is"]
        for kw in code_keywords:
            if lowered.startswith(kw):
                return True
        return False

    def _gemini_convert_messages(self, messages):
        contents = []
        for msg in messages:
            if msg["role"] == "system":
                continue
            role = "model" if msg["role"] == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": msg["content"]}]})
        return contents

    def ask_question_stream(self, question: str):
        resume = self.resume_text if self.resume_text else "Not provided"
        jd = self.jd_text if self.jd_text else "Not provided"
        profile = self.profile_text if self.profile_text else "Not specified"
        code = self.code_context if self.code_context else "No code provided"
        transcript = "\n".join(self.transcript[-4:]) if self.transcript else "None yet"

        system_prompt = SYSTEM_PROMPT.format(
            resume=resume, jd=jd, profile=profile,
            code=code, transcript=transcript
        )

        messages = [{"role": "system", "content": system_prompt}]
        with self._lock:
            for msg in self.conversation_history[-4:]:
                messages.append(msg)
        messages.append({"role": "user", "content": question})

        tried = 0
        total = len(self._providers)

        while tried < total:
            tried += 1
            provider = self._current()
            ptype = provider.type

            try:
                if ptype in ("groq", "openai"):
                    response = provider.client.chat.completions.create(
                        model=provider.chat_model,
                        messages=messages,
                        temperature=0.5,
                        max_tokens=1200,
                        stream=True,
                        timeout=60
                    )
                    full_answer = ""
                    start_time = time.time()
                    for chunk in response:
                        if time.time() - start_time > 60:
                            yield "\n[Response timeout]"
                            break
                        if chunk.choices[0].delta.content:
                            text = chunk.choices[0].delta.content
                            full_answer += text
                            yield text

                elif ptype == "gemini":
                    contents = self._gemini_convert_messages(messages)
                    response = provider.client.models.generate_content_stream(
                        model=provider.chat_model,
                        contents=contents,
                        config={
                            "system_instruction": system_prompt,
                            "temperature": 0.5,
                            "max_output_tokens": 1200,
                        }
                    )
                    full_answer = ""
                    start_time = time.time()
                    for chunk in response:
                        if time.time() - start_time > 60:
                            yield "\n[Response timeout]"
                            break
                        if hasattr(chunk, 'text') and chunk.text:
                            full_answer += chunk.text
                            yield chunk.text

                if full_answer:
                    with self._lock:
                        self.conversation_history.append({"role": "user", "content": question})
                        self.conversation_history.append({"role": "assistant", "content": full_answer})
                        if len(self.conversation_history) > 50:
                            self.conversation_history = self.conversation_history[-40:]
                return

            except Exception as e:
                if _is_permanent(e):
                    print(f"{ptype.upper()} permanently exhausted - excluded.")
                    if self._active_count() > 1:
                        self._kill()
                        time.sleep(2)
                        yield f"\n[{ptype.upper()} limit ended - switched to next key]"
                        continue
                    print(f"Only one working provider left ({ptype.upper()}), keeping it. Will wait for it to recover.")
                    time.sleep(20)
                    yield f"\n[{ptype.upper()} quota exhausted - waiting for reset...]"
                    return
                elif _is_rate_limit(e):
                    retry_after = _parse_retry_after(e)
                    print(f"Rate limited on {ptype.upper()}.")
                    if tried < total:
                        self._rotate()
                        time.sleep(2)
                    else:
                        wait = min(retry_after, 31)
                        print(f"All providers rate limited. Waiting {wait:.0f}s...")
                        time.sleep(wait)
                        yield f"\n[All providers rate limited - waiting {wait:.0f}s]"
                        return
                else:
                    tb = traceback.format_exc()
                    print(f"LLM error on {ptype.upper()}: {e}\n{tb}")
                    if tried < total:
                        print(f"Rotating to next provider...")
                        self._rotate()
                        time.sleep(2)
                    else:
                        yield f"\n[Error on {ptype.upper()}: {e}]"
                        return

    def ask_question(self, question: str) -> str:
        return "".join(self.ask_question_stream(question))

    def auto_answer_question(self, question: str) -> str:
        with self._lock:
            if question == self.last_auto_answered_q:
                return ""
            self.last_auto_answered_q = question
        return self.ask_question(question)

    def _pixmap_to_bytes(self, pixmap):
        from PyQt5.QtCore import QBuffer, QIODevice
        buffer = QBuffer()
        buffer.open(QIODevice.ReadWrite)
        pixmap.save(buffer, "PNG")
        buffer.close()
        return bytes(buffer.data())

    def _pixmap_to_base64(self, pixmap):
        from PyQt5.QtCore import QBuffer, QIODevice
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        pixmap.save(buffer, "PNG")
        buffer.close()
        return base64.b64encode(buffer.data()).decode("utf-8")

    def extract_text_from_image(self, pixmap):
        tried = 0
        total = len(self._providers)

        while tried < total:
            tried += 1
            provider = self._current()
            ptype = provider.type

            try:
                if ptype in ("groq", "openai"):
                    b64 = self._pixmap_to_base64(pixmap)
                    response = provider.client.chat.completions.create(
                        model=provider.vision_model,
                        messages=[{
                            "role": "user",
                            "content": [
                                {"type": "text", "text": "You are an English OCR engine. Transcribe ALL English text visible in this image character-by-character. If text is in another language, ignore it. Return ONLY the raw English text with no explanations, no markdown, no extra output."},
                                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}}
                            ]
                        }],
                        temperature=0.1,
                        max_tokens=2048,
                        timeout=30
                    )
                    text = response.choices[0].message.content.strip()
                    return text, None

                elif ptype == "gemini":
                    import PIL.Image
                    img_bytes = self._pixmap_to_bytes(pixmap)
                    img = PIL.Image.open(io.BytesIO(img_bytes))
                    response = provider.client.models.generate_content(
                        model=provider.vision_model,
                        contents=[
                            img,
                            "You are an English OCR engine. Transcribe ALL English text visible in this image character-by-character. If text is in another language, ignore it. Return ONLY the raw English text with no explanations, no markdown, no extra output."
                        ],
                    )
                    text = response.text.strip()
                    return text, None

            except Exception as e:
                msg = f"OCR error on {ptype.upper()}: {e}"
                print(msg)
                if tried < total:
                    self._rotate()
                    time.sleep(1)
                else:
                    return "", msg

        return "", "All providers failed for OCR"

    def clear_transcript(self):
        with self._lock:
            self.transcript = []
            self.conversation_history = []
            self.last_auto_answered_q = ""
