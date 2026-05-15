import aiohttp
import asyncio
import base64
import csv
import gspread
import logging
import json
import mimetypes
import nextcord
import os
import pytz
import random
import subprocess
import sys
import re
import requests
import tempfile
import uuid
from nextcord.ext import commands, tasks
from datetime import datetime as dt

from workflow_storage import delete_keepalive_entry, list_keepalive_entries, upsert_keepalive_entry

class MyCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

class Keepalive(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.recurring_messages = {}

    # =========================
    # CACHE MANAGEMENT
    # =========================

    def load_keepalive_messages(self):
        records = list_keepalive_entries()
        self.recurring_messages = {
            int(record['Thread ID']): int(record['User ID'])
            for record in records
            if str(record.get('Action', '')).strip().lower() == 'enable'
        }

    def log_keepalive_action(self, thread_id: int, user_id: int, guild_id: int, action: str):
        now = dt.now().isoformat()

        if action == "enable":
            upsert_keepalive_entry(
                int(thread_id),
                user_id=int(user_id),
                guild_id=int(guild_id),
                action="enable",
                action_timestamp=now,
            )
            self.recurring_messages[thread_id] = user_id

        elif action == "disable":
            upsert_keepalive_entry(
                int(thread_id),
                user_id=int(user_id),
                guild_id=int(guild_id),
                action="disable",
                action_timestamp=now,
            )
            self.recurring_messages.pop(thread_id, None)

    def remove_keepalive_from_sheet(self, thread_id: int):
        delete_keepalive_entry(int(thread_id))
        self.recurring_messages.pop(thread_id, None)

    # =========================
    # COMMANDS
    # =========================

    @nextcord.slash_command(name="keepalive", description="Enable or disable keepalive messages in threads.")
    async def keepalive(
        self,
        interaction: nextcord.Interaction,
        action: str = nextcord.SlashOption(choices=["enable", "disable"]),
        thread: nextcord.Thread = nextcord.SlashOption(required=False)
    ):
        try:
            thread = thread or interaction.channel

            if not isinstance(thread, nextcord.Thread):
                await interaction.response.send_message("This command can only be used in threads.", ephemeral=True)
                return

            if action == "enable":
                if thread.id in self.recurring_messages:
                    await interaction.response.send_message("Keepalive already enabled.", ephemeral=True)
                    return

                await interaction.response.defer(ephemeral=True)

                self.log_keepalive_action(thread.id, interaction.user.id, interaction.guild.id, "enable")

                await interaction.followup.send(f"Keepalive enabled for {thread.mention}", ephemeral=True)

            elif action == "disable":
                if thread.id not in self.recurring_messages:
                    await interaction.response.send_message("No keepalive found.", ephemeral=True)
                    return

                await interaction.response.defer(ephemeral=True)

                self.log_keepalive_action(thread.id, interaction.user.id, interaction.guild.id, "disable")

                await interaction.followup.send(f"Keepalive disabled for {thread.mention}", ephemeral=True)

        except Exception as e:
            print(f"Keepalive error: {e}")
            if not interaction.response.is_done():
                await interaction.response.send_message("Error handling keepalive.", ephemeral=True)

    # =========================
    # RECURRING TASK
    # =========================

    @tasks.loop(hours=24)
    async def check_recurring_messages(self):
        for thread_id in list(self.recurring_messages):
            thread = self.bot.get_channel(thread_id)
            if thread is None:
                try:
                    fetched = await self.bot.fetch_channel(thread_id)
                    thread = fetched if isinstance(fetched, nextcord.Thread) else None
                except Exception:
                    thread = None

            if thread is None or thread.locked:
                self.remove_keepalive_from_sheet(thread_id)
                print(f"Removed invalid thread {thread_id}")
                continue

            try:
                message = await thread.send("This is a keepalive message.")
                await message.delete()
            except Exception as e:
                print(f"Keepalive failed in {thread_id}: {e}")
                if e.__class__.__name__ in {"NotFound", "Forbidden"}:
                    self.remove_keepalive_from_sheet(thread_id)
                    print(f"Removed stale keepalive entry for {thread_id}")

    # =========================
    # EVENTS
    # =========================

    @commands.Cog.listener()
    async def on_ready(self):
        if not self.check_recurring_messages.is_running():
            self.load_keepalive_messages()
            self.check_recurring_messages.start()
            print("Keepalive system started.")


# =========================
# SETUP
# =========================

def setup(bot):
    bot.add_cog(Keepalive(bot))
