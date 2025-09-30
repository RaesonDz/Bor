"""
Content processor - fetches, processes, and stores ideas
"""
import asyncio
from typing import List, Dict, Optional
from sqlalchemy import select
from app.db.session import AsyncSessionLocal
from app.db.models import Source, Idea, AIAnalysis
from app.services.newsapi import NewsAPIService
from app.services.finnhub import FinnhubService
from app.services.alphavantage import AlphaVantageService
from app.services.coingecko import CoinGeckoService
from app.services.unsplash import UnsplashService
from app.services.gemini import GeminiService
from app.utils.hasher import hash_content
from app.utils.logger import logger


class ContentProcessor:
    """Process content from various sources"""
    
    def __init__(self):
        self.newsapi = NewsAPIService()
        self.finnhub = FinnhubService()
        self.alphavantage = AlphaVantageService()
        self.coingecko = CoinGeckoService()
        self.unsplash = UnsplashService()
        self.gemini = GeminiService()
    
    async def fetch_single_source_batch(self, source_type: str = "newsapi", limit: int = 3) -> List[Dict]:
        """Fetch limited content from single source to avoid API pressure"""
        logger.info(f"Fetching {limit} articles from {source_type}...")
        
        content = []
        
        try:
            if source_type == "newsapi":
                articles = await self.newsapi.fetch_financial_news()
                for article in articles[:limit]:  # Limit to prevent API overload
                    # Convert ISO string to datetime (timezone-naive for database)
                    published_at = None
                    if article.get("publishedAt"):
                        try:
                            from datetime import datetime
                            # Parse and convert to naive datetime
                            dt_with_tz = datetime.fromisoformat(article["publishedAt"].replace('Z', '+00:00'))
                            published_at = dt_with_tz.replace(tzinfo=None)
                        except:
                            published_at = None
                    
                    content.append({
                        "source_type": "newsapi",
                        "title": article.get("title", ""),
                        "content": article.get("description", "") or article.get("content", ""),
                        "url": article.get("url", ""),
                        "published_at": published_at,
                        "metadata": article
                    })
            
            elif source_type == "finnhub":
                articles = await self.finnhub.fetch_market_news()
                for article in articles[:limit]:
                    # Convert Unix timestamp to datetime (timezone-naive for database)
                    published_at = None
                    if article.get("datetime"):
                        try:
                            from datetime import datetime
                            published_at = datetime.utcfromtimestamp(article["datetime"])
                        except:
                            published_at = None
                    
                    content.append({
                        "source_type": "finnhub",
                        "title": article.get("headline", ""),
                        "content": article.get("summary", ""),
                        "url": article.get("url", ""),
                        "published_at": published_at,
                        "metadata": article
                    })
            
            elif source_type == "alphavantage":
                articles = await self.alphavantage.fetch_market_news()
                for article in articles[:limit]:
                    # Convert Alpha Vantage format to datetime (timezone-naive for database)
                    published_at = None
                    if article.get("time_published"):
                        try:
                            from datetime import datetime
                            time_str = article["time_published"]
                            # Format: 20250930T155236
                            published_at = datetime.strptime(time_str, "%Y%m%dT%H%M%S")
                        except:
                            published_at = None
                    
                    content.append({
                        "source_type": "alphavantage",
                        "title": article.get("title", ""),
                        "content": article.get("summary", ""),
                        "url": article.get("url", ""),
                        "published_at": published_at,
                        "metadata": article
                    })
            
            elif source_type == "coingecko":
                # Add CoinGecko support
                global_data = await self.coingecko.fetch_global_data()
                trending_coins = await self.coingecko.fetch_trending_coins()
                
                if global_data:
                    content.append({
                        "source_type": "coingecko",
                        "title": "تحديث السوق العالمي للعملات الرقمية",
                        "content": f"القيمة السوقية الإجمالية: ${global_data.get('total_market_cap', {}).get('usd', 0):,.0f}",
                        "url": "https://coingecko.com",
                        "published_at": None,
                        "metadata": {"global_data": global_data, "trending_coins": trending_coins}
                    })
            
            logger.info(f"Successfully fetched {len(content)} articles from {source_type}")
            
        except Exception as e:
            logger.error(f"Error fetching from {source_type}: {e}")
        
        return content
    
    async def check_duplicate(self, content_hash: str) -> bool:
        """Check if content already exists"""
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Source).where(Source.content_hash == content_hash)
            )
            return result.scalar_one_or_none() is not None
    
    async def store_source(self, source_data: Dict) -> Optional[int]:
        """Store source in database"""
        try:
            # Create content hash
            content_for_hash = f"{source_data['title']} {source_data['content']}"
            content_hash = hash_content(content_for_hash)
            
            # Check for duplicates
            if await self.check_duplicate(content_hash):
                logger.info(f"Duplicate content found, skipping: {source_data['title'][:50]}")
                return None
            
            async with AsyncSessionLocal() as session:
                source = Source(
                    source_type=source_data['source_type'],
                    url=source_data['url'],
                    title=source_data['title'],
                    content=source_data['content'],
                    content_hash=content_hash,
                    published_at=source_data.get('published_at'),
                    source_metadata=source_data.get('metadata')
                )
                session.add(source)
                await session.commit()
                await session.refresh(source)
                
                logger.info(f"Stored source #{source.id}: {source.title[:50]}")
                return source.id
                
        except Exception as e:
            logger.error(f"Error storing source: {e}")
            return None
    
    async def process_with_ai(self, source_id: int) -> Optional[int]:
        """Process source content with AI"""
        try:
            async with AsyncSessionLocal() as session:
                # Get source
                result = await session.execute(select(Source).where(Source.id == source_id))
                source = result.scalar_one_or_none()
                
                if not source:
                    logger.error(f"Source {source_id} not found")
                    return None
                
                # Analyze with Gemini
                try:
                    analysis = await self.gemini.analyze_content(
                        content=source.content or "",
                        title=source.title,
                        metadata=source.source_metadata
                    )
                    
                    if not analysis:
                        logger.warning(f"Failed to analyze source {source_id}, creating basic idea")
                        # Create basic idea with proper Arabic translation
                        analysis = self._create_basic_arabic_analysis(source)
                        
                except Exception as e:
                    logger.warning(f"Error during Gemini analysis for source {source_id}: {e}, creating basic idea")
                    # Create basic idea with proper Arabic translation
                    analysis = self._create_basic_arabic_analysis(source)
                
                # Get image from Unsplash
                keywords_str = " ".join(analysis.get("keywords", [])[:3]) if analysis.get("keywords") else "investment finance"
                image_url = await self.unsplash.search_image(keywords_str)
                
                # Create idea
                idea = Idea(
                    source_id=source_id,
                    title_ar=analysis.get("title_ar", ""),
                    summary_ar=analysis.get("summary_ar", ""),
                    keywords=analysis.get("keywords", []),
                    sentiment=analysis.get("sentiment", "neutral"),
                    tags=analysis.get("tags", []),
                    investment_score=analysis.get("investment_score"),
                    rationale=analysis.get("rationale", ""),
                    image_url=image_url,
                    status="pending",
                    approved=False
                )
                session.add(idea)
                await session.flush()
                
                # Store AI analysis
                meta = analysis.get("_meta", {})
                ai_analysis = AIAnalysis(
                    idea_id=idea.id,
                    prompt_used=meta.get("prompt_used", ""),
                    raw_response=meta.get("raw_response", ""),
                    model_name=meta.get("model_name", "gemini-pro"),
                    processing_time=meta.get("processing_time")
                )
                session.add(ai_analysis)
                
                await session.commit()
                await session.refresh(idea)
                
                logger.info(f"Created idea #{idea.id} from source #{source_id}")
                return idea.id
                
        except Exception as e:
            logger.error(f"Error processing source {source_id} with AI: {e}")
            return None
    
    async def process_new_content(self, force_recent: bool = False, max_ideas: int = 1) -> int:
        """Fetch and process new content with controlled rate"""
        logger.info(f"Starting content processing cycle (max {max_ideas} ideas)...")
        
        processed_count = 0
        
        # Check if we need to force fetch recent content
        if force_recent:
            async with AsyncSessionLocal() as session:
                from datetime import datetime
                year_2025_start = datetime(2025, 1, 1)
                
                # Count ideas from 2025
                recent_query = select(Idea).where(Idea.created_at >= year_2025_start)
                result = await session.execute(recent_query)
                recent_ideas = len(result.scalars().all())
                
                if recent_ideas == 0:
                    logger.info("No ideas from 2025 found, creating sample ideas...")
                    processed_count = await self.create_sample_ideas()
                    return processed_count
        
        # Rotate between sources to distribute API calls
        sources = ["newsapi", "finnhub", "alphavantage", "coingecko"]
        successful_sources = []
        
        for source_type in sources:
            if processed_count >= max_ideas:
                break
                
            try:
                # Fetch limited content from this source
                content_batch = await self.fetch_single_source_batch(source_type, limit=2)
                
                if content_batch:
                    successful_sources.append(source_type)
                    logger.info(f"Successfully fetched {len(content_batch)} items from {source_type}")
                
                for content in content_batch:
                    if processed_count >= max_ideas:
                        break
                    
                    # Store source
                    source_id = await self.store_source(content)
                    
                    if source_id:
                        # Process with AI
                        idea_id = await self.process_with_ai(source_id)
                        if idea_id:
                            processed_count += 1
                            logger.info(f"Created idea #{idea_id} from {source_type}")
                            
                            # Send notification immediately
                            await self.notify_new_idea(idea_id)
                            
                            # Small delay between processing
                            import asyncio
                            await asyncio.sleep(1)
                
            except Exception as e:
                logger.error(f"Error processing {source_type}: {e}")
                continue
        
        # If no content was fetched from any source, create sample content
        if processed_count == 0 and not successful_sources:
            logger.warning("No content fetched from any source, creating sample ideas...")
            processed_count = await self.create_sample_ideas()
        
        logger.info(f"Processing complete. Created {processed_count} new ideas from sources: {successful_sources}")
        return processed_count
    
    async def create_sample_ideas(self) -> int:
        """Create sample ideas when no recent content is available"""
        logger.info("Creating sample investment ideas...")
        
        sample_ideas = [
            {
                "title_ar": "توقعات سوق الأسهم السعودية 2025",
                "summary_ar": "مع بداية عام 2025، تشهد السوق السعودية نموًا مستقرًا مدفوعًا برؤية 2030 والاستثمارات في قطاعات التكنولوجيا والطاقة المتجددة. يُتوقع أن تحقق الأسهم التقنية أداءً قويًا خلال الربع الأول.",
                "keywords": ["الأسهم السعودية", "رؤية 2030", "التكنولوجيا", "الطاقة المتجددة"],
                "sentiment": "إيجابي",
                "tags": ["أسهم", "السعودية", "تكنولوجيا"],
                "investment_score": 8.5,
                "rationale": "نمو قوي متوقع مع دعم حكومي"
            },
            {
                "title_ar": "فرص الاستثمار في العملات الرقمية 2025",
                "summary_ar": "مع التطورات التنظيمية الجديدة والقبول المتزايد للعملات الرقمية، تظهر فرص استثمارية واعدة في Bitcoin وEthereum. ينصح بالتنويع والاستثمار التدريجي.",
                "keywords": ["العملات الرقمية", "بيتكوين", "إيثيريوم", "التنظيم"],
                "sentiment": "إيجابي",
                "tags": ["عملات رقمية", "بيتكوين", "تكنولوجيا"],
                "investment_score": 7.0,
                "rationale": "نمو محتمل مع مخاطر متوسطة"
            },
            {
                "title_ar": "استثمارات الذهب في ظل التضخم العالمي",
                "summary_ar": "يواصل الذهب دوره كملاذ آمن في ظل التضخم العالمي وعدم اليقين الاقتصادي. يُنصح بتخصيص 10-15% من المحفظة للمعادن النفيسة كتحوط ضد التضخم.",
                "keywords": ["الذهب", "التضخم", "ملاذ آمن", "تحوط"],
                "sentiment": "محايد إيجابي",
                "tags": ["ذهب وفضة", "تحوط", "استثمار آمن"],
                "investment_score": 7.5,
                "rationale": "استثمار دفاعي موثوق"
            }
        ]
        
        created_count = 0
        
        try:
            async with AsyncSessionLocal() as session:
                for sample in sample_ideas:
                    # Create a dummy source first
                    from app.db.models import Source
                    from app.utils.hasher import hash_content
                    
                    content_hash = hash_content(f"{sample['title_ar']} {sample['summary_ar']}")
                    
                    # Check if already exists
                    existing = await session.execute(
                        select(Source).where(Source.content_hash == content_hash)
                    )
                    if existing.scalar_one_or_none():
                        continue
                    
                    source = Source(
                        source_type="sample",
                        url="https://example.com/sample",
                        title=sample['title_ar'],
                        content=sample['summary_ar'],
                        content_hash=content_hash
                    )
                    session.add(source)
                    await session.flush()
                    
                    # Create idea
                    idea = Idea(
                        source_id=source.id,
                        title_ar=sample['title_ar'],
                        summary_ar=sample['summary_ar'],
                        keywords=sample['keywords'],
                        sentiment=sample['sentiment'],
                        tags=sample['tags'],
                        investment_score=sample['investment_score'],
                        rationale=sample['rationale'],
                        status="pending",
                        approved=False
                    )
                    session.add(idea)
                    created_count += 1
                
                await session.commit()
                logger.info(f"Created {created_count} sample ideas")
                
        except Exception as e:
            logger.error(f"Error creating sample ideas: {e}")
        
        return created_count
    
    async def notify_new_idea(self, idea_id: int):
        """Send notification about new idea"""
        try:
            # Import here to avoid circular imports
            from app.main import get_bot_instance
            bot = get_bot_instance()
            
            if bot:
                await bot.notify_new_idea(idea_id)
                
        except Exception as e:
            logger.error(f"Error notifying about new idea {idea_id}: {e}")
    
    def _create_basic_arabic_analysis(self, source) -> Dict:
        """Create basic Arabic analysis when AI fails"""
        # Simple translation for common financial terms
        title_ar = self._translate_basic_terms(source.title) if source.title else "فكرة استثمارية جديدة"
        summary_ar = self._translate_basic_terms(source.content[:400]) if source.content else "محتوى استثماري للمراجعة"
        
        # Determine category based on content
        tags = self._determine_tags(source.title + " " + (source.content or ""))
        keywords = self._extract_keywords(source.title + " " + (source.content or ""))
        
        return {
            "title_ar": title_ar[:100] + "..." if len(title_ar) > 100 else title_ar,
            "summary_ar": summary_ar + "\n\n[ملاحظة: هذا تحليل أولي يحتاج مراجعة]",
            "keywords": keywords,
            "sentiment": "محايد",
            "tags": tags,
            "investment_score": 6.0,
            "rationale": "تحليل أولي - يُنصح بالمراجعة اليدوية"
        }
    
    def _translate_basic_terms(self, text: str) -> str:
        """Basic translation of financial terms"""
        if not text:
            return ""
            
        translations = {
            # Financial terms
            "stock": "سهم", "stocks": "أسهم",
            "investment": "استثمار", "investments": "استثمارات",
            "market": "سوق", "markets": "أسواق",
            "crypto": "عملات رقمية", "cryptocurrency": "عملة رقمية",
            "bitcoin": "بيتكوين", "ethereum": "إيثيريوم",
            "trading": "تداول", "trade": "تجارة",
            "financial": "مالي", "finance": "تمويل",
            "economy": "اقتصاد", "economic": "اقتصادي",
            "bank": "بنك", "banking": "مصرفي",
            "fund": "صندوق", "funds": "صناديق",
            "portfolio": "محفظة",
            "profit": "ربح", "profits": "أرباح",
            "loss": "خسارة", "losses": "خسائر",
            "growth": "نمو", "revenue": "إيرادات",
            "analysis": "تحليل", "report": "تقرير",
            "company": "شركة", "companies": "شركات",
            "gold": "ذهب", "silver": "فضة",
            "oil": "نفط", "energy": "طاقة",
            "technology": "تكنولوجيا", "tech": "تقنية",
            "artificial intelligence": "ذكاء اصطناعي",
            "AI": "ذكاء اصطناعي",
            "price": "سعر", "prices": "أسعار",
            "value": "قيمة", "valuation": "تقييم",
            "dividend": "توزيعات أرباح",
            "bond": "سند", "bonds": "سندات",
            "real estate": "عقارات",
            "inflation": "تضخم",
            "recession": "ركود",
            "interest rate": "معدل الفائدة",
            "Federal Reserve": "الاحتياطي الفيدرالي",
            "earnings": "أرباح",
            "shares": "أسهم",
            "investor": "مستثمر", "investors": "مستثمرون"
        }
        
        result = text
        for eng, ar in translations.items():
            result = result.replace(eng, ar)
        
        return result
    
    def _determine_tags(self, text: str) -> List[str]:
        """Determine appropriate tags based on content"""
        text_lower = text.lower()
        tags = []
        
        if any(term in text_lower for term in ["stock", "share", "equity", "nasdaq", "s&p"]):
            tags.append("أسهم")
        if any(term in text_lower for term in ["crypto", "bitcoin", "ethereum", "blockchain"]):
            tags.append("عملات رقمية")
        if any(term in text_lower for term in ["gold", "silver", "metal", "commodity"]):
            tags.append("ذهب وفضة")
        if any(term in text_lower for term in ["real estate", "property", "housing"]):
            tags.append("عقارات")
        if any(term in text_lower for term in ["fund", "etf", "mutual"]):
            tags.append("صناديق استثمار")
        if any(term in text_lower for term in ["bond", "treasury", "fixed income"]):
            tags.append("سندات")
        if any(term in text_lower for term in ["oil", "energy", "gas", "renewable"]):
            tags.append("طاقة")
        if any(term in text_lower for term in ["tech", "technology", "ai", "software"]):
            tags.append("تكنولوجيا")
        
        # Default tag if no specific category found
        if not tags:
            tags.append("استثمار")
        
        return tags
    
    def _extract_keywords(self, text: str) -> List[str]:
        """Extract relevant Arabic keywords"""
        keywords = ["استثمار", "مالية"]
        text_lower = text.lower()
        
        keyword_mapping = {
            "stock": "أسهم",
            "crypto": "عملات رقمية",
            "bitcoin": "بيتكوين",
            "gold": "ذهب",
            "market": "سوق",
            "trading": "تداول",
            "profit": "ربح",
            "analysis": "تحليل",
            "growth": "نمو",
            "technology": "تكنولوجيا",
            "energy": "طاقة",
            "bank": "بنك"
        }
        
        for eng, ar in keyword_mapping.items():
            if eng in text_lower and ar not in keywords:
                keywords.append(ar)
        
        return keywords[:5]  # Limit to 5 keywords
    
    async def close(self):
        """Close all services"""
        await self.newsapi.close()
        await self.finnhub.close()
        await self.alphavantage.close()
        await self.coingecko.close()
        await self.unsplash.close()
        await self.gemini.close()
