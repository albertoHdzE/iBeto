"""Configuration loading from configs/ibeto.toml with safe defaults."""

import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = PROJECT_ROOT / "configs" / "ibeto.toml"


@dataclass
class Config:
    base_url: str = "http://localhost:1234/v1"
    model: str = "gemma-4-12b-it-mlx"
    temperature: float = 0.7
    enable_thinking: bool = False  # off = fast replies; toggle at runtime with /think
    max_tokens: int = 2048  # hard cap on reply length (seatbelt vs runaway generation)
    system_prompt: str = "assistant"
    history_file: str = "chat_history.json"
    # Voice mode
    whisper_model: str = "large-v3-turbo"  # multilingual STT; "base"/"medium" are faster
    stt_language: str = ""  # "" = auto-detect the spoken language; or force "en"/"ja"/...
    whisper_threads: int = 0  # CPU threads; 0 = auto (min(cores, 16)). Big speed lever.
    # "xtts" = one neural voice for every language (needs the `xtts` extra);
    # "kokoro" = fast native per-language voices; "say" = robotic macOS fallback.
    tts_engine: str = "xtts"
    tts_xtts_speaker: str = "Claribel Dervla"  # XTTS built-in speaker (the one voice)
    tts_voice: str = "bf_isabella"  # kokoro engine: default/Latin voice (or `say -v` name)
    tts_speed: float = 1.0  # kokoro speaking rate (0.5-2.0)
    tts_model_dir: str = ""  # kokoro cache dir; "" = ~/.cache/ibeto/kokoro
    # Per-language voices: replies are routed by script (see audio/tts.detect_lang).
    tts_voice_zh: str = "zf_xiaobei"  # kokoro Mandarin voice for Chinese replies
    tts_voice_ja: str = "Kyoko"  # macOS JA voice (Kokoro/espeak can't read kanji)
    tts_voice_ar: str = "ar_JO-kareem-medium"  # piper voice for Arabic replies
    tts_voice_de: str = "de_DE-thorsten-medium"  # piper voice for German (Kokoro lacks de)
    tts_voice_es: str = "ef_dora"  # kokoro Spanish voice
    tts_voice_fr: str = "ff_siwis"  # kokoro French voice
    tts_voice_it: str = "if_sara"  # kokoro Italian voice
    tts_voice_pt: str = "pf_dora"  # kokoro Portuguese voice
    tts_piper_dir: str = ""  # piper cache dir; "" = ~/.cache/ibeto/piper
    sample_rate: int = 16000  # Whisper expects 16 kHz mono
    # Vision
    camera_index: int = 0  # OpenCV camera index (iPhone via Continuity is usually 0 or 1)

    # PDF chat (--pdf FILE): llama.cpp's server and three GGUF files, all on this computer
    pdf_server: str = "~/ibeto-data/pdfchat/llama.cpp/build/bin/llama-server"
    pdf_model: str = "~/ibeto-data/pdfchat/gguf/Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
    pdf_embed_model: str = "~/ibeto-data/pdfchat/gguf/embeddinggemma-2-Q8_0.gguf"
    pdf_rerank_model: str = "~/ibeto-data/pdfchat/gguf/bge-reranker-v2-m3-Q8_0.gguf"

    def history_path(self) -> Path:
        """Absolute path to the history file (anchored at the project root)."""
        p = Path(self.history_file)
        return p if p.is_absolute() else PROJECT_ROOT / p


def load_config(path: Path = CONFIG_PATH) -> Config:
    """Load config from TOML, ignoring unknown keys. Falls back to defaults."""
    if not path.exists():
        return Config()
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    known = {f.name for f in fields(Config)}
    return Config(**{k: v for k, v in data.items() if k in known})
