import os
import json
import discord
from discord.ext import tasks
from discord.ui import Select, View
from dotenv import load_dotenv
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime, timedelta

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
SHEET_ID = os.getenv("SHEET_ID")
CHANNEL_ID = int(os.getenv("CHANNEL_ID"))

MESSAGE_ID_FILE = "leaderboard_message_id.json"

# Google Sheets auth
scopes = ["https://www.googleapis.com/auth/spreadsheets.readonly"]
creds = Credentials.from_service_account_file("service-account.json", scopes=scopes)
gc = gspread.authorize(creds)

# Discord client
intents = discord.Intents.default()
client = discord.Client(intents=intents)

leaderboard_message = None  # holds the one persistent message we edit


def parse_payout(value):
    """Convert payout cell to float, handling $425, 1,000, empty, etc."""
    if value is None or value == "":
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace("$", "").replace(",", "")
    if not text or text == "Payout Amount?":
        return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def parse_date(value):
    """Parse payout date from Typeform/Sheet (supports multiple formats)."""
    if not value:
        return None
    text = str(value).strip()
    for fmt in ("%m/%d/%Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def get_submissions():
    sheet = gc.open_by_key(SHEET_ID).sheet1
    rows = sheet.get_all_records()  # list of dicts, keyed by header row

    submissions = []
    for row in rows:
        # Strip whitespace from all keys so column name mismatches don't break things
        clean_row = {key.strip(): value for key, value in row.items()}

        submissions.append({
            # Typeform → Google Sheet column names
            "username": clean_row.get("What is your name?"),
            "email": clean_row.get("What is your email?"),
            "payout": parse_payout(clean_row.get("Payout Amount?")),
            "date": clean_row.get("Payout Date:"),
        })
    return submissions


def get_week_start():
    now = datetime.now()
    # Monday = 0 ... Sunday = 6
    days_since_monday = now.weekday()
    monday = now - timedelta(days=days_since_monday)
    return monday.replace(hour=0, minute=0, second=0, microsecond=0)


def calculate_leaderboard(rows):
    week_start = get_week_start()
    totals = {}
    weekly_counts = {}
    all_time_totals = {}
    all_time_counts = {}

    for row in rows:
        username = row["username"]
        if not username:
            continue

        payout_date = parse_date(row["date"])
        if payout_date is None:
            continue

        # All-time stats count every valid row, regardless of week
        all_time_totals[username] = all_time_totals.get(username, 0) + row["payout"]
        all_time_counts[username] = all_time_counts.get(username, 0) + 1

        if payout_date < week_start:
            continue  # skip from THIS WEEK's totals, but already counted above for all-time

        totals[username] = totals.get(username, 0) + row["payout"]
        weekly_counts[username] = weekly_counts.get(username, 0) + 1

    ranked = sorted(totals.items(), key=lambda x: x[1], reverse=True)
    total_payouts = sum(totals.values())

    stats = {
        "weekly_counts": weekly_counts,
        "all_time_totals": all_time_totals,
        "all_time_counts": all_time_counts,
    }

    return ranked, total_payouts, stats


def build_embed(ranked, total_payouts):
    medals = ["🥇", "🥈", "🥉"]
    lines = []
    for i, (username, total) in enumerate(ranked[:10]):
        rank = medals[i] if i < 3 else f"{i + 1}."
        lines.append(f"{rank} {username} — ${total:,.2f}")

    embed = discord.Embed(
        title="🏆 WEEKLY PAYOUT LEADERBOARD",
        color=0xFFD700
    )
    embed.add_field(name="💰 Total Verified Payouts", value=f"${total_payouts:,.2f}", inline=True)
    embed.add_field(name="👥 Ranked Traders", value=str(len(ranked)), inline=True)
    embed.add_field(
        name="🏆 Rankings",
        value="\n".join(lines) if lines else "No payouts yet",
        inline=False
    )
    embed.timestamp = discord.utils.utcnow()
    return embed


class LeaderboardDropdown(View):
    def __init__(self, ranked, stats):
        super().__init__(timeout=None)  # never expires
        self.ranked_data = {username: total for username, total in ranked}
        self.stats = stats
        self.rank_positions = {username: i + 1 for i, (username, total) in enumerate(ranked)}

        if not ranked:
            return  # no dropdown if nobody has payouts yet

        options = [
            discord.SelectOption(label=username, description=f"${total:,.2f} this week")
            for username, total in ranked[:25]  # Discord allows max 25 options
        ]

        select = Select(placeholder="Select a user to view their metrics...", options=options)
        select.callback = self.on_select
        self.add_item(select)

    async def on_select(self, interaction: discord.Interaction):
        username = interaction.data["values"][0]
        weekly_total = self.ranked_data.get(username, 0)
        weekly_count = self.stats["weekly_counts"].get(username, 0)
        all_time_total = self.stats["all_time_totals"].get(username, 0)
        all_time_count = self.stats["all_time_counts"].get(username, 0)
        rank = self.rank_positions.get(username)

        embed = discord.Embed(
            title=f"📊 {username}'s Stats",
            color=0x00BFFF
        )
        embed.add_field(name="🏅 Current Rank", value=f"#{rank}" if rank else "Unranked", inline=True)
        embed.add_field(name="💰 This Week", value=f"${weekly_total:,.2f}", inline=True)
        embed.add_field(name="📨 Submissions This Week", value=str(weekly_count), inline=True)
        embed.add_field(name="🏆 All-Time Total", value=f"${all_time_total:,.2f}", inline=True)
        embed.add_field(name="📈 All-Time Submissions", value=str(all_time_count), inline=True)

        await interaction.response.send_message(embed=embed, ephemeral=True)


def load_message_id():
    if os.path.exists(MESSAGE_ID_FILE):
        with open(MESSAGE_ID_FILE, "r") as f:
            data = json.load(f)
            return data.get("message_id")
    return None


def save_message_id(message_id):
    with open(MESSAGE_ID_FILE, "w") as f:
        json.dump({"message_id": message_id}, f)


@tasks.loop(seconds=60)
async def update_leaderboard():
    global leaderboard_message
    try:
        rows = get_submissions()
        ranked, total_payouts, stats = calculate_leaderboard(rows)
        embed = build_embed(ranked, total_payouts)
        view = LeaderboardDropdown(ranked, stats)

        channel = client.get_channel(CHANNEL_ID)
        if channel is None:
            channel = await client.fetch_channel(CHANNEL_ID)

        # If we don't have a message in memory yet, try loading a saved ID
        if leaderboard_message is None:
            saved_id = load_message_id()
            if saved_id:
                try:
                    leaderboard_message = await channel.fetch_message(saved_id)
                except discord.NotFound:
                    leaderboard_message = None  # old message is gone, will post fresh

        if leaderboard_message:
            try:
                await leaderboard_message.edit(embed=embed, view=view)
            except discord.NotFound:
                leaderboard_message = await channel.send(embed=embed, view=view)
                save_message_id(leaderboard_message.id)
        else:
            leaderboard_message = await channel.send(embed=embed, view=view)
            save_message_id(leaderboard_message.id)

        print("Leaderboard updated.")
    except Exception as e:
        print(f"Failed to update leaderboard: {e}")


@client.event
async def on_ready():
    print(f"Logged in as {client.user}")
    update_leaderboard.start()


client.run(DISCORD_TOKEN)