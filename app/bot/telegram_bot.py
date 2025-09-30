
"""
Telegram Bot for admin control with keyboard interface
"""
import asyncio
from datetime import datetime
from typing import Optional
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
)
from sqlalchemy import select, desc
from app.db.session import AsyncSessionLocal
from app.db.models import Idea, Schedule, User, AuditLog
from app.utils.logger import logger
from app.utils.config import config


class TelegramBot:
    """Telegram bot for admin control with keyboard interface"""
    
    def __init__(self, publisher_callback=None):
        self.token = config.TELEGRAM_BOT_TOKEN
        self.admin_id = config.TELEGRAM_ADMIN_ID
        self.channel_id = config.TELEGRAM_CHANNEL_ID
        self.publisher_callback = publisher_callback
        self.application = None
        self.live_updates_enabled = {}  # Track live updates per user
        self.search_states = {}  # Track search modes per user
        self.bot_settings = {}  # Store bot settings
    
    def is_admin(self, user_id: int) -> bool:
        """Check if user is admin"""
        return user_id == self.admin_id
    
    def get_main_keyboard(self):
        """Get main menu keyboard"""
        keyboard = [
            [KeyboardButton("📊 حالة البوت"), KeyboardButton("📝 الأفكار الجديدة")],
            [KeyboardButton("✅ الأفكار المعتمدة"), KeyboardButton("📢 الأفكار المنشورة")],
            [KeyboardButton("🔄 التحديث المباشر"), KeyboardButton("⚙️ الإعدادات")],
            [KeyboardButton("📈 الإحصائيات"), KeyboardButton("🔍 البحث")]
        ]
        return ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=False)
    
    def get_idea_actions_keyboard(self, idea_id: int, approved: bool, published: bool):
        """Get action buttons for an idea"""
        keyboard = []
        
        if not approved:
            keyboard.append([InlineKeyboardButton("✅ اعتماد", callback_data=f"approve_{idea_id}")])
        
        if approved and not published:
            keyboard.append([
                InlineKeyboardButton("📢 نشر الآن", callback_data=f"publish_{idea_id}"),
                InlineKeyboardButton("⏰ جدولة", callback_data=f"schedule_{idea_id}")
            ])
        
        keyboard.append([
            InlineKeyboardButton("📋 التفاصيل الكاملة", callback_data=f"details_{idea_id}"),
            InlineKeyboardButton("🗑️ حذف", callback_data=f"delete_{idea_id}")
        ])
        
        keyboard.append([InlineKeyboardButton("🔙 القائمة الرئيسية", callback_data="main_menu")])
        
        return InlineKeyboardMarkup(keyboard)
    
    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /start command"""
        if not self.is_admin(update.effective_user.id):
            await update.message.reply_text("غير مصرح لك باستخدام هذا البوت.")
            return
        
        welcome_message = """
🤖 مرحباً بك في بوت نشر المحتوى الاستثماري

استخدم الأزرار أدناه للتحكم في البوت وإدارة المحتوى:

📊 حالة البوت - عرض حالة النظام والإحصائيات
📝 الأفكار الجديدة - عرض الأفكار قيد الانتظار
✅ الأفكار المعتمدة - عرض الأفكار المعتمدة
📢 الأفكار المنشورة - عرض الأفكار المنشورة
🔄 التحديث المباشر - تفعيل/إلغاء التحديثات الفورية
⚙️ الإعدادات - إعدادات البوت والنشر
        """
        
        await update.message.reply_text(
            welcome_message, 
            reply_markup=self.get_main_keyboard()
        )
    
    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle keyboard button presses"""
        if not self.is_admin(update.effective_user.id):
            return
        
        text = update.message.text
        
        # Check if user is in search mode
        search_mode = None
        try:
            search_mode = context.user_data.get('search_mode') if context.user_data else None
        except:
            # Fallback to global search states
            search_states = getattr(self, 'search_states', {})
            search_mode = search_states.get(update.effective_user.id)
        
        if search_mode == 'title':
            await self.perform_title_search(update, context, text)
            return
        
        if text == "📊 حالة البوت":
            await self.show_status(update, context)
        elif text == "📝 الأفكار الجديدة":
            await self.show_pending_ideas(update, context)
        elif text == "✅ الأفكار المعتمدة":
            await self.show_approved_ideas(update, context)
        elif text == "📢 الأفكار المنشورة":
            await self.show_published_ideas(update, context)
        elif text == "🔄 التحديث المباشر":
            await self.toggle_live_updates(update, context)
        elif text == "⚙️ الإعدادات":
            await self.show_settings(update, context)
        elif text == "📈 الإحصائيات":
            await self.show_statistics(update, context)
        elif text == "🔍 البحث":
            await self.show_search_options(update, context)
    
    async def show_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Show bot status"""
        try:
            async with AsyncSessionLocal() as session:
                # Count ideas
                pending_query = select(Idea).where(Idea.status == "pending")
                approved_query = select(Idea).where(Idea.approved == True)
                published_query = select(Idea).where(Idea.published == True)
                
                pending_result = await session.execute(pending_query)
                approved_result = await session.execute(approved_query)
                published_result = await session.execute(published_query)
                
                pending_count = len(pending_result.scalars().all())
                approved_count = len(approved_result.scalars().all())
                published_count = len(published_result.scalars().all())
            
            live_status = "🟢 مفعل" if self.live_updates_enabled.get(update.effective_user.id) else "🔴 معطل"
            
            status_message = f"""
📊 حالة البوت

✅ البوت نشط
⏰ الوقت الحالي: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}
🔄 التحديث المباشر: {live_status}

📈 الإحصائيات:
• أفكار قيد الانتظار: {pending_count}
• أفكار معتمدة: {approved_count} 
• أفكار منشورة: {published_count}
• إجمالي الأفكار: {pending_count + approved_count + published_count}

📺 القناة: {config.TELEGRAM_CHANNEL_ID}
            """
            
            keyboard = [
                [InlineKeyboardButton("🔄 تحديث", callback_data="force_refresh")],
                [InlineKeyboardButton("📥 جلب أفكار جديدة", callback_data="fetch_new_ideas")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await update.message.reply_text(status_message, reply_markup=reply_markup)
            
        except Exception as e:
            logger.error(f"Error in show_status: {e}")
            await update.message.reply_text("حدث خطأ أثناء جلب الحالة.")
    
    async def show_pending_ideas(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Show pending ideas"""
        try:
            async with AsyncSessionLocal() as session:
                query = select(Idea).where(Idea.status == "pending").order_by(desc(Idea.created_at)).limit(5)
                result = await session.execute(query)
                ideas = result.scalars().all()
                
                if not ideas:
                    await update.message.reply_text("لا توجد أفكار قيد الانتظار حالياً.")
                    return
                
                for idea in ideas:
                    await self.send_idea_summary(update.message.chat_id, idea)
                    
        except Exception as e:
            logger.error(f"Error in show_pending_ideas: {e}")
            await update.message.reply_text("حدث خطأ أثناء جلب الأفكار.")
    
    async def show_approved_ideas(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Show approved ideas"""
        try:
            async with AsyncSessionLocal() as session:
                query = select(Idea).where(
                    (Idea.approved == True) & (Idea.published == False)
                ).order_by(desc(Idea.created_at)).limit(5)
                result = await session.execute(query)
                ideas = result.scalars().all()
                
                if not ideas:
                    await update.message.reply_text("لا توجد أفكار معتمدة غير منشورة حالياً.")
                    return
                
                for idea in ideas:
                    await self.send_idea_summary(update.message.chat_id, idea)
                    
        except Exception as e:
            logger.error(f"Error in show_approved_ideas: {e}")
            await update.message.reply_text("حدث خطأ أثناء جلب الأفكار المعتمدة.")
    
    async def show_published_ideas(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Show published ideas"""
        try:
            async with AsyncSessionLocal() as session:
                query = select(Idea).where(Idea.published == True).order_by(desc(Idea.published_at)).limit(5)
                result = await session.execute(query)
                ideas = result.scalars().all()
                
                if not ideas:
                    await update.message.reply_text("لا توجد أفكار منشورة حالياً.")
                    return
                
                for idea in ideas:
                    await self.send_idea_summary(update.message.chat_id, idea)
                    
        except Exception as e:
            logger.error(f"Error in show_published_ideas: {e}")
            await update.message.reply_text("حدث خطأ أثناء جلب الأفكار المنشورة.")
    
    async def send_idea_summary(self, chat_id: int, idea):
        """Send idea summary with action buttons"""
        status_emoji = "✅" if idea.approved else "⏳"
        published_emoji = "📢" if idea.published else ""
        
        message = f"""
{status_emoji} {published_emoji} فكرة استثمارية #{idea.id}

📌 {idea.title_ar}

📝 {idea.summary_ar[:200]}{'...' if len(idea.summary_ar) > 200 else ''}

📊 التقييم: {idea.investment_score}/10
💭 المشاعر: {idea.sentiment}
🏷️ التصنيفات: {', '.join(idea.tags or [])}

📅 {idea.created_at.strftime('%Y-%m-%d %H:%M')}
        """
        
        reply_markup = self.get_idea_actions_keyboard(idea.id, idea.approved, idea.published)
        
        if idea.image_url:
            await self.application.bot.send_photo(
                chat_id=chat_id,
                photo=idea.image_url,
                caption=message,
                reply_markup=reply_markup
            )
        else:
            await self.application.bot.send_message(
                chat_id=chat_id,
                text=message,
                reply_markup=reply_markup
            )
    
    async def toggle_live_updates(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Toggle live updates for the user"""
        user_id = update.effective_user.id
        current_status = self.live_updates_enabled.get(user_id, False)
        new_status = not current_status
        self.live_updates_enabled[user_id] = new_status
        
        if new_status:
            await update.message.reply_text(
                "🟢 تم تفعيل التحديث المباشر! ستتلقى إشعارات فورية عند إضافة أفكار جديدة."
            )
            # Start live updates task
            asyncio.create_task(self.live_updates_task(user_id))
        else:
            await update.message.reply_text("🔴 تم إلغاء التحديث المباشر.")
    
    async def live_updates_task(self, user_id: int):
        """Task for sending live updates"""
        last_check = datetime.utcnow()
        check_interval = 30  # seconds
        
        logger.info(f"Starting live updates for user {user_id}")
        
        while self.live_updates_enabled.get(user_id, False):
            try:
                async with AsyncSessionLocal() as session:
                    # Check for new ideas since last check
                    query = select(Idea).where(Idea.created_at > last_check).order_by(desc(Idea.created_at))
                    result = await session.execute(query)
                    new_ideas = result.scalars().all()
                    
                    if new_ideas:
                        for idea in new_ideas:
                            if self.application:  # Check if application is still available
                                try:
                                    await self.application.bot.send_message(
                                        chat_id=user_id,
                                        text=f"🆕 فكرة جديدة تم إضافتها!\n\n📌 {idea.title_ar[:50]}...\n📊 التقييم: {idea.investment_score}/10"
                                    )
                                    await self.send_idea_summary(user_id, idea)
                                except Exception as send_error:
                                    logger.error(f"Error sending live update: {send_error}")
                    
                    last_check = datetime.utcnow()
                
                await asyncio.sleep(check_interval)
                
            except Exception as e:
                logger.error(f"Error in live_updates_task: {e}")
                await asyncio.sleep(60)  # Wait longer on error
                
        logger.info(f"Live updates stopped for user {user_id}")
    
    async def show_settings(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Show bot settings"""
        keyboard = [
            [InlineKeyboardButton("📊 إعدادات النشر", callback_data="publish_settings")],
            [InlineKeyboardButton("⏰ إعدادات الجدولة", callback_data="schedule_settings")],
            [InlineKeyboardButton("🔔 إعدادات الإشعارات", callback_data="notification_settings")],
            [InlineKeyboardButton("🔙 القائمة الرئيسية", callback_data="main_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(
            "⚙️ إعدادات البوت\n\nاختر القسم الذي تريد تعديله:",
            reply_markup=reply_markup
        )
    
    async def show_statistics(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Show detailed statistics"""
        try:
            async with AsyncSessionLocal() as session:
                # Detailed statistics
                total_query = select(Idea)
                total_result = await session.execute(total_query)
                total_ideas = len(total_result.scalars().all())
                
                # Today's statistics
                from datetime import date
                today = date.today()
                today_query = select(Idea).where(Idea.created_at >= today)
                today_result = await session.execute(today_query)
                today_ideas = len(today_result.scalars().all())
                
                # Sentiment distribution
                sentiments = {}
                all_ideas = total_result.scalars().all()
                for idea in all_ideas:
                    sentiment = idea.sentiment or 'unknown'
                    sentiments[sentiment] = sentiments.get(sentiment, 0) + 1
            
            stats_message = f"""
📈 إحصائيات مفصلة

📊 الإجمالي:
• إجمالي الأفكار: {total_ideas}
• أفكار اليوم: {today_ideas}

💭 توزيع المشاعر:
"""
            for sentiment, count in sentiments.items():
                stats_message += f"• {sentiment}: {count}\n"
            
            keyboard = [[InlineKeyboardButton("🔄 تحديث الإحصائيات", callback_data="refresh_stats")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await update.message.reply_text(stats_message, reply_markup=reply_markup)
            
        except Exception as e:
            logger.error(f"Error in show_statistics: {e}")
            await update.message.reply_text("حدث خطأ أثناء جلب الإحصائيات.")
    
    async def show_search_options(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Show search options"""
        keyboard = [
            [InlineKeyboardButton("🔍 البحث بالعنوان", callback_data="search_title")],
            [InlineKeyboardButton("🏷️ البحث بالتصنيف", callback_data="search_tag")],
            [InlineKeyboardButton("📊 البحث بالتقييم", callback_data="search_score")],
            [InlineKeyboardButton("🔙 القائمة الرئيسية", callback_data="main_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(
            "🔍 خيارات البحث\n\nكيف تريد البحث في الأفكار؟",
            reply_markup=reply_markup
        )
    
    async def button_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle button callbacks"""
        query = update.callback_query
        await query.answer()
        
        if not self.is_admin(query.from_user.id):
            return
        
        data = query.data
        
        try:
            if data.startswith("approve_"):
                await self.handle_approve(query, data)
            elif data.startswith("publish_"):
                await self.handle_publish(query, data)
            elif data.startswith("details_"):
                await self.handle_details(query, data)
            elif data.startswith("delete_"):
                await self.handle_delete(query, data)
            elif data.startswith("confirm_delete_"):
                await self.handle_confirm_delete(query, data)
            elif data.startswith("schedule_"):
                if "_1h_" in data or "_3h_" in data or "_6h_" in data or "_12h_" in data:
                    await self.handle_schedule_time(query, data)
                else:
                    await self.handle_schedule(query, data)
            elif data.startswith("search_tag_"):
                await self.handle_search_tag_specific(query, data)
            elif data.startswith("search_score_"):
                await self.handle_search_score_specific(query, data)
            elif data == "main_menu":
                await self.handle_main_menu(query)
            elif data == "refresh_status" or data == "force_refresh":
                await self.handle_force_refresh(query, context)
            elif data == "refresh_stats":
                await self.handle_refresh_stats(query, context)
            elif data == "publish_settings":
                await self.handle_publish_settings(query)
            elif data == "schedule_settings":
                await self.handle_schedule_settings(query)
            elif data == "notification_settings":
                await self.handle_notification_settings(query)
            elif data == "search_title":
                await self.handle_search_title(query, context)
            elif data == "search_tag":
                await self.handle_search_tag(query)
            elif data == "search_score":
                await self.handle_search_score(query)
            elif data == "search_options":
                await self.show_search_options_callback(query)
            elif data == "main_settings":
                await self.show_settings_callback(query)
            elif data == "fetch_new_ideas":
                await self.handle_fetch_new_ideas(query)
            elif data == "test_sources":
                await self.handle_test_sources(query)
            elif data.startswith("toggle_"):
                await self.handle_toggle_settings(query, data)
            elif data.startswith("change_"):
                await self.handle_change_settings(query, data)
            else:
                logger.warning(f"Unknown callback data: {data}")
                await query.edit_message_text("❌ هذه الوظيفة غير متاحة حالياً.")
                
        except Exception as e:
            logger.error(f"Error in button_callback for data '{data}': {e}")
            await query.edit_message_text(f"❌ حدث خطأ: {str(e)}")
    
    async def handle_schedule_time(self, query, data):
        """Handle scheduled time selection"""
        parts = data.split("_")
        if len(parts) >= 3:
            time_period = parts[1]
            idea_id = int(parts[2])
            
            from datetime import datetime, timedelta
            
            # Calculate scheduled time
            hours_map = {"1h": 1, "3h": 3, "6h": 6, "12h": 12}
            hours = hours_map.get(time_period, 1)
            scheduled_time = datetime.utcnow() + timedelta(hours=hours)
            
            try:
                async with AsyncSessionLocal() as session:
                    from app.db.models import Schedule
                    
                    schedule = Schedule(
                        idea_id=idea_id,
                        scheduled_at=scheduled_time,
                        status="scheduled"
                    )
                    session.add(schedule)
                    await session.commit()
                    
                    await query.edit_message_text(
                        f"⏰ تم جدولة الفكرة #{idea_id} للنشر في {scheduled_time.strftime('%Y-%m-%d %H:%M')} UTC"
                    )
                    
            except Exception as e:
                logger.error(f"Error scheduling idea {idea_id}: {e}")
                await query.edit_message_text(f"❌ خطأ في جدولة الفكرة #{idea_id}")
    
    async def handle_search_tag_specific(self, query, data):
        """Handle specific tag search"""
        tag = data.split("_")[-1]
        tag_map = {
            "stocks": "أسهم",
            "crypto": "عملات رقمية", 
            "metals": "ذهب وفضة",
            "realestate": "عقارات",
            "funds": "صناديق استثمار"
        }
        
        search_tag = tag_map.get(tag, tag)
        
        try:
            async with AsyncSessionLocal() as session:
                from sqlalchemy import text
                # Use PostgreSQL JSONB operator for array contains
                query_db = select(Idea).where(
                    text("tags @> :tag_array")
                ).params(tag_array=f'["{search_tag}"]').order_by(desc(Idea.created_at)).limit(10)
                
                result = await session.execute(query_db)
                ideas = result.scalars().all()
                
                if not ideas:
                    # Fallback to simple text search in tags if JSONB search fails
                    query_db_fallback = select(Idea).where(
                        Idea.tags.isnot(None)
                    ).order_by(desc(Idea.created_at))
                    
                    all_result = await session.execute(query_db_fallback)
                    all_ideas = all_result.scalars().all()
                    
                    # Filter manually
                    ideas = [idea for idea in all_ideas 
                            if idea.tags and search_tag in idea.tags][:10]
                
                if not ideas:
                    await query.edit_message_text(
                        f"لم يتم العثور على أفكار بتصنيف '{search_tag}'"
                    )
                    return
                
                await query.edit_message_text(
                    f"🏷️ نتائج البحث بتصنيف '{search_tag}'\n\nتم العثور على {len(ideas)} نتيجة:"
                )
                
                for idea in ideas:
                    await self.send_idea_summary(query.message.chat_id, idea)
                    
        except Exception as e:
            logger.error(f"Error in tag search: {e}")
            await query.edit_message_text("حدث خطأ أثناء البحث.")
    
    async def handle_search_score_specific(self, query, data):
        """Handle specific score search"""
        score_range = data.split("_")[-1]
        
        score_ranges = {
            "9-10": (9, 10),
            "7-8": (7, 8),
            "5-6": (5, 6),
            "3-4": (3, 4),
            "1-2": (1, 2)
        }
        
        min_score, max_score = score_ranges.get(score_range, (0, 10))
        
        try:
            async with AsyncSessionLocal() as session:
                query_db = select(Idea).where(
                    (Idea.investment_score >= min_score) & 
                    (Idea.investment_score <= max_score)
                ).order_by(desc(Idea.created_at)).limit(10)
                
                result = await session.execute(query_db)
                ideas = result.scalars().all()
                
                if not ideas:
                    await query.edit_message_text(
                        f"لم يتم العثور على أفكار بتقييم {score_range}"
                    )
                    return
                
                await query.edit_message_text(
                    f"📊 نتائج البحث بتقييم {score_range}\n\nتم العثور على {len(ideas)} نتيجة:"
                )
                
                for idea in ideas:
                    await self.send_idea_summary(query.message.chat_id, idea)
                    
        except Exception as e:
            logger.error(f"Error in score search: {e}")
            await query.edit_message_text("حدث خطأ أثناء البحث.")
    
    async def handle_fetch_new_ideas(self, query):
        """Handle manual fetch of new ideas"""
        await query.edit_message_text("🔄 جاري جلب فكرة جديدة...")
        
        try:
            # Import here to avoid circular imports
            from app.services.content_processor import ContentProcessor
            
            processor = ContentProcessor()
            # Process only 1 idea at a time to avoid API pressure
            count = await processor.process_new_content(force_recent=True, max_ideas=1)
            await processor.close()
            
            if count > 0:
                await query.edit_message_text(
                    f"✅ تم جلب ومعالجة {count} فكرة جديدة بنجاح!\n\n"
                    f"🔔 ستظهر في قسم 'الأفكار الجديدة' وتحتاج للاعتماد قبل النشر.\n\n"
                    f"💡 يمكنك الضغط على الزر مرة أخرى لجلب فكرة أخرى."
                )
                
                # Show the new idea immediately
                await asyncio.sleep(1)
                await self.show_latest_idea(query.from_user.id)
                
            else:
                await query.edit_message_text(
                    "ℹ️ لم يتم العثور على محتوى جديد من المصادر حالياً.\n\n"
                    "💡 جرب مرة أخرى لاحقاً أو تحقق من اتصال الإنترنت."
                )
                
        except Exception as e:
            logger.error(f"Error fetching new ideas: {e}")
            await query.edit_message_text(f"❌ خطأ في جلب الأفكار: {str(e)}")
    
    async def show_latest_idea(self, user_id: int):
        """Show the latest idea to user"""
        try:
            async with AsyncSessionLocal() as session:
                # Get the latest idea
                query = select(Idea).order_by(desc(Idea.created_at)).limit(1)
                result = await session.execute(query)
                idea = result.scalar_one_or_none()
                
                if idea:
                    await self.send_idea_summary(user_id, idea)
                    
        except Exception as e:
            logger.error(f"Error showing latest idea: {e}")
    
    async def handle_force_refresh(self, query, context):
        """Handle force refresh with timestamp"""
        try:
            current_time = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')
            
            async with AsyncSessionLocal() as session:
                # Count ideas
                pending_query = select(Idea).where(Idea.status == "pending")
                approved_query = select(Idea).where(Idea.approved == True)
                published_query = select(Idea).where(Idea.published == True)
                
                pending_result = await session.execute(pending_query)
                approved_result = await session.execute(approved_query)
                published_result = await session.execute(published_query)
                
                pending_count = len(pending_result.scalars().all())
                approved_count = len(approved_result.scalars().all())
                published_count = len(published_result.scalars().all())
            
            live_status = "🟢 مفعل" if self.live_updates_enabled.get(query.from_user.id) else "🔴 معطل"
            
            status_message = f"""
📊 حالة البوت - تم التحديث

✅ البوت نشط
⏰ آخر تحديث: {current_time}
🔄 التحديث المباشر: {live_status}

📈 الإحصائيات:
• أفكار قيد الانتظار: {pending_count}
• أفكار معتمدة: {approved_count} 
• أفكار منشورة: {published_count}
• إجمالي الأفكار: {pending_count + approved_count + published_count}

📺 القناة: {config.TELEGRAM_CHANNEL_ID}
            """
            
            keyboard = [
                [InlineKeyboardButton("🔄 تحديث", callback_data="force_refresh")],
                [InlineKeyboardButton("📥 جلب أفكار جديدة", callback_data="fetch_new_ideas")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(status_message, reply_markup=reply_markup)
            
        except Exception as e:
            logger.error(f"Error in handle_force_refresh: {e}")
            await query.edit_message_text("حدث خطأ أثناء التحديث.")
    
    async def handle_approve(self, query, data):
        """Handle approve button"""
        idea_id = int(data.split("_")[1])
        
        try:
            async with AsyncSessionLocal() as session:
                result = await session.execute(select(Idea).where(Idea.id == idea_id))
                idea = result.scalar_one_or_none()
                
                if idea:
                    idea.approved = True
                    idea.status = "approved"
                    session.add(idea)
                    await session.commit()
                    
                    # Send new message instead of editing when message has photo
                    await self.application.bot.send_message(
                        chat_id=query.message.chat_id,
                        text=f"✅ تم اعتماد الفكرة #{idea_id} بنجاح!",
                        reply_markup=InlineKeyboardMarkup([[
                            InlineKeyboardButton("📢 نشر الآن", callback_data=f"publish_{idea_id}"),
                            InlineKeyboardButton("⏰ جدولة", callback_data=f"schedule_{idea_id}")
                        ]])
                    )
                    logger.info(f"Idea {idea_id} approved by admin")
        except Exception as e:
            logger.error(f"Error approving idea {idea_id}: {e}")
            await self.application.bot.send_message(
                chat_id=query.message.chat_id,
                text=f"❌ خطأ في اعتماد الفكرة #{idea_id}"
            )
    
    async def handle_publish(self, query, data):
        """Handle publish button"""
        idea_id = int(data.split("_")[1])
        
        if self.publisher_callback:
            success = await self.publisher_callback(idea_id)
            if success:
                await query.edit_message_text(f"📢 تم نشر الفكرة #{idea_id} بنجاح!")
            else:
                await query.edit_message_text(f"❌ فشل نشر الفكرة #{idea_id}")
        else:
            await query.edit_message_text("خدمة النشر غير متاحة حالياً.")
    
    async def handle_details(self, query, data):
        """Handle details button"""
        idea_id = int(data.split("_")[1])
        
        try:
            async with AsyncSessionLocal() as session:
                result = await session.execute(select(Idea).where(Idea.id == idea_id))
                idea = result.scalar_one_or_none()
                
                if not idea:
                    await self.application.bot.send_message(
                        chat_id=query.message.chat_id,
                        text="الفكرة غير موجودة."
                    )
                    return
                
                message = f"""
📄 تفاصيل الفكرة #{idea.id}

📌 {idea.title_ar}

📝 الملخص الكامل:
{idea.summary_ar}

📊 التقييم الاستثماري: {idea.investment_score}/10
💭 المشاعر: {idea.sentiment}
🏷️ التصنيفات: {', '.join(idea.tags or [])}
🔗 الكلمات المفتاحية: {', '.join(idea.keywords or [])}

✅ معتمدة: {'نعم' if idea.approved else 'لا'}
📢 منشورة: {'نعم' if idea.published else 'لا'}
🖼️ صورة: {'نعم' if idea.image_url else 'لا'}

📅 تاريخ الإنشاء: {idea.created_at.strftime('%Y-%m-%d %H:%M')}
                """
                
                keyboard = [[InlineKeyboardButton("🔙 رجوع", callback_data="main_menu")]]
                reply_markup = InlineKeyboardMarkup(keyboard)
                
                # Send new message instead of editing
                await self.application.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=message,
                    reply_markup=reply_markup
                )
                
        except Exception as e:
            logger.error(f"Error showing details for idea {idea_id}: {e}")
            await self.application.bot.send_message(
                chat_id=query.message.chat_id,
                text="حدث خطأ أثناء عرض التفاصيل."
            )
    
    async def handle_delete(self, query, data):
        """Handle delete button"""
        idea_id = int(data.split("_")[1])
        
        keyboard = [
            [InlineKeyboardButton("✅ تأكيد الحذف", callback_data=f"confirm_delete_{idea_id}")],
            [InlineKeyboardButton("❌ إلغاء", callback_data="main_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(
            f"⚠️ هل أنت متأكد من حذف الفكرة #{idea_id}؟\n\nهذا الإجراء لا يمكن التراجع عنه.",
            reply_markup=reply_markup
        )
    
    async def handle_confirm_delete(self, query, data):
        """Handle confirmed delete"""
        idea_id = int(data.split("_")[2])
        
        try:
            async with AsyncSessionLocal() as session:
                result = await session.execute(select(Idea).where(Idea.id == idea_id))
                idea = result.scalar_one_or_none()
                
                if idea:
                    await session.delete(idea)
                    await session.commit()
                    
                    await query.edit_message_text(
                        f"🗑️ تم حذف الفكرة #{idea_id} بنجاح!"
                    )
                    logger.info(f"Idea {idea_id} deleted by admin")
                else:
                    await query.edit_message_text("❌ الفكرة غير موجودة.")
                    
        except Exception as e:
            logger.error(f"Error deleting idea {idea_id}: {e}")
            await query.edit_message_text(f"❌ خطأ في حذف الفكرة #{idea_id}")
    
    async def handle_schedule(self, query, data):
        """Handle schedule button"""
        idea_id = int(data.split("_")[1])
        
        keyboard = [
            [InlineKeyboardButton("⏰ خلال ساعة", callback_data=f"schedule_1h_{idea_id}")],
            [InlineKeyboardButton("🕐 خلال 3 ساعات", callback_data=f"schedule_3h_{idea_id}")],
            [InlineKeyboardButton("📅 خلال 6 ساعات", callback_data=f"schedule_6h_{idea_id}")],
            [InlineKeyboardButton("🌙 خلال 12 ساعة", callback_data=f"schedule_12h_{idea_id}")],
            [InlineKeyboardButton("🔙 رجوع", callback_data="main_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(
            f"⏰ جدولة نشر الفكرة #{idea_id}\n\nمتى تريد نشرها؟",
            reply_markup=reply_markup
        )
    
    async def handle_main_menu(self, query):
        """Handle main menu button"""
        welcome_message = """
🤖 القائمة الرئيسية

استخدم الأزرار أدناه للتحكم في البوت وإدارة المحتوى:

📊 حالة البوت - عرض حالة النظام والإحصائيات
📝 الأفكار الجديدة - عرض الأفكار قيد الانتظار
✅ الأفكار المعتمدة - عرض الأفكار المعتمدة
📢 الأفكار المنشورة - عرض الأفكار المنشورة
🔄 التحديث المباشر - تفعيل/إلغاء التحديثات الفورية
⚙️ الإعدادات - إعدادات البوت والنشر
        """
        
        # Send new message instead of editing when there might be photos
        try:
            await query.edit_message_text(welcome_message)
        except:
            # Fallback: send new message
            await self.application.bot.send_message(
                chat_id=query.message.chat_id,
                text=welcome_message,
                reply_markup=self.get_main_keyboard()
            )
    
    async def handle_refresh_status(self, query, context):
        """Handle refresh status button"""
        # Use force_refresh to avoid message duplication
        await self.handle_force_refresh(query, context)
    
    async def handle_refresh_stats(self, query, context):
        """Handle refresh statistics button"""
        try:
            async with AsyncSessionLocal() as session:
                # Detailed statistics
                total_query = select(Idea)
                total_result = await session.execute(total_query)
                total_ideas = len(total_result.scalars().all())
                
                # Today's statistics
                from datetime import date
                today = date.today()
                today_query = select(Idea).where(Idea.created_at >= today)
                today_result = await session.execute(today_query)
                today_ideas = len(today_result.scalars().all())
                
                # Sentiment distribution
                sentiments = {}
                all_ideas = total_result.scalars().all()
                for idea in all_ideas:
                    sentiment = idea.sentiment or 'unknown'
                    sentiments[sentiment] = sentiments.get(sentiment, 0) + 1
            
            stats_message = f"""
📈 إحصائيات مفصلة

📊 الإجمالي:
• إجمالي الأفكار: {total_ideas}
• أفكار اليوم: {today_ideas}

💭 توزيع المشاعر:
"""
            for sentiment, count in sentiments.items():
                stats_message += f"• {sentiment}: {count}\n"
            
            keyboard = [[InlineKeyboardButton("🔄 تحديث الإحصائيات", callback_data="refresh_stats")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(stats_message, reply_markup=reply_markup)
            
        except Exception as e:
            logger.error(f"Error in handle_refresh_stats: {e}")
            await query.edit_message_text("حدث خطأ أثناء تحديث الإحصائيات.")
    
    async def handle_publish_settings(self, query):
        """Handle publish settings"""
        # Get current settings from config
        from app.utils.config import config
        
        settings_message = f"""
📊 إعدادات النشر

🔧 الإعدادات الحالية:
• النشر التلقائي: مفعل
• فترة النشر: كل {config.PUBLISH_INTERVAL_HOURS} ساعات
• جلب المحتوى: كل {config.FETCH_INTERVAL_HOURS} ساعات
• التحقق من الجودة: مفعل
• نشر الصور: {'مفعل' if config.UNSPLASH_KEY else 'معطل - مفتاح Unsplash مفقود'}

📊 حالة المصادر:
• NewsAPI: {'🟢 متصل' if config.NEWSAPI_KEY else '🔴 مفتاح مفقود'}
• Finnhub: {'🟢 متصل' if config.FINNHUB_KEY else '🔴 مفتاح مفقود'}
• Alpha Vantage: {'🟢 متصل' if config.ALPHAVANTAGE_KEY else '🔴 مفتاح مفقود'}
• CoinGecko: {'🟢 متصل' if config.COINGECKO_KEY else '🔴 مفتاح مفقود'}
• Gemini AI: {'🟢 متصل' if config.GEMINI_API_KEY else '🔴 مفتاح مفقود'}

⚙️ خيارات التعديل:
        """
        
        keyboard = [
            [InlineKeyboardButton("🔄 تغيير فترة النشر", callback_data="change_publish_interval")],
            [InlineKeyboardButton("📊 تعديل عدد المنشورات", callback_data="change_posts_count")],
            [InlineKeyboardButton("✅ تفعيل/إلغاء النشر التلقائي", callback_data="toggle_auto_publish")],
            [InlineKeyboardButton("🔧 فحص المصادر", callback_data="test_sources")],
            [InlineKeyboardButton("🔙 رجوع للإعدادات", callback_data="main_settings")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(settings_message, reply_markup=reply_markup)
    
    async def handle_schedule_settings(self, query):
        """Handle schedule settings"""
        settings_message = """
⏰ إعدادات الجدولة

🕐 الإعدادات الحالية:
• جلب المحتوى: كل 6 ساعات
• معالجة الأفكار: تلقائياً
• أوقات النشر المفضلة: 9ص، 1ظ، 5م، 9م
• تجنب عطل نهاية الأسبوع: مفعل

⚙️ خيارات التعديل:
        """
        
        keyboard = [
            [InlineKeyboardButton("🕐 تغيير أوقات النشر", callback_data="change_publish_times")],
            [InlineKeyboardButton("📅 إعدادات أيام العمل", callback_data="change_work_days")],
            [InlineKeyboardButton("⏱️ تعديل فترة الجلب", callback_data="change_fetch_interval")],
            [InlineKeyboardButton("🔙 رجوع للإعدادات", callback_data="main_settings")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(settings_message, reply_markup=reply_markup)
    
    async def handle_notification_settings(self, query):
        """Handle notification settings"""
        settings_message = """
🔔 إعدادات الإشعارات

📱 الإعدادات الحالية:
• إشعارات الأفكار الجديدة: مفعل
• إشعارات النشر: مفعل
• إشعارات الأخطاء: مفعل
• التقارير اليومية: مفعل

⚙️ خيارات التعديل:
        """
        
        keyboard = [
            [InlineKeyboardButton("🆕 تفعيل/إلغاء إشعارات الأفكار", callback_data="toggle_idea_notifications")],
            [InlineKeyboardButton("📢 تفعيل/إلغاء إشعارات النشر", callback_data="toggle_publish_notifications")],
            [InlineKeyboardButton("❌ تفعيل/إلغاء إشعارات الأخطاء", callback_data="toggle_error_notifications")],
            [InlineKeyboardButton("🔙 رجوع للإعدادات", callback_data="main_settings")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(settings_message, reply_markup=reply_markup)
    
    async def handle_search_title(self, query, context):
        """Handle search by title"""
        search_message = """
🔍 البحث بالعنوان

أرسل العنوان أو جزء منه للبحث في الأفكار:

💡 أمثلة:
• "سهم أرامكو"
• "العملات الرقمية"  
• "الذهب"
• "صناديق الاستثمار"

اكتب ما تريد البحث عنه:
        """
        
        keyboard = [[InlineKeyboardButton("🔙 رجوع لخيارات البحث", callback_data="search_options")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(search_message, reply_markup=reply_markup)
        # Set user state for search using proper method
        try:
            context.user_data.clear()
            context.user_data.update({'search_mode': 'title'})
        except Exception as e:
            logger.warning(f"Could not set user_data: {e}")
            # Alternative: store search state globally
            self.search_states = getattr(self, 'search_states', {})
            self.search_states[query.from_user.id] = 'title'
    
    async def handle_search_tag(self, query):
        """Handle search by tag"""
        search_message = """
🏷️ البحث بالتصنيف

اختر التصنيف للبحث في الأفكار:
        """
        
        keyboard = [
            [InlineKeyboardButton("📈 أسهم", callback_data="search_tag_stocks")],
            [InlineKeyboardButton("💰 عملات رقمية", callback_data="search_tag_crypto")],
            [InlineKeyboardButton("🏅 ذهب وفضة", callback_data="search_tag_metals")],
            [InlineKeyboardButton("🏢 عقارات", callback_data="search_tag_realestate")],
            [InlineKeyboardButton("💼 صناديق استثمار", callback_data="search_tag_funds")],
            [InlineKeyboardButton("🔙 رجوع لخيارات البحث", callback_data="search_options")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(search_message, reply_markup=reply_markup)
    
    async def handle_search_score(self, query):
        """Handle search by investment score"""
        search_message = """
📊 البحث بالتقييم الاستثماري

اختر نطاق التقييم للبحث في الأفكار:
        """
        
        keyboard = [
            [InlineKeyboardButton("⭐ تقييم ممتاز (9-10)", callback_data="search_score_9-10")],
            [InlineKeyboardButton("🌟 تقييم جيد جداً (7-8)", callback_data="search_score_7-8")],
            [InlineKeyboardButton("✨ تقييم جيد (5-6)", callback_data="search_score_5-6")],
            [InlineKeyboardButton("💫 تقييم متوسط (3-4)", callback_data="search_score_3-4")],
            [InlineKeyboardButton("⚡ تقييم ضعيف (1-2)", callback_data="search_score_1-2")],
            [InlineKeyboardButton("🔙 رجوع لخيارات البحث", callback_data="search_options")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(search_message, reply_markup=reply_markup)
    
    async def show_search_options_callback(self, query):
        """Show search options via callback"""
        keyboard = [
            [InlineKeyboardButton("🔍 البحث بالعنوان", callback_data="search_title")],
            [InlineKeyboardButton("🏷️ البحث بالتصنيف", callback_data="search_tag")],
            [InlineKeyboardButton("📊 البحث بالتقييم", callback_data="search_score")],
            [InlineKeyboardButton("🔙 القائمة الرئيسية", callback_data="main_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(
            "🔍 خيارات البحث\n\nكيف تريد البحث في الأفكار؟",
            reply_markup=reply_markup
        )
    
    async def show_settings_callback(self, query):
        """Show settings via callback"""
        keyboard = [
            [InlineKeyboardButton("📊 إعدادات النشر", callback_data="publish_settings")],
            [InlineKeyboardButton("⏰ إعدادات الجدولة", callback_data="schedule_settings")],
            [InlineKeyboardButton("🔔 إعدادات الإشعارات", callback_data="notification_settings")],
            [InlineKeyboardButton("🔙 القائمة الرئيسية", callback_data="main_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(
            "⚙️ إعدادات البوت\n\nاختر القسم الذي تريد تعديله:",
            reply_markup=reply_markup
        )
    
    async def handle_toggle_settings(self, query, data):
        """Handle toggle settings buttons"""
        setting_name = data.replace("toggle_", "")
        
        # Store current settings state (you can expand this with database storage)
        current_settings = getattr(self, 'bot_settings', {})
        current_value = current_settings.get(setting_name, True)
        new_value = not current_value
        current_settings[setting_name] = new_value
        self.bot_settings = current_settings
        
        status = "مفعل" if new_value else "معطل"
        setting_display = {
            "idea_notifications": "إشعارات الأفكار الجديدة",
            "publish_notifications": "إشعارات النشر", 
            "error_notifications": "إشعارات الأخطاء",
            "auto_publish": "النشر التلقائي"
        }
        
        display_name = setting_display.get(setting_name, setting_name)
        
        await query.edit_message_text(
            f"✅ تم تحديث {display_name}\n\nالحالة الحالية: {status}",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 رجوع للإعدادات", callback_data="notification_settings")
            ]])
        )
    
    async def handle_change_settings(self, query, data):
        """Handle change settings buttons"""
        setting_name = data.replace("change_", "")
        
        setting_messages = {
            "publish_interval": "⏰ تغيير فترة النشر\n\nالفترة الحالية: كل 4 ساعات\nهذه الميزة قيد التطوير.",
            "posts_count": "📊 تعديل عدد المنشورات\n\nالعدد الحالي: 6 منشورات يومياً\nهذه الميزة قيد التطوير.",
            "publish_times": "🕐 تغيير أوقات النشر\n\nالأوقات الحالية: 9ص، 1ظ، 5م، 9م\nهذه الميزة قيد التطوير.",
            "work_days": "📅 إعدادات أيام العمل\n\nالأيام الحالية: الأحد - الخميس\nهذه الميزة قيد التطوير.",
            "fetch_interval": "⏱️ تعديل فترة الجلب\n\nالفترة الحالية: كل 6 ساعات\nهذه الميزة قيد التطوير."
        }
        
        message = setting_messages.get(setting_name, "هذه الميزة قيد التطوير.")
        
        await query.edit_message_text(
            message,
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 رجوع للإعدادات", callback_data="schedule_settings")
            ]])
        )
    
    async def handle_test_sources(self, query):
        """Test all data sources"""
        await query.edit_message_text("🔧 جاري فحص المصادر...")
        
        results = []
        
        try:
            # Import content processor
            from app.services.content_processor import ContentProcessor
            processor = ContentProcessor()
            
            # Test each source
            sources = ["newsapi", "finnhub", "alphavantage", "coingecko"]
            
            for source in sources:
                try:
                    content = await processor.fetch_single_source_batch(source, limit=1)
                    if content:
                        results.append(f"✅ {source.upper()}: {len(content)} عنصر")
                    else:
                        results.append(f"⚠️ {source.upper()}: لا توجد بيانات")
                except Exception as e:
                    results.append(f"❌ {source.upper()}: خطأ - {str(e)[:50]}")
            
            await processor.close()
            
            # Test image service
            try:
                image_url = await processor.unsplash.search_image("investment")
                if image_url:
                    results.append("✅ UNSPLASH: متصل")
                else:
                    results.append("⚠️ UNSPLASH: لا توجد صور")
            except Exception as e:
                results.append(f"❌ UNSPLASH: خطأ - {str(e)[:50]}")
            
            test_message = f"""
🔧 نتائج فحص المصادر

{chr(10).join(results)}

💡 تم الفحص في: {datetime.utcnow().strftime('%H:%M:%S UTC')}
            """
            
            await query.edit_message_text(
                test_message,
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔙 رجوع للإعدادات", callback_data="publish_settings")
                ]])
            )
            
        except Exception as e:
            await query.edit_message_text(
                f"❌ خطأ أثناء فحص المصادر: {str(e)}",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔙 رجوع للإعدادات", callback_data="publish_settings")
                ]])
            )
    
    async def perform_title_search(self, update: Update, context: ContextTypes.DEFAULT_TYPE, search_term: str):
        """Perform title search"""
        try:
            # Clear search mode
            try:
                if context.user_data:
                    context.user_data.pop('search_mode', None)
            except:
                # Clear from global search states
                search_states = getattr(self, 'search_states', {})
                search_states.pop(update.effective_user.id, None)
            
            async with AsyncSessionLocal() as session:
                # Search for ideas with title containing the search term
                query = select(Idea).where(
                    Idea.title_ar.ilike(f"%{search_term}%")
                ).order_by(desc(Idea.created_at)).limit(10)
                
                result = await session.execute(query)
                ideas = result.scalars().all()
                
                if not ideas:
                    await update.message.reply_text(
                        f"لم يتم العثور على أفكار تحتوي على '{search_term}'"
                    )
                    return
                
                await update.message.reply_text(
                    f"🔍 نتائج البحث عن '{search_term}'\n\nتم العثور على {len(ideas)} نتيجة:"
                )
                
                for idea in ideas:
                    await self.send_idea_summary(update.message.chat_id, idea)
                    
        except Exception as e:
            logger.error(f"Error in title search: {e}")
            await update.message.reply_text("حدث خطأ أثناء البحث.")
    
    async def error_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle errors"""
        logger.error(f"Update {update} caused error {context.error}")
    
    async def start(self):
        """Start the bot"""
        if not self.token:
            logger.error("Telegram bot token not configured")
            return
        
        self.application = Application.builder().token(self.token).build()
        
        # Add handlers
        self.application.add_handler(CommandHandler("start", self.start_command))
        self.application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message))
        self.application.add_handler(CallbackQueryHandler(self.button_callback))
        self.application.add_error_handler(self.error_handler)
        
        # Start bot
        await self.application.initialize()
        await self.application.start()
        await self.application.updater.start_polling()
        
        logger.info("Telegram bot started successfully")
    
    async def stop(self):
        """Stop the bot"""
        if self.application:
            await self.application.updater.stop()
            await self.application.stop()
            await self.application.shutdown()
            logger.info("Telegram bot stopped")
    
    async def send_message_to_admin(self, message: str):
        """Send message to admin"""
        if self.application and self.admin_id:
            try:
                await self.application.bot.send_message(
                    chat_id=self.admin_id,
                    text=message
                )
            except Exception as e:
                logger.error(f"Error sending message to admin: {e}")
    
    async def notify_new_idea(self, idea_id: int):
        """Notify admin about new idea"""
        if not self.application or not self.admin_id:
            return
        
        try:
            async with AsyncSessionLocal() as session:
                result = await session.execute(select(Idea).where(Idea.id == idea_id))
                idea = result.scalar_one_or_none()
                
                if idea:
                    # Send notification to all users with live updates enabled
                    for user_id, enabled in self.live_updates_enabled.items():
                        if enabled:
                            await self.send_idea_summary(user_id, idea)
                    
        except Exception as e:
            logger.error(f"Error notifying about new idea {idea_id}: {e}")
    
    async def publish_to_channel(self, idea_id: int) -> bool:
        """Publish idea to channel"""
        try:
            async with AsyncSessionLocal() as session:
                result = await session.execute(select(Idea).where(Idea.id == idea_id))
                idea = result.scalar_one_or_none()
                
                if not idea or not idea.approved:
                    logger.warning(f"Idea {idea_id} not found or not approved")
                    return False
                
                # Prepare message
                message = f"""
📊 {idea.title_ar}

{idea.summary_ar}

💰 التقييم الاستثماري: {idea.investment_score}/10
💭 المشاعر السوقية: {idea.sentiment}

🏷️ {' '.join([f'#{tag}' for tag in (idea.tags or [])])}
                """
                
                # Try to send with image first
                success = False
                if idea.image_url and self.application:
                    try:
                        await self.application.bot.send_photo(
                            chat_id=self.channel_id,
                            photo=idea.image_url,
                            caption=message,
                            parse_mode='HTML'
                        )
                        success = True
                        logger.info(f"Published idea {idea_id} with image to channel")
                    except Exception as img_error:
                        logger.warning(f"Failed to send image for idea {idea_id}: {img_error}")
                        # Fall back to text message
                        success = False
                
                # Send as text message if image failed or no image
                if not success and self.application:
                    try:
                        await self.application.bot.send_message(
                            chat_id=self.channel_id,
                            text=message,
                            parse_mode='HTML'
                        )
                        success = True
                        logger.info(f"Published idea {idea_id} as text to channel")
                    except Exception as text_error:
                        logger.error(f"Failed to send text message for idea {idea_id}: {text_error}")
                        return False
                
                if success:
                    # Update idea status
                    idea.published = True
                    idea.published_at = datetime.utcnow()
                    session.add(idea)
                    await session.commit()
                    return True
                
                return False
                
        except Exception as e:
            logger.error(f"Error publishing idea {idea_id}: {e}")
            return False
