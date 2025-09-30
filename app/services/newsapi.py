"""
NewsAPI service for fetching financial news
"""
import httpx
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from app.utils.logger import logger
from app.utils.config import config


class NewsAPIService:
    """Service for fetching news from NewsAPI"""
    
    BASE_URL = "https://newsapi.org/v2"
    
    def __init__(self):
        self.api_key = config.NEWSAPI_KEY
        self.client = httpx.AsyncClient(timeout=30.0)
    
    async def fetch_financial_news(
        self, 
        query: str = "stock OR investment OR financial markets",
        language: str = "en",
        page_size: int = 20
    ) -> List[Dict]:
        """Fetch financial news articles"""
        if not self.api_key:
            logger.warning("NewsAPI key not configured")
            return []
        
        try:
            from_date = (datetime.utcnow() - timedelta(days=1)).strftime("%Y-%m-%d")
            
            params = {
                "q": query,
                "language": language,
                "from": from_date,
                "sortBy": "publishedAt",
                "pageSize": page_size,
                "apiKey": self.api_key
            }
            
            response = await self.client.get(
                f"{self.BASE_URL}/everything",
                params=params
            )
            response.raise_for_status()
            
            data = response.json()
            articles = data.get("articles", [])
            
            logger.info(f"Fetched {len(articles)} articles from NewsAPI")
            return articles
            
        except Exception as e:
            logger.error(f"Error fetching from NewsAPI: {e}")
            return []
    
    async def close(self):
        """Close HTTP client"""
        await self.client.aclose()
