"""
Scheduler for automated content fetching and publishing
"""
import asyncio
from datetime import datetime
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select
from app.db.session import AsyncSessionLocal
from app.db.models import Idea
from app.services.content_processor import ContentProcessor
from app.utils.logger import logger
from app.utils.config import config


class ContentScheduler:
    """Scheduler for automated tasks"""
    
    def __init__(self, bot=None):
        self.scheduler = AsyncIOScheduler()
        self.processor = ContentProcessor()
        self.bot = bot
        self.is_running = False
    
    async def fetch_and_process_job(self):
        """Job to fetch and process new content with rate limiting"""
        try:
            logger.info("Running scheduled fetch and process job...")
            # Process only 1-2 ideas per scheduled run to avoid API pressure
            count = await self.processor.process_new_content(max_ideas=2)
            
            # Notify admin
            if self.bot and count > 0:
                await self.bot.send_message_to_admin(
                    f"✅ تم معالجة {count} فكرة جديدة تلقائياً."
                )
            elif count == 0:
                logger.info("No new content found in scheduled job")
                
        except Exception as e:
            logger.error(f"Error in fetch job: {e}")
            if self.bot:
                await self.bot.send_message_to_admin(
                    f"❌ خطأ في معالجة المحتوى: {str(e)}"
                )
    
    async def publish_approved_ideas_job(self):
        """Job to publish approved ideas"""
        try:
            logger.info("Running scheduled publish job...")
            
            async with AsyncSessionLocal() as session:
                # Get approved but unpublished ideas
                query = select(Idea).where(
                    Idea.approved == True,
                    Idea.published == False
                ).order_by(Idea.created_at).limit(1)
                
                result = await session.execute(query)
                idea = result.scalar_one_or_none()
                
                if idea and self.bot:
                    success = await self.bot.publish_to_channel(idea.id)
                    if success:
                        logger.info(f"Published idea {idea.id}")
                        if self.bot:
                            await self.bot.send_message_to_admin(
                                f"📢 تم نشر الفكرة #{idea.id} تلقائياً"
                            )
                    else:
                        logger.error(f"Failed to publish idea {idea.id}")
                else:
                    logger.info("No approved ideas to publish")
                    
        except Exception as e:
            logger.error(f"Error in publish job: {e}")
            if self.bot:
                await self.bot.send_message_to_admin(
                    f"❌ خطأ في النشر التلقائي: {str(e)}"
                )
    
    def start(self):
        """Start the scheduler"""
        if self.is_running:
            logger.warning("Scheduler already running")
            return
        
        # Add jobs
        self.scheduler.add_job(
            self.fetch_and_process_job,
            IntervalTrigger(hours=config.FETCH_INTERVAL_HOURS),
            id="fetch_job",
            name="Fetch and process content",
            replace_existing=True
        )
        
        self.scheduler.add_job(
            self.publish_approved_ideas_job,
            IntervalTrigger(hours=config.PUBLISH_INTERVAL_HOURS),
            id="publish_job",
            name="Publish approved ideas",
            replace_existing=True
        )
        
        self.scheduler.start()
        self.is_running = True
        logger.info("Scheduler started successfully")
    
    def stop(self):
        """Stop the scheduler"""
        if not self.is_running:
            return
        
        self.scheduler.shutdown()
        self.is_running = False
        logger.info("Scheduler stopped")
    
    async def close(self):
        """Close resources"""
        self.stop()
        await self.processor.close()
