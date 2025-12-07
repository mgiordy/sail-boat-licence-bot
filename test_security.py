#!/usr/bin/env python3
"""
Security tests to prevent accidental credential leaks.

CRITICAL: These tests ensure that real bot tokens and chat IDs
are never committed to version control.
"""

import unittest
import json
import os


class TestConfigSecurity(unittest.TestCase):
    """Test that config files don't contain real credentials."""

    def test_config_example_has_placeholders(self):
        """
        SECURITY TEST: Verify config.example.json has placeholder values.

        This ensures we never commit real credentials to git.
        """
        with open('config.example.json', 'r') as f:
            example_config = json.load(f)

        # Check bot token is placeholder
        self.assertEqual(
            example_config['bot_token'],
            'YOUR_BOT_TOKEN_HERE',
            "❌ SECURITY VIOLATION: config.example.json contains a real bot token!"
        )

        # Check chat ID is placeholder
        self.assertEqual(
            example_config['chat_id'],
            0,
            "❌ SECURITY VIOLATION: config.example.json contains a real chat ID!"
        )

        print("✅ SECURITY CHECK PASSED: config.example.json has placeholder credentials")

    def test_config_example_structure_matches_real(self):
        """
        Verify config.example.json has the same structure as config.json.

        This ensures the example is always up-to-date and usable.
        """
        # Skip if config.json doesn't exist yet
        if not os.path.exists('config.json'):
            self.skipTest("config.json doesn't exist yet (first run)")

        with open('config.example.json', 'r') as f:
            example_config = json.load(f)

        with open('config.json', 'r') as f:
            real_config = json.load(f)

        # Check all keys exist
        self.assertEqual(
            set(example_config.keys()),
            set(real_config.keys()),
            "config.example.json structure doesn't match config.json"
        )

        # Check reminder structure
        if example_config.get('reminders'):
            example_reminder_keys = set(example_config['reminders'][0].keys())
            if real_config.get('reminders'):
                real_reminder_keys = set(real_config['reminders'][0].keys())
                self.assertEqual(
                    example_reminder_keys,
                    real_reminder_keys,
                    "Reminder structure in example doesn't match real config"
                )

        print("✅ STRUCTURE CHECK PASSED: config.example.json matches config.json structure")

    def test_config_json_is_gitignored(self):
        """
        SECURITY TEST: Verify config.json is in .gitignore.

        This prevents accidental commits of real credentials.
        """
        with open('.gitignore', 'r') as f:
            gitignore_content = f.read()

        self.assertIn(
            'config.json',
            gitignore_content,
            "❌ SECURITY VIOLATION: config.json is not in .gitignore!"
        )

        print("✅ SECURITY CHECK PASSED: config.json is gitignored")

    def test_responses_json_is_gitignored(self):
        """
        PRIVACY TEST: Verify responses.json is in .gitignore.

        This prevents leaking user data and response history.
        """
        with open('.gitignore', 'r') as f:
            gitignore_content = f.read()

        self.assertIn(
            'responses.json',
            gitignore_content,
            "❌ PRIVACY VIOLATION: responses.json is not in .gitignore!"
        )

        print("✅ PRIVACY CHECK PASSED: responses.json is gitignored")

    def test_log_files_are_gitignored(self):
        """
        PRIVACY TEST: Verify log files are in .gitignore.

        Logs may contain sensitive information like chat IDs and usernames.
        """
        with open('.gitignore', 'r') as f:
            gitignore_content = f.read()

        self.assertIn(
            '*.log',
            gitignore_content,
            "❌ PRIVACY VIOLATION: *.log is not in .gitignore!"
        )

        self.assertIn(
            'bot.log',
            gitignore_content,
            "❌ PRIVACY VIOLATION: bot.log is not in .gitignore!"
        )

        print("✅ PRIVACY CHECK PASSED: Log files are gitignored")


class TestNoHardcodedSecrets(unittest.TestCase):
    """Test that source code doesn't contain hardcoded secrets."""

    def test_no_bot_token_in_source(self):
        """
        SECURITY TEST: Verify bot_main.py doesn't contain hardcoded tokens.

        All credentials should come from config.json.
        """
        with open('bot_main.py', 'r') as f:
            source = f.read()

        # Check for common token patterns (Telegram bot tokens are format: 123456:ABC...)
        suspicious_patterns = [
            r'\d{9,10}:[A-Za-z0-9_-]{35}',  # Telegram bot token pattern
        ]

        import re
        for pattern in suspicious_patterns:
            matches = re.findall(pattern, source)
            self.assertEqual(
                len(matches),
                0,
                f"❌ SECURITY VIOLATION: Possible hardcoded token found in bot_main.py: {matches}"
            )

        print("✅ SECURITY CHECK PASSED: No hardcoded tokens in source code")


if __name__ == '__main__':
    # Run with verbose output
    unittest.main(verbosity=2)
