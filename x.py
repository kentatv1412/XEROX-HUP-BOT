import discord
import requests
import asyncio
import random
import string
import time
import json
import base64
import threading
import subprocess
import sys
import os
from datetime import datetime, timezone
import aiohttp
from discord.ext import commands, tasks
from discord import app_commands
from groq import AsyncGroq
from collections import defaultdict

# ==================== CONFIG ====================
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GROQ_API_KEY  = os.getenv("GROQ_API_KEY")  # Groq API Key

CHANNEL_ID      = 1484068339436224572
GUILD_ID        = 1439513796329738312
KEY_URL         = "https://linkvertise.com/1346532/tK7AVLxmgo3Q?o=sharing"

GITHUB_TOKEN    = os.getenv("GITHUB_TOKEN")  # GitHub token (ใช้กับ GitHub Contents API)
GITHUB_USERNAME = "kentatv1412"
GITHUB_REPO     = "XEROX-HUPKEY"
FILE_PATH       = "key.txt"
ROBLOX_SCRIPT   = "main.py"

EMOJI_ROLE_MAP  = {"✅": 1449721369456807977}
ROLE_PANEL_FILE = "role_panel_config.json"

HEADERS = {
    "Authorization": f"token {GITHUB_TOKEN}",
    "Accept": "application/vnd.github.v3+json"
}

# ==================== AI CONFIG ====================
ALLOWED_CHANNEL_IDS = [1485216293832495124]

if not DISCORD_TOKEN:
    raise RuntimeError("Missing env var: DISCORD_TOKEN")
if not GROQ_API_KEY:
    raise RuntimeError("Missing env var: GROQ_API_KEY")
if not GITHUB_TOKEN:
    raise RuntimeError("Missing env var: GITHUB_TOKEN")

client_ai   = AsyncGroq(api_key=GROQ_API_KEY)
GROQ_MODEL  = "llama-3.3-70b-versatile"

SYSTEM_PROMPT = """คุณคือ AI Assistant ที่ฉลาดและเป็นมิตร ชื่อว่า "XEROX BOT"
คุณตอบคำถามได้ทุกเรื่อง ทั้งภาษาไทยและอังกฤษ
ตอบกระชับ ชัดเจน และเป็นประโยชน์ที่สุด"""

# ==================== BOT ====================
intents = discord.Intents.default()
intents.message_content = True
intents.members         = True
intents.reactions       = True
intents.guilds          = True
bot = commands.Bot(command_prefix="!", intents=intents)

conversation_history = defaultdict(list)
message_id = None
bot_loop   = None
role_panel_config = {}

# ==================== HELPERS ====================
def is_allowed_channel(channel):
    if isinstance(channel, discord.DMChannel):
        return True
    return channel.id in ALLOWED_CHANNEL_IDS

def run_async(coro):
    future = asyncio.run_coroutine_threadsafe(coro, bot_loop)
    try:
        return future.result(timeout=30)
    except Exception as e:
        print(f"❌ Error: {e}")

def load_role_panel_config():
    global role_panel_config
    if not os.path.exists(ROLE_PANEL_FILE):
        role_panel_config = {}
        return
    try:
        with open(ROLE_PANEL_FILE, "r", encoding="utf-8") as f:
            role_panel_config = json.load(f)
    except Exception:
        role_panel_config = {}

def save_role_panel_config():
    with open(ROLE_PANEL_FILE, "w", encoding="utf-8") as f:
        json.dump(role_panel_config, f, ensure_ascii=False, indent=2)

# ==================== KEY FUNCTIONS ====================
def generate_key():
    chars = string.ascii_uppercase + string.digits
    return f"XEROX-{''.join(random.choices(chars,k=4))}-{''.join(random.choices(chars,k=4))}-{''.join(random.choices(chars,k=4))}"

def get_existing_keys():
    url = f"https://api.github.com/repos/{GITHUB_USERNAME}/{GITHUB_REPO}/contents/{FILE_PATH}"
    r = requests.get(url, headers=HEADERS)
    if r.status_code == 200:
        data = r.json()
        return base64.b64decode(data["content"]).decode("utf-8"), data["sha"]
    return "", None

def parse_keys(content):
    keys = {}
    for line in content.strip().splitlines():
        if "|" in line:
            parts = line.strip().split("|")
            if len(parts) == 2:
                keys[parts[0].strip()] = int(parts[1].strip())
    return keys

def remove_expired(keys):
    now = int(time.time())
    return {k: v for k, v in keys.items() if v > now}

def upload_keys(keys, sha=None):
    content = "\n".join([f"{k}|{v}" for k, v in keys.items()])
    encoded = base64.b64encode(content.encode()).decode()
    url     = f"https://api.github.com/repos/{GITHUB_USERNAME}/{GITHUB_REPO}/contents/{FILE_PATH}"
    payload = {"message": "Update keys", "content": encoded}
    if sha:
        payload["sha"] = sha
    r = requests.put(url, headers=HEADERS, data=json.dumps(payload))
    return r.status_code in (200, 201)

def build_embed():
    embed = discord.Embed(
        title="🔑 XEROX HUP Keys",
        description="Key พร้อมใช้งานแล้ว!\nกด **Get Key** เพื่อรับ key ของคุณ",
        color=0xC81E1E
    )
    embed.set_footer(text="XEROX HUP • Key System")
    return embed

# ==================== DISCORD VIEWS ====================
class KeyView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🔗 Get Key", style=discord.ButtonStyle.danger)
    async def get_key(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(
            f"🔗 กดลิงก์นี้เพื่อรับ key:\n{KEY_URL}",
            ephemeral=True
        )

class MemberRoleView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Member",
        style=discord.ButtonStyle.blurple,
        custom_id="xerox_member_role_button"
    )
    async def claim_member_role(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.guild:
            await interaction.response.send_message("❌ คำสั่งนี้ใช้ได้เฉพาะในเซิร์ฟเวอร์", ephemeral=True)
            return

        cfg = role_panel_config or {}
        role_id = cfg.get("role_id")
        if not role_id:
            await interaction.response.send_message("❌ ยังไม่ได้ตั้งค่าระบบรับยศ", ephemeral=True)
            return

        role = interaction.guild.get_role(int(role_id))
        if not role:
            await interaction.response.send_message("❌ ไม่พบยศที่ตั้งค่าไว้แล้ว", ephemeral=True)
            return

        member = interaction.guild.get_member(interaction.user.id)
        if not member:
            await interaction.response.send_message("❌ ไม่พบสมาชิก", ephemeral=True)
            return

        if role in member.roles:
            await interaction.response.send_message(f"✅ คุณมียศ `{role.name}` อยู่แล้ว", ephemeral=True)
            return

        await member.add_roles(role, reason="Claim member role via panel button")
        await interaction.response.send_message(f"✅ รับยศ `{role.name}` เรียบร้อยแล้ว", ephemeral=True)

# ==================== PURGE ====================
async def purge_channel(channel):
    deleted = 0
    while True:
        msgs = [m async for m in channel.history(limit=100)]
        if not msgs:
            break
        try:
            await channel.delete_messages(msgs)
            deleted += len(msgs)
        except discord.errors.HTTPException:
            for m in msgs:
                try:
                    await m.delete()
                    deleted += 1
                except:
                    pass
                await asyncio.sleep(0.5)
        await asyncio.sleep(1)
    return deleted

# ==================== BOT EVENTS ====================
@bot.event
async def on_ready():
    load_role_panel_config()
    bot.add_view(MemberRoleView())

    # ✅ Sync เฉพาะ guild นี้ก่อน (ขึ้นทันที ไม่ต้องรอ 1 ชั่วโมง)
    guild = discord.Object(id=GUILD_ID)
    bot.tree.copy_global_to(guild=guild)
    await bot.tree.sync(guild=guild)

    print(f"✅ Bot online: {bot.user}")
    print(f"✅ Slash commands synced!")
    print("✅ Member role panel view loaded")
    auto_reset_keys.start()
    await bot.change_presence(activity=discord.Activity(
        type=discord.ActivityType.watching,
        name="Roblox Scripts 🔍"
    ))

@bot.event
async def on_message(message):
    if message.author == bot.user:
        return
    if message.author.bot:
        return
    if not is_allowed_channel(message.channel):
        return

    await bot.process_commands(message)

    if not message.content.startswith("!"):
        if message.content.strip():
            await handle_ai_response(message, message.content)

@bot.event
async def on_raw_reaction_add(payload):
    if payload.user_id == bot.user.id or payload.guild_id != GUILD_ID:
        return
    if payload.message_id != message_id:
        return
    guild   = bot.get_guild(GUILD_ID)
    role_id = EMOJI_ROLE_MAP.get(str(payload.emoji))
    if role_id:
        role   = guild.get_role(role_id)
        member = guild.get_member(payload.user_id)
        if role and member:
            await member.add_roles(role)

@bot.event
async def on_raw_reaction_remove(payload):
    if payload.user_id == bot.user.id or payload.guild_id != GUILD_ID:
        return
    if payload.message_id != message_id:
        return
    guild   = bot.get_guild(GUILD_ID)
    role_id = EMOJI_ROLE_MAP.get(str(payload.emoji))
    if role_id:
        role   = guild.get_role(role_id)
        member = guild.get_member(payload.user_id)
        if role and member:
            await member.remove_roles(role)

@bot.tree.command(name="setmemberpanel", description="ตั้งค่าการ์ดกดรับยศ (เลือกห้องได้)")
@app_commands.checks.has_permissions(administrator=True)
@app_commands.describe(
    channel="ห้องที่ต้องการส่งการ์ดรับยศ",
    role="ยศที่ต้องการให้ผู้ใช้กดรับ",
    title="หัวข้อการ์ด",
    image_url="ลิงก์รูปภาพสำหรับการ์ด",
    button_text="ข้อความบนปุ่ม (แสดงผลจำกัดตาม Discord)"
)
async def set_member_panel(
    interaction: discord.Interaction,
    channel: discord.TextChannel,
    role: discord.Role,
    title: str = "รับยศเพื่อยืนยัน",
    image_url: str = "",
    button_text: str = "Member"
):
    # ตั้งค่าปุ่ม label ใหม่ (Discord จำกัด label ยาวสุด 80 ตัวอักษร)
    safe_label = (button_text or "Member").strip()[:80]

    view = MemberRoleView()
    if safe_label != "Member":
        view.children[0].label = safe_label

    embed = discord.Embed(
        title=title or "รับยศเพื่อยืนยัน",
        description="กดปุ่มด้านล่างเพื่อรับยศ",
        color=discord.Color.blurple()
    )

    if image_url and image_url.startswith(("http://", "https://")):
        embed.set_image(url=image_url)
    embed.set_footer(text="XEROX HUP • Role Verification")

    msg = await channel.send(embed=embed, view=view)

    role_panel_config.clear()
    role_panel_config.update({
        "guild_id": interaction.guild_id,
        "channel_id": channel.id,
        "message_id": msg.id,
        "role_id": role.id,
        "title": title,
        "image_url": image_url,
        "button_text": safe_label
    })
    save_role_panel_config()

    await interaction.response.send_message(
        f"✅ ตั้งค่าระบบรับยศแล้ว\n"
        f"• ห้อง: {channel.mention}\n"
        f"• ยศ: `{role.name}`\n"
        f"• ปุ่ม: `{safe_label}`",
        ephemeral=True
    )

# ==================== AUTO RESET KEYS ====================
@tasks.loop(hours=7)
async def auto_reset_keys():
    print("🔄 กำลังรีเซ็ต key...")
    content, sha = get_existing_keys()
    expire       = int(time.time()) + (7 * 3600)
    new_key      = generate_key()
    new_keys     = {new_key: expire}

    if not upload_keys(new_keys, sha):
        print("❌ รีเซ็ต key ล้มเหลว!")
        return

    print(f"✅ key ใหม่: {new_key}")
    channel = bot.get_channel(CHANNEL_ID)
    if not channel:
        return

    deleted = await purge_channel(channel)
    print(f"🗑️ ลบ {deleted} ข้อความ")
    await channel.send(embed=build_embed(), view=KeyView())
    print("✅ ส่ง embed ใหม่สำเร็จ!")

# ─────────────────────────────────────
#  !rules
# ─────────────────────────────────────
@bot.command(name="rules")
@commands.has_permissions(administrator=True)
async def send_rules(ctx):
    await ctx.message.delete()

    embed_header = discord.Embed(
        title="📋 XEROX HUP — Community Guidelines",
        description=(
            "ยินดีต้อนรับสู่ **XEROX HUP**! 🎮\n"
            "เซิร์ฟเวอร์นี้เป็นพื้นที่สำหรับสาย **Roblox, Scripting และ Executor** โดยเฉพาะ\n"
            "อ่านกฎให้ครบก่อนนะ ไม่งั้น staff จัดการได้เลยโดยไม่ต้องเตือน 😤\n\n"
            "By staying in this server, you agree to follow all rules below.\n"
            "ฝ่าฝืนกฎ = warn / mute / kick / ban แล้วแต่ความหนักของเรื่อง"
        ),
        color=discord.Color.red()
    )
    await ctx.channel.send(embed=embed_header)

    rules = [
        ("1. 🤝  Respect / ให้เกียรติกัน",
         "ห้ามด่า harassment หรือ personal attack ไม่ว่าจะกับสมาชิกหรือ staff\n"
         "Don't be a dickhead — treat others how you wanna be treated. ง่ายมาก 🙂"),
        ("2. 📂  Channel Usage / ใช้ห้องให้ถูก",
         "แต่ละห้องมีไว้เพื่ออะไรก็ใช้เพื่อนั้น\n"
         "อย่าเอา script ไปโพสในห้อง general หรือเอาเรื่องไร้สาระไปสแปมในห้อง executor 💀"),
        ("3. 🎙️  Voice Channels / VC",
         "ห้ามส่งเสียงดังเกินไป ไม่ว่าจะเป็น soundboard, music blast หรือกรี๊ดใส่ไมค์\n"
         "Push-to-talk ถ้าแบ็คกราวนด์มึงดังเกิน staff kick ได้เลยไม่ต้องบอกก่อน 🔇"),
        ("4. 🚫  No Drama / ไม่เอาดราม่า",
         "มีปัญหาส่วนตัวกันไปแก้นอกเซิร์ฟ อย่าเอามาลงที่นี่\n"
         "Drama ใน VC หรือ chat = staff จัดการทันที ไม่มีการเจรจา"),
        ("5. 🤬  Slurs / คำด่าแรง",
         "Zero tolerance สำหรับ slur ทุกประเภท — racial, homophobic, transphobic ฯลฯ\n"
         "Ban ทันทีไม่มีการเตือน ไม่มีข้อยกเว้น. Simple. 🙅"),
        ("6. 🏷️  Nicknames / ชื่อในเซิร์ฟ",
         "ใช้ชื่อที่อ่านออกและไม่แอบอ้างเป็น staff\n"
         "ชื่อที่เป็น invisible character หรือ troll names โดน reset ได้เลยโดยไม่แจ้ง"),
        ("7. 🔞  No NSFW / ไม่เอาของโป๊",
         "ห้ามโพสรูป คลิป หรือลิงก์ NSFW นอกห้องที่กำหนด\n"
         "ใครโพสในห้องทั่วไป = mute หนักหน่อย ban เลย"),
        ("8. 🤖  Roblox / Script / Executor Rules",
         "แชร์ script หรือ executor ได้ในห้องที่กำหนดเท่านั้น ❌ ห้ามส่งใน DM โดยไม่ได้รับอนุญาต"),
        ("9. 📢  No Spam / Self-Promotion",
         "ห้าม spam ข้อความหรือ emoji ซ้ำๆ\n"
         "Self-promo หรือโฆษณา server อื่นโดยไม่ได้รับอนุญาตจาก staff = kick ทันที"),
    ]

    embed_rules = discord.Embed(color=discord.Color.red())
    for name, value in rules:
        embed_rules.add_field(name=name, value=value, inline=False)
    embed_rules.set_footer(text="XEROX HUP Staff Team • อ่านแล้วก็เล่นได้เลย สนุกกัน 🚀")
    await ctx.channel.send(embed=embed_rules)

@send_rules.error
async def rules_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ แกไม่มีสิทธิ์ใช้คำสั่งนี้นะ", delete_after=5)

# ─────────────────────────────────────
#  !executors
# ─────────────────────────────────────
@bot.command(name="executors")
@commands.has_permissions(administrator=True)
async def send_executors(ctx):
    await ctx.message.delete()

    embed = discord.Embed(
        title="🚀 XEROX HUP — Executor List",
        description="รายชื่อ Executor ที่แนะนำ พร้อมสถานะและระดับอันตราย\nอัปเดตโดย Staff Team",
        color=discord.Color.red()
    )
    embed.add_field(
        name="📱 Android",
        value=(
            "**Delta** 🟢 (สถานะ: ใช้การได้/ยังออนไลน์)\n"
            "[Download](https://delta-executor.com/) • ระดับอันตราย: ปานกลาง\n\n"
            "**Codex** 🟢 (สถานะ: ใช้การได้)\n"
            "[Download](https://www.codex.lol) • ระดับอันตราย: ปานกลาง\n\n"
            "**Ronix** 🟢 (สถานะ: ใช้การได้)\n"
            "[Download](https://wearedevs.net/d/Ronix) • ระดับอันตราย: ปานกลาง\n\n"
            "**Arceus X** 🟢 (สถานะ: ใช้การได้/แต่ต้องระวัง)\n"
            "[Download](https://spdmteam.com/index) • ระดับอันตราย: ⚠️ สูง (มีของปลอมเยอะมาก)\n\n"
            "**Cryptic** 🟢 (สถานะ: ใช้การได้)\n"
            "[Download](https://crypticexecutor.com)"
        ),
        inline=False
    )
    embed.add_field(
        name="📱 iOS",
        value=(
            "**Delta** 🟢 (สถานะ: ใช้การได้)\n"
            "[Download](https://delta-executor.com/) • ระดับอันตราย: ปานกลาง"
        ),
        inline=False
    )
    embed.add_field(
        name="💻 PC",
        value=(
            "**Solara** 🟢 (สถานะ: ใช้การได้)\n"
            "[Download](https://delta-executor.com/) • ระดับอันตราย: ปานกลาง\n\n"
            "**Xeno** 🟢 (สถานะ: ใช้การได้)\n"
            "[Download](https://xeno.now/) • ระดับอันตราย: น้อย ✅"
        ),
        inline=False
    )
    embed.set_footer(text="XEROX HUP • อัปเดตล่าสุดโดย Staff Team 🚀")
    await ctx.channel.send(content="@everyone", embed=embed)

@send_executors.error
async def executors_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ แกไม่มีสิทธิ์ใช้คำสั่งนี้นะ", delete_after=5)

# ==================== SLASH: /scripts ====================
class ScriptsPaginator(discord.ui.View):
    def __init__(self, scripts, query, user_id):
        super().__init__(timeout=60)
        self.scripts = scripts
        self.query   = query
        self.user_id = user_id
        self.page    = 0
        self.update_buttons()

    def _normalize_scriptblox_image_url(self, value):
        """
        API มักส่งรูปเป็น path เช่น `/images/script/...webp`
        ต้องต่อ base url ให้เป็น full url ก่อนใส่ใน embed
        """
        if not value or not isinstance(value, str):
            return None
        if value.startswith("http://") or value.startswith("https://"):
            return value
        if value.startswith("//"):
            return "https:" + value
        if value.startswith("/"):
            return "https://scriptblox.com" + value
        return "https://scriptblox.com/" + value.lstrip("/")

    def _format_iso_datetime(self, value):
        if not value or not isinstance(value, str):
            return None
        try:
            # createdAt ใน API เป็น ISO เช่น `2026-03-26T04:28:09.464Z`
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            dt = dt.astimezone(timezone.utc)
            return dt.strftime("%Y-%m-%d")
        except Exception:
            return None

    def build_embed(self):
        script         = self.scripts[self.page]
        title          = script.get("title", "ไม่มีชื่อ")
        game           = script.get("game", {}).get("name", "Unknown")
        views          = script.get("views", 0)
        # รองรับทั้ง field แบบเก่า/ใหม่ (จาก API ของ scriptblox ตอนนี้มักเป็น `key` และ `verified`)
        is_key         = script.get("isKey", script.get("key", False))
        is_verified    = script.get("isVerified", script.get("verified", False))
        slug           = script.get("slug", "")
        created_at     = script.get("createdAt") or script.get("lastBump")
        script_content = script.get("script", "")

        image_url = self._normalize_scriptblox_image_url(
            script.get("image") or script.get("imageUrl") or script.get("thumbnail")
        )
        created_text = self._format_iso_datetime(created_at)

        embed = discord.Embed(
            title=title,
            url=f"https://scriptblox.com/script/{slug}",
            color=discord.Color.green() if not is_key else discord.Color.orange()
        )
        if image_url:
            # ใช้รูปใหญ่เหมือนการ์ดในตัวอย่าง
            embed.set_image(url=image_url)
            # เผื่อระบบจำกัดรูปใหญ่ บางครั้ง thumbnail ช่วยให้เห็นภาพ
            embed.set_thumbnail(url=image_url)

        embed.add_field(name="🎮 เกม", value=game, inline=True)
        embed.add_field(name="✅ Verified author", value="ใช่ ✅" if is_verified else "ไม่ใช่", inline=True)
        embed.add_field(name="🔑 Key", value="ต้องการคีย์ 🔐" if is_key else "Keyless ✅", inline=True)
        embed.add_field(name="👁️ Views", value=f"{views:,}", inline=True)
        if created_text:
            embed.add_field(name="🗓️ Created", value=created_text, inline=True)
        embed.set_footer(text=f"Scriptblox • XEROX HUP 🚀 | {self.page+1}/{len(self.scripts)} | ค้นหา: {self.query}")
        return embed

    def update_buttons(self):
        self.prev_btn.disabled = self.page == 0
        self.next_btn.disabled = self.page >= len(self.scripts) - 1

    @discord.ui.button(label="◀ ก่อนหน้า", style=discord.ButtonStyle.grey)
    async def prev_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ ไม่ใช่คำสั่งของคุณ", ephemeral=True)
            return
        self.page -= 1
        self.update_buttons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="ถัดไป ▶", style=discord.ButtonStyle.grey)
    async def next_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ ไม่ใช่คำสั่งของคุณ", ephemeral=True)
            return
        self.page += 1
        self.update_buttons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Copy script", style=discord.ButtonStyle.secondary)
    async def copy_script_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ ไม่ใช่คำสั่งของคุณ", ephemeral=True)
            return

        script_content = self.scripts[self.page].get("script", "")
        if not script_content:
            await interaction.response.send_message("❌ ไม่มีโค้ดสคริปในผลลัพธ์นี้", ephemeral=True)
            return

        # ข้อความใน Discord มีขนาดจำกัด จึงตัดให้อยู่ในขอบเขต
        limit = 1900
        preview = script_content[:limit] + ("..." if len(script_content) > limit else "")
        await interaction.response.send_message(
            f"📋 ก๊อปปี้โค้ดนี้ได้เลย:\n```lua\n{preview}\n```",
            ephemeral=True
        )

    @discord.ui.button(label="View", style=discord.ButtonStyle.primary)
    async def view_script_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ ไม่ใช่คำสั่งของคุณ", ephemeral=True)
            return

        slug = self.scripts[self.page].get("slug", "")
        url = f"https://scriptblox.com/script/{slug}"
        await interaction.response.send_message(f"🔗 เปิดหน้าเว็บ:\n{url}", ephemeral=True)

    @discord.ui.button(label="Download", style=discord.ButtonStyle.success)
    async def download_script_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ ไม่ใช่คำสั่งของคุณ", ephemeral=True)
            return

        import io

        script_content = self.scripts[self.page].get("script", "")
        if not script_content:
            await interaction.response.send_message("❌ ไม่มีโค้ดสคริปในผลลัพธ์นี้", ephemeral=True)
            return

        slug = self.scripts[self.page].get("slug", "") or "script"
        filename = f"{slug}.lua"
        file_obj = io.BytesIO(script_content.encode("utf-8", errors="ignore"))
        discord_file = discord.File(file_obj, filename=filename)

        try:
            await interaction.response.send_message(
                "⬇️ ดาวน์โหลดไฟล์ `.lua` สำเร็จ (กดเพื่อบันทึกได้เลย)",
                file=discord_file,
                ephemeral=True
            )
        except Exception:
            # Fallback: ถ้า Discord ไม่รองรับไฟล์ ephemeral
            limit = 1900
            preview = script_content[:limit] + ("..." if len(script_content) > limit else "")
            await interaction.response.send_message(
                f"⬇️ ดาวน์โหลดไม่ได้ในโหมดนี้ แสดงโค้ดแทน:\n```lua\n{preview}\n```",
                ephemeral=True
            )

@bot.tree.command(name="scripts", description="🔍 ค้นหาสคริป Roblox ทั้งหมดของเกมที่ระบุ")
@app_commands.describe(
    query="ชื่อเกมที่ต้องการ เช่น Blox Fruits",
    mode="กรองประเภทสคริป"
)
@app_commands.choices(mode=[
    app_commands.Choice(name="ทั้งหมด", value="all"),
    app_commands.Choice(name="ฟรี (ไม่มีคีย์)", value="free"),
    app_commands.Choice(name="มีคีย์", value="key"),
])
async def scripts_get(interaction: discord.Interaction, query: str, mode: app_commands.Choice[str] = None):
    await interaction.response.defer()
    try:
        params = {"q": query, "max": 20}
        if mode:
            if mode.value == "free":
                # API ของ scriptblox ใช้ `key=0/1`
                params["key"] = 0
            elif mode.value == "key":
                params["key"] = 1

        async with aiohttp.ClientSession() as session:
            async with session.get("https://scriptblox.com/api/script/search", params=params) as resp:
                data = await resp.json()

        scripts = data.get("result", {}).get("scripts", [])
        if not scripts:
            await interaction.followup.send("❌ ไม่พบสคริปที่ค้นหาครับ")
            return

        # ✅ แสดงทีละอัน กดปุ่มเลื่อนได้
        view = ScriptsPaginator(scripts, query, interaction.user.id)
        await interaction.followup.send(
            content=f"🔍 พบ **{len(scripts)}** สคริปสำหรับ **{query}**",
            embed=view.build_embed(),
            view=view
        )

    except Exception as e:
        await interaction.followup.send(f"❌ เกิดข้อผิดพลาด: `{str(e)[:200]}`")

# ==================== SLASH: /genid ====================
@bot.tree.command(name="genid", description="สร้าง Roblox ID ใหม่")
@app_commands.checks.has_permissions(administrator=True)
@app_commands.describe(amount="จำนวน ID ที่ต้องการสร้าง")
async def slash_genid(interaction: discord.Interaction, amount: int = 1):
    await interaction.response.defer()
    embed = discord.Embed(title="🤖 กำลังสร้าง Roblox ID...", description=f"จำนวน: **{amount}** ID\nกรุณารอสักครู่...", color=0xC81E1E)
    msg = await interaction.followup.send(embed=embed)
    try:
        inputs = "\n".join(["", "", "", "", "", "", "", "", "", "", str(amount)]) + "\n"
        proc = await asyncio.create_subprocess_exec(
            sys.executable, ROBLOX_SCRIPT,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(inputs.encode()), timeout=300)
        output   = stdout.decode("utf-8", errors="ignore")
        accounts = [line.strip() for line in output.splitlines() if "ไอดี:" in line and "รหัส:" in line]

        if accounts:
            result_embed = discord.Embed(title="✅ สร้าง Roblox ID สำเร็จ!", color=0x00C851)
            for acc in accounts:
                result_embed.add_field(name="🎮 Account", value=f"`{acc}`", inline=False)
            result_embed.set_footer(text="XEROX HUP • Roblox ID Gen")
            await msg.edit(embed=result_embed)
        else:
            await msg.edit(embed=discord.Embed(title="❌ สร้าง ID ล้มเหลว", description="ไม่พบข้อมูล account ในผลลัพธ์", color=0xFF0000))

    except asyncio.TimeoutError:
        await msg.edit(embed=discord.Embed(title="⏰ Timeout", description="ใช้เวลานานเกินไป กรุณาลองใหม่", color=0xFF0000))
    except Exception as e:
        await msg.edit(embed=discord.Embed(title="❌ Error", description=f"```{str(e)}```", color=0xFF0000))

# ==================== SLASH: /keys ====================
@bot.tree.command(name="keys", description="แสดง key ทั้งหมด")
async def slash_keys(interaction: discord.Interaction):
    data = get_keys_raw()
    if not data:
        await interaction.response.send_message("❌ ดึง key ไม่ได้", ephemeral=True)
        return
    await interaction.response.send_message(embed=build_embed(), view=KeyView())

def get_keys_raw():
    try:
        return requests.get(KEY_URL).text.strip()
    except:
        return None

# ==================== SLASH: /reset /history /help ====================
@bot.tree.command(name="reset", description="🗑️ ล้างประวัติการสนทนา AI")
async def slash_reset(interaction: discord.Interaction):
    conversation_history[interaction.user.id].clear()
    await interaction.response.send_message("🗑️ ล้างประวัติการสนทนาแล้ว!", ephemeral=True)

@bot.tree.command(name="history", description="📜 ดูประวัติการสนทนา AI")
async def slash_history(interaction: discord.Interaction):
    history = conversation_history[interaction.user.id]
    if not history:
        await interaction.response.send_message("📭 ยังไม่มีประวัติการสนทนา", ephemeral=True)
        return
    embed = discord.Embed(title="📜 ประวัติการสนทนา", color=discord.Color.blue())
    for i, msg in enumerate(history[-10:], 1):
        role    = "👤 คุณ" if msg["role"] == "user" else "🤖 AI"
        preview = msg["content"][:100] + "..." if len(msg["content"]) > 100 else msg["content"]
        embed.add_field(name=f"{i}. {role}", value=preview, inline=False)
    embed.set_footer(text=f"รวม {len(history)} ข้อความ")
    await interaction.response.send_message(embed=embed, ephemeral=True)

@bot.tree.command(name="help", description="📖 ดูคำสั่งทั้งหมด")
async def slash_help(interaction: discord.Interaction):
    embed = discord.Embed(title="🤖 XEROX BOT — คำสั่งทั้งหมด", description="XEROX HUP Bot พร้อมใช้งาน!", color=discord.Color.red())
    embed.add_field(name="👮 Admin (prefix !)", value="`!rules` — ส่งกฎของเซิร์ฟ\n`!executors` — ส่งรายชื่อ Executor", inline=False)
    embed.add_field(name="🔑 Key System", value="`/keys` — ดู key\n`/genid` — สร้าง Roblox ID (Admin)", inline=False)
    embed.add_field(name="🔍 สคริป", value="`/scripts` — ค้นหาสคริป Roblox", inline=False)
    embed.add_field(name="🤖 AI Chat", value="พิมข้อความในห้องได้เลย บอทตอบอัตโนมัติ!", inline=False)
    embed.add_field(name="⚙️ อื่นๆ", value="`/reset` — ล้างประวัติ AI\n`/history` — ดูประวัติ AI\n`/help` — คำสั่งทั้งหมด", inline=False)
    embed.set_footer(text="Powered by Groq ⚡ + Scriptblox 🚀")
    await interaction.response.send_message(embed=embed)

# ==================== AI RESPONSE ====================
async def handle_ai_response(message, user_text: str):
    user_id = message.author.id
    async with message.channel.typing():
        try:
            conversation_history[user_id].append({"role": "user", "content": user_text})
            if len(conversation_history[user_id]) > 20:
                conversation_history[user_id] = conversation_history[user_id][-20:]

            response = await client_ai.chat.completions.create(
                model=GROQ_MODEL,
                messages=[{"role": "system", "content": SYSTEM_PROMPT}, *conversation_history[user_id]],
                max_tokens=1024,
            )
            ai_reply = response.choices[0].message.content
            conversation_history[user_id].append({"role": "assistant", "content": ai_reply})

            if len(ai_reply) <= 2000:
                await message.reply(ai_reply)
            else:
                chunks = [ai_reply[i:i+1990] for i in range(0, len(ai_reply), 1990)]
                for i, chunk in enumerate(chunks):
                    if i == 0:
                        await message.reply(chunk)
                    else:
                        await message.channel.send(chunk)

        except Exception as e:
            await message.reply(f"❌ เกิดข้อผิดพลาด: `{str(e)[:300]}`")

# ==================== CMD COMMANDS ====================
def cmd_genkey(args):
    try:
        amount = int(args[0]) if len(args) > 0 else 1
        hours  = int(args[1]) if len(args) > 1 else 24
    except:
        print("❌ ใช้: genkey <จำนวน> <ชั่วโมง>  เช่น genkey 5 24")
        return

    content, sha = get_existing_keys()
    keys         = remove_expired(parse_keys(content))
    expire       = int(time.time()) + hours * 3600
    new_keys     = []

    for _ in range(amount):
        k = generate_key()
        keys[k] = expire
        new_keys.append(k)

    if upload_keys(keys, sha):
        print(f"✅ สร้าง {amount} key สำเร็จ! หมดอายุใน {hours}h")
        for k in new_keys:
            print(f"  🔑 {k}")
    else:
        print("❌ อัปโหลดล้มเหลว!")

def cmd_listkeys(args):
    content, _ = get_existing_keys()
    keys       = remove_expired(parse_keys(content))
    if not keys:
        print("📭 ไม่มี key ที่ใช้งานได้")
        return
    now = int(time.time())
    print(f"\n📋 Key ทั้งหมด ({len(keys)} อัน):")
    for k, v in keys.items():
        r = v - now
        print(f"  🔑 {k}  ⏱ {r//3600}h {(r%3600)//60}m")

def cmd_delkeys(args):
    confirm = input("⚠️  ยืนยันลบ key ทั้งหมด? (y/n): ").strip().lower()
    if confirm != "y":
        print("❌ ยกเลิก")
        return
    content, sha = get_existing_keys()
    if upload_keys({}, sha):
        print("✅ ลบ key ทั้งหมดสำเร็จ!")
    else:
        print("❌ ลบล้มเหลว!")

def cmd_postkeys(args):
    if not bot.is_ready():
        print("❌ Bot ยังไม่พร้อม")
        return
    async def _post():
        channel = bot.get_channel(CHANNEL_ID)
        if channel:
            await channel.send(embed=build_embed(), view=KeyView())
            print("✅ โพสต์สำเร็จ!")
        else:
            print("❌ ไม่พบ channel")
    run_async(_post())

def cmd_purge(args):
    if not bot.is_ready():
        print("❌ Bot ยังไม่พร้อม")
        return
    try:
        channel_id = int(args[0]) if len(args) > 0 else CHANNEL_ID
    except:
        print("❌ ใช้: purge <channel_id>")
        return
    confirm = input(f"⚠️  ยืนยันลบข้อความทั้งหมดใน {channel_id}? (y/n): ").strip().lower()
    if confirm != "y":
        print("❌ ยกเลิก")
        return
    async def _purge():
        channel = bot.get_channel(channel_id)
        if not channel:
            print("❌ ไม่พบ channel")
            return
        deleted = await purge_channel(channel)
        print(f"✅ ลบสำเร็จ {deleted} ข้อความ!")
    run_async(_purge())

def cmd_setup(args):
    if not bot.is_ready():
        print("❌ Bot ยังไม่พร้อม")
        return
    async def _setup():
        global message_id
        channel     = bot.get_channel(CHANNEL_ID)
        description = "\n".join([f"{e} - รับยศ" for e in EMOJI_ROLE_MAP])
        msg         = await channel.send(f"กดเพื่อรับยศ:\n{description}")
        for emoji in EMOJI_ROLE_MAP:
            await msg.add_reaction(emoji)
        message_id = msg.id
        print("✅ ตั้งค่า Reaction Role สำเร็จ!")
    run_async(_setup())

def cmd_genid(args):
    try:
        amount = int(args[0]) if len(args) > 0 else 1
    except:
        print("❌ ใช้: genid <จำนวน>  เช่น genid 3")
        return
    print(f"🤖 กำลังสร้าง {amount} Roblox ID...")
    inputs = "\n".join(["", "", "", "", "", "", "", "", "", "", str(amount)]) + "\n"
    try:
        proc = subprocess.Popen(
            [sys.executable, ROBLOX_SCRIPT],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        stdout, _ = proc.communicate(inputs.encode(), timeout=300)
        output    = stdout.decode("utf-8", errors="ignore")
        accounts  = [line.strip() for line in output.splitlines() if "ไอดี:" in line and "รหัส:" in line]
        if accounts:
            print(f"✅ สร้างสำเร็จ {len(accounts)} ID!")
            for acc in accounts:
                print(f"  🎮 {acc}")
        else:
            print("❌ ไม่พบ account ในผลลัพธ์")
    except subprocess.TimeoutExpired:
        print("❌ Timeout!")
    except Exception as e:
        print(f"❌ Error: {e}")

def cmd_help(args):
    print("""
╔══════════════════════════════════════════╗
║       XEROX HUP - CMD Commands           ║
╠══════════════════════════════════════════╣
║  genkey <amount> <hours>                 ║
║  listkeys  - ดู key ทั้งหมด             ║
║  delkeys   - ลบ key ทั้งหมด             ║
║  postkeys  - โพสต์ key ไปยัง Discord    ║
║  purge <channel_id>                      ║
║  setup     - ตั้งค่า Reaction Role      ║
║  genid <amount> - สร้าง Roblox ID       ║
║  help      - แสดงคำสั่งทั้งหมด         ║
║  exit      - ออกจากโปรแกรม              ║
╚══════════════════════════════════════════╝
""")

# ==================== CMD LOOP ====================
COMMANDS = {
    "genkey":   cmd_genkey,
    "listkeys": cmd_listkeys,
    "delkeys":  cmd_delkeys,
    "postkeys": cmd_postkeys,
    "purge":    cmd_purge,
    "setup":    cmd_setup,
    "genid":    cmd_genid,
    "help":     cmd_help,
}

def cmd_loop():
    print("\n✅ XEROX HUP Control Panel พร้อมใช้งาน!")
    print("พิมพ์ 'help' เพื่อดูคำสั่งทั้งหมด\n")
    while True:
        try:
            raw = input("XEROX> ").strip()
            if not raw:
                continue
            parts = raw.split()
            cmd   = parts[0].lower()
            args  = parts[1:]
            if cmd == "exit":
                print("👋 ออกจากโปรแกรม")
                break
            elif cmd in COMMANDS:
                COMMANDS[cmd](args)
            else:
                print(f"❌ ไม่รู้จักคำสั่ง '{cmd}' พิมพ์ 'help' เพื่อดูคำสั่ง")
        except KeyboardInterrupt:
            print("\n👋 ออกจากโปรแกรม")
            break

# ==================== MAIN ====================
def run_bot():
    global bot_loop
    bot_loop = asyncio.new_event_loop()
    asyncio.set_event_loop(bot_loop)
    async def start():
        while True:
            try:
                await bot.start(DISCORD_TOKEN)
            except Exception as e:
                print(f"❌ Bot crashed: {e} — restarting in 5s...")
                await asyncio.sleep(5)
    bot_loop.run_until_complete(start())

if __name__ == "__main__":
    # ถ้ารันบน Render/บริการที่ไม่มี stdin แบบ interactive
    # จะไม่เข้า cmd loop เพื่อไม่ให้บอทค้าง/หลุดระบบ
    interactive = hasattr(sys.stdin, "isatty") and sys.stdin.isatty()
    if interactive:
        threading.Thread(target=run_bot, daemon=True).start()
        print("⏳ กำลังเชื่อมต่อ bot...")
        time.sleep(3)
        cmd_loop()
    else:
        run_bot()