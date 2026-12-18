"""Configuration: reads .env (simple KEY=VALUE) and environment variables."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env(path=None):
    p = Path(path) if path else ROOT / ".env"
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def get(name, default=""):
    return os.environ.get(name, default)


def data_dir():
    d = Path(get("DATA_DIR", str(ROOT / "data")))
    d.mkdir(parents=True, exist_ok=True)
    return d


LOCAL_HOSTS = ("localhost", "127.0.0.1", "[::1]", "::1")
FEATURES = ("capture", "breakdown", "chat")


def _int(name, default):
    try:
        return int(get(name, str(default)))
    except ValueError:
        return default


def llm_config():
    """LLM_PROVIDER = mock | anthropic | openai_compat | ollama.
    `ollama` is a shortcut for a model served by Ollama on this Pi (OpenAI-compatible API, no key)."""
    provider = get("LLM_PROVIDER", "mock").strip().lower()
    ollama = provider == "ollama"
    if ollama:
        provider = "openai_compat"
    if provider not in ("mock", "anthropic", "openai_compat"):
        provider = "mock"
    base = get("LLM_BASE_URL", "") or ("http://127.0.0.1:11434/v1" if ollama else "")
    host = base.split("://", 1)[-1].split("/", 1)[0].rsplit(":", 1)[0] if base else ""
    local = provider == "openai_compat" and host in LOCAL_HOSTS
    default_use = "capture,breakdown" if local else "capture,breakdown,chat"
    use = {f.strip() for f in get("LLM_USE", default_use).split(",") if f.strip() in FEATURES}
    return {
        "provider": provider,
        "model": get("LLM_MODEL", "qwen2.5:1.5b" if ollama else "claude-haiku-5-5"),
        "api_key": get("LLM_API_KEY", ""),
        "base_url": base,
        "local": local,
        "use": use,
        "timeout": max(1, _int("LLM_TIMEOUT", 90 if local else 20)),
        "max_tokens": max(32, _int("LLM_MAX_TOKENS", 160 if local else 400)),
    }
