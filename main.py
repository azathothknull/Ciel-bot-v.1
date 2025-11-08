# main.py — paste this whole file into Replit (overwrite existing)
import os
import json
import random
import discord
from discord.ext import commands
from flask import Flask
from threading import Thread

# ------------------ keep-alive (for UptimeRobot) ------------------
app = Flask('')

@app.route('/')
def home():
    return "I'm alive!"

def run_web():
    app.run(host='0.0.0.0', port=8080)

def keep_alive():
    t = Thread(target=run_web)
    t.daemon = True
    t.start()

# ------------------ Files & Helpers ------------------
LEVEL_FILE = "levels.json"
INSTANCE_FILE = "instances.json"

def read_json(path, default):
    try:
        if os.path.exists(path):
            with open(path, "r") as f:
                return json.load(f)
    except Exception as e:
        print(f"[!] Error reading {path}: {e}")
    return default

def write_json(path, data):
    try:
        with open(path, "w") as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        print(f"[!] Error writing {path}: {e}")

# load persistent data
levels = read_json(LEVEL_FILE, {})
instances_data = read_json(INSTANCE_FILE, {"numbers": [], "message_id": None, "channel_id": None})

# ------------------ Discord bot setup ------------------
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)  # override default help

# ------------------ Utility functions ------------------
def add_xp_for_user(user_id_str, amount):
    if user_id_str not in levels:
        levels[user_id_str] = {"exp": 0, "level": 1}
    levels[user_id_str]["exp"] += amount
    lvl = levels[user_id_str]["level"]
    next_lvl_exp = lvl * 100
    leveled = False
    if levels[user_id_str]["exp"] >= next_lvl_exp:
        # carry over leftover XP
        levels[user_id_str]["exp"] = levels[user_id_str]["exp"] - next_lvl_exp
        levels[user_id_str]["level"] = lvl + 1
        leveled = True
    write_json(LEVEL_FILE, levels)
    return leveled

def format_columns(numbers, per_row=5, column_width=6):
    """Format instance numbers into clean 5-column rows with separators."""
    rows = []
    for i in range(0, len(numbers), per_row):
        chunk = numbers[i:i + per_row]
        row = " | ".join(f"{num:^{column_width}}" for num in chunk)
        rows.append(row)
    return "\n".join(rows)

# ------------------ Events ------------------
@bot.event
async def on_ready():
    print(f"✅ Logged in as {bot.user} (ID: {bot.user.id})")
    print("Bot ready — commands: !lvl, !set ins, !add ins, !help")

@bot.event
async def on_message(message):
    # XP: ignore bots
    if message.author.bot:
        return

    user_id = str(message.author.id)
    xp_gain = random.randint(5, 15)
    leveled = add_xp_for_user(user_id, xp_gain)
    if leveled:
        new_level = levels[user_id]["level"]
        # embed level-up
        embed = discord.Embed(
            title="✨ Level Up!",
            description=f"**{message.author.display_name}** reached **Level {new_level}**! 🎉",
            color=discord.Color.gold()
        )
        try:
            embed.set_thumbnail(url=message.author.display_avatar.url)
        except:
            pass
        try:
            await message.channel.send(embed=embed)
        except:
            # if sending fails, ignore quietly
            pass

    # allow commands to run
    await bot.process_commands(message)

# ------------------ Commands ------------------
@bot.command(name="lvl")
async def cmd_lvl(ctx):
    user_id = str(ctx.author.id)
    if user_id not in levels:
        levels[user_id] = {"exp": 0, "level": 1}
        write_json(LEVEL_FILE, levels)
    user = levels[user_id]
    next_lvl_exp = user["level"] * 100
    embed = discord.Embed(
        title=f"🧙 {ctx.author.display_name}'s Level",
        description=f"**Level:** {user['level']}\n**EXP:** {user['exp']}/{next_lvl_exp}",
        color=discord.Color.blue()
    )
    try:
        embed.set_thumbnail(url=ctx.author.display_avatar.url)
    except:
        pass
    await ctx.send(embed=embed)

@bot.command(name="set")
async def cmd_set(ctx, arg=None, *nums):
    # usage: !set ins 100 104 107
    if (arg or "").lower() != "ins":
        await ctx.send("Usage: `!set ins <numbers...>`")
        return
    if not nums:
        await ctx.send("⚠️ Provide instance numbers, e.g. `!set ins 100 104 107`")
        return
    # parse ints
    try:
        numbers = sorted(set(int(x) for x in nums))
    except ValueError:
        await ctx.send("⚠️ All instance numbers must be integers.")
        return

    instances_data["numbers"] = numbers

    formatted = format_columns(numbers, per_row=4, column_width=6)
    try:
        msg = await ctx.send(f"**🏰 Dungeon Instances:**\n```\n{formatted}\n```")
    except Exception as e:
        await ctx.send(f"Failed to send instance message: {e}")
        return

    instances_data["message_id"] = msg.id
    instances_data["channel_id"] = ctx.channel.id
    write_json(INSTANCE_FILE, instances_data)
    await ctx.send("✅ Instance list set and saved.")

@bot.command(name="add")
async def cmd_add(ctx, arg=None, *nums):
    # usage: !add ins 110 115
    if (arg or "").lower() != "ins":
        await ctx.send("Usage: `!add ins <numbers...>`")
        return
    if not nums:
        await ctx.send("⚠️ Provide instance numbers to add, e.g. `!add ins 110 113`")
        return
    try:
        new_numbers = sorted(set(int(x) for x in nums))
    except ValueError:
        await ctx.send("⚠️ All instance numbers must be integers.")
        return

    # merge and sort unique
    current = instances_data.get("numbers", [])
    merged = sorted(set(current + new_numbers))
    instances_data["numbers"] = merged

    formatted = format_columns(merged, per_row=4, column_width=6)

    # try to edit the previously saved message
    msg_id = instances_data.get("message_id")
    ch_id = instances_data.get("channel_id")
    if msg_id and ch_id:
        try:
            channel = bot.get_channel(ch_id)
            if channel is None:
                # try fetch channel
                channel = await bot.fetch_channel(ch_id)
            msg = await channel.fetch_message(msg_id)
            await msg.edit(content=f"**🏰 Dungeon Instances:**\n```\n{formatted}\n```")
            write_json(INSTANCE_FILE, instances_data)
            await ctx.send("✅ Added and updated instance list.")
            return
        except Exception as e:
            # fallback to sending a new message
            print(f"[!] Could not edit old message: {e}")

    # fallback: send a new message and save its id
    try:
        msg = await ctx.send(f"**🏰 Dungeon Instances:**\n```\n{formatted}\n```")
        instances_data["message_id"] = msg.id
        instances_data["channel_id"] = ctx.channel.id
        write_json(INSTANCE_FILE, instances_data)
        await ctx.send("✅ Added and created a new instance message.")
    except Exception as e:
        await ctx.send(f"Failed to post instance list: {e}")

@bot.command(name="help")
async def cmd_help(ctx):
    embed = discord.Embed(
        title="🧭 Bot Commands",
        description="Use these commands to interact with the bot",
        color=discord.Color.purple()
    )
    embed.add_field(name="!lvl", value="Show your current level and EXP.", inline=False)
    embed.add_field(name="!set ins <numbers...>", value="Create/reset the dungeon instance list.", inline=False)
    embed.add_field(name="!add ins <numbers...>", value="Add numbers to the saved instance list (edits the same message).", inline=False)
    embed.add_field(name="!help", value="Show this help message.", inline=False)
    embed.set_footer(text="Made with 💙")
    await ctx.send(embed=embed)

# ------------------ Start everything ------------------
from keep_alive import keep_alive
import os

keep_alive()

TOKEN = os.getenv("TOKEN")
if not TOKEN:
    print("[ERROR] TOKEN environment variable is missing. Add it as a secret named TOKEN.")
else:
    bot.run(TOKEN)
