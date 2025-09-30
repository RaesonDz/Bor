
"""
Main application entry point
"""
import asyncio
import signal
import uvicorn
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.db.session import init_db
from app.bot.telegram_bot import TelegramBot
from app.scheduler import ContentScheduler
from app.utils.logger import logger
from app.utils.config import config


# Global instances
bot = None
scheduler = None

# Make bot accessible globally for notifications
def get_bot_instance():
    """Get the global bot instance"""
    return bot


async def publisher_callback(idea_id: int) -> bool:
    """Callback for publishing ideas"""
    global bot
    if bot:
        return await bot.publish_to_channel(idea_id)
    return False


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager"""
    global bot, scheduler

    logger.info("Starting Telegram Publishing Bot...")

    # Initialize database
    logger.info("Initializing database...")
    await init_db()

    # Start Telegram bot
    logger.info("Starting Telegram bot...")
    bot = TelegramBot(publisher_callback=publisher_callback)
    asyncio.create_task(bot.start())

    # Wait a bit for bot to initialize
    await asyncio.sleep(2)

    # Start scheduler
    logger.info("Starting scheduler...")
    scheduler = ContentScheduler(bot=bot)
    scheduler.start()

    logger.info("✅ All systems started successfully!")

    # Send startup notification to admin
    if bot and config.TELEGRAM_ADMIN_ID:
        await asyncio.sleep(1)
        await bot.send_message_to_admin(
            "🤖 البوت بدأ العمل بنجاح!\n\n"
            "استخدم /start للحصول على لوحة التحكم."
        )

    yield

    # Cleanup
    logger.info("Shutting down...")
    if scheduler:
        await scheduler.close()
    if bot:
        await bot.stop()
    logger.info("Shutdown complete")


# Create FastAPI app
from app.api import app as api_app

# Attach lifespan to API app
api_app.router.lifespan_context = lifespan


async def main():
    """Main function"""
    try:
        # Configure uvicorn
        config_uvicorn = uvicorn.Config(
            api_app,
            host="0.0.0.0",
            port=5000,
            log_level="info",
            lifespan="on"
        )

        server = uvicorn.Server(config_uvicorn)

        # Setup signal handlers
        def signal_handler(signum, frame):
            logger.info(f"Received signal {signum}")
            server.should_exit = True

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)

        # Run server
        await server.serve()

    except Exception as e:
        logger.error(f"Error in main: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(main())
