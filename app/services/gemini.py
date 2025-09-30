"""
Gemini AI service for content processing and analysis
"""
import json
import time
from typing import Dict, Optional
import google.generativeai as genai
from app.utils.logger import logger
from app.utils.config import config


class GeminiService:
    """Service for Gemini AI processing"""
    
    def __init__(self):
        self.api_key = config.GEMINI_API_KEY
        if self.api_key:
            genai.configure(api_key=self.api_key)
            # Use the current available model
            self.model = genai.GenerativeModel('gemini-1.5-flash')
        else:
            self.model = None
            logger.warning("Gemini API key not configured")
    
    def load_prompt_template(self) -> str:
        """Load prompt template from file"""
        try:
            with open("prompts/gemini_investment_prompt.txt", "r", encoding="utf-8") as f:
                return f.read()
        except Exception as e:
            logger.error(f"Error loading prompt template: {e}")
            return ""
    
    async def analyze_content(
        self,
        content: str,
        title: str = "",
        metadata: Optional[Dict] = None
    ) -> Optional[Dict]:
        """Analyze and rewrite content in Arabic"""
        if not self.model:
            logger.error("Gemini model not initialized")
            return None
        
        try:
            start_time = time.time()
            
            # Prepare content for analysis
            full_content = f"Title: {title}\n\nContent: {content}"
            if metadata:
                full_content += f"\n\nMetadata: {json.dumps(metadata, ensure_ascii=False)}"
            
            # Load prompt template
            prompt_template = self.load_prompt_template()
            if not prompt_template:
                logger.error("Failed to load prompt template")
                return None
            
            # Format prompt
            prompt = prompt_template.format(content=full_content)
            
            # Generate content
            response = self.model.generate_content(prompt)
            
            processing_time = time.time() - start_time
            
            # Extract JSON from response
            response_text = response.text.strip()
            
            # Try to find JSON in response
            if "```json" in response_text:
                json_start = response_text.find("```json") + 7
                json_end = response_text.find("```", json_start)
                response_text = response_text[json_start:json_end].strip()
            elif "```" in response_text:
                json_start = response_text.find("```") + 3
                json_end = response_text.rfind("```")
                response_text = response_text[json_start:json_end].strip()
            
            # Parse JSON
            result = json.loads(response_text)
            
            # Add metadata
            result["_meta"] = {
                "prompt_used": prompt,
                "raw_response": response.text,
                "model_name": "gemini-1.5-flash",
                "processing_time": processing_time
            }
            
            logger.info(f"Successfully analyzed content in {processing_time:.2f}s")
            return result
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON response: {e}")
            logger.error(f"Response text: {response.text if 'response' in locals() else 'N/A'}")
            # Create fallback analysis in Arabic
            return self._create_fallback_analysis(content, title)
        except Exception as e:
            logger.error(f"Error in Gemini analysis: {e}")
            # Create fallback analysis in Arabic
            return self._create_fallback_analysis(content, title)
    
    def _create_fallback_analysis(self, content: str, title: str) -> Dict:
        """Create fallback analysis when AI fails"""
        return {
            "title_ar": self._translate_to_arabic(title) if title else "فكرة استثمارية جديدة",
            "summary_ar": self._translate_to_arabic(content[:400]) if content else "محتوى استثماري للمراجعة",
            "keywords": ["استثمار", "مالية", "أسواق"],
            "sentiment": "محايد",
            "tags": ["استثمار"],
            "investment_score": 6.0,
            "rationale": "تحليل أولي يحتاج مراجعة يدوية"
        }
    
    def _translate_to_arabic(self, text: str) -> str:
        """Simple translation helper for fallback"""
        # Basic translation mapping for common financial terms
        translations = {
            "stock": "سهم",
            "investment": "استثمار", 
            "market": "سوق",
            "crypto": "عملات رقمية",
            "bitcoin": "بيتكوين",
            "trading": "تداول",
            "financial": "مالي",
            "economy": "اقتصاد",
            "bank": "بنك",
            "fund": "صندوق",
            "portfolio": "محفظة",
            "profit": "ربح",
            "loss": "خسارة",
            "growth": "نمو",
            "analysis": "تحليل"
        }
        
        # Simple word replacement
        result = text.lower()
        for eng, ar in translations.items():
            result = result.replace(eng, ar)
        
        return result if result != text.lower() else f"ترجمة: {text}"
    
    async def close(self):
        """Cleanup resources"""
        pass
