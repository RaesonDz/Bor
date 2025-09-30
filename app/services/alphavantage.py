"""
Alpha Vantage service for fetching stock and market data
"""
import httpx
from typing import List, Dict, Optional
from app.utils.logger import logger
from app.utils.config import config


class AlphaVantageService:
    """Service for fetching data from Alpha Vantage"""
    
    BASE_URL = "https://www.alphavantage.co/query"
    
    def __init__(self):
        self.api_key = config.ALPHAVANTAGE_KEY
        self.client = httpx.AsyncClient(timeout=30.0)
    
    async def fetch_market_news(
        self,
        topics: str = "financial_markets",
        limit: int = 20
    ) -> List[Dict]:
        """Fetch market news and sentiment"""
        if not self.api_key:
            logger.warning("Alpha Vantage key not configured")
            return []
        
        try:
            params = {
                "function": "NEWS_SENTIMENT",
                "topics": topics,
                "limit": limit,
                "apikey": self.api_key
            }
            
            response = await self.client.get(self.BASE_URL, params=params)
            response.raise_for_status()
            
            data = response.json()
            articles = data.get("feed", [])
            
            logger.info(f"Fetched {len(articles)} articles from Alpha Vantage")
            return articles
            
        except Exception as e:
            logger.error(f"Error fetching from Alpha Vantage: {e}")
            return []
    
    async def close(self):
        """Close HTTP client"""
        await self.client.aclose()
