from pydantic import BaseModel


class Settings(BaseModel):
    llm_base_url: str = "http://10.0.0.18:8080/v1"
    llm_api_key: str = "mlx"
    llm_model: str = "mlx-community/gemma-4-31b-it-4bit"
    llm_temperature: float = 0.9
    llm_max_tokens: int = 8192
    llm_timeout: int = 180
    narrative_delimiter: str = "---JSON---"
    narrative_chunk_size: int = 100
    debug_log: str = "~/.aetherloom_debug.log"
    autosave_slot: str = "autosave"
    retry_attempts: int = 3
    retry_backoff_base: int = 2
