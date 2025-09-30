"""
Unsplash service for fetching high-quality images
"""
import httpx
from typing import Optional
from app.utils.logger import logger
from app.utils.config import config


class UnsplashService:
    """Service for fetching images from Unsplash"""
    
    BASE_URL = "https://api.unsplash.com"
    
    def __init__(self):
        self.api_key = config.UNSPLASH_KEY
        self.client = httpx.AsyncClient(timeout=30.0)
    
    async def search_image(
        self,
        query: str,
        orientation: str = "landscape"
    ) -> Optional[str]:
        """Search for an image by keywords"""
        if not self.api_key:
            logger.warning("Unsplash key not configured")
            return self._get_fallback_image()
        
        try:
            # Clean and optimize search query
            clean_query = self._clean_search_query(query)
            
            headers = {
                "Authorization": f"Client-ID {self.api_key}"
            }
            
            params = {
                "query": clean_query,
                "orientation": orientation,
                "per_page": 3,  # Get multiple options
                "content_filter": "high"  # High quality images only
            }
            
            response = await self.client.get(
                f"{self.BASE_URL}/search/photos",
                headers=headers,
                params=params
            )
            response.raise_for_status()
            
            data = response.json()
            results = data.get("results", [])
            
            if results:
                # Pick the best quality image
                best_image = max(results, key=lambda x: x.get("likes", 0))
                image_url = best_image.get("urls", {}).get("regular")
                
                if image_url:
                    logger.info(f"Found image for query: {clean_query}")
                    return image_url
            
            logger.warning(f"No images found for query: {clean_query}")
            return self._get_fallback_image()
            
        except Exception as e:
            logger.error(f"Error fetching from Unsplash: {e}")
            return self._get_fallback_image()
    
    def _clean_search_query(self, query: str) -> str:
        """Clean and optimize search query"""
        # Remove Arabic text and focus on English keywords
        english_keywords = {
            "أسهم": "stocks",
            "عملات رقمية": "cryptocurrency",
            "ذهب": "gold",
            "فضة": "silver", 
            "استثمار": "investment",
            "تداول": "trading",
            "مالية": "finance",
            "بورصة": "stock market",
            "عقارات": "real estate"
        }
        
        # Translate Arabic keywords to English
        for arabic, english in english_keywords.items():
            if arabic in query:
                query = english
                break
        
        # Fallback keywords if no translation found
        if any(char in 'أبتثجحخدذرزسشصضطظعغفقكلمنهوي' for char in query):
            query = "business finance investment"
        
        return query.strip()
    
    def _get_fallback_image(self) -> Optional[str]:
        """Get a fallback image URL"""
        fallback_images = [
            "https://images.unsplash.com/photo-1559526324-4b87b5e36e44?w=800",  # Finance
            "https://images.unsplash.com/photo-1611974789855-9c2a0a7236a3?w=800",  # Trading
            "https://images.unsplash.com/photo-1590283603385-17ffb3a7f29f?w=800",  # Investment
        ]
        import random
        return random.choice(fallback_images)
    
    async def close(self):
        """Close HTTP client"""
        await self.client.aclose()
