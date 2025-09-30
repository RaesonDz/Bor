"""
Configuration and environment variables
"""
import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Application configuration"""
    
    # Database
    DATABASE_URL = os.getenv("DATABASE_URL", "")
    
    # Telegram
    TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_ADMIN_ID = int(os.getenv("TELEGRAM_ADMIN_ID", "0"))
    TELEGRAM_CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL_ID", "")
    
    # AI
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    
    # External APIs
    NEWSAPI_KEY = os.getenv("NEWSAPI_KEY", "")
    FINNHUB_KEY = os.getenv("FINNHUB_KEY", "")
    ALPHAVANTAGE_KEY = os.getenv("ALPHAVANTAGE_KEY", "")
    COINGECKO_KEY = os.getenv("COINGECKO_KEY", "")
    UNSPLASH_KEY = os.getenv("UNSPLASH_KEY", "")
    
    # Scheduling
    FETCH_INTERVAL_HOURS = int(os.getenv("FETCH_INTERVAL_HOURS", "6"))
    PUBLISH_INTERVAL_HOURS = int(os.getenv("PUBLISH_INTERVAL_HOURS", "4"))
    
    # Logging
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")


config = Config()
