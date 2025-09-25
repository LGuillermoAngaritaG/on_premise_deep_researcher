from pydantic_settings import BaseSettings


class AppConfig(BaseSettings):
    WELCOME_MESSAGE: str

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"
