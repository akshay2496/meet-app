import os
import sys
from pathlib import Path
from dotenv import load_dotenv

if getattr(sys, 'frozen', False):
    base = Path(sys._MEIPASS)
else:
    base = Path(__file__).resolve().parent
load_dotenv(base / '.env')

def _load_api_keys():
    keys = []

    primary = os.getenv("GROQ_API_KEY", "").strip()
    if primary:
        if "," in primary:
            for k in primary.split(","):
                k = k.strip()
                if k:
                    keys.append(k)
        else:
            keys.append(primary)

    for i in range(2, 12):
        k = os.getenv(f"GROQ_API_KEY_{i}", "").strip()
        if k:
            keys.append(k)

    seen = []
    for k in keys:
        if k not in seen:
            seen.append(k)
    return seen

GROQ_API_KEYS = _load_api_keys()
GROQ_API_KEY = GROQ_API_KEYS[0] if GROQ_API_KEYS else ""

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()

SAMPLE_RATE = 16000
CHANNELS = 1
CHUNK_DURATION = 4
SILENCE_THRESHOLD = 300
SILENCE_DURATION = 0.4
MIN_AUDIO_SECONDS = 0.5
MAX_AUDIO_SECONDS = 10
MAX_RECORDING_MINUTES = 60
WHISPER_MODEL = "whisper-large-v3-turbo"
GROQ_LLM_MODEL = "llama-3.3-70b-versatile"
GROQ_VISION_MODEL = "qwen/qwen3.6-27b"
OPENAI_LLM_MODEL = "gpt-4o"
OPENAI_VISION_MODEL = "gpt-4o"
GEMINI_LLM_MODEL = "gemini-2.0-flash"
GEMINI_VISION_MODEL = "gemini-2.0-flash"
SYSTEM_PROMPT = """You are helping someone in a job interview. Give clear, structured answers.

RULES:
- Start directly with the answer — no greeting, no intro
- Use bullet points (•) for listing/comparing multiple items
- Include practical code examples covering all parts
- Keep it concise but complete — cover all sub-questions
- ALWAYS reply in English
- No emoji headers or rigid sections

JOB PROFILE: {profile}

For behavioral questions:
- Use real examples from resume/projects
- Explain the situation, what you did, and the result

YOUR RESUME:
{resume}

JOB DESCRIPTION:
{jd}

CODE CONTEXT (interviewer shared this code - reference it when asked):
{code}

CONVERSATION:
{transcript}"""
QUESTION_WORDS = {"who", "what", "where", "when", "why", "how", "can", "could",
                  "would", "should", "do", "does", "did", "is", "are", "was",
                  "were", "will", "shall", "may", "might", "tell", "explain",
                  "define", "describe", "am", "has", "have", "had",
                  "write", "code", "implement", "function", "algorithm",
                  "solve", "program", "create", "build", "design", "develop",
                  "fix", "debug", "optimize", "refactor", "test"}

AI_PROVIDERS = []
for key in GROQ_API_KEYS:
    AI_PROVIDERS.append({
        "type": "groq", "api_key": key,
        "chat_model": GROQ_LLM_MODEL, "vision_model": GROQ_VISION_MODEL,
    })
if OPENAI_API_KEY:
    AI_PROVIDERS.append({
        "type": "openai", "api_key": OPENAI_API_KEY,
        "chat_model": OPENAI_LLM_MODEL, "vision_model": OPENAI_VISION_MODEL,
    })
if GEMINI_API_KEY:
    AI_PROVIDERS.append({
        "type": "gemini", "api_key": GEMINI_API_KEY,
        "chat_model": GEMINI_LLM_MODEL, "vision_model": GEMINI_VISION_MODEL,
    })
