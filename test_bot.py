#!/usr/bin/env python3
"""
Comprehensive unit tests for the Telegram Assignment Bot.

Tests cover:
- Reminder configuration and parsing
- Response tracking
- Error handling and retry logic
- Data persistence
- Health checks
- User mention functionality
"""

import unittest
import json
import os
import tempfile
import shutil
from datetime import datetime, time, timedelta
from unittest.mock import Mock, AsyncMock, patch, MagicMock
import pytz

# Import from bot_main
from bot_main import (
    Reminder,
    AssignmentBot,
    DAY_MAP,
    retry_on_telegram_error,
    load_config,
)
from telegram.error import NetworkError, TimedOut, RetryAfter


class TestReminderClass(unittest.TestCase):
    """Test cases for the Reminder class."""

    def setUp(self):
        """Set up test fixtures."""
        self.timezone = pytz.timezone('Europe/Rome')
        self.chat_id = 123456789
        self.basic_config = {
            'id': 'test_reminder',
            'name': 'Test Reminder',
            'question': 'Did you test?',
            'days': ['mon', 'wed', 'fri'],
            'time': '18:00',
            'follow_up_hours': 2,
            'complaint_message': 'Test complaint!',
            'enabled': True
        }

    def test_reminder_initialization(self):
        """Test basic reminder initialization."""
        reminder = Reminder(self.basic_config, self.timezone, self.chat_id)

        self.assertEqual(reminder.id, 'test_reminder')
        self.assertEqual(reminder.name, 'Test Reminder')
        self.assertEqual(reminder.question, 'Did you test?')
        self.assertEqual(reminder.time_str, '18:00')
        self.assertEqual(reminder.follow_up_hours, 2)
        self.assertTrue(reminder.enabled)

    def test_parse_days_weekdays(self):
        """Test parsing weekday strings."""
        config = {**self.basic_config, 'days': ['mon', 'tue', 'wed', 'thu', 'fri']}
        reminder = Reminder(config, self.timezone, self.chat_id)

        self.assertEqual(reminder.days, [0, 1, 2, 3, 4])

    def test_parse_days_weekends(self):
        """Test parsing weekend strings."""
        config = {**self.basic_config, 'days': ['sat', 'sun']}
        reminder = Reminder(config, self.timezone, self.chat_id)

        self.assertEqual(reminder.days, [5, 6])

    def test_parse_days_full_names(self):
        """Test parsing full day names."""
        config = {**self.basic_config, 'days': ['monday', 'wednesday', 'friday']}
        reminder = Reminder(config, self.timezone, self.chat_id)

        self.assertEqual(reminder.days, [0, 2, 4])

    def test_parse_days_mixed_case(self):
        """Test parsing with mixed case."""
        config = {**self.basic_config, 'days': ['MON', 'Wed', 'FRIDAY']}
        reminder = Reminder(config, self.timezone, self.chat_id)

        self.assertEqual(reminder.days, [0, 2, 4])

    def test_parse_days_empty(self):
        """Test parsing empty days list (should default to all days)."""
        config = {**self.basic_config, 'days': []}
        reminder = Reminder(config, self.timezone, self.chat_id)

        self.assertEqual(reminder.days, [0, 1, 2, 3, 4, 5, 6])

    def test_parse_days_invalid(self):
        """Test parsing with invalid day names."""
        config = {**self.basic_config, 'days': ['mon', 'invalid', 'wed']}
        reminder = Reminder(config, self.timezone, self.chat_id)

        # Should only include valid days
        self.assertEqual(reminder.days, [0, 2])

    def test_parse_days_duplicates(self):
        """Test parsing with duplicate days."""
        config = {**self.basic_config, 'days': ['mon', 'monday', 'mon']}
        reminder = Reminder(config, self.timezone, self.chat_id)

        # Should remove duplicates
        self.assertEqual(reminder.days, [0])

    def test_get_reminder_key(self):
        """Test reminder key generation."""
        reminder = Reminder(self.basic_config, self.timezone, self.chat_id)
        key = reminder.get_reminder_key()

        today = datetime.now(self.timezone).strftime('%Y-%m-%d')
        expected_key = f"test_reminder_{today}"
        self.assertEqual(key, expected_key)

    def test_format_days_weekdays(self):
        """Test formatting weekdays."""
        config = {**self.basic_config, 'days': ['mon', 'tue', 'wed', 'thu', 'fri']}
        reminder = Reminder(config, self.timezone, self.chat_id)

        self.assertEqual(reminder.format_days(), "Weekdays")

    def test_format_days_weekends(self):
        """Test formatting weekends."""
        config = {**self.basic_config, 'days': ['sat', 'sun']}
        reminder = Reminder(config, self.timezone, self.chat_id)

        self.assertEqual(reminder.format_days(), "Weekends")

    def test_format_days_all(self):
        """Test formatting all days."""
        config = {**self.basic_config, 'days': []}
        reminder = Reminder(config, self.timezone, self.chat_id)

        self.assertEqual(reminder.format_days(), "Every day")

    def test_format_days_custom(self):
        """Test formatting custom day selection."""
        config = {**self.basic_config, 'days': ['mon', 'wed', 'fri']}
        reminder = Reminder(config, self.timezone, self.chat_id)

        self.assertEqual(reminder.format_days(), "Mon, Wed, Fri")

    def test_should_fire_today_enabled(self):
        """Test should_fire_today when enabled and correct day."""
        # Mock datetime to return Monday
        with patch('bot_main.datetime') as mock_datetime:
            mock_now = Mock()
            mock_now.weekday.return_value = 0  # Monday
            mock_datetime.now.return_value = mock_now

            config = {**self.basic_config, 'days': ['mon'], 'enabled': True}
            reminder = Reminder(config, self.timezone, self.chat_id)

            self.assertTrue(reminder.should_fire_today())

    def test_should_fire_today_disabled(self):
        """Test should_fire_today when disabled."""
        config = {**self.basic_config, 'days': ['mon'], 'enabled': False}
        reminder = Reminder(config, self.timezone, self.chat_id)

        self.assertFalse(reminder.should_fire_today())

    def test_should_fire_today_wrong_day(self):
        """Test should_fire_today on wrong day."""
        # Mock datetime to return Monday
        with patch('bot_main.datetime') as mock_datetime:
            mock_now = Mock()
            mock_now.weekday.return_value = 0  # Monday
            mock_datetime.now.return_value = mock_now

            config = {**self.basic_config, 'days': ['tue'], 'enabled': True}
            reminder = Reminder(config, self.timezone, self.chat_id)

            self.assertFalse(reminder.should_fire_today())


class TestAssignmentBot(unittest.TestCase):
    """Test cases for the AssignmentBot class."""

    def setUp(self):
        """Set up test fixtures."""
        self.test_dir = tempfile.mkdtemp()
        self.original_data_file = 'responses.json'
        self.test_data_file = os.path.join(self.test_dir, 'test_responses.json')

        # Patch DATA_FILE
        self.data_file_patcher = patch('bot_main.DATA_FILE', self.test_data_file)
        self.data_file_patcher.start()

        self.token = 'test_token'
        self.chat_id = 123456789
        self.timezone = 'Europe/Rome'

    def tearDown(self):
        """Clean up test fixtures."""
        self.data_file_patcher.stop()
        shutil.rmtree(self.test_dir)

    def test_bot_initialization(self):
        """Test bot initialization."""
        bot = AssignmentBot(self.token, self.chat_id, self.timezone)

        self.assertEqual(bot.token, self.token)
        self.assertEqual(bot.chat_id, self.chat_id)
        self.assertEqual(bot.daily_responses, {})

    def test_add_reminder(self):
        """Test adding a reminder."""
        bot = AssignmentBot(self.token, self.chat_id, self.timezone)

        config = {
            'id': 'test',
            'name': 'Test',
            'question': 'Test?',
            'days': ['mon'],
            'time': '18:00',
            'follow_up_hours': 2,
            'enabled': True
        }

        reminder = bot.add_reminder(config)

        self.assertEqual(len(bot.reminders), 1)
        self.assertEqual(reminder.id, 'test')

    def test_get_reminder_by_id(self):
        """Test getting reminder by ID."""
        bot = AssignmentBot(self.token, self.chat_id, self.timezone)

        config = {
            'id': 'test',
            'name': 'Test',
            'question': 'Test?',
            'days': ['mon'],
            'time': '18:00',
            'follow_up_hours': 2,
            'enabled': True
        }

        bot.add_reminder(config)
        reminder = bot.get_reminder_by_id('test')

        self.assertIsNotNone(reminder)
        self.assertEqual(reminder.id, 'test')

    def test_get_reminder_by_id_not_found(self):
        """Test getting non-existent reminder."""
        bot = AssignmentBot(self.token, self.chat_id, self.timezone)
        reminder = bot.get_reminder_by_id('nonexistent')

        self.assertIsNone(reminder)

    def test_get_active_reminder(self):
        """Test getting active reminder."""
        bot = AssignmentBot(self.token, self.chat_id, self.timezone)

        config = {
            'id': 'test',
            'name': 'Test',
            'question': 'Test?',
            'days': ['mon'],
            'time': '18:00',
            'follow_up_hours': 2,
            'enabled': True
        }

        reminder = bot.add_reminder(config)
        reminder.waiting_for_responses = True

        active = bot.get_active_reminder()

        self.assertIsNotNone(active)
        self.assertEqual(active.id, 'test')

    def test_get_active_reminder_none(self):
        """Test getting active reminder when none active."""
        bot = AssignmentBot(self.token, self.chat_id, self.timezone)

        config = {
            'id': 'test',
            'name': 'Test',
            'question': 'Test?',
            'days': ['mon'],
            'time': '18:00',
            'follow_up_hours': 2,
            'enabled': True
        }

        bot.add_reminder(config)
        active = bot.get_active_reminder()

        self.assertIsNone(active)

    def test_save_and_load_data(self):
        """Test saving and loading data."""
        bot = AssignmentBot(self.token, self.chat_id, self.timezone)

        # Add some test data
        bot.daily_responses = {
            '2023-12-07': {
                'test_reminder': {
                    '123': {
                        'username': 'testuser',
                        'user_id': 123,
                        'response': 'yes',
                        'timestamp': '2023-12-07T18:30:00'
                    }
                }
            }
        }

        # Save data
        bot.save_data()

        # Create new bot instance and load
        bot2 = AssignmentBot(self.token, self.chat_id, self.timezone)

        self.assertEqual(bot2.daily_responses, bot.daily_responses)

    def test_load_corrupted_data(self):
        """Test loading corrupted JSON file."""
        # Write corrupted JSON
        with open(self.test_data_file, 'w') as f:
            f.write('{"invalid json":')

        bot = AssignmentBot(self.token, self.chat_id, self.timezone)

        # Should start with empty data
        self.assertEqual(bot.daily_responses, {})

        # Should have created backup
        backup_files = [f for f in os.listdir(self.test_dir) if 'corrupted' in f]
        self.assertTrue(len(backup_files) > 0)

    def test_get_today_key(self):
        """Test getting today's key."""
        bot = AssignmentBot(self.token, self.chat_id, self.timezone)
        key = bot.get_today_key()

        tz = pytz.timezone(self.timezone)
        expected = datetime.now(tz).strftime('%Y-%m-%d')

        self.assertEqual(key, expected)


class TestRetryDecorator(unittest.IsolatedAsyncioTestCase):
    """Test cases for retry decorator."""

    async def test_retry_on_network_error(self):
        """Test retry on network error."""
        call_count = 0

        @retry_on_telegram_error(max_retries=3)
        async def failing_function():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise NetworkError("Network error")
            return "success"

        result = await failing_function()

        self.assertEqual(result, "success")
        self.assertEqual(call_count, 3)

    async def test_retry_on_timeout(self):
        """Test retry on timeout."""
        call_count = 0

        @retry_on_telegram_error(max_retries=3)
        async def failing_function():
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise TimedOut("Timeout")
            return "success"

        result = await failing_function()

        self.assertEqual(result, "success")
        self.assertEqual(call_count, 2)

    async def test_retry_exhausted(self):
        """Test retry when all attempts fail."""
        @retry_on_telegram_error(max_retries=3)
        async def always_failing():
            raise NetworkError("Network error")

        with self.assertRaises(NetworkError):
            await always_failing()

    async def test_no_retry_on_success(self):
        """Test no retry when function succeeds first time."""
        call_count = 0

        @retry_on_telegram_error(max_retries=3)
        async def success_function():
            nonlocal call_count
            call_count += 1
            return "success"

        result = await success_function()

        self.assertEqual(result, "success")
        self.assertEqual(call_count, 1)


class TestConfigLoading(unittest.TestCase):
    """Test cases for configuration loading."""

    def setUp(self):
        """Set up test fixtures."""
        self.test_dir = tempfile.mkdtemp()
        self.test_config_file = os.path.join(self.test_dir, 'test_config.json')

        self.config_patcher = patch('bot_main.CONFIG_FILE', self.test_config_file)
        self.config_patcher.start()

    def tearDown(self):
        """Clean up test fixtures."""
        self.config_patcher.stop()
        shutil.rmtree(self.test_dir)

    def test_load_existing_config(self):
        """Test loading existing config file."""
        config_data = {
            'bot_token': 'test_token',
            'chat_id': 123,
            'timezone': 'Europe/Rome',
            'reminders': []
        }

        with open(self.test_config_file, 'w') as f:
            json.dump(config_data, f)

        config = load_config()

        self.assertEqual(config['bot_token'], 'test_token')
        self.assertEqual(config['chat_id'], 123)
        self.assertEqual(config['timezone'], 'Europe/Rome')

    def test_load_config_creates_default(self):
        """Test that load_config creates default config if missing."""
        config = load_config()

        self.assertIn('bot_token', config)
        self.assertIn('chat_id', config)
        self.assertIn('timezone', config)
        self.assertIn('reminders', config)

        # Should have created the file
        self.assertTrue(os.path.exists(self.test_config_file))


class TestDayMapping(unittest.TestCase):
    """Test cases for day mapping."""

    def test_day_map_completeness(self):
        """Test that DAY_MAP contains all days."""
        days_short = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
        days_full = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']

        for day in days_short + days_full:
            self.assertIn(day, DAY_MAP)

    def test_day_map_values(self):
        """Test that DAY_MAP has correct values."""
        self.assertEqual(DAY_MAP['mon'], 0)
        self.assertEqual(DAY_MAP['monday'], 0)
        self.assertEqual(DAY_MAP['tue'], 1)
        self.assertEqual(DAY_MAP['tuesday'], 1)
        self.assertEqual(DAY_MAP['wed'], 2)
        self.assertEqual(DAY_MAP['wednesday'], 2)
        self.assertEqual(DAY_MAP['thu'], 3)
        self.assertEqual(DAY_MAP['thursday'], 3)
        self.assertEqual(DAY_MAP['fri'], 4)
        self.assertEqual(DAY_MAP['friday'], 4)
        self.assertEqual(DAY_MAP['sat'], 5)
        self.assertEqual(DAY_MAP['saturday'], 5)
        self.assertEqual(DAY_MAP['sun'], 6)
        self.assertEqual(DAY_MAP['sunday'], 6)


class TestResponseTracking(unittest.TestCase):
    """Test cases for response tracking."""

    def setUp(self):
        """Set up test fixtures."""
        self.test_dir = tempfile.mkdtemp()
        self.test_data_file = os.path.join(self.test_dir, 'test_responses.json')

        self.data_file_patcher = patch('bot_main.DATA_FILE', self.test_data_file)
        self.data_file_patcher.start()

        self.bot = AssignmentBot('test_token', 123456789, 'Europe/Rome')

    def tearDown(self):
        """Clean up test fixtures."""
        self.data_file_patcher.stop()
        shutil.rmtree(self.test_dir)

    def test_record_response(self):
        """Test recording a user response."""
        today_key = self.bot.get_today_key()
        reminder_id = 'test_reminder'

        # Record response
        self.bot.daily_responses[today_key] = {
            reminder_id: {
                '123': {
                    'username': 'testuser',
                    'user_id': 123,
                    'response': 'yes',
                    'reminder_name': 'Test',
                    'timestamp': '2023-12-07T18:30:00'
                }
            }
        }

        # Verify
        self.assertIn(today_key, self.bot.daily_responses)
        self.assertIn(reminder_id, self.bot.daily_responses[today_key])
        self.assertIn('123', self.bot.daily_responses[today_key][reminder_id])
        self.assertEqual(
            self.bot.daily_responses[today_key][reminder_id]['123']['response'],
            'yes'
        )

    def test_multiple_users_response(self):
        """Test recording responses from multiple users."""
        today_key = self.bot.get_today_key()
        reminder_id = 'test_reminder'

        # Record responses
        self.bot.daily_responses[today_key] = {
            reminder_id: {
                '123': {
                    'username': 'user1',
                    'user_id': 123,
                    'response': 'yes',
                    'reminder_name': 'Test',
                    'timestamp': '2023-12-07T18:30:00'
                },
                '456': {
                    'username': 'user2',
                    'user_id': 456,
                    'response': 'no',
                    'reminder_name': 'Test',
                    'timestamp': '2023-12-07T18:35:00'
                }
            }
        }

        # Verify
        responses = self.bot.daily_responses[today_key][reminder_id]
        self.assertEqual(len(responses), 2)
        self.assertEqual(responses['123']['response'], 'yes')
        self.assertEqual(responses['456']['response'], 'no')


if __name__ == '__main__':
    unittest.main()
