"""
Simple FastAPI for health check and monitoring
"""
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import select, func
from app.db.session import AsyncSessionLocal
from app.db.models import Idea, Source
from app.utils.logger import logger


app = FastAPI(title="Telegram Publishing Bot API")


@app.get("/")
async def root():
    """Root endpoint"""
    return {"message": "Telegram Publishing Bot API", "status": "running"}


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    try:
        async with AsyncSessionLocal() as session:
            # Test database connection
            result = await session.execute(select(func.count(Idea.id)))
            count = result.scalar()
        
        return JSONResponse({
            "status": "healthy",
            "database": "connected",
            "ideas_count": count
        })
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "error": str(e)
            }
        )


@app.get("/ideas")
async def get_ideas(limit: int = 10, skip: int = 0):
    """Get recent ideas"""
    try:
        async with AsyncSessionLocal() as session:
            query = select(Idea).order_by(Idea.created_at.desc()).offset(skip).limit(limit)
            result = await session.execute(query)
            ideas = result.scalars().all()
            
            ideas_data = []
            for idea in ideas:
                ideas_data.append({
                    "id": idea.id,
                    "title_ar": idea.title_ar,
                    "summary_ar": idea.summary_ar[:200] + "...",
                    "investment_score": idea.investment_score,
                    "sentiment": idea.sentiment,
                    "approved": idea.approved,
                    "published": idea.published,
                    "created_at": idea.created_at.isoformat()
                })
            
            return {"ideas": ideas_data, "count": len(ideas_data)}
            
    except Exception as e:
        logger.error(f"Error getting ideas: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": str(e)}
        )


@app.get("/stats")
async def get_stats():
    """Get statistics"""
    try:
        async with AsyncSessionLocal() as session:
            total_ideas = await session.execute(select(func.count(Idea.id)))
            approved_ideas = await session.execute(
                select(func.count(Idea.id)).where(Idea.approved == True)
            )
            published_ideas = await session.execute(
                select(func.count(Idea.id)).where(Idea.published == True)
            )
            total_sources = await session.execute(select(func.count(Source.id)))
            
            return {
                "total_ideas": total_ideas.scalar(),
                "approved_ideas": approved_ideas.scalar(),
                "published_ideas": published_ideas.scalar(),
                "total_sources": total_sources.scalar()
            }
            
    except Exception as e:
        logger.error(f"Error getting stats: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": str(e)}
        )
