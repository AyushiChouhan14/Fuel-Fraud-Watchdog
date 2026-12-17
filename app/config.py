from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    fraud_risk_threshold: float = 0.8
    # Characteristic distance: exponential distance component reaches ~63% saturation (1 - 1/e) when distance_km == full_scale.
    distance_risk_full_km: float = 25.0
    route_deviation_full_km: float = 30.0
    route_deviation_weight: float = 0.35

    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "mistral"
    use_ollama: bool = False

    vector_store_enabled: bool = True
    chroma_persist_dir: str = "data/chroma"
    vector_store_auto_ingest_benign: bool = False


settings = Settings()
