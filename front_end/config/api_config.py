from pydantic_settings import BaseSettings


class APIConfig(BaseSettings):
    BASE_URL: str = "http://localhost:8000"
    CONVERSE_ENDPOINT: str | None = None  # Endpoint that you call and get response from
    CREATE_SESSION_ENDPOINT: str | None = (
        None  # Endpoint that you call to create a new session
    )
    GET_SESSION_ENDPOINT: str | None = None  # Endpoint that you call to get a session
    DELETE_SESSION_ENDPOINT: str | None = (
        None  # Endpoint that you call to delete a session
    )

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"
