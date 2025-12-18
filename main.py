import os, re, json, time, datetime as dt, random
from pathlib import Path
from typing import Dict, Any, Optional

import aiohttp
import discord
from discord.ext import commands
from discord import app_commands
from dotenv import load_dotenv

load_dotenv()

# ================= IDs =================
HELPER_ROLE_ID = 1451223237869572167
VERIFY_ROLE_ID = 1447823598659305624
VERIFY_CHANNEL_ID = 1414687194941227088

# ================= ENV =================
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

if not DISCORD_TOKEN or not GROQ_API_KEY:
    raise SystemExit("Missing env vars")

# ================= SETUP =================
intents = discord.Intents.default()
intents.members = True
intents.guilds = True
intents.messages = True
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)
DATA = Path("data")
DATA.mkdir(exist_ok=True)

VERIFY_STATS = DATA / "verify_stats.json"
if not VERIFY_STATS.exists():
    VERIFY_STATS.write_text(json.dumps({"verified": 0}, indent=2))

def inc_verified():
    d = json.loads(VERIFY_STATS.read_text())
    d["verified"] += 1
    VERIFY_STATS.write_text(json.dumps(d, indent=2))

# ================= GROQ =================
async def groq_chat(q: str) -> str:
    async with aiohttp.ClientSession() as s:
        async with s.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
            json={"model": "llama3-70b-8192", "messages":[{"role":"user","content":q}]},
            timeout=45
        ) as r:
            j = await r.json()
            return j.get("choices",[{}])[0].get("message",{}).get("content","No response")

# ================= VERIFY =================
class VerifyView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.disabled = False

    @discord.ui.button(label="✅ Verify", style=discord.ButtonStyle.success)
    async def verify(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.disabled:
            return await interaction.response.send_message("⏳ Please wait...", ephemeral=True)

        self.disabled = True
        button.disabled = True
        await interaction.response.edit_message(view=self)

        role = interaction.guild.get_role(VERIFY_ROLE_ID)
        if role:
            await interaction.user.add_roles(role)
            inc_verified()
            await interaction.followup.send("✅ Verified successfully!", ephemeral=True)

        self.disabled = False
        button.disabled = False
        await interaction.message.edit(view=self)

class StaffVerifyView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🛡 Staff Verify", style=discord.ButtonStyle.danger)
    async def staff_verify(self, interaction: discord.Interaction, _):
        if not interaction.user.guild_permissions.manage_roles:
            return await interaction.response.send_message("❌ Staff only", ephemeral=True)
        role = interaction.guild.get_role(VERIFY_ROLE_ID)
        await interaction.user.add_roles(role)
        inc_verified()
        await interaction.response.send_message("✅ Force verified", ephemeral=True)

# ================= TICKETS =================
class TicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="📌 Claim", style=discord.ButtonStyle.primary)
    async def claim(self, interaction: discord.Interaction, _):
        await interaction.channel.send(f"📌 **Claimed by {interaction.user}**")

    @discord.ui.button(label="🔒 Close", style=discord.ButtonStyle.danger)
    async def close(self, interaction: discord.Interaction, _):
        embed = discord.Embed(title="Ticket Closed", description=f"Closed by {interaction.user}", color=discord.Color.red())
        await interaction.channel.send(embed=embed)
        await interaction.channel.edit(name=f"closed-{interaction.channel.name}")

# ================= PANELS =================
class UserPanel(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🤖 Ask AI", style=discord.ButtonStyle.primary)
    async def ask(self, interaction: discord.Interaction, _):
        await interaction.response.send_modal(AskModal())

class AskModal(discord.ui.Modal, title="Ask AI"):
    question = discord.ui.TextInput(label="Question")

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.user.get_role(HELPER_ROLE_ID):
            return await interaction.response.send_message("❌ Helper role required", ephemeral=True)
        await interaction.response.defer(thinking=True)
        ans = await groq_chat(self.question.value)
        await interaction.followup.send(embed=discord.Embed(description=ans[:1900]))

# ================= EVENTS =================
@bot.event
async def on_ready():
    print("✅ BOT ONLINE")
    bot.add_view(VerifyView())
    bot.add_view(StaffVerifyView())
    bot.add_view(UserPanel())
    bot.add_view(TicketView())

    ch = bot.get_channel(VERIFY_CHANNEL_ID)
    if ch:
        await ch.purge(limit=10)
        await ch.send(
            embed=discord.Embed(title="🔐 Verify", description="Click verify to unlock"),
            view=VerifyView()
        )
        await ch.send("Staff tools:", view=StaffVerifyView())

    await bot.tree.sync()

@bot.tree.command(name="panel")
async def panel(interaction: discord.Interaction):
    await interaction.response.send_message("🎛 User Panel", view=UserPanel(), ephemeral=True)

def main():
    bot.run(DISCORD_TOKEN)

if __name__ == "__main__":
    main()
