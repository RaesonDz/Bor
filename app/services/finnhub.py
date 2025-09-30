"""
Finnhub service for fetching stock market news
"""
import httpx
from typing import List, Dict
from datetime import datetime, timedelta
from app.utils.logger import logger
from app.utils.config import config


class FinnhubService:
    """Service for fetching stock market data from Finnhub"""
    
    BASE_URL = "https://finnhub.io/api/v1"
    
    def __init__(self):
        self.api_key = config.FINNHUB_KEY
        self.client = httpx.AsyncClient(timeout=30.0)
    
    async def fetch_market_news(
        self,
        category: str = "general",
        min_id: int = 0
    ) -> List[Dict]:
        """Fetch market news"""
        if not self.api_key:
            logger.warning("Finnhub key not configured")
            return []
        
        try:
            params = {
                "category": category,
                "token": self.api_key
            }
            
            response = await self.client.get(
                f"{self.BASE_URL}/news",
                params=params
            )
            response.raise_for_status()
            
            articles = response.json()
            
            logger.info(f"Fetched {len(articles)} articles from Finnhub")
            return articles
            
        except Exception as e:
            logger.error(f"Error fetching from Finnhub: {e}")
            return []
    
    async def close(self):
        """Close HTTP client"""
        await self.client.aclose()
