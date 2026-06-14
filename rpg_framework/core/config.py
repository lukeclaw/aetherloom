from pathlib import Path

from pydantic import BaseModel


class Settings(BaseModel):
    config_dir: str = "~/.aetherloom"

    llm_provider: str = "mlx"

    llm_base_url: str = "http://10.0.0.18:8080/v1"
    llm_api_key: str = "mlx"
    llm_model: str = "mlx-community/Qwen3.6-27B-AEON-Ultimate-Uncensored-BF16-mlx-4Bit"
    llm_temperature: float = 0.9
    llm_max_tokens: int = 8192
    llm_timeout: int = 180

    lens_base_url: str = "http://10.0.0.18:8765"
    lens_enabled: bool = True
    lens_default_width: int = 512
    lens_default_height: int = 512
    lens_default_steps: int = 20
    lens_output_dir: str = "~/.aetherloom/images"

    thinking_delimiter: str = "---THINKING---"
    narrative_delimiter: str = "---JSON---"
    narrative_chunk_size: int = 100
    debug_log: str = "~/.aetherloom_debug.log"
    autosave_slot: str = "autosave"
    retry_attempts: int = 3
    retry_backoff_base: int = 2

    @property
    def config_path(self) -> Path:
        return Path(self.config_dir).expanduser() / "config.json"

    def save(self):
        path = self.config_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.model_dump_json(indent=2))

    @classmethod
    def load(cls, config_dir: str = "~/.aetherloom") -> "Settings":
        path = Path(config_dir).expanduser() / "config.json"
        if path.exists():
            return cls.model_validate_json(path.read_text())
        return cls(config_dir=config_dir)
