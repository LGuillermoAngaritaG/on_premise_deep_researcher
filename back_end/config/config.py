from pydantic_settings import BaseSettings
from dotenv import load_dotenv
load_dotenv()

class Settings(BaseSettings):
    GOOGLE_API_KEY: str
    MODEL_NAME: str
    DATABASE_URL: str
    class Config:
        #ignore extra fields
        extra = "ignore"
        env_file = ".env"