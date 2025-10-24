import asyncio
import sys
import logging
import os
import json
from datetime import datetime

from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ConversationHandler,
    ContextTypes,
    MessageHandler,
    filters,
)
from telegram.request import HTTPXRequest
from telegram.ext import filters as ptb_filters
from telegram.constants import ParseMode

os.environ["TZ"] = "UTC"

# Ensure a compatible event loop on Windows (fixes asyncio issues on Python 3.14+)
if sys.platform == "win32":
    try:
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    except Exception:
        pass

# Conversation states
CLASS_STATE, FULL_NAME_STATE, CONFIRM_STATE = range(3)

# To-do list conversation states
ADD_TASK_TEXT = range(20, 21)

# --- Data Model ---
# User profiles (for registration and analytics)
user_profiles: dict[int, dict[str, str]] = {}
# user_profiles = { telegram_user_id: { 'full_name': ..., 'username': ..., 'class_name': ... } }

# To-Do List data structure
user_todo_lists: dict[int, dict[str, list[dict[str, str]]]] = {}
# user_todo_lists = {
#   telegram_user_id: {
#       'pending': [ { 'text': '...', 'date': '...', 'category': '...' }, ...],
#       'completed': [ { ... }, ...],
#   },
# }
TODO_STATUSES = ["pending", "completed"]

# Removed complex reading goals system - keeping it simple

# Global set to store registered user IDs for message forwarding
registered_users: set[int] = set()

# Persistence file paths
DATA_DIR = "bot_data"
USER_PROFILES_FILE = os.path.join(DATA_DIR, "user_profiles.json")
TODO_LIST_FILE = os.path.join(DATA_DIR, "todo_list.json") # Renamed from book_tracker.json
REGISTERED_USERS_FILE = os.path.join(DATA_DIR, "registered_users.json")
# Removed reading goals file - keeping it simple

# Ensure data directory exists
os.makedirs(DATA_DIR, exist_ok=True)

# Configure logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


# --- Persistence Functions ---
def save_data():
    """Save all bot data to files"""
    try:
        with open(USER_PROFILES_FILE, 'w', encoding='utf-8') as f:
            json.dump(user_profiles, f, ensure_ascii=False, indent=2)
        
        with open(TODO_LIST_FILE, 'w', encoding='utf-8') as f:
            json.dump(user_todo_lists, f, ensure_ascii=False, indent=2)
        
        with open(REGISTERED_USERS_FILE, 'w', encoding='utf-8') as f:
            json.dump(list(registered_users), f, ensure_ascii=False, indent=2)
        
        # Removed reading goals save - keeping it simple
        
        logger.info("Data saved successfully")
    except Exception as e:
        logger.error(f"Failed to save data: {e}")

def load_data():
    """Load all bot data from files"""
    global user_profiles, user_todo_lists, registered_users
    
    try:
        if os.path.exists(USER_PROFILES_FILE):
            with open(USER_PROFILES_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                user_profiles = {int(k): v for k, v in data.items()}
        
        if os.path.exists(TODO_LIST_FILE):
            with open(TODO_LIST_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                user_todo_lists = {int(k): v for k, v in data.items()}
        
        if os.path.exists(REGISTERED_USERS_FILE):
            with open(REGISTERED_USERS_FILE, 'r', encoding='utf-8') as f:
                registered_users = set(json.load(f))
        
        # Removed reading goals load - keeping it simple
        
        logger.info("Data loaded successfully")
    except Exception as e:
        logger.error(f"Failed to load data: {e}")

def load_config() -> tuple[str, str]:
    load_dotenv()
    bot_token = os.getenv("TELEGRAM_TOKEN")
    channel_id_env = os.getenv("TELEGRAM_CHANNEL_ID")
    if not bot_token or not channel_id_env:
        raise RuntimeError("TELEGRAM_TOKEN or TELEGRAM_CHANNEL_ID is not set")
    return bot_token, channel_id_env.strip()

async def user_is_registered(user_id: int) -> bool:
    return user_id in user_profiles

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return
        
    user_id = user.id
    if await user_is_registered(user_id):
        reply_keyboard = [
            [KeyboardButton("📋 Mening Vazifalarim"), KeyboardButton("💬 Mentorlar bilan Suhbat")],
            [KeyboardButton("📊 Statistika"), KeyboardButton("⚙️ Sozlamalar")],
            [KeyboardButton("❌ Chiqish")]
        ]
        markup = ReplyKeyboardMarkup(reply_keyboard, resize_keyboard=True)
        msg = f"🎉 Salom, {user.full_name}!\n\n✨ Siz ro'yxatdan o'tgansiz. Quyidagi xizmatlardan foydalaning:\n\n📋 Vazifalar - o'z vazifalaringizni boshqaring\n💬 Mentorlar - tajribali mentorlar bilan suhbatlash\n📊 Statistika - o'z natijalaringizni ko'ring"
        await update.message.reply_text(msg, reply_markup=markup)
    else:
        keyboard = [
            [InlineKeyboardButton("🚀 Ro'yxatdan o'tish", callback_data="register")],
            [InlineKeyboardButton("ℹ️ Bot haqida", callback_data="about")],
            [InlineKeyboardButton("❌ Chiqish", callback_data="cancel")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        msg = "🌟 Xush kelibsiz!\n\n🎯 Bu bot sizga vazifalaringizni boshqarish va mentorlar bilan bog'lanish imkonini beradi.\n\n✨ To'liq imkoniyatlar uchun ro'yxatdan o'ting!"
        await update.message.reply_text(msg, reply_markup=reply_markup)

# --- Profile Deletion ---
async def delete_profile_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = query.from_user.id
    if user_id in user_profiles:
        user_profiles.pop(user_id, None)
        user_todo_lists.pop(user_id, None)
        registered_users.discard(user_id)
        save_data()
        msg = "🗑 Profilingiz va barcha ma'lumotlaringiz o'chirildi. Yangi ro'yxatdan o'tish uchun /start bosing."
        await query.message.reply_text(msg, reply_markup=ReplyKeyboardRemove())
        await query.answer()
    else:
        msg = "🤷‍♂️ Profil topilmadi!"
    await query.edit_message_text(msg)

# --- Main Menu Handler ---
async def main_menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle main menu display for inline buttons"""
    user = update.effective_user
    if not user:
        return
    
    user_id = user.id
    if await user_is_registered(user_id):
        text = (
            f"🎉 Salom, {user.full_name}!\n\n"
            f"✨ Siz ro'yxatdan o'tgansiz. Quyidagi xizmatlardan foydalaning:\n\n"
            f"📋 Vazifalar - o'z vazifalaringizni boshqaring\n"
            f"💬 Mentorlar - tajribali mentorlar bilan suhbatlash\n"
            f"📊 Statistika - o'z natijalaringizni ko'ring\n"
            f"⚙️ Sozlamalar - profil sozlamalari"
        )
        
        keyboard = [
            [InlineKeyboardButton("📋 Mening Vazifalarim", callback_data="todo_menu")],
            [InlineKeyboardButton("💬 Mentorlar bilan Suhbat", callback_data="mentor_chat")],
            [InlineKeyboardButton("📊 Statistika", callback_data="detailed_stats")],
            [InlineKeyboardButton("⚙️ Sozlamalar", callback_data="settings_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if update.callback_query:
            await update.callback_query.edit_message_text(text, reply_markup=reply_markup)
        else:
            await update.message.reply_text(text, reply_markup=reply_markup)
    else:
        keyboard = [
            [InlineKeyboardButton("🚀 Ro'yxatdan o'tish", callback_data="register")],
            [InlineKeyboardButton("ℹ️ Bot haqida", callback_data="about")],
            [InlineKeyboardButton("❌ Chiqish", callback_data="cancel")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        text = (
            "🌟 Xush kelibsiz!\n\n"
            "🎯 Bu bot sizga vazifalaringizni boshqarish va mentorlar bilan bog'lanish imkonini beradi.\n\n"
            "✨ To'liq imkoniyatlar uchun ro'yxatdan o'ting!"
        )
        
        if update.callback_query:
            await update.callback_query.edit_message_text(text, reply_markup=reply_markup)
        else:
            await update.message.reply_text(text, reply_markup=reply_markup)

# --- Main Button Router ---
async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    action = query.data
    
    if action == "register":
        await register_entry(update, context)
    elif action == "cancel":
        await query.edit_message_text("Bekor qilindi. /start bilan qayta boshlashingiz mumkin.")
    elif action == "delete_profile":
        await delete_profile_handler(update, context)
    elif action == "back_to_main":
        await main_menu_handler(update, context)
    # To-Do List actions
    elif action == "todo_menu":
        await todo_list_menu(update, context)
    elif action == "add_task":
        return await add_task_entry(update, context)
    elif action == "pending_tasks":
        await task_list_handler(update, context, "pending")
    elif action == "completed_tasks":
        await task_list_handler(update, context, "completed")
    elif action.startswith("taskaction_"):
        await task_action_callback(update, context)
    elif action.startswith("deletetask_"):
        await task_delete_callback(update, context)
    elif action.startswith("movetask_"):
        await task_move_callback(update, context)
    # Mentor Chat actions
    elif action == "mentor_chat":
        await mentor_chat_panel(update, context)
    # Statistics and Settings actions
    elif action == "detailed_stats":
        await detailed_stats_handler(update, context)
    elif action == "settings_menu":
        await settings_handler(update, context)
    elif action == "about":
        await about_handler(update, context)
    else:
        await query.edit_message_text("❗️ Notanish buyruq. /start bilan qayta boshlang.")

# --- Registration Conversation ---
async def register_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user_id = update.effective_user.id
    if await user_is_registered(user_id):
        msg = "Siz allaqachon ro'yxatdan o'tgansiz!"
        if update.callback_query:
            await update.callback_query.edit_message_text(msg)
        else:
            await update.message.reply_text(msg)
        return ConversationHandler.END
    
    message_text = "Keling, ro'yxatdan o'tamiz.\n\n1) Qaysi sinfdasiz? (Masalan: '9-03', '5-04')"
    if update.callback_query:
        await update.callback_query.edit_message_text(message_text)
    else:
        await update.message.reply_text(message_text)
    return CLASS_STATE

async def capture_class(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["class_name"] = update.message.text.strip()
    await update.message.reply_text("2) To'liq ismingizni kiriting (Masalan: Ali Valiyev).")
    return FULL_NAME_STATE

async def capture_full_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["full_name"] = update.message.text.strip()
    user = update.effective_user
    context.user_data["username"] = user.username or "none"
    
    summary = (
        "Ma'lumotlaringizni tasdiqlang:\n\n"
        f"🎓 Sinf: {context.user_data['class_name']}\n"
        f"👤 Ism: {context.user_data['full_name']}\n"
        f"🔗 Telegram: @{context.user_data['username']}\n\n"
        "Tasdiqlaysizmi? ('ha' yoki 'yoq')"
    )
    await update.message.reply_text(summary)
    return CONFIRM_STATE

async def confirm_submission(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip().lower()
    if text in ["ha", "yes"]:
        user = update.effective_user
        user_id = user.id
        
        user_profiles[user_id] = {
            "class_name": context.user_data["class_name"],
            "full_name": context.user_data["full_name"],
            "username": context.user_data["username"],
        }
        registered_users.add(user_id)
        save_data()

        # Notify admin channel
        _, channel_id = load_config()
        profile_link = f"@{user.username}" if user.username else f"tg://user?id={user_id}"
        channel_message = (
            "✅ Yangi foydalanuvchi ro'yxatdan o'tdi\n"
            "---------------------------\n"
            f"Sinf: {user_profiles[user_id]['class_name']}\n"
            f"Ism: {user_profiles[user_id]['full_name']}\n"
            f"Profil: {profile_link}\n"
            f"ID: {user_id}"
        )
        try:
            await context.bot.send_message(chat_id=channel_id, text=channel_message)
        except Exception as e:
            logger.error(f"Failed to send registration to channel: {e}")

        await update.message.reply_text("🎉 Rahmat! Siz muvaffaqiyatli ro'yxatdan o'tdingiz.")
        await start_command(update, context) # Show main menu
        context.user_data.clear()
        return ConversationHandler.END
    else:
        await update.message.reply_text("Bekor qilindi. Qaytadan boshlash uchun /start bosing.")
        context.user_data.clear()
        return ConversationHandler.END

async def cancel_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Okay, jarayon bekor qilindi.")
    context.user_data.clear()
    context.user_data['conversation_cancelled'] = True
    return ConversationHandler.END

# --- To-Do List Handlers ---
async def todo_list_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    if user_id not in user_todo_lists:
        user_todo_lists[user_id] = {status: [] for status in TODO_STATUSES}
        save_data()
    
    pending_count = len(user_todo_lists[user_id].get('pending', []))
    completed_count = len(user_todo_lists[user_id].get('completed', []))
    total_tasks = pending_count + completed_count
    
    # Calculate completion percentage
    completion_rate = (completed_count / total_tasks * 100) if total_tasks > 0 else 0
    
    text = (
        f"📋 *Mening Vazifalarim*\n\n"
        f"📊 *Statistika:*\n"
        f"🔢 Jami vazifalar: {total_tasks}\n"
        f"⏳ Bajarilmagan: {pending_count}\n"
        f"✅ Bajarilgan: {completed_count}\n"
        f"📈 Bajarilish foizi: {completion_rate:.1f}%\n\n"
        f"🎯 *Kerakli bo'limni tanlang:*"
    )
    
    # Progress bar emoji
    progress_emoji = "🟩" * int(completion_rate // 20) + "⬜" * (5 - int(completion_rate // 20))
    if completion_rate > 0:
        text += f"\n\n📊 Progress: {progress_emoji} {completion_rate:.1f}%"
    
    keyboard = [
        [InlineKeyboardButton("✨ Yangi vazifa qo'shish", callback_data="add_task")],
        [InlineKeyboardButton(f"⏳ Bajarilmagan ({pending_count})", callback_data="pending_tasks")],
        [InlineKeyboardButton(f"✅ Bajarilgan ({completed_count})", callback_data="completed_tasks")],
        [InlineKeyboardButton("📊 Batafsil statistika", callback_data="detailed_stats")],
        [InlineKeyboardButton("🏠 Asosiy menyu", callback_data="back_to_main")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=reply_markup, parse_mode="Markdown")
    else:
        await update.message.reply_text(text, reply_markup=reply_markup, parse_mode="Markdown")

def get_task_list_text(user_id, status):
    tasks = user_todo_lists.get(user_id, {}).get(status, [])
    if not tasks:
        if status == "pending":
            return "🎯 Hozircha bajarilmagan vazifalar yo'q!\n\n✨ Yangi vazifa qo'shing va muvaffaqiyatga erishing!"
        else:
            return "🏆 Hozircha bajarilgan vazifalar yo'q!\n\n💪 Vazifalaringizni bajaring va bu yerda ko'ring!"
    
    text = ""
    for i, task in enumerate(tasks, 1):
        # Add different emojis based on task length/complexity
        if len(task['text']) > 50:
            emoji = "🔥"  # Complex task
        elif len(task['text']) > 20:
            emoji = "⭐"  # Medium task
        else:
            emoji = "💫"  # Simple task
            
        text += f"\n{emoji} *{i}. {task['text']}*\n"
        text += f"   📅 Qo'shilgan: {task['date']}\n"
        if status == "completed":
            text += f"   🎉 Muvaffaqiyatli bajarildi!\n"
    return text.strip()

async def task_list_handler(update: Update, context: ContextTypes.DEFAULT_TYPE, status: str):
    user_id = update.effective_user.id
    tasks = user_todo_lists.get(user_id, {}).get(status, [])
    
    status_labels = {
        "pending": "⏳ Bajarilmagan Vazifalar", 
        "completed": "✅ Bajarilgan Vazifalar"
    }
    header = status_labels.get(status, "📋 Vazifalar")
    
    text = f"*{header}*\n\n" + get_task_list_text(user_id, status)
    
    buttons = []
    if tasks:
        for idx, task in enumerate(tasks):
            # Truncate task text for button display
            task_text = (task['text'][:20] + '...') if len(task['text']) > 20 else task['text']
            # Add emoji based on task complexity
            if len(task['text']) > 50:
                emoji = "🔥"
            elif len(task['text']) > 20:
                emoji = "⭐"
            else:
                emoji = "💫"
            buttons.append([
                InlineKeyboardButton(f"{emoji} {idx+1}. {task_text}", callback_data=f"taskaction_{status}_{idx}")
            ])
    
    buttons.append([InlineKeyboardButton("✨ Yangi vazifa qo'shish", callback_data="add_task")])
    buttons.append([InlineKeyboardButton("📊 Statistika", callback_data="detailed_stats")])
    buttons.append([InlineKeyboardButton("⬅️ Orqaga", callback_data="todo_menu")])
    
    reply_markup = InlineKeyboardMarkup(buttons)
    await update.callback_query.edit_message_text(text, reply_markup=reply_markup, parse_mode="Markdown")

async def add_task_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['in_conversation'] = True # Flag to avoid reply keyboard handler conflict
    context.user_data['conversation_cancelled'] = False # Reset cancellation flag
    text = (
        "✨ *Yangi Vazifa Qo'shish*\n\n"
        "📝 Vazifa matnini kiriting:\n\n"
        "💡 *Maslahatlar:*\n"
        "• Aniq va tushunarli yozing\n"
        "• Kichik qadamlarga bo'ling\n"
        "• Muddati bor bo'lsa, qo'shing\n\n"
        "📚 *Kitob o'qish uchun misollar:*\n"
        "• 'Harry Potter kitobining 1-bobini o'qish'\n"
        "• 'Matematika darsligi 10-15 sahifalarini o'qish'\n"
        "• 'Ingliz tili kitobidan 5 ta so'z yodlash'\n\n"
        "❌ Bekor qilish uchun /cancel bosing"
    )
    await update.callback_query.edit_message_text(text, parse_mode="Markdown")
    return ADD_TASK_TEXT

async def add_task_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    # Check if conversation was cancelled
    if context.user_data.get('conversation_cancelled'):
        context.user_data.clear()
        return ConversationHandler.END
    
    task_text = update.message.text.strip()
    user_id = update.effective_user.id
    
    if not task_text:
        await update.message.reply_text("❌ Vazifa matni bo'sh bo'lishi mumkin emas!")
        return ADD_TASK_TEXT
    
    # Auto-categorize tasks based on content
    category = "general"
    if any(keyword in task_text.lower() for keyword in ['kitob', 'o\'qish', 'bob', 'sahifa', 'chapter', 'book', 'read', 'page']):
        category = "reading"
    elif any(keyword in task_text.lower() for keyword in ['matematika', 'math', 'hisob', 'algebra', 'geometriya']):
        category = "math"
    elif any(keyword in task_text.lower() for keyword in ['ingliz', 'english', 'til', 'language', 'so\'z', 'word']):
        category = "language"
    elif any(keyword in task_text.lower() for keyword in ['tarix', 'history', 'geografiya', 'geography']):
        category = "social"
    elif any(keyword in task_text.lower() for keyword in ['fizika', 'physics', 'kimyo', 'chemistry', 'biologiya', 'biology']):
        category = "science"
    
    task = {
        "text": task_text,
        "date": datetime.utcnow().strftime("%Y-%m-%d %H:%M"),
        "category": category
    }
    
    if user_id not in user_todo_lists:
        user_todo_lists[user_id] = {status: [] for status in TODO_STATUSES}
    
    user_todo_lists[user_id]['pending'].append(task)
    save_data()
    
    # Determine task complexity emoji
    if len(task_text) > 50:
        emoji = "🔥"
        complexity = "Murakkab"
    elif len(task_text) > 20:
        emoji = "⭐"
        complexity = "O'rta"
    else:
        emoji = "💫"
        complexity = "Oddiy"
    
    # Category emoji mapping
    category_emojis = {
        "reading": "📚",
        "math": "🔢",
        "language": "🌐",
        "social": "🌍",
        "science": "🔬",
        "general": "📝"
    }
    
    success_text = (
        f"🎉 *Vazifa muvaffaqiyatli qo'shildi!*\n\n"
        f"{emoji} *Vazifa:* {task_text}\n"
        f"📊 *Murakkablik:* {complexity}\n"
        f"🏷️ *Kategoriya:* {category_emojis.get(category, '📝')} {category.title()}\n"
        f"📅 *Qo'shilgan sana:* {task['date']}\n\n"
        f"💪 Endi uni bajarishga harakat qiling!"
    )
    
    await update.message.reply_text(success_text, parse_mode="Markdown")
    context.user_data.clear() # End conversation
    await todo_list_menu(update, context)
    return ConversationHandler.END

async def task_action_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    _, status, idx_str = query.data.split("_")
    idx = int(idx_str)
    user_id = query.from_user.id
    
    task = user_todo_lists[user_id][status][idx]
    
    # Determine task complexity emoji
    if len(task['text']) > 50:
        emoji = "🔥"
        complexity = "Murakkab"
    elif len(task['text']) > 20:
        emoji = "⭐"
        complexity = "O'rta"
    else:
        emoji = "💫"
        complexity = "Oddiy"
    
    text = (
        f"📋 *Vazifa Tafsilotlari*\n\n"
        f"{emoji} *Vazifa:* {task['text']}\n"
        f"📊 *Murakkablik:* {complexity}\n"
        f"📅 *Qo'shilgan sana:* {task['date']}\n"
        f"📊 *Holat:* {'⏳ Bajarilmagan' if status == 'pending' else '✅ Bajarilgan'}\n\n"
        f"🎯 *Kerakli amalni tanlang:*"
    )
    
    buttons = [
        [InlineKeyboardButton("🗑 O'chirish", callback_data=f"deletetask_{status}_{idx}")]
    ]
    if status == "pending":
        buttons.append([InlineKeyboardButton("✅ Bajarildi deb belgilash", callback_data=f"movetask_{status}_{idx}_completed")])
    else:
        buttons.append([InlineKeyboardButton("⏳ Bajarilmagan deb belgilash", callback_data=f"movetask_{status}_{idx}_pending")])
        
    buttons.append([InlineKeyboardButton("⬅️ Orqaga", callback_data=f"{status}_tasks")])
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(buttons), parse_mode="Markdown")

async def task_delete_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    _, status, idx_str = query.data.split("_")
    idx = int(idx_str)
    user_id = query.from_user.id
    
    removed = user_todo_lists[user_id][status].pop(idx)
    save_data()
    
    # Determine complexity emoji for the deleted task
    if len(removed['text']) > 50:
        emoji = "🔥"
    elif len(removed['text']) > 20:
        emoji = "⭐"
    else:
        emoji = "💫"
    
    text = (
        f"🗑 *Vazifa o'chirildi*\n\n"
        f"{emoji} *Vazifa:* {removed['text']}\n"
        f"📅 *O'chirilgan sana:* {datetime.utcnow().strftime('%Y-%m-%d %H:%M')}\n\n"
        f"✅ Vazifa muvaffaqiyatli o'chirildi!"
    )
    
    await query.edit_message_text(text, parse_mode="Markdown")
    await task_list_handler(update, context, status)

async def task_move_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    _, old_status, idx_str, new_status = query.data.split("_")
    idx = int(idx_str)
    user_id = query.from_user.id
    
    task = user_todo_lists[user_id][old_status].pop(idx)
    user_todo_lists[user_id][new_status].append(task)
    save_data()
    
    # Determine complexity emoji
    if len(task['text']) > 50:
        emoji = "🔥"
    elif len(task['text']) > 20:
        emoji = "⭐"
    else:
        emoji = "💫"
    
    status_labels = {
        "pending": "⏳ Bajarilmagan",
        "completed": "✅ Bajarilgan"
    }
    
    text = (
        f"🎉 *Vazifa holati o'zgartirildi*\n\n"
        f"{emoji} *Vazifa:* {task['text']}\n"
        f"📊 *Yangi holat:* {status_labels.get(new_status, new_status)}\n"
        f"📅 *O'zgartirilgan sana:* {datetime.utcnow().strftime('%Y-%m-%d %H:%M')}\n\n"
    )
    
    if new_status == "completed":
        text += "🏆 Tabriklaymiz! Vazifa bajarildi!"
    else:
        text += "⏳ Vazifa bajarilmagan ro'yxatiga qaytarildi."
    
    await query.edit_message_text(text, parse_mode="Markdown")
    await task_list_handler(update, context, old_status)

# --- Mentor Chat Panel ---
async def mentor_chat_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "💬 *Mentorlar bilan Suhbat*\n\n"
        "🎓 *Mentorlar:*\n\n"
        "👨‍💻 *@TheEgoistOfAllTime* - Odilov Odil\n"
        "👨‍💻 *@EAziza_07* - Egamberdiyeva Aziza\n"
        "👨‍💻 *@nurmuhammadabdulhayev* - Abdulhayev Nurmuhammad\n"
        "💡 *Mentorlar bilan bog'lanish uchun tugmalardan foydalaning:*\n"
        "• Shaxsiy suhbat boshlash\n"
        "• Savollar berish\n"
        "• Maslahat olish\n\n"
        "✨ *Maslahat:* Savollaringizni aniq va tushunarli yozing!"
    )
    
    keyboard = [
        [InlineKeyboardButton("👨‍💻 Odil", url="https://t.me/TheEgoistOfAllTime")],
        [InlineKeyboardButton("👨‍💻 Aziza", url="https://t.me/EAziza_07")],
        [InlineKeyboardButton("👨‍💻 Nurmuhammad", url="https://t.me/nurmuhammadabdulhayev")],
        [InlineKeyboardButton("📋 Mening Vazifalarim", callback_data="todo_menu")],
        [InlineKeyboardButton("🏠 Asosiy menyu", callback_data="back_to_main")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=reply_markup, parse_mode="Markdown")
    else:
        await update.message.reply_text(text, reply_markup=reply_markup, parse_mode="Markdown")

# Removed complex reading goals handler - keeping it simple

# --- Statistics Handler ---
async def detailed_stats_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id not in user_todo_lists:
        user_todo_lists[user_id] = {status: [] for status in TODO_STATUSES}
        save_data()
    
    pending_tasks = user_todo_lists[user_id].get('pending', [])
    completed_tasks = user_todo_lists[user_id].get('completed', [])
    all_tasks = pending_tasks + completed_tasks
    total_tasks = len(all_tasks)
    
    # Calculate completion rate
    completion_rate = (len(completed_tasks) / total_tasks * 100) if total_tasks > 0 else 0
    
    # Calculate average task length
    avg_length = sum(len(task['text']) for task in all_tasks) / len(all_tasks) if all_tasks else 0
    
    # Task complexity analysis
    complex_tasks = [task for task in all_tasks if len(task['text']) > 50]
    medium_tasks = [task for task in all_tasks if 20 < len(task['text']) <= 50]
    simple_tasks = [task for task in all_tasks if len(task['text']) <= 20]
    
    # Simple reading task detection
    reading_tasks = [task for task in all_tasks if any(keyword in task['text'].lower() for keyword in 
                     ['kitob', 'o\'qish', 'bob', 'sahifa', 'chapter', 'book', 'read', 'page'])]
    completed_reading_tasks = [task for task in completed_tasks if any(keyword in task['text'].lower() for keyword in 
                                ['kitob', 'o\'qish', 'bob', 'sahifa', 'chapter', 'book', 'read', 'page'])]
    
    text = (
        f"📊 *Batafsil Statistika*\n\n"
        f"📈 *Umumiy ko'rsatkichlar:*\n"
        f"🔢 Jami vazifalar: {total_tasks}\n"
        f"⏳ Bajarilmagan: {len(pending_tasks)}\n"
        f"✅ Bajarilgan: {len(completed_tasks)}\n"
        f"📊 Bajarilish foizi: {completion_rate:.1f}%\n\n"
        f"📝 *Vazifa tahlili:*\n"
        f"🔥 Murakkab vazifalar: {len(complex_tasks)}\n"
        f"⭐️ O'rta vazifalar: {len(medium_tasks)}\n"
        f"💫 Oddiy vazifalar: {len(simple_tasks)}\n"
        f"📏 O'rtacha uzunlik: {avg_length:.1f} belgi\n\n"
        f"📚 *O'qish vazifalari:*\n"
        f"📖 Jami o'qish vazifalari: {len(reading_tasks)}\n"
        f"✅ Bajarilgan o'qish vazifalari: {len(completed_reading_tasks)}\n\n"
    )
    
    # Progress visualization
    progress_emoji = "🟩" * int(completion_rate // 20) + "⬜" * (5 - int(completion_rate // 20))
    text += f"📊 Umumiy progress: {progress_emoji} {completion_rate:.1f}%\n\n"
    
    # Simple achievement system
    if len(completed_tasks) >= 10:
        text += f"🏆 *Yutuq:* 10 ta vazifa bajarildi!\n\n"
    
    # Motivational message
    if completion_rate >= 80:
        text += "🏆 Ajoyib! Siz juda samarali ishlayapsiz!"
    elif completion_rate >= 50:
        text += "💪 Yaxshi! Davom eting, siz to'g'ri yo'ldasiz!"
    elif completion_rate > 0:
        text += "🎯 Boshlash yaxshi! Endi davom eting!"
    else:
        text += "🚀 Keling, birinchi vazifani qo'shamiz!"
    
    keyboard = [
        [InlineKeyboardButton("📋 Vazifalar ro'yxati", callback_data="todo_menu")],
        [InlineKeyboardButton("🏠 Asosiy menyu", callback_data="back_to_main")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=reply_markup, parse_mode="Markdown")
    else:
        await update.message.reply_text(text, reply_markup=reply_markup, parse_mode="Markdown")

# --- Settings Handler ---
async def settings_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user_profile = user_profiles.get(user_id, {})
    
    text = (
        f"⚙️ *Sozlamalar*\n\n"
        f"👤 *Profil ma'lumotlari:*\n"
        f"🎓 Sinf: {user_profile.get('class_name', 'Noma\'lum')}\n"
        f"👤 Ism: {user_profile.get('full_name', 'Noma\'lum')}\n"
        f"🔗 Username: @{user_profile.get('username', 'Noma\'lum')}\n\n"
        f"📊 *Vazifa sozlamalari:*\n"
        f"• Vazifalar avtomatik saqlanadi\n"
        f"• Statistika real vaqtda hisoblanadi\n"
        f"• Mentorlar bilan bog'lanish mumkin\n\n"
        f"🔧 *Mavjud sozlamalar:*"
    )
    
    keyboard = [
        [InlineKeyboardButton("🗑 Profilni o'chirish", callback_data="delete_profile")],
        [InlineKeyboardButton("📊 Statistika", callback_data="detailed_stats")],
        [InlineKeyboardButton("🏠 Asosiy menyu", callback_data="back_to_main")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=reply_markup, parse_mode="Markdown")
    else:
        await update.message.reply_text(text, reply_markup=reply_markup, parse_mode="Markdown")

# --- About Handler ---
async def about_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "ℹ️ *Bot haqida*\n\n"
        "🎯 *Maqsad:*\n"
        "Bu bot sizga vazifalaringizni boshqarish va mentorlar bilan bog'lanish imkonini beradi.\n\n"
        "✨ *Imkoniyatlar:*\n"
        "• 📋 Vazifalarni qo'shish va boshqarish\n"
        "• 📊 Batafsil statistika\n"
        "• 💬 Mentorlar bilan suhbat\n"
        "• 🎯 Maqsadli rivojlanish\n\n"
        "👥 *Mentorlar bilan ishlash!*\n"
        "🚀 *Boshlash uchun ro'yxatdan o'ting!*"
    )
    
    keyboard = [
        [InlineKeyboardButton("🚀 Ro'yxatdan o'tish", callback_data="register")],
        [InlineKeyboardButton("❌ Chiqish", callback_data="cancel")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=reply_markup, parse_mode="Markdown")
    else:
        await update.message.reply_text(text, reply_markup=reply_markup, parse_mode="Markdown")

# --- Reply Keyboard Handler (Main Menu) ---
async def reply_keyboard_menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # This is a critical guard to prevent this handler from firing during a conversation
    if context.user_data.get('in_conversation'):
        return
    
    # Additional guard: check if user is in any conversation state
    if hasattr(context, 'user_data') and context.user_data.get('in_conversation'):
        return
        
    text = (update.message.text or "").strip()
    
    # Check if this looks like a conversation response (not a menu button)
    if text and not any(button_text in text for button_text in [
        "📋 Mening Vazifalarim", "💬 Mentorlar bilan Suhbat", 
        "📊 Statistika", "⚙️ Sozlamalar", "❌ Chiqish"
    ]):
        # This might be a conversation input, don't interfere
        return
    
    if text == "📋 Mening Vazifalarim":
        await todo_list_menu(update, context)
    elif text == "💬 Mentorlar bilan Suhbat":
        await mentor_chat_panel(update, context)
    elif text == "📊 Statistika":
        await detailed_stats_handler(update, context)
    # Removed reading goals handler - keeping it simple
    elif text == "⚙️ Sozlamalar":
        await settings_handler(update, context)
    elif text == "❌ Chiqish":
        await update.message.reply_text(
            "👋 Xayr! Botdan chiqdingiz.\n\n"
            "🔄 Qayta kirish uchun /start bosing.",
            reply_markup=ReplyKeyboardRemove()
        )
    else:
        # Only show error message for actual unknown commands
        await update.message.reply_text(
            "🤔 Noma'lum buyruq!\n\n"
            "📋 Quyidagi tugmalardan foydalaning:\n"
            "• 📋 Mening Vazifalarim\n"
            "• 💬 Mentorlar bilan Suhbat\n"
            "• 📊 Statistika\n"
            "• ⚙️ Sozlamalar\n\n"
            "🔄 Yoki /start bosing"
        )

def build_application(bot_token: str) -> Application:
    request = HTTPXRequest(connect_timeout=30.0, read_timeout=30.0)
    application = Application.builder().token(bot_token).request(request).build()

    registration_conv = ConversationHandler(
        entry_points=[
            CommandHandler("register", register_entry),
            CallbackQueryHandler(register_entry, pattern="^register$")
        ],
        states={
            CLASS_STATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, capture_class)],
            FULL_NAME_STATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, capture_full_name)],
            CONFIRM_STATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, confirm_submission)],
        },
        fallbacks=[CommandHandler("cancel", cancel_command)],
        allow_reentry=True,
    )
    
    add_task_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(add_task_entry, pattern="^add_task$")],
        states={
            ADD_TASK_TEXT: [MessageHandler(ptb_filters.TEXT & ~ptb_filters.COMMAND, add_task_text)],
        },
        fallbacks=[CommandHandler("cancel", cancel_command)],
        allow_reentry=True,
    )

    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("cancel", cancel_command))
    
    # Add conversation handlers with higher priority (group 0)
    application.add_handler(registration_conv)
    application.add_handler(add_task_conv)
    
    # General callback handler for all inline buttons
    application.add_handler(CallbackQueryHandler(button_callback))

    # Reply keyboard handler (group 1, so it runs after conversations)
    application.add_handler(MessageHandler(ptb_filters.TEXT & ~ptb_filters.COMMAND, reply_keyboard_menu_handler), group=1)
    
    return application

def main() -> None:
    load_data()
    bot_token, _ = load_config()
    app = build_application(bot_token)
    
    # Ensure an event loop exists for this thread (fixes "no current event loop")
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    
    logger.info("Bot starting...")
    try:
        app.run_polling(drop_pending_updates=True)
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot shutdown initiated.")
    finally:
        save_data()
        logger.info("Bot stopped. Data saved.")

if __name__ == "__main__":
    main()
