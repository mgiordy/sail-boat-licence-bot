#!/usr/bin/env python3
"""
Telegram Bot for Daily Assignment Tracking
Flexible reminder system with configurable schedules
Tracks responses and pings non-responders after a specified delay

This bot provides enterprise-grade reliability with:
- Automatic retry logic with exponential backoff
- Connection health monitoring
- File-based logging with rotation
- Comprehensive error handling
"""

import logging
import json
import os
import asyncio
from datetime import datetime, time, timedelta
from typing import Dict, List, Optional, Set, Any
from logging.handlers import RotatingFileHandler
from functools import wraps
from http.server import HTTPServer, BaseHTTPRequestHandler
from threading import Thread

from telegram import Update, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)
from telegram.error import TelegramError, NetworkError, TimedOut, RetryAfter
import pytz

# Configuration
CONFIG_FILE = "config.json"
DATA_FILE = "responses.json"
LOG_FILE = "bot.log"
HEALTH_CHECK_PORT = 8080

# Retry configuration
MAX_RETRIES = 3
INITIAL_RETRY_DELAY = 1.0  # seconds
MAX_RETRY_DELAY = 60.0  # seconds
BACKOFF_MULTIPLIER = 2.0

# Day mapping for string parsing
DAY_MAP = {
    'mon': 0, 'monday': 0,
    'tue': 1, 'tuesday': 1,
    'wed': 2, 'wednesday': 2,
    'thu': 3, 'thursday': 3,
    'fri': 4, 'friday': 4,
    'sat': 5, 'saturday': 5,
    'sun': 6, 'sunday': 6,
}

# Global health status
health_status = {
    'status': 'healthy',
    'last_successful_message': None,
    'last_error': None,
    'start_time': datetime.now(),
    'message_count': 0,
    'error_count': 0,
}


def setup_logging() -> logging.Logger:
    """
    Configure logging with both file and console handlers.
    Uses rotating file handler to prevent log files from growing too large.

    Returns:
        logging.Logger: Configured logger instance
    """
    logger = logging.getLogger(__name__)
    logger.setLevel(logging.INFO)

    # Remove existing handlers to avoid duplicates
    logger.handlers.clear()

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_format = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)

    # File handler with rotation (max 10MB per file, keep 5 backup files)
    try:
        file_handler = RotatingFileHandler(
            LOG_FILE,
            maxBytes=10 * 1024 * 1024,  # 10MB
            backupCount=5,
            encoding='utf-8'
        )
        file_handler.setLevel(logging.INFO)
        file_format = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(file_format)
        logger.addHandler(file_handler)
        logger.info(f"File logging initialized: {LOG_FILE}")
    except Exception as e:
        logger.warning(f"Could not initialize file logging: {e}")

    return logger


logger = setup_logging()


def retry_on_telegram_error(max_retries: int = MAX_RETRIES):
    """
    Decorator that implements exponential backoff retry logic for Telegram API calls.

    Args:
        max_retries: Maximum number of retry attempts

    Returns:
        Decorated function with retry logic
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            retry_delay = INITIAL_RETRY_DELAY
            last_exception = None

            for attempt in range(max_retries):
                try:
                    result = await func(*args, **kwargs)
                    if attempt > 0:
                        logger.info(f"{func.__name__} succeeded after {attempt + 1} attempts")
                    health_status['last_successful_message'] = datetime.now()
                    health_status['message_count'] += 1
                    return result

                except RetryAfter as e:
                    # Telegram tells us exactly how long to wait
                    wait_time = e.retry_after + 1
                    logger.warning(f"{func.__name__} rate limited. Waiting {wait_time}s (attempt {attempt + 1}/{max_retries})")
                    await asyncio.sleep(wait_time)
                    last_exception = e

                except (NetworkError, TimedOut) as e:
                    logger.warning(f"{func.__name__} network error: {e} (attempt {attempt + 1}/{max_retries})")
                    if attempt < max_retries - 1:
                        logger.info(f"Retrying in {retry_delay}s...")
                        await asyncio.sleep(retry_delay)
                        retry_delay = min(retry_delay * BACKOFF_MULTIPLIER, MAX_RETRY_DELAY)
                    last_exception = e

                except TelegramError as e:
                    # Log but don't retry for other Telegram errors
                    logger.error(f"{func.__name__} Telegram error: {e}")
                    health_status['last_error'] = str(e)
                    health_status['error_count'] += 1
                    raise

                except Exception as e:
                    logger.error(f"{func.__name__} unexpected error: {e}", exc_info=True)
                    health_status['last_error'] = str(e)
                    health_status['error_count'] += 1
                    raise

            # All retries exhausted
            logger.error(f"{func.__name__} failed after {max_retries} attempts")
            health_status['last_error'] = f"Max retries exceeded: {last_exception}"
            health_status['error_count'] += 1
            health_status['status'] = 'degraded'
            raise last_exception

        return wrapper
    return decorator


class HealthCheckHandler(BaseHTTPRequestHandler):
    """HTTP handler for health check endpoint."""

    def do_GET(self):
        """Handle GET requests for health status."""
        if self.path == '/health':
            uptime = datetime.now() - health_status['start_time']

            response = {
                'status': health_status['status'],
                'uptime_seconds': int(uptime.total_seconds()),
                'message_count': health_status['message_count'],
                'error_count': health_status['error_count'],
                'last_successful_message': health_status['last_successful_message'].isoformat() if health_status['last_successful_message'] else None,
                'last_error': health_status['last_error'],
            }

            # Determine HTTP status code
            status_code = 200 if health_status['status'] == 'healthy' else 503

            self.send_response(status_code)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(response, indent=2).encode())
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        """Suppress default HTTP server logging."""
        pass


def start_health_check_server(port: int = HEALTH_CHECK_PORT):
    """
    Start HTTP server for health checks in a background thread.

    Args:
        port: Port number for the health check server
    """
    try:
        server = HTTPServer(('0.0.0.0', port), HealthCheckHandler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        logger.info(f"Health check server started on port {port}")
        logger.info(f"Access health status at: http://localhost:{port}/health")
    except Exception as e:
        logger.error(f"Failed to start health check server: {e}")


class Reminder:
    """
    Configurable reminder that can be scheduled on specific days.

    Handles:
    - Scheduling questions based on day of week
    - Tracking user responses
    - Sending complaints to non-responders with @mentions
    - Retry logic for failed message sends
    """

    def __init__(self, reminder_config: dict, timezone: pytz.timezone, chat_id: int):
        """
        Initialize a new reminder.

        Args:
            reminder_config: Dictionary containing reminder configuration
            timezone: Timezone for scheduling
            chat_id: Telegram chat ID where reminders are sent
        """
        self.id: str = reminder_config.get('id', 'reminder')
        self.name: str = reminder_config.get('name', 'Reminder')
        self.question: str = reminder_config.get('question', 'Did you complete your task?')
        self.days: List[int] = self._parse_days(reminder_config.get('days', []))
        self.time_str: str = reminder_config.get('time', '18:00')
        self.follow_up_hours: float = reminder_config.get('follow_up_hours', 2)
        self.complaint_message: str = reminder_config.get(
            'complaint_message',
            "⚠️ ATTENTION! You didn't complete your task or didn't respond!"
        )
        self.enabled: bool = reminder_config.get('enabled', True)

        self.timezone: pytz.timezone = timezone
        self.chat_id: int = chat_id
        self.waiting_for_responses: bool = False
        self.asked_users: Set[int] = set()  # Track who was asked

        logger.info(f"Created reminder '{self.id}': {self.name} for days {self.days} at {self.time_str}")

    def _parse_days(self, days_config: List[str]) -> List[int]:
        """
        Parse day strings into weekday numbers.

        Args:
            days_config: List of day strings (e.g., ['mon', 'tue', 'wed'])

        Returns:
            List of weekday numbers (0=Monday, 6=Sunday)
        """
        if not days_config:
            return list(range(7))  # All days if not specified

        parsed_days = []
        for day in days_config:
            day_lower = day.lower().strip()
            if day_lower in DAY_MAP:
                parsed_days.append(DAY_MAP[day_lower])
            else:
                logger.warning(f"Unknown day '{day}' in reminder '{self.id}', ignoring")

        return sorted(set(parsed_days))

    def should_fire_today(self) -> bool:
        """
        Check if this reminder should fire today.

        Returns:
            bool: True if reminder should fire today
        """
        if not self.enabled:
            return False
        today_weekday = datetime.now(self.timezone).weekday()
        return today_weekday in self.days

    def get_reminder_key(self) -> str:
        """
        Get unique key for today's reminder instance.

        Returns:
            str: Unique key in format 'reminder_id_YYYY-MM-DD'
        """
        date_str = datetime.now(self.timezone).strftime('%Y-%m-%d')
        return f"{self.id}_{date_str}"

    @retry_on_telegram_error()
    async def ask_question(self, context: ContextTypes.DEFAULT_TYPE):
        """
        Send the reminder question with retry logic.

        Args:
            context: Telegram context object
        """
        if not self.should_fire_today():
            logger.info(f"Reminder '{self.id}' not scheduled for today")
            return

        keyboard = [[KeyboardButton("Yes"), KeyboardButton("No")]]
        reply_markup = ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)

        await context.bot.send_message(
            chat_id=self.chat_id,
            text=f"📢 {self.question}\n\nReply with 'yes' or 'no'",
            reply_markup=reply_markup
        )

        self.waiting_for_responses = True
        self.asked_users.clear()  # Reset for new day

        logger.info(f"Asked question for reminder '{self.id}': {self.name}")

        # Schedule follow-up
        context.job_queue.run_once(
            self.send_complaints,
            when=timedelta(hours=self.follow_up_hours),
            name=f"followup_{self.get_reminder_key()}",
            data={'reminder': self}
        )

    @retry_on_telegram_error()
    async def send_complaints(self, context: ContextTypes.DEFAULT_TYPE):
        """
        Send complaint messages after follow-up period.
        Mentions users directly with @username.

        Args:
            context: Telegram context object
        """
        self.waiting_for_responses = False

        bot_data = context.bot_data['bot_instance']
        today_key = bot_data.get_today_key()

        # Get responses for this specific reminder
        responses = bot_data.daily_responses.get(today_key, {}).get(self.id, {})

        # Track users who didn't complete and users who didn't respond
        no_completion_users = []  # Users who said 'no'
        no_response_users = []    # Users who didn't respond at all

        # Find people who said 'no'
        for user_id, data in responses.items():
            if data.get('response') == 'no':
                username = data.get('username', 'Someone')
                user_telegram_id = data.get('user_id')
                no_completion_users.append((username, user_telegram_id))

        # Find people who didn't respond
        responded_user_ids = set(int(uid) for uid in responses.keys())
        for asked_user_id in self.asked_users:
            if asked_user_id not in responded_user_ids:
                # We don't have username for non-responders, so we'll mention by ID
                no_response_users.append(asked_user_id)

        # Send complaints
        complaints = []

        if no_completion_users:
            # Mention users who said 'no' using @username or ID
            mentions = []
            for username, user_id in no_completion_users:
                if username and username != 'Someone':
                    mentions.append(f"@{username}")
                elif user_id:
                    mentions.append(f"[User](tg://user?id={user_id})")
                else:
                    mentions.append("Someone")

            complaint = f"{self.complaint_message}\n\n😤 " + ", ".join(mentions) + " - Get it done!"
            complaints.append(complaint)
            logger.info(f"Complaint for users who said 'no' in reminder '{self.id}': {mentions}")

        if no_response_users:
            # Mention users who didn't respond at all
            mentions = [f"[User](tg://user?id={uid})" for uid in no_response_users]
            complaint = (
                f"😡 HELLO?! ANYONE THERE?!\n\n"
                f"These people didn't respond to: {self.question}\n\n"
                + ", ".join(mentions) + "\n\n"
                f"This is unacceptable! Answer me next time!"
            )
            complaints.append(complaint)
            logger.info(f"Complaint for non-responders in reminder '{self.id}': {no_response_users}")

        # If nobody responded at all (and we don't have asked_users tracked)
        if not responses and not self.asked_users:
            complaint = (
                f"😡 HELLO?! ANYONE THERE?!\n\n"
                f"Nobody responded to: {self.question}\n\n"
                f"This is unacceptable! Answer me next time!"
            )
            complaints.append(complaint)
            logger.info(f"Sent 'no response' complaint for reminder '{self.id}'")

        # Send all complaints
        for complaint in complaints:
            try:
                await context.bot.send_message(
                    chat_id=self.chat_id,
                    text=complaint,
                    parse_mode='Markdown'
                )
            except Exception as e:
                # If markdown fails, try without it
                logger.warning(f"Failed to send with Markdown, retrying without: {e}")
                await context.bot.send_message(
                    chat_id=self.chat_id,
                    text=complaint
                )

    def format_days(self) -> str:
        """
        Format days of week list into readable string.

        Returns:
            str: Human-readable day schedule
        """
        day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        if len(self.days) == 7:
            return "Every day"
        elif self.days == [5, 6]:
            return "Weekends"
        elif self.days == [0, 1, 2, 3, 4]:
            return "Weekdays"
        else:
            return ", ".join([day_names[d] for d in sorted(self.days)])


class AssignmentBot:
    """
    Main bot instance that manages multiple reminders.

    Provides:
    - Multiple configurable reminders with different schedules
    - Persistent response storage
    - Timezone-aware scheduling
    - Error recovery and data integrity
    """

    def __init__(self, token: str, chat_id: int, timezone: str = "Europe/Rome"):
        """
        Initialize the bot instance.

        Args:
            token: Telegram bot token
            chat_id: Telegram chat ID where messages are sent
            timezone: Timezone string (e.g., 'Europe/Rome')
        """
        self.token: str = token
        self.chat_id: int = chat_id
        self.timezone: pytz.timezone = pytz.timezone(timezone)
        self.reminders: List[Reminder] = []
        self.daily_responses: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self.load_data()

    def load_data(self) -> None:
        """
        Load response data from file with error handling.

        Handles:
        - Missing file (creates empty state)
        - Corrupted JSON (logs error and continues)
        - File permission errors
        """
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.daily_responses = data.get('responses', {})
                    logger.info(f"Loaded existing response data from {DATA_FILE}")
            except json.JSONDecodeError as e:
                logger.error(f"Corrupted JSON in {DATA_FILE}: {e}. Starting with empty data.")
                self.daily_responses = {}
                self._backup_corrupted_file()
            except PermissionError as e:
                logger.error(f"Permission denied reading {DATA_FILE}: {e}")
                self.daily_responses = {}
            except Exception as e:
                logger.error(f"Unexpected error loading data: {e}", exc_info=True)
                self.daily_responses = {}
        else:
            logger.info(f"{DATA_FILE} not found, starting with empty data")
            self.daily_responses = {}

    def _backup_corrupted_file(self) -> None:
        """Create backup of corrupted data file."""
        try:
            backup_name = f"{DATA_FILE}.corrupted.{int(datetime.now().timestamp())}"
            os.rename(DATA_FILE, backup_name)
            logger.info(f"Backed up corrupted file to {backup_name}")
        except Exception as e:
            logger.error(f"Failed to backup corrupted file: {e}")

    def save_data(self) -> None:
        """
        Save response data to file with atomic write.

        Uses temporary file + rename for atomic writes to prevent corruption.
        """
        try:
            data = {
                'responses': self.daily_responses,
                'last_updated': datetime.now(self.timezone).isoformat()
            }

            # Write to temporary file first
            temp_file = f"{DATA_FILE}.tmp"
            with open(temp_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)

            # Atomic rename
            os.replace(temp_file, DATA_FILE)
            logger.info("Saved response data")

        except PermissionError as e:
            logger.error(f"Permission denied writing to {DATA_FILE}: {e}")
        except Exception as e:
            logger.error(f"Error saving data: {e}", exc_info=True)
            # Clean up temp file if it exists
            if os.path.exists(temp_file):
                try:
                    os.remove(temp_file)
                except:
                    pass

    def add_reminder(self, reminder_config: dict) -> Reminder:
        """
        Create and add a new reminder to the bot.

        Args:
            reminder_config: Dictionary containing reminder configuration

        Returns:
            Reminder: The created reminder instance
        """
        reminder = Reminder(reminder_config, self.timezone, self.chat_id)
        self.reminders.append(reminder)
        return reminder

    def get_today_key(self) -> str:
        """
        Get today's date key for tracking.

        Returns:
            str: Date string in YYYY-MM-DD format
        """
        return datetime.now(self.timezone).strftime('%Y-%m-%d')

    def get_reminder_by_id(self, reminder_id: str) -> Optional[Reminder]:
        """
        Get a reminder by its ID.

        Args:
            reminder_id: Unique reminder identifier

        Returns:
            Optional[Reminder]: Reminder instance or None if not found
        """
        for reminder in self.reminders:
            if reminder.id == reminder_id:
                return reminder
        return None

    def get_active_reminder(self) -> Optional[Reminder]:
        """
        Get the currently active reminder waiting for responses.

        Returns:
            Optional[Reminder]: Active reminder or None
        """
        for reminder in self.reminders:
            if reminder.waiting_for_responses:
                return reminder
        return None

    async def notify_connection_issue(self, context: ContextTypes.DEFAULT_TYPE, error: Exception) -> None:
        """
        Notify about connection issues if they persist.

        Args:
            context: Telegram context object
            error: The exception that occurred
        """
        try:
            error_msg = (
                f"⚠️ Bot Connection Issue\n\n"
                f"The bot encountered a connection problem:\n"
                f"{type(error).__name__}: {str(error)}\n\n"
                f"The bot will continue retrying automatically."
            )
            await context.bot.send_message(chat_id=self.chat_id, text=error_msg)
        except Exception as e:
            logger.error(f"Failed to send connection issue notification: {e}")


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command"""
    bot_data: AssignmentBot = context.bot_data['bot_instance']
    
    # Build reminder schedule info
    if bot_data.reminders:
        schedule_info = "\n".join([
            f"• {r.name}: {r.time_str} on {r.format_days()}"
            for r in bot_data.reminders if r.enabled
        ])
    else:
        schedule_info = "No reminders configured"
    
    await update.message.reply_text(
        "👋 Hello! I'm your assignment tracking bot.\n\n"
        f"📅 Active reminders:\n{schedule_info}\n\n"
        "Commands:\n"
        "/start - Show this message\n"
        "/status - Check today's responses\n"
        "/reminders - List all configured reminders\n"
        "/help - Show help information"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /help command"""
    await update.message.reply_text(
        "📚 How this bot works:\n\n"
        "1. At scheduled times, I'll ask if you completed your tasks\n"
        "2. Reply with 'yes' or 'no' within the time limit\n"
        "3. If you don't reply or say 'no', I'll ping you!\n\n"
        "Use /reminders to see all configured reminders and their schedules."
    )


async def reminders_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /reminders command - show all configured reminders"""
    bot_data: AssignmentBot = context.bot_data['bot_instance']
    
    if not bot_data.reminders:
        await update.message.reply_text("📭 No reminders configured.")
        return
    
    message = "📋 Configured Reminders:\n\n"
    
    for reminder in bot_data.reminders:
        status = "✅ Enabled" if reminder.enabled else "❌ Disabled"
        message += f"**{reminder.name}** ({reminder.id}) - {status}\n"
        message += f"  🕐 Time: {reminder.time_str}\n"
        message += f"  📅 Days: {reminder.format_days()}\n"
        message += f"  ⏱️ Follow-up: {reminder.follow_up_hours} hours\n"
        message += f"  ❓ Question: {reminder.question}\n\n"
    
    await update.message.reply_text(message, parse_mode=None)


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /status command - show today's responses"""
    bot_data: AssignmentBot = context.bot_data['bot_instance']
    today_key = bot_data.get_today_key()
    
    if today_key not in bot_data.daily_responses or not bot_data.daily_responses[today_key]:
        await update.message.reply_text("📭 No responses recorded for today yet.")
        return
    
    message = f"📊 Today's responses ({today_key}):\n\n"
    
    # Group by reminder
    for reminder_id, user_responses in bot_data.daily_responses[today_key].items():
        reminder = bot_data.get_reminder_by_id(reminder_id)
        reminder_name = reminder.name if reminder else reminder_id
        
        message += f"**{reminder_name}**\n"
        for user_id, data in user_responses.items():
            username = data.get('username', 'Unknown')
            response = data.get('response', 'No response')
            emoji = "✅" if response == "yes" else "❌"
            message += f"  {emoji} {username}: {response}\n"
        message += "\n"
    
    await update.message.reply_text(message, parse_mode=None)


async def handle_response(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handle user responses to daily questions.

    Tracks user responses and stores them with username and user ID
    for later mention in complaint messages.

    Args:
        update: Telegram update object
        context: Telegram context object
    """
    bot_data: AssignmentBot = context.bot_data['bot_instance']

    # Check if any reminder is waiting for responses
    active_reminder = bot_data.get_active_reminder()
    if not active_reminder:
        return

    user = update.effective_user
    if not user:
        return

    # Track that this user was asked
    active_reminder.asked_users.add(user.id)

    message_text = update.message.text.lower().strip()

    # Check if this is a yes/no response
    if message_text not in ['yes', 'no', 'sì', 'si', 'y', 'n']:
        return

    # Normalize response
    response = 'yes' if message_text in ['yes', 'sì', 'si', 'y'] else 'no'

    # Record response for the active reminder
    today_key = bot_data.get_today_key()
    if today_key not in bot_data.daily_responses:
        bot_data.daily_responses[today_key] = {}
    if active_reminder.id not in bot_data.daily_responses[today_key]:
        bot_data.daily_responses[today_key][active_reminder.id] = {}

    bot_data.daily_responses[today_key][active_reminder.id][str(user.id)] = {
        'username': user.username or user.first_name,
        'user_id': user.id,
        'response': response,
        'reminder_name': active_reminder.name,
        'timestamp': datetime.now(bot_data.timezone).isoformat()
    }

    bot_data.save_data()

    # Send confirmation
    try:
        if response == 'yes':
            await update.message.reply_text(
                f"✅ Great job, {user.first_name}! Marked as completed for {active_reminder.name}."
            )
        else:
            await update.message.reply_text(
                f"❌ Noted, {user.first_name}. You didn't complete it."
            )
    except Exception as e:
        logger.error(f"Failed to send confirmation message: {e}")

    logger.info(f"Recorded response from {user.username or user.first_name} for '{active_reminder.id}': {response}")


def load_config() -> dict:
    """Load configuration from file"""
    if not os.path.exists(CONFIG_FILE):
        # Create default config with example reminders
        config = {
            "bot_token": "YOUR_BOT_TOKEN_HERE",
            "chat_id": 0,
            "timezone": "Europe/Rome",
            "reminders": [
                {
                    "id": "assignment",
                    "name": "Daily Assignment",
                    "question": "Did you complete your assignment today?",
                    "days": ["mon", "tue", "wed", "thu", "fri"],
                    "time": "18:00",
                    "follow_up_hours": 2,
                    "complaint_message": "⚠️ ATTENTION! You didn't complete your assignment!",
                    "enabled": True
                },
                {
                    "id": "carteggio",
                    "name": "Weekend Carteggio",
                    "question": "Did you do your carteggio today?",
                    "days": ["sat", "sun"],
                    "time": "18:00",
                    "follow_up_hours": 2,
                    "complaint_message": "⚠️ Hey! Where's your carteggio?!",
                    "enabled": True
                }
            ]
        }
        with open(CONFIG_FILE, 'w') as f:
            json.dump(config, f, indent=2)
        logger.warning(f"Created {CONFIG_FILE}. Please edit it with your bot token and chat ID.")
        return config
    
    with open(CONFIG_FILE, 'r') as f:
        return json.load(f)


async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Global error handler for the bot.

    Logs errors and notifies users about persistent connection issues.

    Args:
        update: Telegram update object that caused the error
        context: Telegram context object
    """
    error = context.error
    logger.error(f"Update {update} caused error {error}", exc_info=True)

    # Update health status
    health_status['last_error'] = str(error)
    health_status['error_count'] += 1

    # Notify about connection issues
    if isinstance(error, (NetworkError, TimedOut)):
        if health_status['error_count'] % 5 == 0:  # Every 5th network error
            bot_data = context.bot_data.get('bot_instance')
            if bot_data:
                await bot_data.notify_connection_issue(context, error)
            health_status['status'] = 'degraded'


def main():
    """
    Main function to run the bot.

    Initializes:
    - Configuration loading
    - Bot instance
    - Reminder scheduling
    - Health check server
    - Command handlers
    - Error handlers
    """
    logger.info("=" * 60)
    logger.info("Starting Telegram Assignment Bot")
    logger.info("=" * 60)

    # Start health check server
    start_health_check_server()

    # Load configuration
    config = load_config()

    bot_token = config.get('bot_token')
    chat_id = config.get('chat_id')
    timezone_str = config.get('timezone', 'Europe/Rome')
    reminders_config = config.get('reminders', [])

    if bot_token == "YOUR_BOT_TOKEN_HERE" or chat_id == 0:
        logger.error(
            f"Please edit {CONFIG_FILE} with your bot token and chat ID!\n"
            "Get your bot token from @BotFather on Telegram.\n"
            "To get chat ID, add the bot to your group and send a message, "
            "then check https://api.telegram.org/bot<YourBOTToken>/getUpdates"
        )
        return

    # Create bot instance
    try:
        bot_instance = AssignmentBot(bot_token, chat_id, timezone_str)
    except Exception as e:
        logger.error(f"Failed to create bot instance: {e}", exc_info=True)
        return

    # Add reminders from config
    for reminder_config in reminders_config:
        try:
            bot_instance.add_reminder(reminder_config)
        except Exception as e:
            logger.error(f"Failed to add reminder {reminder_config.get('id', 'unknown')}: {e}")

    if not bot_instance.reminders:
        logger.warning("No reminders configured! Add reminders to config.json")

    # Create application
    application = Application.builder().token(bot_token).build()

    # Store bot instance in application data
    application.bot_data['bot_instance'] = bot_instance

    # Add handlers
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("status", status_command))
    application.add_handler(CommandHandler("reminders", reminders_command))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_response))

    # Add error handler
    application.add_error_handler(error_handler)

    # Schedule all reminders
    job_queue = application.job_queue

    for reminder in bot_instance.reminders:
        if not reminder.enabled:
            logger.info(f"Skipping disabled reminder '{reminder.id}'")
            continue

        # Parse time for this reminder
        try:
            hour, minute = map(int, reminder.time_str.split(':'))
            reminder_time = time(hour=hour, minute=minute, tzinfo=bot_instance.timezone)

            # Schedule daily job
            job_queue.run_daily(
                reminder.ask_question,
                time=reminder_time,
                name=f"reminder_{reminder.id}",
                days=tuple(reminder.days)
            )

            logger.info(f"✓ Scheduled reminder '{reminder.id}' for {reminder.time_str} on days {reminder.days}")
        except ValueError as e:
            logger.error(f"Invalid time format for reminder '{reminder.id}': {reminder.time_str}. Use HH:MM format.")
        except Exception as e:
            logger.error(f"Failed to schedule reminder '{reminder.id}': {e}", exc_info=True)

    logger.info("")
    logger.info(f"✓ Bot started successfully!")
    logger.info(f"  Chat ID: {chat_id}")
    logger.info(f"  Timezone: {timezone_str}")
    logger.info(f"  Active reminders: {len([r for r in bot_instance.reminders if r.enabled])}")
    logger.info(f"  Health check: http://localhost:{HEALTH_CHECK_PORT}/health")
    logger.info("=" * 60)

    # Start the bot
    try:
        application.run_polling(allowed_updates=Update.ALL_TYPES)
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
    except Exception as e:
        logger.error(f"Bot crashed: {e}", exc_info=True)
        raise


if __name__ == '__main__':
    main()
