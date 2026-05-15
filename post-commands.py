##########################################
############### POST EMBED ###############
##########################################



active_embed_requests = {}  # Store active embed requests to avoid multiple input

class EmbedPostView(View):
    def __init__(self, interaction, character_name, character_image, embed_color):
        super().__init__(timeout=300)  # 5 minutes timeout
        self.interaction = interaction
        self.character_name = character_name
        self.character_image = character_image
        self.embed_color = embed_color

    async def process_message(self, message):
        if message.author != self.interaction.user:
            return

        if message.content.lower() == "abort":
            await message.delete()
            await self.interaction.followup.send("Embed post canceled!", ephemeral=True)
            bot.remove_listener(self.process_message, "on_message")
            return

        color = COLOR_MAP.get(self.embed_color, Colour.orange())
        embed = Embed(description=message.content, color=color)

        webhook_url = await get_webhook_url(self.interaction.channel)
        if not webhook_url:
            webhook_url = await create_webhook(self.interaction.channel)

        webhook = nextcord.Webhook.from_url(webhook_url, session=bot.http._HTTPClient__session)
        await webhook.send(embed=embed, username=self.character_name, avatar_url=self.character_image)

        await message.delete()
        await self.interaction.delete_original_message()  # Delete the ephemeral message

        # Stop listening for user input
        bot.remove_listener(self.process_message, "on_message")

@bot.slash_command(name="embed-post", description="Create a custom embed as your character")
async def embed_post_command(
    interaction: Interaction,
    character: str = SlashOption(name="character", description="Select one of your characters", required=True, autocomplete=True),
    embed_color: str = SlashOption(name="embed-color", description="Set the color of the embed sidebar (persistent)", choices=list(COLOR_MAP.keys()), required=False)
):
    user_id = str(interaction.user.id)
    char_data = get_all_characters().get(user_id, {}).get(character, {})

    if not char_data:
        await interaction.response.send_message("Character not found.", ephemeral=True)
        return

    if embed_color:
        char_data["Embed Color"] = embed_color
        save_character_data(user_id, character, char_data)
    
    color = char_data.get("Embed Color", "orange")
    character_image = char_data.get("Image", "https://i.imgur.com/KYFgekZ.jpeg")

    await interaction.response.send_message(f"Please send the text you wish to include in the embed as {character}!", ephemeral=True)
    
    view = EmbedPostView(interaction, character, character_image, color)
    bot.add_view(view)
    bot.add_listener(view.process_message, "on_message")

async def get_webhook_url(channel):
    webhooks = await channel.webhooks()
    for webhook in webhooks:
        if webhook.name == "Embed Webhook":
            return webhook.url
    return None

async def create_webhook(channel):
    webhook = await channel.create_webhook(name="Embed Webhook")
    return webhook.url

@embed_post_command.on_autocomplete("character")
async def autocomplete_characters(interaction: Interaction, current: str):
    user_id = str(interaction.user.id)
    character_data = get_all_characters()
    characters = character_data.get(user_id, {})
    matching_characters = [char for char in characters if current.lower() in char.lower()]
    return matching_characters[:25]  # Return only the first 25 matches to avoid overwhelming Discord's limits



#########################################
############### EDIT POST ###############
#########################################

import json

WEBHOOK_FILE = "webhooks.json"

def load_webhook_data():
    if os.path.exists(WEBHOOK_FILE):
        with open(WEBHOOK_FILE, 'r') as file:
            return json.load(file)
    return {}

def save_webhook_data(data):
    with open(WEBHOOK_FILE, 'w') as file:
        json.dump(data, file, indent=4)

webhook_data = load_webhook_data()


@bot.event
async def on_message(message):
    if message.author == bot.user:
        return

    if message.content.startswith("!edit"):
        if not message.reference:
            await message.channel.send("You must reply to a message you sent with `/post` or `/post-embed` to use this command.", delete_after=10, ephemeral=True)
            return

        try:
            reference_message = await message.channel.fetch_message(message.reference.message_id)
        except Exception as e:
            await message.channel.send(f"Failed to fetch the referenced message: {e}", delete_after=10)
            return

        # Check if the referenced message is from a webhook
        webhook_id = reference_message.webhook_id or webhook_data.get(str(reference_message.id))
        if not webhook_id:
            await message.channel.send("You can only edit messages you sent with the bot using `/post` or `/post-embed`.", delete_after=10, ephemeral=True)
            return

        # Store webhook ID if not already stored
        webhook_data[str(reference_message.id)] = webhook_id
        save_webhook_data(webhook_data)

        # Get the character name from the original message
        character_name = reference_message.author.name
        character_data = get_all_characters()
        user_id = str(message.author.id)

        character = None
        for char_name, data in character_data.get(user_id, {}).items():
            if data["Character Name"] == character_name:
                character = char_name
                break

        if not character:
            await message.channel.send("You cannot edit posts belonging to another user!", delete_after=10, ephemeral=True)
            return

        # Extract new content from the edit command
        new_content = message.content[len("!edit"):].strip()

        # Get the webhook
        webhooks = await message.channel.webhooks()
        webhook = nextcord.utils.get(webhooks, id=webhook_id)
        if not webhook:
            await message.channel.send("Webhook not found. Cannot edit the message.", delete_after=10)
            return

        try:
            # Check if the message contains embeds
            if reference_message.embeds:
                embed = reference_message.embeds[0]
                embed.description = new_content  # Update the embed's description
                await webhook.edit_message(message_id=reference_message.id, embed=embed)
            else:
                await webhook.edit_message(message_id=reference_message.id, content=new_content)
            
            await message.delete()
        except Exception as e:
            await message.channel.send(f"Failed to edit the message: {e}", delete_after=10)
            return

    if message.content.startswith("!delete"):
        if not message.reference:
            await message.channel.send("You must reply to a message you sent with `/post` or `/post-embed` to use this command!", delete_after=10, ephemeral=True)
            return

        try:
            reference_message = await message.channel.fetch_message(message.reference.message_id)
        except Exception as e:
            await message.channel.send(f"Failed to fetch the referenced message: {e}", delete_after=10, ephemeral=True)
            return

        # Check if the referenced message is from a webhook
        webhook_id = reference_message.webhook_id or webhook_data.get(str(reference_message.id))
        if not webhook_id:
            await message.channel.send("You can only delete messages you sent with `/post` or `/post-embed` with this command!", delete_after=10, ephemeral=True)
            return

        # Store webhook ID if not already stored
        webhook_data[str(reference_message.id)] = webhook_id
        save_webhook_data(webhook_data)

        # Get the character name from the original message
        character_name = reference_message.author.name
        character_data = get_all_characters()
        user_id = str(message.author.id)

        character = None
        for char_name, data in character_data.get(user_id, {}).items():
            if data["Character Name"] == character_name:
                character = char_name
                break

        if not character:
            await message.channel.send("You cannot delete posts belonging to another character.", delete_after=10, ephemeral=True)
            return

        # Ask for confirmation
        await message.channel.send("Are you sure you want to delete this message? Reply with 'yes' to confirm.", delete_after=30, ephemeral=True)
        
        def check(m):
            return m.author == message.author and m.channel == message.channel

        try:
            confirmation = await bot.wait_for('message', check=check, timeout=30)
            if confirmation.content.lower() == "yes":
                # Get the webhook
                webhooks = await message.channel.webhooks()
                webhook = nextcord.utils.get(webhooks, id=webhook_id)
                if not webhook:
                    await message.channel.send("Webhook not found. Cannot delete the message.", delete_after=10)
                    return

                try:
                    await webhook.delete_message(reference_message.id)
                    await message.delete()
                    await confirmation.delete()
                except Exception as e:
                    await message.channel.send(f"Failed to delete the message: {e}", delete_after=10)
                    return
            else:
                await message.channel.send("Message deletion canceled.", delete_after=10, ephemeral=True)
                await confirmation.delete()
        except Exception as e:
            await message.channel.send("No response received. Message deletion canceled.", delete_after=10, ephemeral=True)
            return
