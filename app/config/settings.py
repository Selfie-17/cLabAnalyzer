from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict



class Settings(BaseSettings):
    APP_NAME: str = "C Lab Automated Evaluation System"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"
    SECRET_KEY: str = "dev-secret-key-change-in-production-12345"
    
    # Database (Default to SQLite for local development in Module 0)
    DATABASE_URL: str = "sqlite:///./app.db"
    
    # Model Provider (gemini, mock, ollama, vllm)
    MODEL_PROVIDER: str = "gemini"
    GEMINI_API_KEY: str = Field(default="", description="Gemini API Key")
    GEMINI_MODEL: str = "gemini-3.6-flash"
    OLLAMA_BASE_URL: str = Field(default="http://localhost:11434", description="Base URL for local Ollama API server")
    OLLAMA_CONNECT_TIMEOUT: float = Field(default=10.0, description="Ollama connection timeout in seconds")
    OLLAMA_READ_TIMEOUT: float = Field(default=300.0, description="Ollama read/inference timeout in seconds")
    TIER1_MODEL: str = "gemini-3.6-flash"
    TIER2_MODEL: str = "gemini-3.6-flash"
    OCR_MODEL: str = "gemini-3.6-flash"

    P0_MODEL: str = "gemini-3.6-flash"
    A1_MODEL: str = "gemini-3.6-flash"
    A2_MODEL: str = "gemini-3.6-flash"
    A3_MODEL: str = "gemini-3.6-flash"
    A4_MODEL: str = "gemini-3.6-flash"
    A5_MODEL: str = "gemini-3.6-flash"
    A6_MODEL: str = "gemini-3.6-flash"
    A7_MODEL: str = "gemini-3.6-flash"
    A8_MODEL: str = "gemini-3.6-flash"
    A9_MODEL: str = "gemini-3.6-flash"
    A10_MODEL: str = "gemini-3.6-flash"
    A11_MODEL: str = "gemini-3.6-flash"


    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
