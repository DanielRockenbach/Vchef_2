import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


def configuracao_local():
    load_dotenv(ROOT / ".env")
    banco = Path(os.getenv("VCHEF_DATABASE", ".local/vchef.db"))
    return {
        "DATABASE": ROOT / banco,
        "J3_RUNTIME": ROOT / ".local" / "analises_nutricionais",
        "J3_ENGINE": ROOT / "motor_j3",
        "J3_PYTHON": os.getenv("VCHEF_J3_PYTHON"),
        "J3_A3": os.getenv("VCHEF_J3_A3"),
        "J3_F4": os.getenv("VCHEF_J3_F4"),
        "SECRET_KEY": os.getenv("VCHEF_SECRET_KEY"),
        "FRONTEND_DIST": ROOT / "frontend" / "dist",
        "LOCAL_PORT": int(os.getenv("VCHEF_PORT", "5000")),
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "MAX_CONTENT_LENGTH": 256 * 1024,
        "DEMO_MODE": os.getenv("VCHEF_DEMO_MODE") == "1",
        "DEMO_EMAIL": os.getenv("VCHEF_DEMO_EMAIL", "demo@vchef.test"),
        "DEMO_PASSWORD": os.getenv("VCHEF_DEMO_PASSWORD") or "vchef-demo-local",
        "AI_PROVIDER": os.getenv("VCHEF_AI_PROVIDER", "gemini"),
        "CHAT_TIMEOUT": int(os.getenv("VCHEF_CHAT_TIMEOUT", "90")),
        "CHAT_TIMEZONE": os.getenv("VCHEF_CHAT_TIMEZONE", "America/Sao_Paulo"),
        "GEMINI_API_KEY": os.getenv("GEMINI_API_KEY"),
        "GEMINI_MODEL": os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        "NVIDIA_API_KEY": os.getenv("NVIDIA_API_KEY"),
        "CLOUDFLARE_ACCOUNT_ID": os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip(),
        "CLOUDFLARE_API_TOKEN": os.getenv("CLOUDFLARE_API_TOKEN", "").strip(),
        "NVIDIA_MODEL": os.getenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b"),
    }
