"""
CoinGecko service for fetching cryptocurrency news
"""
import httpx
from typing import List, Dict
from app.utils.logger import logger
from app.utils.config import config


class CoinGeckoService:
    """Service for fetching crypto data from CoinGecko"""
    
    BASE_URL = "https://api.coingecko.com/api/v3"
    
    def __init__(self):
        self.api_key = config.COINGECKO_KEY
        self.client = httpx.AsyncClient(timeout=30.0)
    
    async def fetch_trending_coins(self) -> List[Dict]:
        """Fetch trending cryptocurrencies"""
        try:
            headers = {}
            if self.api_key:
                headers["x-cg-demo-api-key"] = self.api_key
            
            response = await self.client.get(
                f"{self.BASE_URL}/search/trending",
                headers=headers
            )
            response.raise_for_status()
            
            data = response.json()
            coins = data.get("coins", [])
            
            logger.info(f"Fetched {len(coins)} trending coins from CoinGecko")
            return coins
            
        except Exception as e:
            logger.error(f"Error fetching from CoinGecko: {e}")
            return []
    
    async def fetch_global_data(self) -> Dict:
        """Fetch global crypto market data"""
        try:
            headers = {}
            if self.api_key:
                headers["x-cg-demo-api-key"] = self.api_key
            
            response = await self.client.get(
                f"{self.BASE_URL}/global",
                headers=headers
            )
            response.raise_for_status()
            
            data = response.json()
            
            logger.info("Fetched global crypto data from CoinGecko")
            return data.get("data", {})
            
        except Exception as e:
            logger.error(f"Error fetching global data from CoinGecko: {e}")
            return {}
    
    async def close(self):
        """Close HTTP client"""
        await self.client.aclose()
