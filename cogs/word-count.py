import nextcord
from nextcord.ext import commands


# If this decorator exists elsewhere, import it instead
# from your_utils import channel_blacklist

def channel_blacklist(func):
    async def wrapper(*args, **kwargs):
        return await func(*args, **kwargs)
    return wrapper


class WordCount(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    EMBED_COLOR = 0xFF0000

    @staticmethod
    def count_words(text: str) -> int:
        return len([word for word in (text or "").split() if word.strip()])

    @classmethod
    def count_message_words(cls, message: nextcord.Message) -> int:
        total = cls.count_words(message.content)
        for embed in message.embeds:
            total += cls.count_words(embed.title or "")
            total += cls.count_words(embed.description or "")
            if embed.author:
                total += cls.count_words(embed.author.name or "")
            if embed.footer:
                total += cls.count_words(embed.footer.text or "")
            for field in embed.fields:
                total += cls.count_words(field.name or "")
                total += cls.count_words(field.value or "")
        return total

    @nextcord.slash_command(
        name="wordcount",
        description="Count the total words in the current thread"
    )
    @channel_blacklist
    async def wordcount(self, interaction: nextcord.Interaction):
        try:
            channel = interaction.channel

            if channel.type in (
                nextcord.ChannelType.public_thread,
                nextcord.ChannelType.private_thread
            ):
                thread = channel
                print(f"Command invoked in thread ID: {thread.id}")

                total_words = 0

                async for message in thread.history(limit=None):
                    total_words += self.count_message_words(message)

                embed = nextcord.Embed(
                    description=f"This thread's Total Word Count is **{total_words}** words!",
                    color=self.EMBED_COLOR
                )

                await interaction.response.send_message(embed=embed)

            else:
                await interaction.response.send_message(
                    "*This command must be run in a thread, sorry!*",
                    ephemeral=True
                )

        except Exception as e:
            await interaction.response.send_message(
                f"An error occurred: {e}",
                ephemeral=True
            )


def setup(bot):
    bot.add_cog(WordCount(bot))
