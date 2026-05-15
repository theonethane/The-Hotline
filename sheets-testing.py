# pip install gspread oauth2client
# pip install pytz
# imgur Client ID - ad60d2dd234fdea
# imgur client secret - 9c5340fd6046162d9b8b951669a783c1416da396

import asyncio
import gspread
import logging
import nextcord
import os
import pytz
import random
import re
import requests
import tempfile

from datetime import datetime as dt, time, timezone, timedelta
from functools import wraps
from imgurpython import ImgurClient
from nextcord.ext import commands, tasks
from nextcord import ChannelType, Colour, Embed, File, Interaction, Permissions, SlashOption
from nextcord.ui import Button, View
from oauth2client.service_account import ServiceAccountCredentials

intents = nextcord.Intents.default()
intents.message_content = True
intents.guilds = True
intents.messages = True

bot = commands.Bot(command_prefix="!", intents=intents)
sys_random = random.SystemRandom()

eastern = pytz.timezone('US/Eastern')

#Track open interactive embeds
active_deletion_prompts = {}

# Initialize your Imgur client
IMGUR_CLIENT_ID = 'ad60d2dd234fdea'
IMGUR_CLIENT_SECRET = '9c5340fd6046162d9b8b951669a783c1416da396'
IMGUR_ACCESS_TOKEN ='6d005c9390ac57cc1697c9e853f55999a284bbea'
imgur_client = ImgurClient(IMGUR_CLIENT_ID, IMGUR_CLIENT_SECRET)


def upload_to_imgur(file_path):
    client_id = 'ad60d2dd234fdea'
    client_secret = '9c5340fd6046162d9b8b951669a783c1416da396'
    headers = {"Authorization": f"Client-ID {client_id}"}
    url = "https://api.imgur.com/3/upload"
    
    with open(file_path, 'rb') as file:
        response = requests.post(url, headers=headers, files={'image': file})
        if response.status_code == 200:
            return response.json()['data']['link']
        else:
            raise Exception(f"Failed to upload image to Imgur: {response.status_code} {response.text}")
			
			

# Legacy sheet integration has been removed from the active runtime.
class _LegacySheetProxy:
    def __getattr__(self, _name):
        raise RuntimeError("sheets-testing.py is a legacy script and no longer supports live Google Sheets access.")


characters_sheet = _LegacySheetProxy()


def get_deleted_characters_sheet():
    raise RuntimeError("sheets-testing.py is a legacy script and no longer supports live Google Sheets access.")

def get_all_characters():
    records = characters_sheet.get_all_records()
    character_data = {}

    for record in records:
        user_id = str(record['User ID'])
        character_name = record['Character Name']

        if user_id not in character_data:
            character_data[user_id] = {}

        character_data[user_id][character_name] = {
            'name': character_name,
            'rank': record.get('Rank', ''),
            'class': record.get('Class', ''),
            'image': record.get('Image', 'https://i.imgur.com/KYFgekZ.jpeg'),
            'card_front': record.get('Card Front', ''),
            'card_back': record.get('Card Back', ''),
            'level': record.get('Level', 1),
            'missions': record.get('Missions', 0),
            'character_sheet': record.get('Character Sheet', ''),
            'owner': record.get('Owner', ''),
            'DT': record.get('DT', 0),
            'MP': record.get('MP', 0),
            'Ryo': record.get('Ryo', 0),
            'Last Mission': record.get('Last Mission', '1/1/1'),
            'team': record.get('Team', ''),  # Ensure 'team' is retrieved correctly
            'Last Weekly Claim': record.get('Last Weekly Claim', '')
        }
    return character_data


def save_character_data(user_id, char_name, data):
    records = characters_sheet.get_all_records()
    found = False
    for idx, record in enumerate(records):
        if str(record['User ID']) == user_id and record['Character Name'] == char_name:
            row_number = idx + 2  # Adding 2 because get_all_records() excludes header row and lists start at 0
            cell_range = f'C{row_number}:Q{row_number}'
            cell_values = [
                data['rank'],
                data['class'],
                data['image'],
                data['card_front'],
                data['card_back'],
                data['level'],
                data['missions'],
                data['character_sheet'],
                data['owner'],
                data['DT'],
                data['MP'],
                data['Ryo'],
                data['Last Mission'],
                data.get('Last Weekly Claim', ''),
                data.get('Team', '')
            ]
            characters_sheet.update(range_name=cell_range, values=[cell_values])
            found = True
            break
    
    if not found:
        # Add new character if not found
        new_row = [
            user_id,
            char_name,
            data['rank'],
            data['class'],
            data['image'],
            data['card_front'],
            data['card_back'],
            data['level'],
            data['missions'],
            data['character_sheet'],
            data['owner'],
            data['DT'],
            data['MP'],
            data['Ryo'],
            data['Last Mission'],
            data.get('Last Weekly Claim', 'lol'),
            data.get('Team','')
        ]
        characters_sheet.append_row(new_row)


def get_timestamp():
    now = dt.now()
    return now.strftime("%Y-%m-%d %H:%M:%S")

@bot.event
async def on_ready():
    global character_data
    character_data = get_all_characters()
    print(f'Logged in as {bot.user.name}')
    check_recurring_messages.start()

channel_settings = {
    "mission_claims": None,
    "thread_claims": None,
    "user_channels": [],
    "moderator_channels": []
}

def has_special_role(member):
    return any(role.name in SPECIAL_ROLES for role in member.roles)
	
def has_moderator_role(member):
    return any(role.name in MODERATOR_ROLES for role in member.roles)
	
def get_timestamp():
    est = pytz.timezone('US/Eastern')
    return dt.now(est).strftime("%Y-%m-%d %H:%M:%S")
	

def requires_characters(func):
    @wraps(func)
    async def wrapper(interaction, *args, **kwargs):
        user_id = str(interaction.user.id)
        character_data = get_all_characters()
        if user_id not in character_data or not character_data[user_id]:
            await interaction.response.send_message("You can only run this command if you have a character created!", ephemeral=True)
            return
        await func(interaction, *args, **kwargs)
    return wrapper
	
# Static Server Variables
MODERATOR_ROLES = ["Kage", "Kage Assistant", "Intel", "Intel Assistant", "Research", "Research Assistance", "Sage", "Sage Assistant"]
SPECIAL_ROLES = ["Kage", "Kage Assistant", "Intel", "Intel Assistant", "Research", "Research Assistance", "Sage", "Sage Assistant"]
recurring_messages = {}
logging_channel_id = 1258876995752955904
MAX_LEVEL = 5

##############

@bot.event
async def on_ready():
    print(f'Logged in as {bot.user.name}')
    check_recurring_messages.start()

@bot.slash_command(name="keepalive", description="Manage keepalive messages in threads")
async def keepalive(
    interaction: Interaction,
    action: str = SlashOption(name="action", description="Action to perform", choices={"enable": "enable", "disable": "disable", "list": "list"}, required=True),
    thread: nextcord.Thread = SlashOption(name="thread", description="Thread to enable/disable keepalive", required=False, autocomplete=True)
):
    if action == "enable":
        await enable_keepalive(interaction, thread)
    elif action == "disable":
        await disable_keepalive(interaction, thread)
    elif action == "list":
        await list_keepalives(interaction)

async def enable_keepalive(interaction: nextcord.Interaction, thread: nextcord.Thread = None):
    if isinstance(interaction.channel, nextcord.Thread):
        recurring_messages[interaction.channel.id] = interaction.user.id
        await interaction.response.send_message("Recurring message set up for this thread.")
    elif has_special_role(interaction.user):
        if thread:
            recurring_messages[thread.id] = interaction.user.id
            await interaction.response.send_message(f"Recurring message set up for {thread.mention}.")
        else:
            await interaction.response.send_message("You must specify a thread to enable keepalive when using this command outside of a thread.", ephemeral=True)
    else:
        await interaction.response.send_message("This command can only be used in threads or by users with special roles.", ephemeral=True)

async def disable_keepalive(interaction: nextcord.Interaction, thread: nextcord.Thread = None):
    user_id = interaction.user.id
    if thread:
        # Check if the user has permission to remove the keepalive
        if thread.id in recurring_messages:
            if recurring_messages[thread.id] == user_id or has_special_role(interaction.user):
                del recurring_messages[thread.id]
                await interaction.response.send_message(f"Recurring message removed from {thread.mention}.")
            else:
                await interaction.response.send_message("You do not have permission to remove this keepalive.", ephemeral=True)
        else:
            await interaction.response.send_message(f"No recurring message is set up for {thread.mention}.")
    else:
        # Remove recurring message from the current thread
        if isinstance(interaction.channel, nextcord.Thread):
            if interaction.channel.id in recurring_messages:
                if recurring_messages[interaction.channel.id] == user_id or has_special_role(interaction.user):
                    del recurring_messages[interaction.channel.id]
                    await interaction.response.send_message("Recurring message removed from this thread.")
                else:
                    await interaction.response.send_message("You do not have permission to remove this keepalive.", ephemeral=True)
            else:
                await interaction.response.send_message("No recurring message is set up for this thread.")
        else:
            await interaction.response.send_message("This command can only be used in threads or with a specified thread.", ephemeral=True)

async def list_keepalives(interaction: nextcord.Interaction):
    threads = [bot.get_channel(thread_id).mention for thread_id in recurring_messages]
    if threads:
        await interaction.response.send_message(f"Recurring messages are set up in the following threads: {', '.join(threads)}")
    else:
        await interaction.response.send_message("No recurring messages are set up.")

@keepalive.on_autocomplete("thread")
async def autocomplete_threads(interaction: Interaction, current: str):
    action = nextcord.utils.get(interaction.data["options"], name="action")["value"]  # Get the action selected
    if action == "disable":
        threads = [bot.get_channel(thread_id) for thread_id in recurring_messages if bot.get_channel(thread_id)]
    elif action == "enable":
        threads = [thread for thread in interaction.guild.threads if not thread.locked]
    else:
        threads = []

    return [
        nextcord.SlashOptionChoice(name=thread.name, value=str(thread.id))
        for thread in threads
        if current.lower() in thread.name.lower()
    ]

@tasks.loop(seconds=28800)
async def check_recurring_messages():
    for thread_id in list(recurring_messages):  # Use list to avoid RuntimeError due to dictionary size change
        thread = bot.get_channel(thread_id)
        if thread is not None:
            if thread.locked:
                del recurring_messages[thread_id]
                print(f"Recurring message disabled for locked thread {thread_id}")
            else:
                try:
                    message = await thread.send("Recurring message.")
                    await asyncio.sleep(1)
                    await message.delete()
                except Exception as e:
                    print(f"Error sending/deleting message in {thread_id}: {e}")

@bot.event
async def on_ready():
    print(f'Logged in as {bot.user.name}')
    check_recurring_messages.start()

##############################
####### CHARACTERS ###############
##############################

class CharacterListView(nextcord.ui.View):
    def __init__(self, embed_pages):
        super().__init__()
        self.embed_pages = embed_pages
        self.current_page = 0
        self.previous_button.disabled = True
        self.next_button.disabled = len(embed_pages) <= 1

    @nextcord.ui.button(label="Previous", style=nextcord.ButtonStyle.primary)
    async def previous_button(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        if self.current_page > 0:
            self.current_page -= 1
            self.next_button.disabled = False
            if self.current_page == 0:
                self.previous_button.disabled = True
            await interaction.response.edit_message(embed=self.embed_pages[self.current_page], view=self)

    @nextcord.ui.button(label="Next", style=nextcord.ButtonStyle.primary)
    async def next_button(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        if self.current_page < len(self.embed_pages) - 1:
            self.current_page += 1
            self.previous_button.disabled = False
            if self.current_page >= len(self.embed_pages) - 1:
                self.next_button.disabled = True
            await interaction.response.edit_message(embed=self.embed_pages[self.current_page], view=self)

    @nextcord.ui.button(label="Close", style=nextcord.ButtonStyle.danger)
    async def close_button(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await interaction.message.delete()
        self.stop()

@bot.slash_command(name="characters", description="Show all characters with pagination")
async def characters(interaction: Interaction, username: str = SlashOption(name="username", description="Filter by username", required=False)):
    character_data = get_all_characters()
    embed_pages = []
    page = Embed(title="Characters and Owners", color=0xFFA500)
    count = 0

    print(f"Username filter: {username}")

    # Handle username mention
    if username and username.startswith("<@") and username.endswith(">"):
        username = username[2:-1]
        if username.startswith("!"):  # For cases where the mention format is <@!ID>
            username = username[1:]

    for user_id, characters in character_data.items():
        try:
            user = await bot.fetch_user(user_id)
            user_name = user.name
        except nextcord.errors.NotFound:
            user_name = f"Unknown User (ID: {user_id})"

        print(f"Checking user: {user_name} (ID: {user_id})")

        # Filter by username if provided
        if username and username.lower() not in user_name.lower() and username != user_id:
            print(f"Skipping user: {user_name} because it does not match the filter")
            continue

        character_list = "\n".join([f" • [{char_name}](https://discord.com/channels/{interaction.guild_id}/{char_info['card_front'][2:-1]})" for char_name, char_info in characters.items()])
        if count + len(characters) > 10:
            embed_pages.append(page)
            page = Embed(title="Characters and Owners", color=0xFFA500)
            count = 0

        page.add_field(name=user_name, value=character_list, inline=False)
        count += len(characters)

    if count > 0 or len(embed_pages) == 0:
        embed_pages.append(page)

    view = CharacterListView(embed_pages)
    await interaction.response.send_message(embed=embed_pages[0], view=view)


###############################
############ Give #############
###############################


@bot.slash_command(name="give", description="(Moderator only!) Gives resources to characters")
@requires_characters
async def give(
    interaction: Interaction,
    characters: str = SlashOption(name="characters", description="Target characters (or 'all'), comma-separated", required=True, autocomplete=True),
    dt: int = SlashOption(name="dt", description="Amount of DT to give", required=False),
    mp: int = SlashOption(name="mp", description="Amount of MP to give", required=False),
    ryo: int = SlashOption(name="ryo", description="Amount of Ryo to give", required=False)
):
    if not has_special_role(interaction.user):
        await interaction.response.send_message("You do not have permission to use this command.", ephemeral=True)
        return

    character_data = get_all_characters()

    target_names = [name.strip() for name in characters.split(",")]

    if "all" in target_names:
        embed = Embed(title="Confirmation Needed", description="Are you sure you want to give resources to all characters?", color=0xFFA500)
        await interaction.response.send_message(embed=embed, ephemeral=True, view=ConfirmView(interaction, dt, mp, ryo, character_data))
        return

    valid_characters = []
    team_characters = {}

    for char_name in target_names:
        if char_name.lower().startswith("team "):
            team_number_str = char_name.split(" ")[1]
            if team_number_str.isdigit():
                team_number = int(team_number_str)
                for user_id, chars in character_data.items():
                    for char, data in chars.items():
                        if data.get("team") == team_number:
                            valid_characters.append(char)
                            if team_number not in team_characters:
                                team_characters[team_number] = []
                            team_characters[team_number].append(char)
            else:
                await interaction.response.send_message(f"Invalid team number: {team_number_str}.", ephemeral=True)
                return
        else:
            found = False
            for user_id, chars in character_data.items():
                if char_name in chars:
                    valid_characters.append(char_name)
                    found = True
                    break
            if not found:
                await interaction.response.send_message(f"Invalid character name: {char_name}.", ephemeral=True)
                return

    if not valid_characters:
        await interaction.response.send_message("No valid target characters found.", ephemeral=True)
        return

    valid_characters = list(set(valid_characters))

    targets = [(uid, char) for uid in character_data for char in valid_characters if char in character_data[uid]]

    for target_user_id, target_character in targets:
        if dt:
            character_data[target_user_id][target_character]["DT"] = character_data[target_user_id][target_character].get("DT", 0) + dt
        if mp:
            character_data[target_user_id][target_character]["MP"] = character_data[target_user_id][target_character].get("MP", 0) + mp
        if ryo:
            character_data[target_user_id][target_character]["Ryo"] = character_data[target_user_id][target_character].get("Ryo", 0) + ryo
        save_character_data(target_user_id, target_character, character_data[target_user_id][target_character])

    resources_added = []
    if dt:
        resources_added.append(f"{dt} DT")
    if mp:
        resources_added.append(f"{mp} MP")
    if ryo:
        resources_added.append(f"{ryo} Ryo")

    resource_text = ""
    if len(resources_added) == 1:
        resource_text = f"{resources_added[0]} has been given to"
    elif len(resources_added) == 2:
        resource_text = f"{resources_added[0]} and {resources_added[1]} have been given to"
    elif len(resources_added) == 3:
        resource_text = f"{resources_added[0]}, {resources_added[1]}, and {resources_added[2]} have been given to"

    character_names = [char for uid, char in targets]
    if len(character_names) == 1:
        character_list = character_names[0]
    elif len(character_names) == 2:
        character_list = f"{character_names[0]} and {character_names[1]}"
    else:
        character_list = ", ".join(character_names[:-1]) + f", and {character_names[-1]}"

    embed = Embed(title="Resources Transferred", description=f"{resource_text} {character_list}.", color=0xFFA500)
    await interaction.response.send_message(embed=embed)

    if logging_channel_id:
        logging_channel = bot.get_channel(logging_channel_id)
        if logging_channel:
            timestamp = get_timestamp()
            logging_message = f"[{timestamp}] - **{interaction.user.name}**: {resource_text} {character_list}."
            await logging_channel.send(logging_message)

class ConfirmView(nextcord.ui.View):
    def __init__(self, interaction, dt, mp, ryo, character_data):
        super().__init__()
        self.interaction = interaction
        self.dt = dt
        self.mp = mp
        self.ryo = ryo
        self.character_data = character_data

    @nextcord.ui.button(label="Yes, I'm sure", style=nextcord.ButtonStyle.green)
    async def confirm(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        if interaction.user != self.interaction.user:
            await interaction.response.send_message("You cannot confirm this action.", ephemeral=True)
            return

        for user_id, characters in self.character_data.items():
            for character, resources in characters.items():
                if self.dt:
                    resources["DT"] = resources.get("DT", 0) + self.dt
                if self.mp:
                    resources["MP"] = resources.get("MP", 0) + self.mp
                if self.ryo:
                    resources["Ryo"] = resources.get("Ryo", 0) + self.ryo
                save_character_data(user_id, character, resources)

        resources_added = []
        if self.dt:
            resources_added.append(f"{self.dt} DT")
        if self.mp:
            resources_added.append(f"{self.mp} MP")
        if self.ryo:
            resources_added.append(f"{self.ryo} Ryo")

        resource_text = ""
        if len(resources_added) == 1:
            resource_text = f"{resources_added[0]} has been given to"
        elif len(resources_added) == 2:
            resource_text = f"{resources_added[0]} and {resources_added[1]} have been given to"
        elif len(resources_added) == 3:
            resource_text is f"{resources_added[0]}, {resources_added[1]}, and {resources_added[2]} have been given to"

        character_list = "all characters"

        embed = Embed(title="Resources Transferred", description=f"{resource_text} {character_list}.", color=0xFFA500)
        await self.interaction.followup.send(embed=embed)
        self.stop()

    @nextcord.ui.button(label="No, I changed my mind", style=nextcord.ButtonStyle.red)
    async def cancel(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        if interaction.user != self.interaction.user:
            await interaction.response.send_message("You cannot cancel this action.", ephemeral=True)
            return

        await self.interaction.followup.send("Action cancelled.", ephemeral=True)
        self.stop()

@give.on_autocomplete("characters")
async def autocomplete_target_characters(interaction: Interaction, current: str):
    character_data = get_all_characters()
    partial_target = current.rsplit(",", 1)[-1].strip()
    characters = ["all"]
    for user_id, chars in character_data.items():
        characters.extend(chars.keys())
    team_numbers = {char_data.get('team') for chars in character_data.values() for char_data in chars.values() if char_data.get('team') and char_data.get('team') != 0}
    autocomplete_options = ["all"] + [f"Team {team}" for team in team_numbers] + characters
    return [char for char in autocomplete_options if partial_target.lower() in char.lower()]








########### TAKE ##############

@bot.slash_command(name="take", description="(Moderator Only!) Removes resources from characters")
async def take(
    interaction: Interaction,
    characters: str = SlashOption(name="characters", description="Target characters (or 'all'), comma-separated", required=True, autocomplete=True),
    dt: int = SlashOption(name="dt", description="Amount of DT to remove", required=False),
    mp: int = SlashOption(name="mp", description="Amount of MP to remove", required=False),
    ryo: int = SlashOption(name="ryo", description="Amount of Ryo to remove", required=False)
):
    if not has_special_role(interaction.user):
        await interaction.response.send_message("You do not have permission to use this command.", ephemeral=True)
        return

    character_data = get_all_characters()

    target_names = [name.strip() for name in characters.split(",")]

    if "all" in target_names:
        embed = Embed(title="Confirmation Needed", description="Are you sure you want to remove resources from all characters?", color=0xFFA500)
        await interaction.response.send_message(embed=embed, ephemeral=True, view=ConfirmTakeView(interaction, dt, mp, ryo, character_data))
        return

    valid_characters = []
    team_characters = {}

    for char_name in target_names:
        if char_name.lower().startswith("team "):
            team_number = char_name.split(" ")[1]
            if team_number.isdigit():
                team_number = int(team_number)
                for user_id, chars in character_data.items():
                    team_members = [char for char, data in chars.items() if data.get("Team") == team_number]
                    if team_members:
                        if team_number not in team_characters:
                            team_characters[team_number] = []
                        team_characters[team_number].extend(team_members)
                        valid_characters.extend(team_members)
            else:
                await interaction.response.send_message(f"Invalid team number: {team_number}.", ephemeral=True)
                return
        elif any(char_name in chars for chars in character_data.values()):
            valid_characters.append(char_name)
        else:
            await interaction.response.send_message(f"Invalid character name: {char_name}.", ephemeral=True)
            return

    if not valid_characters:
        await interaction.response.send_message("No valid target characters found.", ephemeral=True)
        return

    valid_characters = list(set(valid_characters))

    targets = [(uid, char) for uid in character_data for char in valid_characters if char in character_data[uid]]

    for target_user_id, target_character in targets:
        if dt:
            actual_dt = min(dt, character_data[target_user_id][target_character].get("DT", 0))
            character_data[target_user_id][target_character]["DT"] -= actual_dt
        if mp:
            actual_mp = min(mp, character_data[target_user_id][target_character].get("MP", 0))
            character_data[target_user_id][target_character]["MP"] -= actual_mp
        if ryo:
            actual_ryo = min(ryo, character_data[target_user_id][target_character].get("Ryo", 0))
            character_data[target_user_id][target_character]["Ryo"] -= actual_ryo
        save_character_data(target_user_id, target_character, character_data[target_user_id][target_character])

    resources_removed = []
    if dt:
        resources_removed.append(f"{dt} DT")
    if mp:
        resources_removed.append(f"{mp} MP")
    if ryo:
        resources_removed.append(f"{ryo} Ryo")

    resource_text = ""
    if len(resources_removed) == 1:
        resource_text = f"{resources_removed[0]} has been removed from"
    elif len(resources_removed) == 2:
        resource_text = f"{resources_removed[0]} and {resources_removed[1]} have been removed from"
    elif len(resources_removed) == 3:
        resource_text = f"{resources_removed[0]}, {resources_removed[1]}, and {resources_removed[2]} have been removed from"

    character_names = [char for uid, char in targets]
    if len(character_names) == 1:
        character_list = character_names[0]
    elif len(character_names) == 2:
        character_list = f"{character_names[0]} and {character_names[1]}"
    else:
        character_list = ", ".join(character_names[:-1]) + f", and {character_names[-1]}"

    embed = Embed(title="Resources Removed", description=f"{resource_text} {character_list}.", color=0xFFA500)
    await interaction.response.send_message(embed=embed)
    
    # Send message to logging channel
    if logging_channel_id:
        logging_channel = bot.get_channel(logging_channel_id)
        if logging_channel:
            timestamp = get_timestamp()
            logging_message = f"[{timestamp}] - **{interaction.user.name}**: {resource_text} {character_list}."
            await logging_channel.send(logging_message)

class ConfirmTakeView(nextcord.ui.View):
    def __init__(self, interaction, dt, mp, ryo, character_data):
        super().__init__()
        self.interaction = interaction
        self.dt = dt
        self.mp = mp
        self.ryo = ryo
        self.character_data = character_data

    @nextcord.ui.button(label="Yes, I'm sure", style=nextcord.ButtonStyle.green)
    async def confirm(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        if interaction.user != self.interaction.user:
            await interaction.response.send_message("You cannot confirm this action.", ephemeral=True)
            return

        for user_id, characters in self.character_data.items():
            for character, resources in characters.items():
                if self.dt:
                    actual_dt = min(self.dt, resources.get("DT", 0))
                    resources["DT"] -= actual_dt
                if self.mp:
                    actual_mp = min(self.mp, resources.get("MP", 0))
                    resources["MP"] -= actual_mp
                if self.ryo:
                    actual_ryo = min(self.ryo, resources.get("Ryo", 0))
                    resources["Ryo"] -= actual_ryo
                save_character_data(user_id, character, resources)

        resources_removed = []
        if self.dt:
            resources_removed.append(f"{self.dt} DT")
        if self.mp:
            resources_removed.append(f"{self.mp} MP")
        if self.ryo:
            resources_removed.append(f"{self.ryo} Ryo")

        resource_text = ""
        if len(resources_removed) == 1:
            resource_text is f"{resources_removed[0]} has been removed from"
        elif len(resources_removed) == 2:
            resource_text is f"{resources_removed[0]} and {resources_removed[1]} have been removed from"
        elif len(resources_removed) == 3:
            resource_text is f"{resources_removed[0]}, {resources_removed[1]}, and {resources_removed[2]} have been removed from"

        character_list = "all characters"

        embed = Embed(title="Resources Removed", description=f"{resource_text} {character_list}.", color=0xFFA500)
        await self.interaction.followup.send(embed=embed)
        self.stop()

    @nextcord.ui.button(label="No, I changed my mind", style=nextcord.ButtonStyle.red)
    async def cancel(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        if interaction.user != self.interaction.user:
            await interaction.response.send_message("You cannot cancel this action.", ephemeral=True)
            return

        await self.interaction.followup.send("Action cancelled.", ephemeral=True)
        self.stop()

@take.on_autocomplete("characters")
async def autocomplete_target_characters(interaction: Interaction, current: str):
    character_data = get_all_characters()
    partial_target = current.rsplit(",", 1)[-1].strip()
    characters = ["all"]
    for user_id, chars in character_data.items():
        characters.extend(chars.keys())
    team_numbers = {char_data.get('Team') for chars in character_data.values() for char_data in chars.values() if char_data.get('Team')}
    autocomplete_options = ["all"] + [f"Team {team}" for team in team_numbers] + characters
    return [char for char in autocomplete_options if partial_target.lower() in char.lower()]


########################################
############## PAY #####################
########################################

@bot.slash_command(name="pay", description="Pays Ryo from one character to another")
@requires_characters
async def pay(
    interaction: Interaction,
    source: str = SlashOption(name="source", description="Source character", required=True, autocomplete=True),
    target: str = SlashOption(name="target", description="Target character", required=True, autocomplete=True),
    quantity: int = SlashOption(name="quantity", description="Amount to pay", required=True),
    description: str = SlashOption(name="description", description="Please describe the reason for this transaction here", required=True)
):
    user_id = str(interaction.user.id)
    character_data = get_all_characters()

    # Check if source character exists and belongs to the user
    if source not in character_data.get(user_id, {}):
        await interaction.response.send_message("Source character not found.", ephemeral=True)
        return

    # Check if source character has enough Ryo
    if character_data[user_id][source]["Ryo"] < quantity:
        current_balance = character_data[user_id][source]["Ryo"]
        embed = Embed(
            title="Insufficient Balance",
            description=f"Your source character {source} does not have enough Ryo to make this payment.",
            color=0xFF0000
        )
        embed.add_field(name="Attempted Payment", value=f"{quantity} Ryo", inline=True)
        embed.add_field(name="Current Balance", value=f"{current_balance} Ryo", inline=True)
        await interaction.response.send_message(embed=embed, ephemeral=True, view=CloseView())
        return

    # Check if target character exists
    target_user_id = None
    for uid, characters in character_data.items():
        if target in characters:
            target_user_id = uid
            break
    else:
        await interaction.response.send_message("Target character not found.", ephemeral=True)
        return

    new_balance = character_data[user_id][source]["Ryo"] - quantity
    embed = Embed(title="Confirmation Needed", description=f"Sending {quantity} Ryo from         {source} to {target}.", color=0xFFA500)
    embed.add_field(name="Source Character Balance", value=f"{new_balance} Ryo", inline=True)

    await interaction.response.send_message(embed=embed, ephemeral=True, view=ConfirmPayView(interaction, source, quantity, target, new_balance, target_user_id, description))

class ConfirmPayView(nextcord.ui.View):
    def __init__(self, interaction, source, quantity, target, new_balance, target_user_id, description):
        super().__init__()
        self.interaction = interaction
        self.source = source
        self.quantity = quantity
        self.target = target
        self.new_balance = new_balance
        self.target_user_id = target_user_id
        self.description = description

    @nextcord.ui.button(label="Confirm", style=nextcord.ButtonStyle.green)
    async def confirm(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        if interaction.user != self.interaction.user:
            await interaction.response.send_message("You cannot confirm this action.", ephemeral=True)
            return

        user_id = str(self.interaction.user.id)
        target_user_id = self.target_user_id
        character_data = get_all_characters()

        # Update source character
        character_data[user_id][self.source]["Ryo"] -= self.quantity
        source_row_idx = None
        for idx, record in enumerate(characters_sheet.get_all_records()):
            if record['User ID'] == int(user_id) and record['Character Name'] == self.source:
                source_row_idx = idx + 2
                break
        if source_row_idx:
            characters_sheet.update(values=[[character_data[user_id][self.source]["Ryo"]]], range_name=f'N{source_row_idx}')

        # Update target character
        character_data[target_user_id][self.target]["Ryo"] += self.quantity
        target_row_idx = None
        for idx, record in enumerate(characters_sheet.get_all_records()):
            if record['User ID'] == int(target_user_id) and record['Character Name'] == self.target:
                target_row_idx = idx + 2
                break
        if target_row_idx:
            characters_sheet.update(values=[[character_data[target_user_id][self.target]["Ryo"]]], range_name=f'N{target_row_idx}')

        embed = Embed(title="Payment Made", description=f"{self.source} has paid {self.target} {self.quantity} Ryo.", color=0xFFA500)
        embed.add_field(name="Source Character Balance", value=f"{character_data[user_id][self.source]['Ryo']} Ryo", inline=True)
        embed.add_field(name="Target Character Balance", value=f"{character_data[target_user_id][self.target]['Ryo']} Ryo", inline=True)
        await self.interaction.followup.send(embed=embed)
        self.stop()

        # Send message to logging channel
        if logging_channel_id:
            logging_channel = bot.get_channel(logging_channel_id)
            if logging_channel:
                timestamp = get_timestamp()
                logging_message = f"[{timestamp}] - **{self.interaction.user.name}**: {self.quantity} Ryo has been sent from {self.source} to {self.target}."
                await logging_channel.send(logging_message)

        # Send messages to card back threads
        source_thread_id = character_data[user_id][self.source]['card_back']
        target_thread_id = character_data[target_user_id][self.target]['card_back']

        if source_thread_id != target_thread_id:
            source_embed = Embed(title="Payment Made", description=f"{self.source} has paid {self.target} {self.quantity} Ryo.\n\nNew Ryo Balance: {character_data[user_id][self.source]['Ryo']} Ryo", color=0xFFA500)
            source_thread = bot.get_channel(int(source_thread_id[2:-1]))
            if source_thread:
                await source_thread.send(embed=source_embed)

            target_embed = Embed(title="Payment Received", description=f"{self.source} has paid {self.target} {self.quantity} Ryo.\n\nNew Ryo Balance: {character_data[target_user_id][self.target]['Ryo']} Ryo", color=0xFFA500)
            target_thread = bot.get_channel(int(target_thread_id[2:-1]))
            if target_thread:
                await target_thread.send(embed=target_embed)

        else:
            source_embed = Embed(title="Payment Made", description=f"{self.source} has paid {self.target} {self.quantity} Ryo.\n\nNew Ryo Balance: {character_data[user_id][self.source]['Ryo']} Ryo", color=0xFFA500)
            source_thread = bot.get_channel(int(source_thread_id[2:-1]))
            if source_thread:
                await source_thread.send(embed=source_embed)

    @nextcord.ui.button(label="Cancel", style=nextcord.ButtonStyle.red)
    async def cancel(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        if interaction.user != self.interaction.user:
            await interaction.response.send_message("You cannot cancel this action.", ephemeral=True)
            return

        await self.interaction.followup.send("Action cancelled.", ephemeral=True)
        self.stop()

class CloseView(nextcord.ui.View):
    @nextcord.ui.button(label="Close", style=nextcord.ButtonStyle.red)
    async def close(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await interaction.message.delete()

@pay.on_autocomplete("source")
async def autocomplete_source_characters(interaction: Interaction, current: str):
    user_id = str(interaction.user.id)
    character_data = get_all_characters()
    characters = character_data.get(user_id, {}).keys()
    return [char for char in characters if current.lower() in char.lower()]

@pay.on_autocomplete("target")
async def autocomplete_target_characters(interaction: Interaction, current: str):
    character_data = get_all_characters()
    characters = []
    for user_id, chars in character_data.items():
        characters.extend(chars.keys())
    return [char for char in characters if current.lower() in char.lower()]





########################################
############## EARN #####################
########################################

@bot.slash_command(name="earn", description="Earn Ryo for your character")
@requires_characters
async def earn(
    interaction: Interaction,
    character: str = SlashOption(name="character", description="Character name", required=True, autocomplete=True),
    ryo: int = SlashOption(name="ryo", description="Amount of Ryo to earn", required=True),
    description: str = SlashOption(name="description", description="Description of how Ryo was earned", required=True),
    dt: int = SlashOption(name="dt", description="Amount of DT to spend", required=False, default=0)
):
    try:
        character_data = get_all_characters()
        user_id = str(interaction.user.id)

        # Check if character belongs to the user
        if user_id not in character_data or character not in character_data[user_id]:
            await interaction.response.send_message("Character not found.", ephemeral=True)
            return

        char_data = character_data[user_id][character]

        # Check if character has enough DT
        if dt > 0 and char_data['DT'] < dt:
            await interaction.response.send_message(f"Not enough DT. You have {char_data['DT']} DT left.", ephemeral=True)
            return

        # Calculate new values
        new_ryo_balance = char_data['Ryo'] + ryo
        new_dt_balance = char_data['DT'] - dt if dt > 0 else char_data['DT']

        # Create confirmation embed
        embed = Embed(title="Confirmation Needed", description=f"Earning {ryo} Ryo for {character} with description: {description}.", color=0xFFA500)
        embed.add_field(name="New Ryo Balance", value=f"{new_ryo_balance} Ryo", inline=False)
        if dt > 0:
            embed.add_field(name="New DT Balance", value=f"{new_dt_balance} DT", inline=False)

        await interaction.response.send_message(embed=embed, ephemeral=True, view=ConfirmEarnView(interaction, character, ryo, description, dt, new_ryo_balance, new_dt_balance))

    except Exception as e:
        await interaction.followup.send(f"An error occurred: {e}", ephemeral=True)

class ConfirmEarnView(nextcord.ui.View):
    def __init__(self, interaction, character, ryo, description, dt, new_ryo_balance, new_dt_balance):
        super().__init__()
        self.interaction = interaction
        self.character = character
        self.ryo = ryo
        self.description = description
        self.dt = dt
        self.new_ryo_balance = new_ryo_balance
        self.new_dt_balance = new_dt_balance

    @nextcord.ui.button(label="Confirm", style=nextcord.ButtonStyle.green)
    async def confirm(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        if interaction.user != self.interaction.user:
            await interaction.response.send_message("You cannot confirm this action.", ephemeral=True)
            return

        user_id = str(self.interaction.user.id)
        character_data = get_all_characters()

        # Update character data
        char_data = character_data[user_id][self.character]
        char_data['Ryo'] += self.ryo
        if self.dt > 0:
            char_data['DT'] -= self.dt

        save_character_data(user_id, self.character, char_data)

        # Create embed for success message
        embed = Embed(title="Ryo Earned", description=f"**{self.character}** has earned **{self.ryo} Ryo** for {self.description}", color=0xFFA500)
        embed.add_field(name="New Ryo Balance", value=f"{self.new_ryo_balance} Ryo", inline=False)
        if self.dt > 0:
            embed.add_field(name="New DT Balance", value=f"{self.new_dt_balance} DT", inline=False)

        # Check if the command is run in the character's card back thread
        card_back_thread_id = int(char_data['card_back'][2:-1])  # Extract thread ID from the format <#ID>
        if interaction.channel_id == card_back_thread_id:
            await interaction.response.edit_message(embed=embed, view=None)
        else:
            await interaction.response.edit_message(embed=embed, view=None)
            card_back_thread = bot.get_channel(card_back_thread_id)
            if card_back_thread:
                await card_back_thread.send(embed=embed)

        # Send logging message
        if logging_channel_id:
            logging_channel = bot.get_channel(logging_channel_id)
            if logging_channel:
                logging_message = f"[{get_timestamp()}] - {self.interaction.user} executed /earn command: {self.character} earned {self.ryo} Ryo for {self.description}"
                if self.dt > 0:
                    logging_message += f" ({self.dt} DT Spent)"
                await logging_channel.send(logging_message)

        self.stop()

    @nextcord.ui.button(label="Cancel", style=nextcord.ButtonStyle.red)
    async def cancel(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        if interaction.user != self.interaction.user:
            await interaction.response.send_message("You cannot cancel this action.", ephemeral=True)
            return

        await interaction.response.edit_message(content="Action cancelled.", embed=None, view=None)
        self.stop()


@earn.on_autocomplete("character")
async def character_autocomplete(interaction: Interaction, current: str):
    user_id = str(interaction.user.id)
    character_data = get_all_characters()
    if user_id in character_data:
        characters = character_data[user_id].keys()
        return [character for character in characters if current.lower() in character.lower()]
    return []



####################################################
################### BALANCE ########################
####################################################

@bot.slash_command(name="balance", description="View all your characters' DT, MP, and Ryo totals")
@requires_characters
async def balance(
    interaction: Interaction,
    character: str = SlashOption(name="character", description="Character name", required=False, autocomplete=True)
):
    user_id = str(interaction.user.id)
    character_data = get_all_characters()
    embed = Embed(title="Balance", color=0xFFA500)

    def get_resource_text(resources):
        resource_keys = ["DT", "MP", "Ryo"]
        return "\n".join([f"{key}: {resources.get(key, 0)}" for key in resource_keys])

    if character:
        # Check if the specified character belongs to the user
        if character not in character_data.get(user_id, {}):
            await interaction.response.send_message("You do not own the specified character.", ephemeral=True)
            return

        resources = character_data[user_id][character]
        resource_list = get_resource_text(resources)
        embed.add_field(name=character, value=resource_list, inline=False)
    else:
        # List all characters and their resources for the user
        for char_name, resources in character_data.get(user_id, {}).items():
            resource_list = get_resource_text(resources)
            embed.add_field(name=char_name, value=resource_list, inline=False)

    await interaction.response.send_message(embed=embed)

@balance.on_autocomplete("character")
async def autocomplete_characters(interaction: Interaction, current: str):
    user_id = str(interaction.user.id)
    character_data = get_all_characters()
    characters = character_data.get(user_id, {}).keys()
    return [char for char in characters if current.lower() in char.lower()]




####################################
############ SPEND ############
####################################



@bot.slash_command(name="spend", description="Spend resources from your character (resources are removed, not transferred to another target)")
@requires_characters
async def spend(
    interaction: Interaction,
    character: str = SlashOption(name="character", description="Character name", required=True, autocomplete=True),
    description: str = SlashOption(name="description", description="Description of what resources are being spent on", required=True),	
    dt: int = SlashOption(name="dt", description="Amount of DT to spend", required=False, default=0),
    ryo: int = SlashOption(name="ryo", description="Amount of Ryo to spend", required=False, default=0)
):
    try:
        character_data = get_all_characters()
        user_id = str(interaction.user.id)

        if user_id not in character_data or character not in character_data[user_id]:
            await interaction.response.send_message("Character not found.", ephemeral=True)
            return

        char_data = character_data[user_id][character]

        spent_any = False
        embed = Embed(title=f"Resource Spending for {character}", color=0xFFA500)
        remaining_resources = []

        # Add description as the first field
        embed.add_field(name="Description", value=description, inline=False)

        if dt > 0:
            if char_data['DT'] >= dt:
                char_data['DT'] -= dt
                embed.add_field(name="DT Spent", value=f"{dt} DT", inline=True)
                remaining_resources.append(f"{char_data['DT']} DT")
                spent_any = True
            else:
                embed.add_field(name="DT Error", value=f"Not enough DT. You have {char_data['DT']} DT left.", inline=True)

        if ryo > 0:
            if char_data['Ryo'] >= ryo:                    
                char_data['Ryo'] -= ryo
                embed.add_field(name="Ryo Spent", value=f"{ryo} Ryo", inline=True)
                remaining_resources.append(f"{char_data['Ryo']} Ryo")
                spent_any = True
            else:
                embed.add_field(name="Ryo Error", value=f"Not enough Ryo. You have {char_data['Ryo']} Ryo left.", inline=True)

        if spent_any:
            save_character_data(user_id, character, char_data)
            embed.add_field(name="Remaining Resources", value="\n".join(remaining_resources), inline=False)
            await interaction.response.send_message(embed=embed)

            # Send logging message
            if logging_channel_id:
                logging_channel = bot.get_channel(logging_channel_id)
                if logging_channel:
                    spent_resources_str = ', '.join([f"{dt} DT", f"{ryo} Ryo"])
                    remaining_resources_str = ', '.join(remaining_resources)
                    logging_message = f"[{get_timestamp()}] - {interaction.user} spent {spent_resources_str} for {character}. Remaining resources: {remaining_resources_str} Description: {description}"
                    await logging_channel.send(logging_message)
        else:
            if len(embed.fields) == 1:  # Only the description field is present
                embed.add_field(name="No Resources Spent", value="No resources were specified to spend.", inline=False)
            await interaction.response.send_message(embed=embed)
    
    except Exception as e:
        await interaction.followup.send(f"An error occurred: {e}", ephemeral=True)

@spend.on_autocomplete("character")
async def character_autocomplete(interaction: Interaction, current: str):
    user_id = str(interaction.user.id)
    character_data = get_all_characters()
    if user_id in character_data:
        characters = character_data[user_id].keys()
        return [character for character in characters if current.lower() in character.lower()]                                 
    return []





	
	
	
############## CHARACTER #####################

############## CREATE CHARACTER #####################



@bot.slash_command(name="character", description="Manage characters")
async def character(interaction: Interaction, action: str = SlashOption(
        name="action", description="Action to perform", choices={
            "Create a new character": "create",
            "Delete an existing character": "delete",
            "Show details for a character": "show",
            "Edit an existing character": "edit",
            "Level up a character": "level-up"
        }, required=True), name: str = SlashOption(name="name", description="Character name", required=True, autocomplete=True)):
    character_data = get_all_characters()
    if action == "create":
        if any(name in chars for chars in character_data.values()):
            await interaction.response.send_message("This character name is already in use. Please choose a different name.", ephemeral=True)
            return
        view = CharacterCreateView(interaction.user)
        view.data['name'] = name
        message = await interaction.response.send_message(embed=main_menu_embed(), view=view)
        await view.set_message(message)
        await view.update_embed(interaction, 'name')
    elif action == "delete":
        await delete_character(interaction, name)
    elif action == "show":
        await show_character(interaction, name)
    elif action == "edit":
        await edit_character(interaction, name)
    elif action == "level-up":
        await level_up_character(interaction, name)
    

@character.on_autocomplete("name")
async def autocomplete_characters(interaction: Interaction, current: str):
    character_data = get_all_characters()
    action = None
    for option in interaction.data["options"]:
        if option["name"] == "action":
            action = option["value"]
            break

    if action == "create":
        return []
    
    characters = []
    for user_id, chars in character_data.items():
        characters.extend(chars.keys())
    return [char for char in characters if current.lower() in char.lower()]

@requires_characters
async def edit_character(interaction, name):
    user_id = str(interaction.user.id)
    character_data = get_all_characters()
    if name not in character_data.get(user_id, {}) and not has_special_role(interaction.user):
        await interaction.response.send_message("You can only edit your own characters.", ephemeral=True)
        return

    char_data = character_data[user_id].get(name, {})
    char_data.setdefault('name', name)
    char_data.setdefault('rank', '')
    char_data.setdefault('image', 'https://i.imgur.com/KYFgekZ.jpeg')
    char_data.setdefault('card_front', '')
    char_data.setdefault('card_back', '')
    char_data.setdefault('level', 1)
    char_data.setdefault('missions', 0)
    char_data.setdefault('character_sheet', '')
    char_data.setdefault('class', '')
    char_data.setdefault('team', '')  # Default value for the new Team field
    char_data.setdefault('Last Weekly Claim', '')  # Default value for Last Weekly Claim
    char_data.setdefault('Last Mission', '1/1/1')

    view = CharacterCreateView(interaction.user, editing_name=name)
    view.data = char_data
    message = await interaction.response.send_message(embed=create_step_embed('name', char_data), view=view)
    await view.set_message(message)

@bot.slash_command(name="show-character", description="Show a character's details")
async def show_character(interaction: nextcord.Interaction, name: str):
    character_data = get_all_characters()
    formatted_name = f"**{name}**"  # Bold the character name
    embed = nextcord.Embed(title=formatted_name, color=0xFFA500)
    view = nextcord.ui.View()

    for user_id, characters in character_data.items():
        if name in characters:
            char_data = characters[name]
            owner = char_data.get("owner", interaction.user.name)
            embed.add_field(name="Played by", value=owner, inline=False)

            if char_data.get("image"):
                embed.set_thumbnail(url=char_data.get("image"))
            if char_data.get("class"):
                embed.add_field(name="Class", value=char_data.get("class"), inline=True)
            embed.add_field(name="Level", value=char_data.get("level", 1), inline=True)
            embed.add_field(name="Rank", value=char_data.get("rank", "Unknown"), inline=True)

            team_value = char_data.get("team", "Not set")
            embed.add_field(name="Team", value=team_value, inline=True)
            embed.add_field(name="Missions", value=char_data.get("missions", 0), inline=True)
            embed.add_field(name="Last Mission", value=char_data.get("Last Mission", "N/A"), inline=True)
            embed.add_field(name="DT", value=char_data.get("DT", 0), inline=True)
            embed.add_field(name="MP", value=char_data.get("MP", 0), inline=True)
            embed.add_field(name="Ryo", value=char_data.get("Ryo", 0), inline=True)

            # Add buttons for Character Sheet, Card Front, and Card Back
            if char_data.get('character_sheet'):
                view.add_item(nextcord.ui.Button(label="Sheet", url=char_data['character_sheet'], style=nextcord.ButtonStyle.green))
            if char_data.get('card_front'):
                thread_id = int(char_data['card_front'][2:-1])
                thread = interaction.guild.get_thread(thread_id)
                if thread:
                    view.add_item(nextcord.ui.Button(label="Card Front", url=f"https://discord.com/channels/{interaction.guild.id}/{thread.id}", style=nextcord.ButtonStyle.link))
            if char_data.get('card_back'):
                thread_id = int(char_data['card_back'][2:-1])
                thread = interaction.guild.get_thread(thread_id)
                if thread:
                    view.add_item(nextcord.ui.Button(label="Card Back", url=f"https://discord.com/channels/{interaction.guild.id}/{thread.id}", style=nextcord.ButtonStyle.link))
            
            # Add Close Sheet button
            close_button = nextcord.ui.Button(label="Close Sheet", style=nextcord.ButtonStyle.danger)
            async def close_callback(interaction):
                await interaction.message.delete()
            close_button.callback = close_callback
            view.add_item(close_button)
            
            break
    else:
        embed.description = "Character not found."

    await interaction.response.send_message(embed=embed, view=view)





class CharacterCreateView(nextcord.ui.View):
    def __init__(self, user, editing_name=None):
        super().__init__(timeout=120)  # Extend timeout to 2 minutes
        self.user = user
        self.editing_name = editing_name  # Store the name of the character being edited
        self.data = {
            'name': '',
            'rank': '',
            'class': '',  # New field
            'image': 'https://i.imgur.com/KYFgekZ.jpeg',
            'card_front': '',
            'card_back': '',
            'level': 1,
            'missions': 0,
            'character_sheet': '',
            'owner': user.name,  # Store the owner's username
            'DT': 100,
            'MP': 50,
            'Ryo': 10000,
            'Last Mission': '01/01/1000',
            'team': 0,
            'Last Weekly Claim': ''  # Adding default value for Last Weekly Claim
        }
        self.current_step = None
        self.message = None
        self.waiting_for_input = False  # Add a flag to indicate if waiting for input
        self.cancelled = False  # Add a flag to indicate if the process is canceled
        self.current_task = None  # Add a task to track the current wait_for task

    async def set_message(self, message):
        self.message = message

    async def update_embed(self, interaction, step, error_message=None):
        self.current_step = step
        error_messages = [error_message] if error_message else None
        embed = create_step_embed(step, self.data, error_messages)
        try:
            await interaction.response.edit_message(embed=embed, view=self)
        except nextcord.errors.InteractionResponded:
            await self.message.edit(embed=embed, view=self)
        
        # Cancel any existing task
        if self.current_task is not None:
            self.current_task.cancel()
        
        # Start a new wait_for task
        self.current_task = asyncio.create_task(self.wait_for_input(interaction))

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user != self.user:
            await interaction.response.send_message("You can't interact with this character creation process.", ephemeral=True)
            return False
        return True

    @nextcord.ui.button(label="Name", style=nextcord.ButtonStyle.blurple)
    async def name(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await self.update_embed(interaction, 'name')

    @nextcord.ui.button(label="Rank", style=nextcord.ButtonStyle.blurple)
    async def rank(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await self.update_embed(interaction, 'rank')

    @nextcord.ui.button(label="Class", style=nextcord.ButtonStyle.blurple)
    async def class_(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await self.update_embed(interaction, 'class')

    @nextcord.ui.button(label="Team", style=nextcord.ButtonStyle.blurple)
    async def team(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await self.update_embed(interaction, 'team')

    @nextcord.ui.button(label="Image", style=nextcord.ButtonStyle.blurple)
    async def image(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await self.update_embed(interaction, 'image')

    @nextcord.ui.button(label="Card Front", style=nextcord.ButtonStyle.blurple)
    async def card_front(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await self.update_embed(interaction, 'card_front')

    @nextcord.ui.button(label="Card Back", style=nextcord.ButtonStyle.blurple)
    async def card_back(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await self.update_embed(interaction, 'card_back')

    @nextcord.ui.button(label="Character Sheet", style=nextcord.ButtonStyle.blurple)
    async def character_sheet(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await self.update_embed(interaction, 'character_sheet')

    @nextcord.ui.button(label="Level", style=nextcord.ButtonStyle.gray)
    async def level(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        if has_special_role(interaction.user):
            await self.update_embed(interaction, 'level')
        else:
            await interaction.response.send_message("You don't have permission to set the level.", ephemeral=True)

    @nextcord.ui.button(label="Missions", style=nextcord.ButtonStyle.gray)
    async def missions(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        if has_special_role(interaction.user):
            await self.update_embed(interaction, 'missions')
        else:
            await interaction.response.send_message("You don't have permission to set the missions count.", ephemeral=True)

    @nextcord.ui.button(label="Last Mission", style=nextcord.ButtonStyle.gray)
    async def last_mission(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        if has_special_role(interaction.user):
            await self.update_embed(interaction, 'last_mission')
        else:
            await interaction.response.send_message("You don't have permission to set the last mission date.", ephemeral=True)

    @nextcord.ui.button(label="Submit", style=nextcord.ButtonStyle.green)
    async def submit(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        if self.current_step == 'confirm_submit':
            required_fields = ['name', 'rank', 'class', 'image', 'card_front', 'card_back', 'team', 'character_sheet']
            missing_fields = [field for field in required_fields if not self.data[field]]
            if missing_fields:
                formatted_fields = [field.replace('_', ' ').title() for field in missing_fields]
                missing_fields_str = ", ".join(formatted_fields)
                error_message = f"The following fields are missing: {missing_fields_str}. Please fill them out before submitting."
                await self.update_embed(interaction, self.current_step, error_message)
                return

            if not self.data['name']:
                await self.update_embed(interaction, self.current_step, "You must provide a character name.")
                return
            if self.is_duplicate_name(self.data['name']):
                if self.editing_name is None or self.data['name'] != self.editing_name:
                    await self.update_embed(interaction, self.current_step, "This character name is already in use. Please choose a different name.")
                    return

            await self.submit_character(interaction)
        else:
            required_fields = ['name', 'rank', 'class', 'image', 'card_front', 'card_back', 'team', 'character_sheet']
            missing_fields = [field for field in required_fields if not self.data[field]]
            if missing_fields:
                formatted_fields = [field.replace('_', ' ').title() for field in missing_fields]
                missing_fields_str = ", ".join(formatted_fields)
                error_message = f"The following fields are missing: {missing_fields_str}. Please fill them out before submitting."
                await self.update_embed(interaction, self.current_step, error_message)
            else:
                self.current_step = 'confirm_submit'
                embed = Embed(title="Submit Confirmation", description="Press Submit again to confirm your submission.", color=0xFFA500)
                await interaction.response.edit_message(embed=embed, view=self)
        
    @nextcord.ui.button(label="Cancel", style=nextcord.ButtonStyle.red)
    async def cancel(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        if self.current_step == 'confirm_cancel':
            self.cancelled = True  # Set the canceled flag to true
            embed = Embed(title="Character Creation Canceled", description="Character creation has been canceled!", color=0xFFA500)
            await interaction.response.edit_message(embed=embed, view=None)
            self.stop()  # Stop the view
        else:
            self.current_step = 'confirm_cancel'
            embed = Embed(title="Cancel Confirmation", description="Press Cancel again to confirm cancelation.", color=0xFFA500)
            await interaction.response.edit_message(embed=embed, view=self)

    def is_duplicate_name(self, name):
        character_data = get_all_characters()
        for chars in character_data.values():
            if name in chars:
                return True
        return False

    async def wait_for_input(self, interaction):
        while not self.cancelled:  # Loop while not canceled
            try:
                response = await bot.wait_for('message', timeout=120, check=lambda m: m.author == self.user and m.channel == interaction.channel)
                
                if self.cancelled:  # Check again if cancelled
                    return

                try:
                    await response.delete()
                except nextcord.errors.NotFound:
                    pass  # Ignore if message is already deleted

                if self.cancelled:
                    self.stop()  # Ensure view is stopped if canceled
                    return  # Exit if the process was canceled

                valid_input = True
                if self.current_step == 'name':
                    if self.is_duplicate_name(response.content):
                        await self.update_embed(interaction, 'name', "This character name is already in use. Please choose a different name.")
                        valid_input = False
                    else:
                        self.data['name'] = response.content
                elif self.current_step == 'rank':
                    self.data['rank'] = response.content
                elif self.current_step == 'class':  # Handling input for Class
                    self.data['class'] = response.content
                elif self.current_step == 'image':
                    if response.attachments:
                        attachment = response.attachments[0]
                        file_path = os.path.join(tempfile.gettempdir(), attachment.filename)
                        await attachment.save(file_path)
                        try:
                            image_url = upload_to_imgur(file_path)
                            self.data['image'] = image_url
                        except Exception as e:
                            await self.update_embed(interaction, 'image', f"Error uploading image to Imgur: {str(e)}")
                            valid_input = False
                        finally:
                            os.remove(file_path)  # Clean up the temporary file
                    elif re.match(r'^https?://.*\.(png|jpg|jpeg|gif)$', response.content):
                        self.data['image'] = response.content
                    else:
                        await self.update_embed(interaction, 'image', "Please provide a valid image URL (supports .png, .jpg, .jpeg, .gif) or upload an image.")
                        valid_input = False
                elif self.current_step == 'card_front':
                    if re.match(r'^<#\d+>$', response.content):
                        thread_id = int(response.content[2:-1])  # Extract the ID from the mention
                        try:
                            thread = await interaction.guild.fetch_channel(thread_id)
                            if isinstance(thread, nextcord.Thread):
                                self.data['card_front'] = response.content
                            else:
                                await self.update_embed(interaction, 'card_front', "Please provide a valid Card Front thread link (e.g., #thread-name-here).")
                                valid_input = False
                        except Exception:
                            await self.update_embed(interaction, 'card_front', "Please provide a valid Card Front thread link (e.g., #thread-name-here).")
                            valid_input = False
                    else:
                        await self.update_embed(interaction, 'card_front', "Please provide a valid Card Front thread link (e.g., #thread-name-here).")
                        valid_input = False
                elif self.current_step == 'card_back':
                    if re.match(r'^<#\d+>$', response.content):
                        thread_id = int(response.content[2:-1])  # Extract the ID from the mention
                        try:
                            thread = await interaction.guild.fetch_channel(thread_id)
                            if isinstance(thread, nextcord.Thread):
                                self.data['card_back'] = response.content
                            else:
                                await self.update_embed(interaction, 'card_back', "Please provide a valid Card Back thread link (e.g., #thread-name-here).")
                                valid_input = False
                        except Exception:
                            await self.update_embed(interaction, 'card_back', "Please provide a valid Card Back thread link (e.g., #thread-name-here).")
                            valid_input = False
                    else:
                        await self.update_embed(interaction, 'card_back', "Please provide a valid Card Back thread link (e.g., #thread-name-here).")
                        valid_input = False
                elif self.current_step == 'level':
                    try:
                        self.data['level'] = int(response.content)
                    except ValueError:
                        await self.update_embed(interaction, 'level', "Please provide a valid integer for level.")
                        valid_input = False
                elif self.current_step == 'character_sheet':
                    if re.match(r'^https?://.*$', response.content):
                        self.data['character_sheet'] = response.content
                    else:
                        await self.update_embed(interaction, 'character_sheet', "Please provide a valid URL for the character sheet.")
                        valid_input = False
                elif self.current_step == 'missions':
                    try:
                        self.data['missions'] = int(response.content)
                    except ValueError:
                        await self.update_embed(interaction, 'missions', "Please provide a valid integer for missions.")
                        valid_input = False
                elif self.current_step == 'last_mission':
                    if re.match(r'^\d{2}/\d{2}/\d{4}$', response.content):
                        self.data['Last Mission'] = response.content
                    else:
                        await self.update_embed(interaction, 'last_mission', "Please provide a valid date in MM/DD/YYYY format.")
                        valid_input = False
                elif self.current_step == 'team':  # Handling input for Team
                    if response.content.strip() == '':
                        self.data['team'] = ''
                    else:
                        try:
                            self.data['team'] = int(response.content)
                        except ValueError:
                            await self.update_embed(interaction, 'team', "Please provide a valid integer for the team.")
                            valid_input = False

                if valid_input:
                    self.waiting_for_input = False  # Stop waiting for input if valid input is provided
                    await self.message.edit(embed=create_step_embed(self.current_step, self.data), view=self)
            except asyncio.TimeoutError:
                if not self.cancelled:  # Only send timeout message if not canceled
                    embed = Embed(title="Character Creation Timed Out", description="You took too long to respond. Please restart the character creation process.", color=0xFF0000)
                    await self.message.edit(embed=embed, view=None)
                self.stop()  # Stop the view
                break

    async def submit_character(self, interaction):
        user_id = str(self.user.id)
        character_data = get_all_characters()
        if user_id not in character_data:
            character_data[user_id] = {}

        new_name = self.data['name']
        if self.editing_name and new_name != self.editing_name:
            if self.editing_name in character_data[user_id]:
                character_data[user_id][new_name] = character_data[user_id].pop(self.editing_name)
            else:
                await interaction.response.send_message("An error occurred while updating the character name.", ephemeral=True)
                return

        character_data[user_id][new_name] = self.data

        records = characters_sheet.get_all_records()
        if self.editing_name:
            for idx, record in enumerate(records):
                if record['User ID'] == int(user_id) and record['Character Name'] == self.editing_name:
                    characters_sheet.update(values=[
                        [
                            user_id,
                            self.data['name'],
                            self.data['rank'],
                            self.data['class'],
                            self.data['image'],
                            self.data['card_front'],
                            self.data['card_back'],
                            self.data['level'],
                            self.data['missions'],
                            self.data['character_sheet'],
                            self.data['owner'],
                            self.data['DT'],
                            self.data['MP'],
                            self.data['Ryo'],
                            self.data['Last Mission'],
                            self.data['Last Weekly Claim'],
                            self.data['team']
                        ]
                    ], range_name=f'A{idx + 2}:Q{idx + 2}')
                    break
        else:
            new_row = [
                user_id,
                self.data['name'],
                self.data['rank'],
                self.data['class'],
                self.data['image'],
                self.data['card_front'],
                self.data['card_back'],
                self.data['level'],
                self.data['missions'],
                self.data['character_sheet'],
                self.data['owner'],
                self.data['DT'],
                self.data['MP'],
                self.data['Ryo'],
                self.data['Last Mission'],
                self.data['Last Weekly Claim'],
                self.data['team']
            ]
            characters_sheet.append_row(new_row)

        # Ensure the wait_for_input coroutine is stopped
        self.cancelled = True
        if self.current_task is not None:
            self.current_task.cancel()

        embed = Embed(title="Character Updated" if self.editing_name else "Character Created", description=f"{new_name} has been {'updated' if self.editing_name else 'created'}!", color=0xFFA500)
        await self.message.delete()
        await interaction.channel.send(embed=embed)
        self.stop()
		
def create_step_embed(step, data, error_messages=None):
    step_titles = {
        'name': 'Name',
        'rank': 'Rank',
        'class': 'Class',
        'image': 'Image',
        'card_front': 'Card Front',
        'card_back': 'Card Back',
        'level': 'Level',
        'character_sheet': 'Character Sheet',
        'missions': 'Missions',
        'team': 'Team',
        'last_mission': 'Last Mission'
    }
    embed = Embed(title=f"{step_titles.get(step, step)}", color=0xFFA500)
    
    if step == 'name':
        embed.description = "Enter your character's name."
        embed.add_field(name="Current Value", value=data.get('name', "Not set"), inline=False)
    elif step == 'rank':
        embed.description = "Select your character's rank."
        embed.add_field(name="Options", value="Genin, Chuunin, Jonin, Academy Student", inline=False)
        embed.add_field(name="Current Value", value=data.get('rank', "Not set"), inline=False)
    elif step == 'class':
        embed.description = "Enter your character's class."
        embed.add_field(name="Current Value", value=data.get('class', "Not set"), inline=False)
    elif step == 'image':
        embed.description = "Provide an image URL for your character (supports .png, .jpg, .jpeg, .gif) or upload an image."
        embed.add_field(name="Current Value", value=data.get('image', "Not set"), inline=False)
    elif step == 'card_front':
        embed.description = "Provide the Card Front thread link via mention, e.g. #thread-name-here."
        embed.add_field(name="Current Value", value=data.get('card_front', "Not set"), inline=False)
    elif step == 'card_back':
        embed.description = "Provide the Card Back thread link, e.g. #thread-name-here."
        embed.add_field(name="Current Value", value=data.get('card_back', "Not set"), inline=False)
    elif step == 'level':
        embed.description = "Enter the level of your character (default is 1)."
        embed.add_field(name="Current Value", value=data.get('level', 1), inline=False)
    elif step == 'character_sheet':
        embed.description = "Provide the character sheet URL."
        embed.add_field(name="Current Value", value=data.get('character_sheet', "Not set"), inline=False)
    elif step == 'missions':
        embed.description = "Enter the number of missions your character has completed."
        embed.add_field(name="Current Value", value=data.get('missions', 0), inline=False)
    elif step == 'last_mission':
        embed.description = "Provide the date of the last mission in MM/DD/YYYY format."
        embed.add_field(name="Current Value", value=data.get('Last Mission', '1/1/1'), inline=False)
    elif step == 'team':
        embed.description = "Enter your character's team. Please enter 0 if this character is not on a team."
        embed.add_field(name="Current Value", value=data.get('team', "Not set"), inline=False)

    if error_messages:
        embed.add_field(name="Errors", value="\n".join(error_messages), inline=False)

    embed.set_footer(text="Type your response and send it as a message.")
    return embed

def main_menu_embed():
    description = "Welcome to the Character Creation process. Please follow the prompts to set up your character."
    embed = nextcord.Embed(title="Character Creation Guide", description=description, color=0xFFA500)
    embed.add_field(name="Name", value="Enter your character's name.", inline=False)
    embed.add_field(name="Rank", value="Select your character's rank. Options: Genin, Chuunin, Jonin, Academy Student", inline=False)
    embed.add_field(name="Class", value="Enter your character's class.", inline=False)  # Added Class field
    embed.add_field(name="Team", value="Enter your character's team. Please enter 0 if this character is not on a team.", inline=False)  # Moved Team field
    embed.add_field(name="Image", value="Provide an image URL for your character (supports .png, .jpg, .jpeg, .gif) or upload an image.", inline=False)
    embed.add_field(name="Card Front", value="Provide the Card Front thread link.", inline=False)
    embed.add_field(name="Card Back", value="Provide the Card Back thread link.", inline=False)
    embed.add_field(name="Character Sheet", value="Provide the character sheet URL.", inline=False)  # Moved Character Sheet field
    embed.add_field(name="Level", value="Enter the level of your character (default is 1).", inline=False)
    embed.add_field(name="Missions", value="Enter the number of missions (default is 0).", inline=False)
    embed.add_field(name="Last Mission", value="Set the date of the last mission (MM/DD/YYYY).", inline=False)  # Added Last Mission field
    return embed

def create_confirmation_embed(data):
    embed = nextcord.Embed(title=f"{data['name']}", color=0xFFA500)
    embed.add_field(name="Name", value=data['name'], inline=False)
    embed.add_field(name="Rank", value=data['rank'], inline=False)
    embed.add_field(name="Class", value=data['class'], inline=False)  # Added Class field
    if data['image']:
        embed.set_thumbnail(url=data['image'])
    if data.get('character_sheet'):
        embed.add_field(name="Character Sheet", value=f"[Link]({data['character_sheet']})", inline=False)
    embed.add_field(name="Level", value=data.get('level', 1), inline=True)
    embed.add_field(name="Missions", value=data.get('missions', 0), inline=True)
    embed.add_field(name="Card Front", value=data['card_front'], inline=False)
    embed.add_field(name="Card Back", value=data['card_back'], inline=False)
    embed.add_field(name="DT", value=data.get('DT', 0), inline=True)
    embed.add_field(name="MP", value=data.get('MP', 0), inline=True)
    embed.add_field(name="Ryo", value=data.get('Ryo', 0), inline=True)
    embed.add_field(name="Team", value=data.get('team', 0), inline=True)  # New field for Team
    embed.add_field(name="Last Mission", value=data.get('Last Mission', 'N/A'), inline=True)  # Added Last Mission field
    return embed


# Other functions like get_all_characters(), delete_character(), level_up_character() etc. should be included here if not already in your script.

@requires_characters
async def delete_character(interaction, name):
    user_id = str(interaction.user.id)
    if user_id in active_deletion_prompts:
        await interaction.response.send_message("You already have an active deletion prompt. Please complete or cancel it before starting a new one.", ephemeral=True)
        return

    character_data = get_all_characters()
    if name not in character_data.get(user_id, {}) and not has_special_role(interaction.user):
        await interaction.response.send_message("You can only delete your own characters.", ephemeral=True)
        return

    embed = Embed(title="Confirm Deletion", description=f"Are you sure you want to delete **{name}**?", color=0xFFA500)
    view = ConfirmDeleteView(interaction, name)
    active_deletion_prompts[user_id] = view  # Mark the user as having an active prompt
    message = await interaction.response.send_message(embed=embed, view=view)
    view.message = message

class ConfirmDeleteView(nextcord.ui.View):
    def __init__(self, interaction, name):
        super().__init__(timeout=120)  # Set a timeout of 2 minutes
        self.interaction = interaction
        self.name = name
        self.user_id = str(interaction.user.id)
        self.message = None  # Initialize message attribute

    @nextcord.ui.button(label="Confirm", style=nextcord.ButtonStyle.green)
    async def confirm(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        if interaction.user != self.interaction.user:
            await interaction.response.send_message("You can't confirm this action.", ephemeral=True)
            return

        character_data = get_all_characters()
        user_id = str(self.interaction.user.id)
        if user_id in character_data and self.name in character_data[user_id]:
            deleted_characters_sheet = get_deleted_characters_sheet()  # Retrieve the deleted characters sheet
            # Copy the character data to "Deleted Characters" sheet
            records = characters_sheet.get_all_records()
            for idx, record in enumerate(records):
                if record['User ID'] == int(user_id) and record['Character Name'] == self.name:
                    deleted_characters_sheet.append_row(list(record.values()))
                    characters_sheet.delete_rows(idx + 2)
                    break

            embed = Embed(title="Character Deleted", description=f"**{self.name}** has been deleted!", color=0xFFA500)
            await self.interaction.followup.send(embed=embed)

            # Log the deletion
            if logging_channel_id:
                logging_channel = bot.get_channel(logging_channel_id)
                if logging_channel:
                    logging_message = f"[{get_timestamp()}] - **{interaction.user}** deleted character **{self.name}**."
                    await logging_channel.send(logging_message)

            active_deletion_prompts.pop(self.user_id, None)  # Remove the active prompt
        else:
            await self.interaction.followup.send("Character not found or you do not have permission to delete this character.", ephemeral=True)

        await self.message.delete()  # Delete the original prompt message
        self.stop()

    @nextcord.ui.button(label="Cancel", style=nextcord.ButtonStyle.red)
    async def cancel(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        if interaction.user != self.interaction.user:
            await interaction.response.send_message("You can't cancel this action.", ephemeral=True)
            return

        embed = Embed(title="Character Deletion Canceled", description=f"Deletion of **{self.name}** has been canceled!", color=0xFFA500)
        await self.interaction.followup.send(embed=embed)
        active_deletion_prompts.pop(self.user_id, None)  # Remove the active prompt

        await self.message.delete()  # Delete the original prompt message
        self.stop()

    async def on_timeout(self):
        # Called when the view times out
        active_deletion_prompts.pop(self.user_id, None)  # Remove the active prompt
        embed = Embed(title="Character Deletion Timed Out", description="The character deletion process has timed out.", color=0xFF0000)
        await self.interaction.followup.send(embed=embed)
        if self.message:
            await self.message.delete()  # Delete the original prompt message
        self.stop()

# Ensure the view is stopped when necessary
def clean_up_deletion_prompt(user_id):
    if user_id in active_deletion_prompts:
        view = active_deletion_prompts.pop(user_id)
        view.stop()

@requires_characters
async def level_up_character(interaction, name):
    print(f"Level up character command invoked with name: {name}")
    character_data = get_all_characters()
    user_id = str(interaction.user.id)
    lower_case_character_names = {char_name.lower(): char_name for char_name in character_data[user_id].keys()}

    if user_id not in character_data or name.lower() not in lower_case_character_names:
        await interaction.response.send_message("Character not found.", ephemeral=True)
        return

    correct_character_name = lower_case_character_names[name.lower()]
    char_data = character_data[user_id][correct_character_name]

    level_up_chart = {
        1: 0, 2: 3, 3: 5, 4: 7, 5: 9, 6: 11, 7: 13, 8: 15, 9: 17, 10: 19,
        11: 21, 12: 23, 13: 25, 14: 27, 15: 30, 16: 32, 17: 34, 18: 36, 19: 38, 20: 40
    }

    current_level = char_data.get('level', 1)
    next_level = current_level + 1

    if next_level > MAX_LEVEL:
        char_data['MP'] = 0
        save_character_data(user_id, correct_character_name, char_data)
        await interaction.response.send_message(
            embed=Embed(
                title="Level Cap Reached",
                description=f"**{correct_character_name}** has reached the current level cap of **{MAX_LEVEL}**.\nYou have reached the current level cap, and any excess MP has been removed from **{correct_character_name}**.",
                color=0xFF0000
            ),
            ephemeral=True
        )
        return

    mp_required = level_up_chart.get(next_level, float('inf'))

    if char_data['MP'] >= mp_required:
        char_data['MP'] -= mp_required
        char_data['level'] = next_level
        save_character_data(user_id, correct_character_name, char_data)
        await interaction.response.send_message(
            embed=Embed(
                title="Congratulations!",
                description=f"**{correct_character_name}** has reached level **{next_level}**! Your MP total is now **{char_data['MP']}**.",
                color=0xFFA500
            )
        )
    else:
        await interaction.response.send_message(
            embed=Embed(
                title="Insufficient MP",
                description=f"Reach level **{next_level}** requires **{mp_required}** MP. **{correct_character_name}** only has **{char_data['MP']}** MP available.",
                color=0xFF0000
            ),
            ephemeral=True
        )

def save_character_data(user_id, character_name, char_data):
    character_data = get_all_characters()
    character_data[user_id][character_name] = char_data

    records = characters_sheet.get_all_records()
    for idx, record in enumerate(records):
        if record['User ID'] == int(user_id) and record['Character Name'] == character_name:
            characters_sheet.update(values=[
                [
                    user_id,
                    char_data.get('name', ''),
                    char_data.get('rank', ''),
                    char_data.get('class', ''),
                    char_data.get('image', ''),
                    char_data.get('card_front', ''),
                    char_data.get('card_back', ''),
                    char_data.get('level', 1),
                    char_data.get('missions', 0),
                    char_data.get('character_sheet', ''),
                    char_data.get('owner', ''),
                    char_data.get('DT', 0),
                    char_data.get('MP', 0),
                    char_data.get('Ryo', 0),
                    char_data.get('Last Mission', '1/1/1'),
                    char_data.get('Last Weekly Claim', ''),
                    char_data.get('team', 0)
                ]
            ], range_name=f'A{idx + 2}:Q{idx + 2}')
            break



	
########################################################
############## Weeklyy Claims #####################
########################################################



@bot.slash_command(name="claim-weekly", description="Claim your weekly DT allowance")
@requires_characters
async def claim_weekly(interaction: Interaction):
    character_data = get_all_characters()
    user_id = str(interaction.user.id)
    user_characters = character_data.get(user_id, {})

    if not user_characters:
        await interaction.response.send_message("You do not own any characters.", ephemeral=True)
        return

    # Check if the user has moderator roles
    is_moderator = has_moderator_role(interaction.user)
    base_dt = 5
    additional_dt = 2 if is_moderator else 0
    total_dt = base_dt + additional_dt

    current_time = dt.now(eastern)
    can_claim = False
    claim_failures = []

    for char_name, char_data in user_characters.items():
        last_claim_time_str = char_data.get('Last Weekly Claim', '')
        if last_claim_time_str:
            last_claim_time = dt.fromisoformat(last_claim_time_str)
            next_claim_time = (last_claim_time + timedelta(days=(7 - last_claim_time.weekday()))).replace(hour=0, minute=1, second=0, microsecond=0)
        else:
            next_claim_time = current_time  # Allow claim if no previous claim time found

        if current_time >= next_claim_time:
            # Eligible for weekly claim
            char_data['DT'] = char_data.get('DT', 0) + total_dt
            char_data['Last Weekly Claim'] = current_time.isoformat()
            save_character_data(user_id, char_name, char_data)
            can_claim = True

            # Send the embed message to the character's card back thread
            card_back_thread = char_data.get("card_back")
            if card_back_thread:
                thread = bot.get_channel(int(card_back_thread.strip("<#>")))
                if thread:
                    if is_moderator:
                        embed = Embed(
                            title="Weekly Downtime",
                            description=f"{char_name} has received their weekly allotment of 5 DT, along with an additional 2 DT for your service!\nNew Total: **{char_data['DT']} DT**",
                            color=0xFFA500
                        )
                    else:
                        embed = Embed(
                            title="Weekly Downtime",
                            description=f"{char_name} has received their weekly allotment of 5 DT!\nNew Total: **{char_data['DT']} DT**",
                            color=0xFFA500
                        )
                    await thread.send(embed=embed)
        else:
            # Not eligible yet
            next_claim_time_str = next_claim_time.strftime('%Y-%m-%d at 12:01 AM EST')
            card_back_thread = char_data.get("card_back")
            if card_back_thread:
                thread = bot.get_channel(int(card_back_thread.strip("<#>")))
                if thread:
                    embed = Embed(
                        title="Weekly Downtime",
                        description=f"{char_name} cannot claim Weekly DT again until {next_claim_time_str}.",
                        color=0xFFA500
                    )
                    await thread.send(embed=embed)
            claim_failures.append(char_name)

    # Respond to the user's initial input
    if can_claim:
        if interaction.channel.id in [int(char_data['card_back'].strip("<#>")) for char_data in user_characters.values()]:
            await interaction.response.send_message("Your characters have claimed their weekly DT allotment.", ephemeral=True)
        else:
            await interaction.response.send_message("Your characters have claimed their weekly DT allotment.", ephemeral=False)
    else:
        await interaction.response.send_message("No characters were eligible to claim weekly DT.", ephemeral=True)

def can_claim_weekly(last_claim_time):
    now = dt.now(eastern)
    last_claim = last_claim_time.astimezone(eastern)
    next_monday = (last_claim + timedelta(days=(7 - last_claim.weekday()))).replace(hour=0, minute=1, second=0, microsecond=0)
    print(f"Next eligible claim time: {next_monday}")
    return now >= next_monday

def get_next_claim_time(last_claim_time):
    last_claim = last_claim_time.astimezone(eastern)
    next_monday = (last_claim + timedelta(days=(7 - last_claim.weekday()))).replace(hour=0, minute=1, second=0, microsecond=0)
    return next_monday.strftime('%Y-%m-%d at 12:01 AM EST')




########################################################
############## SET LOGGING CHANNEL #####################
########################################################
#
#@bot.slash_command(name="logging", description="Logging related commands", default_member_permissions=Permissions(administrator=True))
#async def logging(interaction: Interaction):
#    pass  # This will act as the command group
#
#@logging.subcommand(name="set-master-channel", description="Configure the master logging channel")
#async def set_master_channel(interaction: Interaction):
#    embed = Embed(
#        title="Set Master Logging Channel",
#        description="Please mention the channel you want to set as the master logging channel.",
#        color=0xFFA500
#    )
#    view = LoggingChannelView()
#    view.message = await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
#
#class LoggingChannelView(nextcord.ui.View):
#    def __init__(self):
#        super().__init__(timeout=120)
#        self.message = None
#        self.channel_id = None
#
#    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
#        return interaction.user.guild_permissions.administrator
#
#    @nextcord.ui.button(label="Confirm", style=nextcord.ButtonStyle.green)
#    async def confirm(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
#        global logging_channel_id
#        if self.channel_id:
#            logging_channel_id = self.channel_id
#            await interaction.response.send_message(f"Logging channel set to <#{logging_channel_id}>.", ephemeral=True)
#            self.stop()
#        else:
#            await interaction.response.send_message("No channel mentioned. Please mention a channel.", ephemeral=True)
#
#    @nextcord.ui.button(label="Cancel", style=nextcord.ButtonStyle.red)
#    async def cancel(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
#        await interaction.response.send_message("Operation cancelled.", ephemeral=True)
#        self.stop()
#
#    async def on_timeout(self):
#        self.stop()
#
#@bot.event
#async def on_message(message):
#    await bot.process_commands(message)
#    if message.author.bot:
#        return
#    
#    view = LoggingChannelView()
#    view.message = message
#
#    if message.channel_mentions:
#        view.channel_id = message.channel_mentions[0].id
#        embed = Embed(
#            title="Set Master Logging Channel",
#            description=f"Current selected channel: <#{view.channel_id}>\n\nPlease mention the channel you want to set as the master logging channel.",
#            color=0xFFA500
#        )
#        await message.channel.send(embed=embed, view=view)
#
############### THREAD CLAIMS ####################


# Define the moderator role name
moderator_role_name = 1253901423574388748 #Kage



@bot.slash_command(name="claim-thread", description="Claim rewards based on word count in a thread")
@requires_characters
async def thread_claim(
    interaction: Interaction,
    thread: str = SlashOption(name="thread", description="Thread name or ID", required=True),
    characters: str = SlashOption(name="characters", description="Names of the characters involved (comma-separated)", required=True, autocomplete=True),
    character_1: str = SlashOption(name="character-1", description="Additional field for character names", required=False, autocomplete=True),
    character_2: str = SlashOption(name="character-2", description="Additional field for character names", required=False, autocomplete=True),
    character_3: str = SlashOption(name="character-3", description="Additional field for character names", required=False, autocomplete=True),
    character_4: str = SlashOption(name="character-4", description="Additional field for character names", required=False, autocomplete=True),
    character_5: str = SlashOption(name="character-5", description="Additional field for character names", required=False, autocomplete=True)
):
    try:
        # Validate thread link
        if not re.match(r'^<#\d+>$', thread):
            await interaction.response.send_message("Invalid thread link. Please provide a valid thread link.", ephemeral=True)
            return

        # Parse character names
        input_items = [name.strip() for name in characters.split(',')]
        additional_characters = [character_1, character_2, character_3, character_4, character_5]
        for char in additional_characters:
            if char:
                input_items.append(char)

        character_data = get_all_characters()
        valid_characters = set()
        team_characters = {}
        individual_characters = []

        for item in input_items:
            if item.lower().startswith("team "):
                team_number = int(item.split(" ")[1])
                team_characters[team_number] = []
                for user_id, chars in character_data.items():
                    for char_name, char_info in chars.items():
                        if 'team' in char_info and char_info['team'] == team_number:
                            team_characters[team_number].append((char_name, user_id))
            else:
                for user_id, chars in character_data.items():
                    if item in chars:
                        individual_characters.append((item, user_id))
                        break
                else:
                    await interaction.response.send_message(f"Invalid character name: {item}.", ephemeral=True)
                    return

        if not individual_characters and not any(team_characters.values()):
            await interaction.response.send_message("You must specify at least one character or one team number.", ephemeral=True)
            return

        # Fetch the thread object
        thread_id = int(thread[2:-1])  # Extract thread ID from the format <#ID>
        thread_channel = bot.get_channel(thread_id)
        if not thread_channel or not isinstance(thread_channel, nextcord.Thread):
            await interaction.response.send_message("Invalid thread. Please provide a valid thread ID.", ephemeral=True)
            return

        # Calculate word count
        total_words = 0
        async for message in thread_channel.history(limit=None):
            total_words += len(message.content.split())

        # Determine rewards
        if total_words < 1000:
            ryo = 50
            dt = 0
            mp = 0
        elif total_words >= 2000 and total_words < 4000:
            ryo = 150
            dt = 0
            mp = 0
        elif total_words >= 4000 and total_words < 8000:
            ryo = 250
            dt = 1
            mp = 0
        elif total_words >= 8000 and total_words < 12000:
            ryo = 250
            dt = 2
            mp = 0
        elif total_words >= 12000 and total_words < 15000:
            ryo = 375
            dt = 2
            mp = 1
        elif total_words >= 15000:
            ryo = 500
            dt = 3
            mp = 2
        else:
            ryo = 0
            dt = 0
            mp = 0

        rewards = f"{mp} MP, {dt} DT, and {ryo} Ryo" if mp or dt or ryo else "no specific rewards"

        # Prepare rewards for each character
        all_characters = set([char for char, _ in individual_characters])
        for chars in team_characters.values():
            all_characters.update([char for char, _ in chars])

        # Create character list for the embed
        character_list = [f"• {char} <@{user_id}>" for char, user_id in individual_characters]
        for team, chars in team_characters.items():
            team_bullet_points = [f"{char} <@{user_id}>" for char, user_id in chars]
            character_list.append(f"• Team {team}: " + ", ".join(team_bullet_points))

        character_list = "\n".join(character_list)

        # Fetch the Kage role object
        kage_role_id = 1253901423574388748  # Replace with the actual Kage role ID
        kage_role = interaction.guild.get_role(kage_role_id)
        kage_mention = kage_role.mention if kage_role else "Kage"

        # Create the embed
        embed = nextcord.Embed(
            title=thread_channel.name,
            description=f"**Thread:** [Here]({thread_channel.jump_url}) (Word Count: {total_words})\n\n**Characters:**\n{character_list}\n\n**Rewards:** {rewards}",
            color=0xFFA500
        )
        embed.set_thumbnail(url="https://i.imgur.com/tnH2K9o.png")
        embed.set_footer(text=f"Rewards pending Kage approval")

        await interaction.response.send_message(content=kage_mention, embed=embed)
        claim_message = await interaction.original_message()

        # Add reactions for moderator approval
        await claim_message.add_reaction('✅')
        await claim_message.add_reaction('❌')

        def check(reaction, user):
            return user != bot.user and str(reaction.emoji) in ['✅', '❌'] and reaction.message.id == claim_message.id and kage_role in user.roles

        try:
            reaction, user = await bot.wait_for('reaction_add', timeout=86400, check=check)  # 24 hours timeout
            if str(reaction.emoji) == '✅':
                # Add rewards to each character
                regular_rewards = {}
                adjusted_rewards = {}
                for user_id, chars in character_data.items():
                    for char_name in all_characters:
                        if char_name in chars:
                            char_data = chars[char_name]
                            char_level = char_data.get('level', 1)

                            mp_gained = mp
                            ryo_gained = ryo
                            dt_gained = dt

                            if char_level >= MAX_LEVEL and mp > 0:  # Check for characters at or above the MAX_LEVEL
                                mp_gained = 0
                                ryo_gained += 100 * mp
                                key = f"{mp_gained} MP, {dt} DT, and {ryo_gained} Ryo"
                                if key not in adjusted_rewards:
                                    adjusted_rewards[key] = []
                                adjusted_rewards[key].append(char_name)
                            else:
                                key = f"{mp} MP, {dt} DT, and {ryo} Ryo"
                                if key not in regular_rewards:
                                    regular_rewards[key] = []
                                regular_rewards[key].append(char_name)

                            char_data['MP'] += mp_gained
                            char_data['DT'] += dt_gained
                            char_data['Ryo'] += ryo_gained

                            save_character_data(user_id, char_name, char_data)

                            # Send embed to character's card back thread
                            card_back_thread_id = int(char_data['card_back'][2:-1])  # Extract thread ID from the format <#ID>
                            card_back_thread = bot.get_channel(card_back_thread_id)
                            if card_back_thread:
                                new_totals = f"New Totals - MP: {char_data['MP']}, DT: {char_data['DT']}, Ryo: {char_data['Ryo']}"
                                description = f"**{char_name}** gains {mp_gained} MP, {dt_gained} DT, and {ryo_gained} Ryo for their participation in **{thread_channel.mention}**. (Word Count: {total_words})\n\n{new_totals}"
                                char_embed = nextcord.Embed(description=description, color=0xFFA500)
                                await card_back_thread.send(embed=char_embed)

                # Create the new embed description
                new_description = f"**Thread:** [Here]({thread_channel.jump_url}) (Word Count: {total_words})\n\n"
                if mp > 0:
                    if regular_rewards:
                        new_description += "**Rewards:**\n"
                        for key, chars in regular_rewards.items():
                            if len(chars) == 1:
                                new_description += f"> {chars[0]} receives {key}\n"
                            elif len(chars) == 2:
                                new_description += f"> {chars[0]} and {chars[1]} receive {key}\n"
                            else:
                                char_list = ', '.join(chars[:-1]) + f", and {chars[-1]}"
                                new_description += f"> {char_list} receive {key}\n"
                    
                    if adjusted_rewards:
                        new_description += "\n**Adjusted Rewards:**\n"
                        for key, chars in adjusted_rewards.items():
                            if len(chars) == 1:
                                new_description += f"> {chars[0]} is at the level cap and instead receives {key}\n"
                            elif len(chars) == 2:
                                new_description += f"> {chars[0]} and {chars[1]} are at the level cap and instead receive {key}\n"
                            else:
                                char_list = ', '.join(chars[:-1]) + f", and {chars[-1]}"
                                new_description += f"> {char_list} are at the level cap and instead receive {key}\n"
                else:
                    if regular_rewards or adjusted_rewards:
                        new_description += "**Rewards:**\n"
                        all_rewards = {**regular_rewards, **adjusted_rewards}
                        for key, chars in all_rewards.items():
                            if len(chars) == 1:
                                new_description += f"> {chars[0]} receives {key}\n"
                            elif len(chars) == 2:
                                new_description += f"> {chars[0]} and {chars[1]} receive {key}\n"
                            else:
                                char_list = ', '.join(chars[:-1]) + f", and {chars[-1]}"
                                new_description += f"> {char_list} receive {key}\n"

                # Update the original message to show rewards approved
                embed.title += " (APPROVED)"
                embed.set_thumbnail(url="https://i.imgur.com/hjas6d2.jpg")
                embed.description = new_description.strip()
                embed.set_footer(text="")
                await claim_message.edit(embed=embed, view=None)

                # Remove the mention
                await claim_message.edit(content="")

                # Log the approval
                logging_channel = bot.get_channel(logging_channel_id)
                if logging_channel:
                    await logging_channel.send(f"{user} approved the thread claim: {thread_channel.mention}")
            elif str(reaction.emoji) == '❌':
                # Remove the rewards and update the message
                embed.title += " (REJECTED)"
                embed.set_thumbnail(url="https://i.imgur.com/QEBSxq8.png")
                embed.description = f"**Thread:** [Here]({thread_channel.jump_url}) (Word Count: {total_words})\n\n**Characters:**\n{character_list}\n\nThe <@&{MODERATOR_ROLES}> have determined there is an issue with your claim, which cannot be processed at this time."
                embed.set_footer(text="")
                await claim_message.edit(embed=embed, view=None)

                # Remove the mention
                await claim_message.edit(content="")

                # Log the denial
                logging_channel = bot.get_channel(logging_channel_id)
                if logging_channel:
                    await logging_channel.send(f"{user} denied the thread claim: {thread_channel.mention}")

        except asyncio.TimeoutError:
            embed.set_footer(text="Rewards approval timed out")
            await claim_message.edit(embed=embed, view=None)

    except Exception as e:
        try:
            await interaction.followup.send(f"An error occurred: {e}", ephemeral=True)
        except:
            await interaction.response.send_message(f"An error occurred: {e}", ephemeral=True)

@thread_claim.on_autocomplete("characters")
@thread_claim.on_autocomplete("character_1")
@thread_claim.on_autocomplete("character_2")
@thread_claim.on_autocomplete("character_3")
@thread_claim.on_autocomplete("character_4")
@thread_claim.on_autocomplete("character_5")
async def autocomplete_characters(interaction: Interaction, current: str):
    character_data = get_all_characters()
    partial_target = current.rsplit(",", 1)[-1].strip()
    character_names = set()
    team_numbers = set()
    for user_id, chars in character_data.items():
        for char_name, char_info in chars.items():
            if char_name.lower().startswith(partial_target.lower()):
                character_names.add(char_name)
            if 'team' in char_info and char_info['team'] and char_info['team'] != 0:
                team_numbers.add(char_info['team'])

    character_suggestions = [name for name in character_names if partial_target.lower() in name.lower()]
    team_suggestions = [f"Team {team}" for team in sorted(team_numbers) if partial_target.lower() in f"Team {team}".lower()]
    suggestions = ["all"] + team_suggestions + character_suggestions

    await interaction.response.send_autocomplete(suggestions[:25])





############################################
############## CLAIM MISSION  ##############
###########################################


@bot.slash_command(name="claim-mission", description="Claim rewards for a mission")
async def mission_claim(
    interaction: Interaction,
    name: str = SlashOption(name="name", description="Name of the mission", required=True),
    mission_thread: str = SlashOption(name="mission_thread", description="Link to thread where mission occurred", required=True),
    characters: str = SlashOption(name="characters", description="Names of the characters involved (comma-separated)", required=True, autocomplete=True),
    date: str = SlashOption(name="date", description="Date the mission was completed (MM/DD/YYYY)", required=True),
    mp: int = SlashOption(name="mp", description="MP reward", required=False, default=0),
    dt: int = SlashOption(name="dt", description="DT reward", required=False, default=0),
    ryo: int = SlashOption(name="ryo", description="Ryo reward", required=False, default=0),
    other_reward: str = SlashOption(name="other_reward", description="Other reward", required=False, default="")
):
    try:
        # Check if the user has the required roles
        required_roles = ["Kage", "Sage"]
        user_roles = [role.name for role in interaction.user.roles]
        if not any(role in user_roles for role in required_roles):
            await interaction.response.send_message("You do not have permission to use this command.", ephemeral=True)
            return

        # Validate mission thread link
        if not re.match(r'^<#\d+>$', mission_thread):
            await interaction.response.send_message("Invalid thread link. Please provide a valid thread link.", ephemeral=True)
            return

        # Validate date format (MM/DD/YYYY)
        if not re.match(r'^\d{2}/\d{2}/\d{4}$', date):
            await interaction.response.send_message("Invalid date format. Please provide the date in MM/DD/YYYY format.", ephemeral=True)
            return

        # Parse character names
        input_items = [name.strip() for name in characters.split(',')]
        character_data = get_all_characters()
        valid_characters = set()
        team_characters = {}
        individual_characters = []

        for item in input_items:
            if item.lower().startswith("team "):
                team_number = int(item.split(" ")[1])
                team_characters[team_number] = []
                for user_id, chars in character_data.items():
                    for char_name, char_info in chars.items():
                        if 'team' in char_info and char_info['team'] == team_number:
                            team_characters[team_number].append((char_name, user_id))
            else:
                for user_id, chars in character_data.items():
                    if item in chars:
                        individual_characters.append((item, user_id))
                        break
                else:
                    await interaction.response.send_message(f"Invalid character name: {item}.", ephemeral=True)
                    return

        if not individual_characters and not any(team_characters.values()):
            await interaction.response.send_message("You must specify at least one character or one team number.", ephemeral=True)
            return

        # Determine rewards
        regular_rewards = {}
        adjusted_rewards = {}
        player_mentions = {}

        for user_id, chars in character_data.items():
            for char_name, char_info in chars.items():
                if char_name in [char for char, _ in individual_characters] or (char_info.get('team') in team_characters and char_info.get('team') != 0):
                    char_level = char_info.get('level', 1)

                    mp_gained = mp
                    ryo_gained = ryo
                    dt_gained = dt

                    if char_level >= MAX_LEVEL and mp > 0:  # Check for characters at or above the MAX_LEVEL
                        mp_gained = 0
                        ryo_gained += 100 * mp
                        key = f"{mp_gained} MP, {dt} DT, and {ryo_gained} Ryo"
                        if key not in adjusted_rewards:
                            adjusted_rewards[key] = []
                        adjusted_rewards[key].append(char_name)
                    else:
                        key = f"{mp} MP, {dt} DT, and {ryo} Ryo"
                        if key not in regular_rewards:
                            regular_rewards[key] = []
                        regular_rewards[key].append(char_name)

                    char_info['MP'] += mp_gained
                    char_info['DT'] += dt_gained
                    char_info['Ryo'] += ryo_gained
                    char_info['Last Mission'] = date  # Update "Last Mission" with the input date
                    char_info['missions'] = char_info.get('missions', 0) + 1

                    member = interaction.guild.get_member(int(user_id))
                    if member:
                        player_mentions[member.id] = member.mention
                    else:
                        player_mentions[user_id] = f"<@{user_id}>"  # Fallback to mention format

                    save_character_data(user_id, char_name, char_info)

                    # Send embed to character's card back thread
                    card_back_thread_id = int(char_info['card_back'][2:-1])  # Extract thread ID from the format <#ID>
                    card_back_thread = bot.get_channel(card_back_thread_id)
                    if card_back_thread:
                        new_totals = f"New Totals - MP: {char_info['MP']}, DT: {char_info['DT']}, Ryo: {char_info['Ryo']}"
                        description = f"{char_name} gains {mp_gained} MP, {dt_gained} DT, and {ryo_gained} Ryo for their participation in {mission_thread}\n\n{new_totals}"
                        char_embed = nextcord.Embed(description=description, color=0xFFA500)
                        await card_back_thread.send(embed=char_embed)

        # Generate embed message for the channel
        character_list = [f"• {interaction.user.mention} (GM)"]
        for char, user_id in individual_characters:
            character_list.append(f"• {char} <@{user_id}>")
        for team, chars in team_characters.items():
            team_bullet_points = [f"{char} <@{user_id}>" for char, user_id in chars]
            character_list.append(f"• Team {team}: " + ", ".join(team_bullet_points))

        character_list = "\n".join(character_list)
        
        new_description = f"**Mission Thread:** {mission_thread}\n\n**Characters:**\n{character_list}\n\n"
        embed = nextcord.Embed(
            title=name,
            description=new_description.strip(),
            color=0xFFA500
        )

        # Add user's server profile picture to the embed
        embed.set_thumbnail(url=interaction.user.display_avatar.url)

        # Add Rewards and Adjusted Rewards fields
        rewards_description = ""
        adjusted_rewards_description = ""
        if mp > 0:
            if regular_rewards:
                for key, chars in regular_rewards.items():
                    if len(chars) == 1:
                        rewards_description += f"> {chars[0]} receives {key}\n"
                    elif len(chars) == 2:
                        rewards_description += f"> {chars[0]} and {chars[1]} receive {key}\n"
                    else:
                        char_list = ', '.join(chars[:-1]) + f", and {chars[-1]}"
                        rewards_description += f"> {char_list} receive {key}\n"
            
            if adjusted_rewards:
                for key, chars in adjusted_rewards.items():
                    if len(chars) == 1:
                        adjusted_rewards_description += f"> {chars[0]} is at the level cap and instead receives {key}\n"
                    elif len(chars) == 2:
                        adjusted_rewards_description += f"> {chars[0]} and {chars[1]} are at the level cap and instead receive {key}\n"
                    else:
                        char_list = ', '.join(chars[:-1]) + f", and {chars[-1]}"
                        adjusted_rewards_description += f"> {char_list} are at the level cap and instead receive {key}\n"
        else:
            if regular_rewards or adjusted_rewards:
                all_rewards = {**regular_rewards, **adjusted_rewards}
                for key, chars in all_rewards.items():
                    if len(chars) == 1:
                        rewards_description += f"> {chars[0]} receives {key}\n"
                    elif len(chars) == 2:
                        rewards_description += f"> {chars[0]} and {chars[1]} receive {key}\n"
                    else:
                        char_list = ', '.join(chars[:-1]) + f", and {chars[-1]}"
                        rewards_description += f"> {char_list} receive {key}\n"

        if rewards_description:
            embed.add_field(name="Rewards", value=rewards_description.strip(), inline=False)
        if adjusted_rewards_description:
            embed.add_field(name="Adjusted Rewards", value=adjusted_rewards_description.strip(), inline=False)

        await interaction.response.send_message(embed=embed)

        # Send the logging message
        if logging_channel_id:
            logging_channel = bot.get_channel(logging_channel_id)
            if logging_channel:
                logging_message = f"[{get_timestamp()}] - {interaction.user} executed /claim-mission command: {new_description.strip()}"
                await logging_channel.send(logging_message)

    except Exception as e:
        await interaction.followup.send(f"An error occurred: {e}", ephemeral=True)

@mission_claim.on_autocomplete("characters")
async def characters_autocomplete(interaction: Interaction, current: str):
    character_data = get_all_characters()
    partial_target = current.rsplit(",", 1)[-1].strip()
    character_names = set()
    team_numbers = set()
    for user_id, chars in character_data.items():
        for char_name, char_info in chars.items():
            if char_name.lower().startswith(partial_target.lower()):
                character_names.add(char_name)
            if 'team' in char_info and char_info['team'] and char_info['team'] != 0:
                team_numbers.add(char_info['team'])

    character_suggestions = [name for name in character_names if partial_target.lower() in name.lower()]
    team_suggestions = [f"Team {team}" for team in sorted(team_numbers) if partial_target.lower() in f"Team {team}".lower()]
    suggestions = ["all"] + team_suggestions + character_suggestions

    await interaction.response.send_autocomplete(suggestions[:25])




###########################################
############ MISSION APPLICATION ##########
###########################################


@bot.slash_command(name="mission-application", description="Submit a mission application for a character")
@requires_characters
async def mission_application(
    interaction: Interaction,
    character: str = SlashOption(name="character", description="Select a character", required=True, autocomplete=True)
):
    user_id = str(interaction.user.id)
    character_data = get_all_characters()  # Fetch character data from Google Sheets
    char_data = None

    # Find the character data
    for uid, chars in character_data.items():
        if character in chars:
            char_data = chars[character]
            break

    if not char_data:
        await interaction.response.send_message(f"Character {character} not found.", ephemeral=True)
        return

    embed = nextcord.Embed(title=character, color=0xFFA500)
    if 'image' in char_data and char_data['image']:
        embed.set_thumbnail(url=char_data['image'])

    # Create a hyperlink for the character sheet if it exists
    if char_data.get('character_sheet'):
        character_sheet_link = f"[Link]({char_data['character_sheet']})"
    else:
        character_sheet_link = 'No character sheet available'

    embed.add_field(name="Character Sheet", value=character_sheet_link, inline=False)
    embed.add_field(name="Front Card", value=char_data.get('card_front', 'No front card available'), inline=False)
    embed.add_field(name="Missions", value=char_data.get('missions', 0), inline=True)
    embed.add_field(name="Last Mission", value=char_data.get('Last Mission', 'N/A'), inline=True)

    await interaction.response.send_message(embed=embed)

@mission_application.on_autocomplete("character")
async def autocomplete_characters(interaction: Interaction, current: str):
    character_data = get_all_characters()  # Fetch character data from Google Sheets
    characters = []
    for user_id, chars in character_data.items():
        characters.extend(chars.keys())
    return [char for char in characters if current.lower() in char.lower()]




##############################
############ Embed ###########
##############################


COLOR_MAP = {
    "orange": Colour.orange(),
    "red": Colour.red(),
    "blue": Colour.blue(),
    "green": Colour.green(),
    "purple": Colour.purple()
}

async def create_embed(interaction: Interaction, title: str, contents: str, field_1title: str = None, field_1contents: str = None, field_2title: str = None, field_2contents: str = None, field_3title: str = None, field_3contents: str = None, image_position: str = None, image_url: str = None, target_location: nextcord.abc.GuildChannel = None, color: str = "orange"):
    if not has_moderator_role(interaction.user):
        await interaction.followup.send("You do not have permission to use this command.", ephemeral=True)
        return

    def format_bullet_points(text):
        lines = text.split("•")
        formatted_text = []
        for line in lines:
            line = line.strip()
            if line:
                formatted_text.append(f">>> • {line}")
        return "\n".join(formatted_text)

    color = color or "orange"

    if color.lower() not in COLOR_MAP:
        await interaction.followup.send(f"Invalid color choice: {color}. Please choose from {list(COLOR_MAP.keys())}.", ephemeral=True)
        return

    embed = Embed(title=title, description=contents.replace("\\n", "\n"), color=COLOR_MAP[color.lower()])

    if field_1title and field_1contents:
        embed.add_field(name=field_1title, value=format_bullet_points(field_1contents.replace("\\n", "\n")), inline=False)
    if field_2title and field_2contents:
        embed.add_field(name=field_2title, value=format_bullet_points(field_2contents.replace("\\n", "\n")), inline=False)
    if field_3title and field_3contents:
        embed.add_field(name=field_3title, value=format_bullet_points(field_3contents.replace("\\n", "\n")), inline=False)

    if image_url and image_position:
        if image_position.lower() == "bottom":
            embed.set_image(url=image_url)
        elif image_position.lower() == "top":
            embed.set_thumbnail(url=image_url)

    if not target_location:
        target_location = interaction.channel

    await target_location.send(embed=embed)

    command_str = f"/embed title:{title} contents:{contents}"
    if field_1title and field_1contents:
        command_str += f" field_1title:{field_1title} field_1contents:{field_1contents}"
    if field_2title and field_2contents:
        command_str += f" field_2title:{field_2title} field_2contents:{field_2contents}"
    if field_3title and field_3contents:
        command_str += f" field_3title:{field_3title} field_3contents:{field_3contents}"
    if image_position:
        command_str += f" image_position:{image_position}"
    if image_url:
        command_str += f" image_url:{image_url}"
    if target_location:
        command_str += f" target_location:{target_location.mention}"
    command_str += f" color:{color.capitalize()}"

    await interaction.followup.send(f"Embed created!\n```{command_str}```")

@bot.slash_command(name="embed", description="Create a custom embed")
async def embed_command(
    interaction: Interaction,
    title: str = SlashOption(name="title", description="The title of the embed", required=True),
    contents: str = SlashOption(name="contents", description="The contents of the embed. Use \\n for line breaks.", required=True),
    field_1title: str = SlashOption(name="field_1title", description="The title of the first additional field", required=False),
    field_1contents: str = SlashOption(name="field_1contents", description="The contents of the first additional field. Use \\n for line breaks.", required=False),
    field_2title: str = SlashOption(name="field_2title", description="The title of the second additional field", required=False),
    field_2contents: str = SlashOption(name="field_2contents", description="The contents of the second additional field. Use \\n for line breaks.", required=False),
    field_3title: str = SlashOption(name="field_3title", description="The title of the third additional field", required=False),
    field_3contents: str = SlashOption(name="field_3contents", description="The contents of the third additional field. Use \\n for line breaks.", required=False),
    image_position: str = SlashOption(name="image_position", description="The position of the image (top or bottom)", choices={"top": "top", "bottom": "bottom"}, required=False),
    image_url: str = SlashOption(name="image_url", description="The URL of the image (must be a valid image format: jpg, png, gif)", required=False),
    target_location: nextcord.abc.GuildChannel = SlashOption(name="target_location", description="The target channel or thread for the embed", required=False),
    color: str = SlashOption(name="color", description="The sidebar color of the embed", choices={"Orange": "orange", "Red": "red", "Blue": "blue", "Green": "green", "Purple": "purple"}, required=False)
):
    await interaction.response.defer()  # Acknowledge the interaction immediately
    await create_embed(interaction, title, contents, field_1title, field_1contents, field_2title, field_2contents, field_3title, field_3contents, image_position, image_url, target_location, color)

@bot.event
async def on_message(message):
    # Ignore messages from the bot itself
    if message.author == bot.user:
        return

    # Check for command prefix
    if message.content.startswith("!"):
        ctx = await bot.get_context(message)
        if ctx.valid:
            await bot.invoke(ctx)

######### MAX LEVEL #################

@bot.slash_command(name="set-max-level", description="Set the maximum level characters can reach")
async def set_max_level(
    interaction: Interaction,
    level: int = SlashOption(name="level", description="Maximum level", required=True)
):
    # Check if the user has one of the required roles
    user_roles = [role.name for role in interaction.user.roles]
    if not any(role in MODERATOR_ROLES for role in user_roles):
        await interaction.response.send_message("You do not have permission to use this command.", ephemeral=True)
        return

    global MAX_LEVEL
    MAX_LEVEL = level
    await interaction.response.send_message(f"Maximum level has been set to {MAX_LEVEL}.")

# This function is optional but can be used to get the current max level
@bot.slash_command(name="get-max-level", description="Get the current maximum level characters can reach")
async def get_max_level(interaction: Interaction):
    await interaction.response.send_message(f"The current maximum level is {MAX_LEVEL}.")

############### SHOW TEAMS


class TeamPaginationView(nextcord.ui.View):
    def __init__(self, embed_pages):
        super().__init__()
        self.embed_pages = embed_pages
        self.current_page = 0
        self.message = None

    async def update_message(self, interaction):
        if self.embed_pages:
            if self.message:
                await self.message.edit(embed=self.embed_pages[self.current_page], view=self)
            else:
                self.message = await interaction.send(embed=self.embed_pages[self.current_page], view=self)
        else:
            await interaction.send("No teams found.", ephemeral=True)

    @nextcord.ui.button(label="Back", style=nextcord.ButtonStyle.primary)
    async def back_button(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        self.current_page = max(self.current_page - 1, 0)
        await self.update_message(interaction)

    @nextcord.ui.button(label="Forward", style=nextcord.ButtonStyle.primary)
    async def forward_button(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        self.current_page = min(self.current_page + 1, len(self.embed_pages) - 1)
        await self.update_message(interaction)

    @nextcord.ui.button(label="Close", style=nextcord.ButtonStyle.danger)
    async def close_button(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await self.message.delete()
        self.stop()

def create_team_embeds(characters, guild_id, team_number=None):
    team_data = {}
    for user_id, chars in characters.items():
        for char_name, char_info in chars.items():
            team = char_info.get('team', '')
            logging.debug(f"Processing character {char_name} with team {team}")  # Debugging line
            if team and team != 0:  # Ensure team is not zero
                team = str(team)  # Convert team number to string
                if team not in team_data:
                    team_data[team] = []
                team_data[team].append((char_name, char_info['card_front'], user_id))

    logging.debug(f"Team data: {team_data}")  # Debugging line

    embeds = []
    if team_number is not None:
        teams = [str(team_number)]  # Convert to string for matching
    else:
        teams = sorted(team_data.keys())

    logging.debug(f"Teams to display: {teams}")  # Debugging line

    teams_per_page = 3
    for i in range(0, len(teams), teams_per_page):
        embed = Embed(title="Active Teams", color=0xFFA500)
        for team in teams[i:i+teams_per_page]:
            if team in team_data:
                characters_list = '\n'.join([f"> • [{char_name}](https://discord.com/channels/{guild_id}/{card_front[2:-1]}) <@{user_id}>" for char_name, card_front, user_id in team_data[team]])
                embed.add_field(name=f"Team {team}", value=f"{characters_list}", inline=False)
            else:
                embed.add_field(name=f"Team {team}", value="> No characters assigned.", inline=False)
        embeds.append(embed)

    return embeds

@bot.slash_command(name="show-teams", description="Show active teams")
async def show_teams(
    interaction: nextcord.Interaction,
    team_number: str = SlashOption(name="team_number", description="Team number", required=False, autocomplete=True)
):
    characters = get_all_characters()
    logging.debug(f"Characters data: {characters}")  # Debugging line
    if team_number:
        try:
            team_number = int(team_number.split(" ")[1])  # Extract the team number
            logging.debug(f"Selected team number: {team_number}")  # Debugging line
            embed_pages = create_team_embeds(characters, interaction.guild.id, team_number=team_number)
            if not embed_pages:
                await interaction.response.send_message("No characters found for the specified team.", ephemeral=True)
                return
        except (ValueError, IndexError):
            await interaction.response.send_message("Invalid team input selected. Please select a valid team number.", ephemeral=True)
            return
    else:
        embed_pages = create_team_embeds(characters, interaction.guild.id)
        if not embed_pages:
            await interaction.response.send_message("No active teams found.", ephemeral=True)
            return

    view = TeamPaginationView(embed_pages)
    await view.update_message(interaction)

@show_teams.on_autocomplete("team_number")
async def autocomplete_teams(interaction: nextcord.Interaction, current: str):
    characters = get_all_characters()
    team_numbers = set()
    for user_id, chars in characters.items():
        for char_name, char_info in chars.items():
            team = char_info.get('team', '')
            logging.debug(f"Character {char_name} has team {team}")  # Debugging line
            if team and team != 0:  # Ensure team is not zero
                team_numbers.add(team)
    team_numbers = sorted(team_numbers)

    logging.debug(f"Autocomplete teams: {team_numbers}")  # Debugging line

    if current is None:
        current = ""
    suggestions = [f"Team {str(team)}" for team in team_numbers if f"Team {str(team)}".startswith(current)]
    logging.debug(f"Suggestions: {suggestions}")  # Debugging line
    await interaction.response.send_autocomplete(suggestions[:25])

######### ROLLING ##############

class RollView(View):
    def __init__(self, interaction: nextcord.Interaction, count: int, size: int, modifier: int, rolls: list, total: int, hover_text: str, advantage=False, disadvantage=False):
        super().__init__(timeout=180)
        self.interaction = interaction
        self.count = count
        self.size = size
        self.modifier = modifier
        self.rolls = rolls
        self.total = total
        self.hover_text = hover_text
        self.advantage = advantage
        self.disadvantage = disadvantage

        if size == 20:
            self.add_item(nextcord.ui.Button(label="Advantage", style=nextcord.ButtonStyle.success, custom_id="advantage"))
            self.add_item(nextcord.ui.Button(label="Disadvantage", style=nextcord.ButtonStyle.danger, custom_id="disadvantage"))
        
        self.add_item(nextcord.ui.Button(label="Reroll", style=nextcord.ButtonStyle.gray, custom_id="reroll"))
        self.add_item(nextcord.ui.Button(label="Reroll 1s", style=nextcord.ButtonStyle.gray, custom_id="reroll_1s"))
        self.add_item(nextcord.ui.Button(label="Reroll 1s and 2s", style=nextcord.ButtonStyle.gray, custom_id="reroll_1s_2s"))

    async def disable_buttons(self):
        for child in self.children:
            child.disabled = True
        await self.interaction.edit_original_message(view=self)

    async def interaction_check(self, interaction: nextcord.Interaction):
        return interaction.user == self.interaction.user

    async def reroll_logic(self, interaction: nextcord.Interaction, reroll_criteria):
        if reroll_criteria == 'reroll':
            new_rolls = [sys_random.randint(1, self.size) for _ in range(self.count)]
        else:
            new_rolls = [
                sys_random.randint(1, self.size) if (reroll_criteria == 'reroll_1s' and roll == 1) or (reroll_criteria == 'reroll_1s_2s' and roll in [1, 2]) else roll
                for roll in self.rolls
            ]
        
        new_total = sum(new_rolls) + self.modifier
        new_hover_text = f"{' + '.join(map(str, new_rolls))} + {self.modifier} = {new_total}"
        
        if reroll_criteria != 'reroll':
            changes = " + ".join(
                f"**{sys_random.randint(1, self.size)}**" if (reroll_criteria == 'reroll_1s' and roll == 1) or (reroll_criteria == 'reroll_1s_2s' and roll in [1, 2]) else str(roll)
                for roll in self.rolls
            )
            new_hover_text = f"{changes} = {new_total}"
        
        await self.update_embed(interaction, new_total, "Reroll", new_hover_text)
        await self.disable_buttons()

    @nextcord.ui.button(label="Advantage", style=nextcord.ButtonStyle.success)
    async def advantage(self, button: Button, interaction: nextcord.Interaction):
        if interaction.user != self.interaction.user:
            return
        rolls_1 = [sys_random.randint(1, self.size) for _ in range(self.count)]
        rolls_2 = [sys_random.randint(1, self.size) for _ in range(self.count)]
        total_1 = sum(rolls_1) + self.modifier
        total_2 = sum(rolls_2) + self.modifier
        final_total = max(total_1, total_2)
        hover_text = f"Roll 1: {' + '.join(map(str, rolls_1))} + {self.modifier} = {total_1} | Roll 2: {' + '.join(map(str, rolls_2))} + {self.modifier} = {total_2}"
        await self.update_embed(interaction, final_total, "Advantage Reroll", hover_text)
        await self.disable_buttons()

    @nextcord.ui.button(label="Disadvantage", style=nextcord.ButtonStyle.danger)
    async def disadvantage(self, button: Button, interaction: nextcord.Interaction):
        if interaction.user != self.interaction.user:
            return
        rolls_1 = [sys_random.randint(1, self.size) for _ in range(self.count)]
        rolls_2 = [sys_random.randint(1, self.size) for _ in range(self.count)]
        total_1 = sum(rolls_1) + self.modifier
        total_2 = sum(rolls_2) + self.modifier
        final_total = min(total_1, total_2)
        hover_text = f"Roll 1: {' + '.join(map(str, rolls_1))} + {self.modifier} = {total_1} | Roll 2: {' + '.join(map(str, rolls_2))} + {self.modifier} = {total_2}"
        await self.update_embed(interaction, final_total, "Disadvantage Reroll", hover_text)
        await self.disable_buttons()

    @nextcord.ui.button(label="Reroll", style=nextcord.ButtonStyle.gray)
    async def reroll(self, button: Button, interaction: nextcord.Interaction):
        await self.reroll_logic(interaction, 'reroll')

    @nextcord.ui.button(label="Reroll 1s", style=nextcord.ButtonStyle.gray)
    async def reroll_1s(self, button: Button, interaction: nextcord.Interaction):
        await self.reroll_logic(interaction, 'reroll_1s')

    @nextcord.ui.button(label="Reroll 1s and 2s", style=nextcord.ButtonStyle.gray)
    async def reroll_1s_2s(self, button: Button, interaction: nextcord.Interaction):
        await self.reroll_logic(interaction, 'reroll_1s_2s')

    async def update_embed(self, interaction: nextcord.Interaction, final_total: int, title: str, hover_text: str):
        embed = interaction.message.embeds[0]
        embed.title = f"🎲 {title}"
        embed.description = f"Result: {self.hover_text} = {self.total} | {hover_text} = {final_total}"
        embed.set_footer(text=hover_text)
        await interaction.edit_original_message(embed=embed)

@bot.slash_command(description="Roll dice with modifiers")
async def roll(interaction: nextcord.Interaction, count: int, size: int, modifier: int, description: str = None):
    rolls = [sys_random.randint(1, size) for _ in range(count)]
    total = sum(rolls) + modifier
    dice_expression = f"{count}d{size}"
    natural_twenty = True if size == 20 and 20 in rolls else False
    if modifier != 0:
        dice_expression += f"{'+' if modifier > 0 else ''}{modifier}"
    
    result_text = " + ".join(map(str, rolls)) + (f" + {modifier}" if modifier != 0 else "")
    hover_text = f"{result_text} = {total}"
    description_text = f"\n\n**{description}**" if description else ""
    
    embed = nextcord.Embed(
        title=f"🎲 Rolling **{dice_expression}**",
        description=f"Result: {result_text} = {total}{description_text}"
    )
    embed.set_footer(text=hover_text)

    view = RollView(interaction, count, size, modifier, rolls, total, result_text)
    await interaction.response.send_message(embed=embed, view=view)
    
    if natural_twenty:
        confetti_message = f"|| 🎉 || ***Nat 20!!!*** :dimmadab: || 🎉 ||"
        await interaction.followup.send(confetti_message)





# Set BOT_TOKEN in your environment before running this locally.
bot.run(os.getenv("BOT_TOKEN", ""))
