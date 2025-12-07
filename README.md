# ⛵ Sailing License Accountability Bot

*Vibecoded on a Sunday evening to keep ourselves honest about studying for our sailing boat license!*

> **🚨 SECURITY NOTE:** This repo uses `config.example.json` as a template. Your real `config.json` with bot credentials is gitignored. Always run `python test_security.py` before committing!

Born from a lazy Sunday and the realization that we *really* need to study more for our sailing license exams. This bot is here to check in on us daily, track our carteggio practice, and — most importantly — **publicly shame us** if we're slacking. Because nothing motivates quite like a bot calling you out in front of your friends! 😤

## 🎯 What Does It Do?

This Telegram bot is your personal accountability partner with a **zero-tolerance policy** for excuses:

- 📢 **Daily Check-ins**: Asks if you've completed your assignments (daily) and carteggio practice (weekends)
- ⏰ **Shame Timer**: Wait 2 hours for responses, then the roasting begins
- 👉 **Direct Callouts**: Mentions you by @username if you didn't do the work OR didn't even respond
- 😤 **Passive-Aggressive Messages**: Customizable complaint messages for maximum guilt
- 📊 **Progress Tracking**: Keeps receipts of who's been naughty or nice

### Built Like a Tank 🛡️

What started as Sunday vibecoding turned into production-grade code (because why not?):

- 🔄 **Auto-Retry**: Network issues? The bot keeps trying with exponential backoff
- 🏥 **Health Monitoring**: Built-in health check endpoint to make sure the bot is alive
- 📝 **Smart Logging**: Rotating logs so your disk doesn't explode
- 💾 **Atomic Saves**: Your shame data is protected from corruption
- 📊 **Connection Alerts**: Bot tells you if something's wrong
- ✅ **Unit Tests**: Full test coverage because we're professionals (sometimes)

## 🚀 Quick Start (Get Shamed in 5 Minutes)

### 1. Create Your Shame Bot

1. Open Telegram and talk to [@BotFather](https://t.me/BotFather)
2. Send `/newbot` and give it a name (may we suggest "ShameBot" or "CaptainCallout"?)
3. Copy the bot token BotFather gives you
4. Add your bot to a group chat with your study buddies (or use it solo if you're brave)

### 2. Find Your Chat ID (Detective Work Time)

**For a group chat** (recommended for maximum public accountability):
1. Add the bot to your study group
2. Send any message in the group (say hi to your future nemesis!)
3. Open this URL in your browser: `https://api.telegram.org/bot<YOUR_BOT_TOKEN>/getUpdates`
4. Search for `"chat":{"id":` — the negative number is your group chat ID (like `-1234567890`)

**For solo shame** (private chat):
1. Send a message to your bot
2. Visit the same URL as above
3. Your chat ID will be positive this time

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Your Accountability Settings

**IMPORTANT: First time setup:**

```bash
# Copy the example config to create your real config
cp config.example.json config.json
```

Now edit `config.json` and customize the shame parameters (this file is git-ignored for security):

```json
{
  "bot_token": "1234567890:ABCdefGHIjklMNOpqrsTUVwxyz",
  "chat_id": -1234567890,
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
      "enabled": true
    },
    {
      "id": "carteggio",
      "name": "Weekend Carteggio",
      "question": "Did you do your carteggio today?",
      "days": ["sat", "sun"],
      "time": "18:00",
      "follow_up_hours": 2,
      "complaint_message": "⚠️ Hey! Where's your carteggio?!",
      "enabled": true
    }
  ]
}
```

**Configuration Breakdown:**

- `bot_token`: Your bot token from BotFather (keep this secret!)
- `chat_id`: Your chat/group ID (negative for groups, positive for private chats)
- `timezone`: Your timezone (we're in `"Europe/Rome"` because... sailing!)
- `reminders`: Array of shame configurations (see below)

**Reminder Settings (a.k.a. Shame Schedules):**

Each reminder is a contract you're making with accountability:

- `id`: Unique name for this reminder (e.g., `"assignment"`, `"carteggio"`)
- `name`: What shows up in the bot (e.g., `"Daily Assignment"`)
- `question`: What the bot asks you (e.g., `"Did you complete your assignment today?"`)
- `days`: When to ask — use `["mon", "tue", "wed"]` or full names like `["monday"]`
  - Weekdays example: `["mon", "tue", "wed", "thu", "fri"]`
  - Weekends example: `["sat", "sun"]`
  - Every day: `[]` (empty array)
- `time`: When to ask in 24h format (e.g., `"18:00"` = 6 PM)
- `follow_up_hours`: Grace period before the roasting (default: `2` hours)
- `complaint_message`: Your custom shame message (get creative! 😈)
- `enabled`: Turn it on/off with `true` or `false`

### 5. Launch Your Accountability Partner

```bash
python bot_main.py
```

Or be fancy:
```bash
chmod +x bot_main.py
./bot_main.py
```

The bot springs to life and:
- 🏥 Starts a health check server on port 8080
- 📝 Creates rotating log files (keeps receipts forever)
- ⚙️ Loads your config
- ⏰ Begins the countdown to your next check-in

### 6. Check If Your Bot Is Alive

Because even bots need wellness checks:

```bash
curl http://localhost:8080/health
```

You'll get something like:
```json
{
  "status": "healthy",
  "uptime_seconds": 3600,
  "message_count": 42,
  "error_count": 0,
  "last_successful_message": "2023-12-07T18:30:00",
  "last_error": null
}
```

If `status` is `"degraded"`, your bot is struggling. Check the logs!

## 📱 How to Use

### Bot Commands (Your Control Panel)

- `/start` - Meet your new accountability partner
- `/help` - Quick guide on how this whole thing works
- `/status` - See today's hall of shame (or hall of fame!)
- `/reminders` - View all your shame schedules

### The Daily Cycle of Accountability

**6:00 PM** (or whenever you configured):
- 📢 Bot asks: "Did you complete your assignment today?"
- You have **2 hours** to respond with "Yes" or "No"

**8:00 PM** (follow-up time):
- ✅ **Said "Yes"?** Bot congratulates you! Good job, sailor!
- ❌ **Said "No"?** Bot mentions you by @username and calls you out: *"⚠️ ATTENTION! You didn't complete your assignment! 😤 @yourname - Get it done!"*
- 😶 **Didn't respond?** Even worse! Bot publicly shames you with a Telegram mention link
- 👻 **Nobody responded?** The bot goes full caps lock rage mode

**The shame is real. The accountability is real. The sailing license will be real!**

### Example Configurations

**Daily reminder at same time:**
```json
{
  "id": "daily_task",
  "name": "Daily Task",
  "question": "Did you complete your daily task?",
  "days": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
  "time": "20:00",
  "follow_up_hours": 1.5,
  "complaint_message": "⚠️ Complete your daily task!",
  "enabled": true
}
```

**Weekend-only reminder:**
```json
{
  "id": "weekend_review",
  "name": "Weekend Review",
  "question": "Did you do your weekend review?",
  "days": ["sat", "sun"],
  "time": "10:00",
  "follow_up_hours": 3,
  "complaint_message": "😤 Weekend review is important!",
  "enabled": true
}
```

**Weekday-only reminder:**
```json
{
  "id": "work_report",
  "name": "Work Report",
  "question": "Did you submit your work report?",
  "days": ["mon", "tue", "wed", "thu", "fri"],
  "time": "17:30",
  "follow_up_hours": 0.5,
  "complaint_message": "⚠️ Submit your report NOW!",
  "enabled": true
}
```

### Valid Responses (Keep It Simple)

The bot understands (case-insensitive, because we're nice):
- **✅ Yes**: `yes`, `y`, `sì`, `si` (Italian support for our Mediterranean friends!)
- **❌ No**: `no`, `n`

*Pro tip: The bot has convenient Yes/No buttons. Use them.*

## 📂 What's in the Box?

- `bot_main.py` - The brains. 950+ lines of Sunday vibecoding turned production code
- `config.example.json` - Template config with placeholder credentials (safe to commit)
- `config.json` - Your REAL config with secrets (git-ignored, NEVER commit this!)
- `responses.json` - The permanent record of your successes and failures (git-ignored)
- `bot.log` - Rotating logs that keep all the receipts (up to 50MB total)
- `requirements.txt` - Python packages needed
- `test_bot.py` - 400+ lines of tests because we're serious about reliability
- `test_security.py` - Security tests to prevent credential leaks
- `.gitignore` - Keeps your secrets and shame private

## 🔄 Keep the Bot Running Forever

Because accountability doesn't sleep (unfortunately):

### Option 1: systemd (Linux - The Professional Way)

Create `/etc/systemd/system/assignment-bot.service`:

```ini
[Unit]
Description=Telegram Assignment Bot
After=network.target

[Service]
Type=simple
User=your_username
WorkingDirectory=/home/mgiordano/Documents/telegram_bot
ExecStart=/usr/bin/python3 /home/mgiordano/Documents/telegram_bot/bot_main.py
Restart=always

[Install]
WantedBy=multi-user.target
```

Then:
```bash
sudo systemctl enable assignment-bot
sudo systemctl start assignment-bot
```

### Option 2: screen or tmux (The Quick Way)

```bash
screen -S sailing-shame-bot
python bot_main.py
# Press Ctrl+A, then D to detach and let it run
```

Come back later: `screen -r sailing-shame-bot`

## 🎨 Make It Your Own

### Add Another Shame Reminder

Got more things to track? Add them to the `reminders` array in `config.json`:

```json
{
  "id": "gym",
  "name": "Gym Day",
  "question": "Did you go to the gym today?",
  "days": ["mon", "wed", "fri"],
  "time": "21:00",
  "follow_up_hours": 1,
  "complaint_message": "💪 No excuses! Hit the gym!",
  "enabled": true
}
```

### Give Yourself a Break (Temporarily)

Turn off a reminder without deleting it:
```json
{
  "id": "carteggio",
  "enabled": false
}
```

### Change When the Bot Bugs You

```json
{
  "time": "20:30"  // Now asks at 8:30 PM instead
}
```

### Adjust the Shame Timer

```json
{
  "follow_up_hours": 1.5  // Only 90 minutes of grace now!
}
```

### Move to a Different Timezone

```json
{
  "timezone": "America/New_York"  // If you're sailing the Atlantic
}
```

[Full timezone list here](https://en.wikipedia.org/wiki/List_of_tz_database_time_zones).

### Customize Which Days

Use short or full names (we don't judge):

```json
"days": ["mon", "wed", "fri"]             // MWF
"days": ["sat", "sun"]                    // Weekends only
"days": ["monday", "tuesday", "thursday"] // Full names work too
"days": []                                // Every. Single. Day. (masochist mode)
```

## 🧪 Testing (Because We Care About Quality)

Yes, a Sunday vibecode project has unit tests. We're extra like that.

### 🚨 Run Security Tests BEFORE Committing!

```bash
python test_security.py
```

This will check:
- ✅ `config.example.json` has placeholder credentials (not real ones)
- ✅ `config.json` is properly gitignored
- ✅ No hardcoded tokens in source code
- ✅ Log files and response data are gitignored

**🔴 CRITICAL: NEVER commit to git without running security tests first! 🔴**

### Run Unit Tests

```bash
# Install test dependencies (optional, but recommended)
pip install pytest pytest-asyncio pytest-cov

# Run all tests (30+ test cases)
python -m pytest test_bot.py -v

# Check test coverage (spoiler: it's good)
python -m pytest test_bot.py --cov=bot_main --cov-report=html

# Test just the reminder logic
python -m pytest test_bot.py::TestReminderClass -v
```

Or keep it simple:
```bash
python test_bot.py  # Uses built-in unittest
```

### Run All Tests at Once

```bash
python test_security.py && python test_bot.py
```

### 🔒 Pro Tip: Set Up a Git Pre-Commit Hook

Prevent accidents by running security tests automatically before every commit:

```bash
cat > .git/hooks/pre-commit << 'EOF'
#!/bin/bash
echo "🔒 Running security tests before commit..."
python3 test_security.py
if [ $? -ne 0 ]; then
    echo "❌ COMMIT BLOCKED: Security tests failed!"
    echo "Fix the issues above before committing."
    exit 1
fi
echo "✅ Security tests passed. Proceeding with commit."
EOF

chmod +x .git/hooks/pre-commit
```

Now you **cannot** commit without passing security checks! 🎉

## 🔧 When Things Go Wrong

### Bot is Ignoring You
- Double-check your bot token in `config.json`
- Make sure the bot is actually in your group chat
- Verify the chat ID is correct (negative for groups!)
- Hit the health check: `curl http://localhost:8080/health`
- Read the logs: `tail -f bot.log`

### Bot is Shaming at the Wrong Time
- Check your `timezone` in `config.json`
- Restart the bot (it doesn't hot-reload)

### Bot Crashed / Internet Died
- Check `bot.log` for the drama
- Make sure you ran `pip install -r requirements.txt`
- Ensure Python 3.8 or newer
- The bot auto-retries network errors, so just wait
- Check health endpoint to see error count

### Your Shame Data Got Corrupted
- Relax, the bot backs it up as `responses.json.corrupted.TIMESTAMP`
- It'll start fresh automatically
- Your historical shame is preserved in the backup

### Logs Are Eating Your Disk
- Chill, they auto-rotate at 10MB
- Only keeps 5 backups max (50MB total)
- Old logs get yeeted automatically

## 🤓 Advanced Tweaking (For the Brave)

### Change Health Check Port

In `bot_main.py`:
```python
HEALTH_CHECK_PORT = 8080  # Pick your port
```

### Make Retries More/Less Aggressive

In `bot_main.py`:
```python
MAX_RETRIES = 3              # How many times to retry
INITIAL_RETRY_DELAY = 1.0    # Start with 1 second delay
MAX_RETRY_DELAY = 60.0       # Cap at 60 seconds
BACKOFF_MULTIPLIER = 2.0     # Double delay each time
```

### Adjust Log File Size

In `bot_main.py`, find `setup_logging()`:
```python
maxBytes=10 * 1024 * 1024,  # 10MB per file
backupCount=5,               # Keep 5 rotated backups
```

## 🏗️ How It Works (The Nerdy Bits)

### The Accountability Architecture
1. **Retry Decorator**: Exponential backoff = your network hiccups won't stop the shame
2. **Health Monitoring**: Tracks success/fail rates, sends alerts on persistent issues
3. **Atomic Writes**: Your shame data is written safely (file.tmp → rename)
4. **Graceful Degradation**: Non-critical failures won't take down the whole bot

### The Mention Strategy
- Said "no"? → @username callout
- Didn't respond? → Telegram user link mention
- Mixed scenarios get separate complaint messages
- Fallback to generic shaming if usernames unavailable

## 📜 License

Free to use, modify, and sail with! ⛵

Made with ☕, 🎵, and a healthy dose of procrastination on a Sunday evening.

**Now stop reading and go study for your sailing license!** 😤
