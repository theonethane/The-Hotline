import requests


IMGUR_CLIENT_ID = 'fb0d51d14669fdc'
IMGUR_CLIENT_SECRET = '2ba9cde747e24d5bb45955a2a03fca03fba65da1'
IMGUR_ACCESS_TOKEN ='6d005c9390ac57cc1697c9e853f55999a284bbea'
IMGUR_AUTHORIZATION_CODE = '6a8e5aa76380c863947450e32c48b4914d6545e9'
IMGUR_REFRESH_TOKEN = '5267a7b76f6bda534c2ba9beea3d0252bff42177'

CLIENT_ID = 'YOUR_CLIENT_ID'
CLIENT_SECRET = 'YOUR_CLIENT_SECRET'
AUTHORIZATION_CODE = IMGUR_AUTHORIZATION_CODE

url = "https://api.imgur.com/oauth2/token"
payload = {
    'client_id': IMGUR_CLIENT_ID,
    'client_secret': IMGUR_CLIENT_SECRET,
    'grant_type': 'authorization_code',
    'code': AUTHORIZATION_CODE
}

response = requests.post(url, data=payload)


tokens = response.json()

print("Access Token:", tokens['access_token'])
print("Refresh Token:", tokens['refresh_token'])










import nextcord
from nextcord.ext import commands
import os
import tempfile
from imgurpython import ImgurClient
import mimetypes

IMGUR_CLIENT_ID = 'fb0d51d14669fdc'
IMGUR_CLIENT_SECRET = '2ba9cde747e24d5bb45955a2a03fca03fba65da1'
IMGUR_ACCESS_TOKEN ='6d005c9390ac57cc1697c9e853f55999a284bbea'
IMGUR_AUTHORIZATION_CODE = '6a8e5aa76380c863947450e32c48b4914d6545e9'
IMGUR_REFRESH_TOKEN = '5267a7b76f6bda534c2ba9beea3d0252bff42177'


# Initialize the Imgur client
imgur_client = ImgurClient(IMGUR_CLIENT_ID, IMGUR_CLIENT_SECRET)
imgur_client.set_user_auth(IMGUR_ACCESS_TOKEN, IMGUR_REFRESH_TOKEN)

def upload_to_imgur(file_path):
    mime_type, _ = mimetypes.guess_type(file_path)
    print(f"Uploading file: {file_path} with MIME type: {mime_type}")

    try:
        response = imgur_client.upload_from_path(file_path, anon=False)
        print(f"Response: {response}")
        return response['link']
    except Exception as e:
        print(f"Failed to upload image to Imgur: {e}")
        raise Exception(f"Failed to upload image to Imgur: {e}")

intents = nextcord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    print(f'Logged in as {bot.user}')
    print(f'Bot is ready and connected to Discord!')

@bot.command(name='upload')
async def upload(ctx):
    try:
        print(f"Command !upload triggered by {ctx.author}")

        if len(ctx.message.attachments) == 0:
            await ctx.send("Please attach an image to upload.")
            print("No attachments found in the message.")
            return

        attachment = ctx.message.attachments[0]
        
        # Check if the attachment is an image
        if not attachment.content_type.startswith('image/'):
            await ctx.send("The attachment must be an image.")
            print("Attachment is not an image.")
            return

        # Create a temporary file to save the attachment
        with tempfile.NamedTemporaryFile(delete=False) as tmp_file:
            tmp_file_path = tmp_file.name
            await attachment.save(tmp_file_path)
            print(f"Attachment saved to temporary file: {tmp_file_path}")

        try:
            # Upload the image to Imgur
            imgur_url = upload_to_imgur(tmp_file_path)
            await ctx.send(f"Image uploaded successfully: {imgur_url}")
            print(f"Image uploaded successfully: {imgur_url}")
        except Exception as e:
            await ctx.send(f"Failed to upload image to Imgur: {e}")
            print(f"Failed to upload image to Imgur: {e}")
        finally:
            # Clean up the temporary file
            os.remove(tmp_file_path)
            print(f"Temporary file {tmp_file_path} deleted.")
    except Exception as e:
        await ctx.send(f"An error occurred: {e}")
        print(f"An error occurred: {e}")

bot.run('YOUR_BOT_TOKEN')
