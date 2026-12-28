import os
import subprocess
from pathlib import Path

from pydantic import BaseModel


# Where each provider's key is looked up when `llm_api_key` is left blank.
# Keeping the key out of config.json means the file can be synced or shared
# without leaking the credential.
PROVIDER_KEY_ENV = {
    "openrouter": "OPENROUTER_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
}
PROVIDER_KEYCHAIN_SERVICE = {
    "openrouter": "aetherloom/openrouter",
    "deepseek": "aetherloom/deepseek",
}


def _keychain_password(service: str) -> str:
    """Read a password from the macOS keychain. Returns "" if absent."""
    try:
        result = subprocess.run(
            ["security", "find-generic-password", "-s", service, "-w"],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    if result.returncode != 0:
        return ""
    return result.stdout.strip()


class Settings(BaseModel):
    config_dir: str = "~/.aetherloom"

    llm_provider: str = "openrouter"

    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_api_key: str = ""
    llm_model: str = "z-ai/glm-5.3-flash"
    # Tried in order if `llm_model` is unavailable or rate limited. OpenRouter
    # only: other providers ignore the extra models in the payload.
    llm_fallback_models: list[str] = []
    # OpenRouter's reasoning effort. A turn of narration has no correct answer
    # to converge on, so thinking buys latency and tokens and little else.
    # "minimal" rather than "none" because some endpoints reject "none"
    # outright — glm-5.3-flash answers 400 "Reasoning is mandatory for this
    # endpoint" — and on the models measured, "minimal" already returned no
    # reasoning at all. "" omits the field and leaves the model's own default.
    llm_reasoning_effort: str = "minimal"
    # A token budget for reasoning, used instead of `effort` when > 0. Some
    # endpoints take one and not the other — z-ai/glm-5.3-flash rejects
    # effort "none" outright with "Reasoning is mandatory for this endpoint
    # and cannot be disabled", so a small budget is the only way to hold its
    # thinking down.
    llm_reasoning_max_tokens: int = 0

    # "lean" for capable hosted models, "full" for small local ones that need
    # the contract spelled out. See docs/prompts.md.
    prompt_profile: str = "lean"
    llm_temperature: float = 0.9
    llm_max_tokens: int = 8192
    llm_timeout: int = 180

    lens_base_url: str = "http://10.0.0.18:8765"
    lens_enabled: bool = True
    lens_default_width: int = 512
    lens_default_height: int = 512
    lens_default_steps: int = 20
    lens_output_dir: str = "~/.aetherloom/images"

    narrative_delimiter: str = "---JSON---"
    narrative_chunk_size: int = 100
    debug_log: str = "~/.aetherloom_debug.log"
    autosave_slot: str = "autosave"
    retry_attempts: int = 3
    retry_backoff_base: int = 2

    @property
    def config_path(self) -> Path:
        return Path(self.config_dir).expanduser() / "config.json"

    def resolved_api_key(self) -> str:
        """The key to send, preferring config, then environment, then keychain.

        Returns "" when no key is configured anywhere; the backend turns that
        into a readable error rather than a bare 401.
        """
        if self.llm_api_key:
            return self.llm_api_key
        env_name = PROVIDER_KEY_ENV.get(self.llm_provider)
        if env_name and os.environ.get(env_name):
            return os.environ[env_name]
        service = PROVIDER_KEYCHAIN_SERVICE.get(self.llm_provider)
        if service:
            return _keychain_password(service)
        return ""

    def key_source(self) -> str:
        """Describe where the active API key comes from without exposing it."""
        if self.llm_api_key:
            return "inline (config.json)"
        env_name = PROVIDER_KEY_ENV.get(self.llm_provider)
        if env_name and os.environ.get(env_name):
            return f"env ({env_name})"
        service = PROVIDER_KEYCHAIN_SERVICE.get(self.llm_provider)
        if service and _keychain_password(service):
            return f"keychain ({service})"
        return "missing"

    def save(self):
        path = self.config_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.model_dump_json(indent=2), encoding="utf-8")

    @classmethod
    def load(cls, config_dir: str = "~/.aetherloom") -> "Settings":
        path = Path(config_dir).expanduser() / "config.json"
        if path.exists():
            return cls.model_validate_json(path.read_text(encoding="utf-8"))
        return cls(config_dir=config_dir)
