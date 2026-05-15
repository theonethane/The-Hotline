from __future__ import annotations

import nextcord
from nextcord.ext import commands


def _dawn_core_or_error(bot: commands.Bot, interaction: nextcord.Interaction):
    core = bot.get_cog("DawnTestbedCog")
    if core is None:
        return None
    return core


class _DawnActionCogBase(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def _get_core(self, interaction: nextcord.Interaction):
        core = _dawn_core_or_error(self.bot, interaction)
        if core is None:
            await interaction.response.send_message("The DAWN action core is not loaded.", ephemeral=True)
            return None
        return core


class DawnJumpCog(_DawnActionCogBase):
    @nextcord.slash_command(name="jump", description="Spend AP to use Jump.")
    async def jump(self, interaction: nextcord.Interaction):
        core = await self._get_core(interaction)
        if core is None:
            return
        await core.jump(interaction)


class DawnStrideCog(_DawnActionCogBase):
    @nextcord.slash_command(name="stride", description="Spend AP to use Stride.")
    async def stride(self, interaction: nextcord.Interaction):
        core = await self._get_core(interaction)
        if core is None:
            return
        await core.stride(interaction)


class DawnHideCog(_DawnActionCogBase):
    @nextcord.slash_command(name="hide", description="Spend AP to use Hide.")
    async def hide(self, interaction: nextcord.Interaction):
        core = await self._get_core(interaction)
        if core is None:
            return
        await core.hide(interaction)


class DawnShoveCog(_DawnActionCogBase):
    @nextcord.slash_command(name="shove", description="Spend AP to use Shove.")
    async def shove(self, interaction: nextcord.Interaction):
        core = await self._get_core(interaction)
        if core is None:
            return
        await core.shove(interaction)


class DawnInvestigateCog(_DawnActionCogBase):
    @nextcord.slash_command(name="investigate", description="Spend AP to use Investigate.")
    async def investigate(self, interaction: nextcord.Interaction):
        core = await self._get_core(interaction)
        if core is None:
            return
        await core.investigate(interaction)


class DawnInteractCog(_DawnActionCogBase):
    @nextcord.slash_command(name="interact", description="Spend AP to use Interact.")
    async def interact(self, interaction: nextcord.Interaction):
        core = await self._get_core(interaction)
        if core is None:
            return
        await core.interact(interaction)


class DawnImproviseCog(_DawnActionCogBase):
    @nextcord.slash_command(name="improvise", description="Spend AP to use Improvise.")
    async def improvise(self, interaction: nextcord.Interaction):
        core = await self._get_core(interaction)
        if core is None:
            return
        await core.improvise(interaction)


class DawnBreatheCog(_DawnActionCogBase):
    @nextcord.slash_command(name="breathe", description="Spend AP to use Breathe and gain Focus.")
    async def breathe(self, interaction: nextcord.Interaction):
        core = await self._get_core(interaction)
        if core is None:
            return
        await core.breathe(interaction)


class DawnBlockCog(_DawnActionCogBase):
    @nextcord.slash_command(name="block", description="Spend Focus to Block with Body.")
    async def block(self, interaction: nextcord.Interaction):
        core = await self._get_core(interaction)
        if core is None:
            return
        await core.block(interaction)


class DawnDodgeCog(_DawnActionCogBase):
    @nextcord.slash_command(name="dodge", description="Spend Focus to Dodge with Talent or Mind.")
    async def dodge(
        self,
        interaction: nextcord.Interaction,
        attribute: str = nextcord.SlashOption(required=True, choices={"Talent": "talent", "Mind": "mind"}),
    ):
        core = await self._get_core(interaction)
        if core is None:
            return
        await core.dodge(interaction, attribute)


class DawnClashCog(_DawnActionCogBase):
    @nextcord.slash_command(name="clash", description="Spend Focus to Clash with Spirit.")
    async def clash(self, interaction: nextcord.Interaction):
        core = await self._get_core(interaction)
        if core is None:
            return
        await core.clash(interaction)


class DawnPunishCog(_DawnActionCogBase):
    @nextcord.slash_command(name="punish", description="Spend Focus to Punish with Body or Talent.")
    async def punish(
        self,
        interaction: nextcord.Interaction,
        attribute: str = nextcord.SlashOption(required=True, choices={"Body": "body", "Talent": "talent"}),
    ):
        core = await self._get_core(interaction)
        if core is None:
            return
        await core.punish(interaction, attribute)


class DawnDuelCog(_DawnActionCogBase):
    @nextcord.slash_command(name="duel", description="Spend Influence to initiate a Duel.")
    async def duel(self, interaction: nextcord.Interaction):
        core = await self._get_core(interaction)
        if core is None:
            return
        await core.duel(interaction)


class DawnJabCog(_DawnActionCogBase):
    @nextcord.slash_command(name="jab", description="Use a technique-granted Jab action.")
    async def jab(
        self,
        interaction: nextcord.Interaction,
        source: str = nextcord.SlashOption(
            required=True,
            choices={
                "Skirmisher": "skirmisher",
                "Detective": "detective",
            },
        ),
    ):
        core = await self._get_core(interaction)
        if core is None:
            return
        await core.jab(interaction, source)


class DawnPrepCog(_DawnActionCogBase):
    @nextcord.slash_command(name="prep", description="Use a technique-granted Prepare action.")
    async def prep(self, interaction: nextcord.Interaction):
        core = await self._get_core(interaction)
        if core is None:
            return
        await core.prep(interaction)


class DawnCastCog(_DawnActionCogBase):
    @nextcord.slash_command(name="cast", description="Spend AP to Cast with Spirit.")
    async def cast(self, interaction: nextcord.Interaction):
        core = await self._get_core(interaction)
        if core is None:
            return
        await core.cast(interaction)


class DawnChargeCog(_DawnActionCogBase):
    @nextcord.slash_command(name="charge", description="Spend AP to Charge and gain Focus.")
    async def charge(self, interaction: nextcord.Interaction):
        core = await self._get_core(interaction)
        if core is None:
            return
        await core.charge(interaction)


class DawnSkirmishCog(_DawnActionCogBase):
    @nextcord.slash_command(name="skirmish", description="Spend AP to Skirmish with your acting DAWN character.")
    async def skirmish(
        self,
        interaction: nextcord.Interaction,
        attribute: str = nextcord.SlashOption(required=False, choices={"Body": "body", "Talent": "talent"}),
    ):
        core = await self._get_core(interaction)
        if core is None:
            return
        await core.skirmish(interaction, attribute)


class DawnFinisherCog(_DawnActionCogBase):
    @nextcord.slash_command(name="finisher", description="Spend AP to use a simple Finisher roll.")
    async def finisher(
        self,
        interaction: nextcord.Interaction,
        attribute: str = nextcord.SlashOption(required=True, choices={"Body": "body", "Talent": "talent", "Spirit": "spirit", "Mind": "mind"}),
        focus_spent: int = nextcord.SlashOption(required=False, min_value=0, max_value=30),
    ):
        core = await self._get_core(interaction)
        if core is None:
            return
        await core.finisher(interaction, attribute, focus_spent)


def setup(bot: commands.Bot):
    bot.add_cog(DawnJumpCog(bot))
    bot.add_cog(DawnStrideCog(bot))
    bot.add_cog(DawnHideCog(bot))
    bot.add_cog(DawnShoveCog(bot))
    bot.add_cog(DawnInvestigateCog(bot))
    bot.add_cog(DawnInteractCog(bot))
    bot.add_cog(DawnImproviseCog(bot))
    bot.add_cog(DawnBreatheCog(bot))
    bot.add_cog(DawnBlockCog(bot))
    bot.add_cog(DawnDodgeCog(bot))
    bot.add_cog(DawnClashCog(bot))
    bot.add_cog(DawnPunishCog(bot))
    bot.add_cog(DawnDuelCog(bot))
    bot.add_cog(DawnJabCog(bot))
    bot.add_cog(DawnPrepCog(bot))
    bot.add_cog(DawnCastCog(bot))
    bot.add_cog(DawnChargeCog(bot))
    bot.add_cog(DawnSkirmishCog(bot))
    bot.add_cog(DawnFinisherCog(bot))
