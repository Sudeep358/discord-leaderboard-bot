# Discord Trading Payout Leaderboard Bot

A Discord bot that reads student trading-payout submissions from a Google Sheet
(collected via a Google Form) and posts/updates a live weekly leaderboard in Discord.

## How it works

1. Students submit their payout info through a Google Form.
2. Form responses are automatically saved to a linked Google Sheet.
3. The bot reads that sheet every 60 seconds.
4. It calculates each student's total payout for the current week (resets every Monday).
5. It posts a single leaderboard message and edits it in place (no message spam).
6. A dropdown below the leaderboard lets students privately view their own stats:
   current rank, this week's total, submissions this week, all-time total,
   and all-time submissions.

## Requirements

- Python 3.10+
- A Discord bot application + token
- A Google Cloud service account with access to the target Google Sheet

## Setup

1. Clone this repo:
```bash
   git clone https://github.com/Sudeep358/discord-leaderboard-bot.git
   cd discord-leaderboard-bot
```

2. Install dependencies:
```bash
   pip install -r requirements.txt
```

3. Copy `.env.example` to `.env` and fill in your real values:
```bash
   cp .env.example .env
```
   Then edit `.env`: