import asyncio
import os
import random
import subprocess
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from urllib.error import URLError
from urllib.request import Request, urlopen

import mafic
import nextcord
from nextcord import Interaction, SlashOption
from nextcord.ext import commands


STREAM_COLOR = 0xC0392B
LAVALINK_PASSWORD = "controlbot-local"
LAVALINK_HOST = "127.0.0.1"
LAVALINK_PORT = 2333
LAVALINK_DIR = Path(r"C:\Control Bot\lavalink")
LAVALINK_JAR = LAVALINK_DIR / "Lavalink.jar"
LAVALINK_STDOUT_LOG = Path(r"C:\Control Bot\runtime\lavalink-stdout.log")
LAVALINK_STDERR_LOG = Path(r"C:\Control Bot\runtime\lavalink-stderr.log")
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass
class QueueItem:
    track: mafic.Track
    requested_by_id: int
    loop: bool = False


def find_java_executable() -> Optional[str]:
    java_home = os.getenv("JAVA_HOME", "").strip()
    if java_home:
        candidate = Path(java_home) / "bin" / "java.exe"
        if candidate.exists():
            return str(candidate)

    candidates = [
        Path(r"C:\Program Files\Eclipse Adoptium"),
        Path(r"C:\Program Files\Microsoft"),
        Path(r"C:\Program Files\Java"),
    ]
    for base in candidates:
        if not base.exists():
            continue
        for java_path in sorted(base.rglob("java.exe"), reverse=True):
            return str(java_path)
    return None


def lavalink_is_ready() -> bool:
    request = Request(
        f"http://{LAVALINK_HOST}:{LAVALINK_PORT}/v4/info",
        headers={"Authorization": LAVALINK_PASSWORD},
    )
    try:
        with urlopen(request, timeout=2) as response:
            return response.status == 200
    except (OSError, URLError):
        return False


class StreamCog(commands.Cog):
    IDLE_DISCONNECT_SECONDS = 300

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.node_pool = mafic.NodePool(bot)
        self.queues: dict[int, deque[QueueItem]] = {}
        self.text_channels: dict[int, int] = {}
        self.voice_channels: dict[int, int] = {}
        self.current_loop_items: dict[int, QueueItem] = {}
        self.suppressed_loop_start_embeds: set[int] = set()
        self.idle_disconnect_tasks: dict[int, asyncio.Task] = {}
        self.startup_lock = asyncio.Lock()
        self.startup_complete = False
        self.lavalink_process: Optional[subprocess.Popen] = None

    def get_queue(self, guild_id: int) -> deque[QueueItem]:
        return self.queues.setdefault(guild_id, deque())

    async def get_target_voice_channel(
        self, interaction: Interaction
    ) -> Optional[nextcord.VoiceChannel | nextcord.StageChannel]:
        user = interaction.user
        if not isinstance(user, nextcord.Member):
            guild = interaction.guild
            if guild is None:
                return None
            try:
                user = await guild.fetch_member(interaction.user.id)
            except Exception:
                return None
        voice_state = getattr(user, "voice", None)
        return getattr(voice_state, "channel", None)

    def build_now_playing_embed(
        self,
        track: mafic.Track,
        voice_channel: nextcord.abc.GuildChannel,
        *,
        queued_remaining: int,
        looping: bool,
    ) -> nextcord.Embed:
        description = f"Now playing **{track.title}**"
        if track.author:
            description += f"\nUploader: {track.author}"
        description += f"\nVoice Channel: {voice_channel.mention}"
        description += f"\nLoop: {'On' if looping else 'Off'}"
        if queued_remaining:
            description += f"\nQueue Remaining: {queued_remaining}"

        embed = nextcord.Embed(
            title="Playback Started",
            description=description,
            color=STREAM_COLOR,
        )
        if track.artwork_url:
            embed.set_thumbnail(url=track.artwork_url)
        return embed

    def build_queue_embed(self, guild_id: int, player: Optional[mafic.Player]) -> nextcord.Embed:
        queue = self.get_queue(guild_id)
        lines: list[str] = []

        current = player.current if player is not None else None
        if current is not None:
            lines.append(f"**Now Playing:** {current.title}")
            lines.append(
                f"**Loop:** {'On' if guild_id in self.current_loop_items else 'Off'}"
            )
            lines.append(f"**Paused:** {'Yes' if getattr(player, 'paused', False) else 'No'}")

        if queue:
            if lines:
                lines.append("")
            lines.append("**Queued Tracks:**")
            for index, item in enumerate(queue, start=1):
                suffix = " `LOOP`" if item.loop else ""
                lines.append(f"`{index}.` {item.track.title}{suffix}")
        elif current is None:
            lines.append("No songs are currently queued.")

        embed = nextcord.Embed(
            title="Voice Queue",
            description="\n".join(lines),
            color=STREAM_COLOR,
        )
        thumbnail = ""
        if current is not None and current.artwork_url:
            thumbnail = current.artwork_url
        elif queue and queue[0].track.artwork_url:
            thumbnail = queue[0].track.artwork_url
        if thumbnail:
            embed.set_thumbnail(url=thumbnail)
        return embed

    def extract_primary_track(self, result: list[mafic.Track] | mafic.Playlist | None) -> Optional[mafic.Track]:
        if result is None:
            return None
        if isinstance(result, mafic.Playlist):
            if (
                result.selected_track is not None
                and isinstance(result.selected_track, int)
                and 0 <= result.selected_track < len(result.tracks)
            ):
                return result.tracks[result.selected_track]
            return result.tracks[0] if result.tracks else None
        return result[0] if result else None

    def get_player(self, guild: nextcord.Guild) -> Optional[mafic.Player]:
        return guild.voice_client if isinstance(guild.voice_client, mafic.Player) else None

    def cancel_idle_disconnect(self, guild_id: int) -> None:
        task = self.idle_disconnect_tasks.pop(guild_id, None)
        if task is not None and not task.done():
            task.cancel()

    async def self_deafen_player(self, guild: nextcord.Guild) -> None:
        me = guild.me or guild.get_member(self.bot.user.id if self.bot.user else 0)
        if me is None and self.bot.user is not None:
            try:
                me = await guild.fetch_member(self.bot.user.id)
            except Exception:
                me = None
        if me is None:
            return
        try:
            await me.edit(deafen=True)
        except Exception:
            pass

    async def disconnect_for_idle(self, guild_id: int) -> None:
        try:
            await asyncio.sleep(self.IDLE_DISCONNECT_SECONDS)
            guild = self.bot.get_guild(guild_id)
            if guild is None:
                return
            player = self.get_player(guild)
            if player is None or not player.is_connected():
                return
            if player.current is not None or self.get_queue(guild_id):
                return
            self.current_loop_items.pop(guild_id, None)
            self.text_channels.pop(guild_id, None)
            self.voice_channels.pop(guild_id, None)
            try:
                await player.disconnect(force=True)
            except Exception:
                pass
            self.queues.pop(guild_id, None)
        except asyncio.CancelledError:
            raise
        finally:
            current_task = self.idle_disconnect_tasks.get(guild_id)
            if current_task is asyncio.current_task():
                self.idle_disconnect_tasks.pop(guild_id, None)

    def schedule_idle_disconnect(self, guild_id: int) -> None:
        self.cancel_idle_disconnect(guild_id)
        self.idle_disconnect_tasks[guild_id] = asyncio.create_task(
            self.disconnect_for_idle(guild_id)
        )

    async def fetch_track_from_url(self, url: str) -> mafic.Track:
        node = self.node_pool.get_random_node()
        result = await node.fetch_tracks(url.strip(), search_type="ytsearch")
        track = self.extract_primary_track(result)
        if track is None:
            raise ValueError("I couldn't find a playable track for that URL.")
        return track

    async def enqueue_track(
        self,
        guild: nextcord.Guild,
        *,
        requester_id: int,
        text_channel_id: int,
        voice_channel: nextcord.VoiceChannel | nextcord.StageChannel,
        url: str,
        loop: bool,
    ) -> str:
        track = await self.fetch_track_from_url(url)
        player = await self.get_or_connect_player(guild, voice_channel)
        await self.ensure_stage_speaker(guild, voice_channel)
        await self.self_deafen_player(guild)

        guild_id = guild.id
        self.cancel_idle_disconnect(guild_id)
        queue = self.get_queue(guild_id)
        queue.append(QueueItem(track=track, requested_by_id=requester_id, loop=loop))
        self.text_channels[guild_id] = text_channel_id
        self.voice_channels[guild_id] = voice_channel.id

        if player.current is None:
            await self.play_next_for_player(player)
            return f"{'Queued looping' if loop else 'Queued'} **{track.title}** in {voice_channel.mention}."

        return f"{'Queued looping' if loop else 'Queued'} **{track.title}** at position `{len(queue)}`."

    async def toggle_current_loop(self, guild: nextcord.Guild, requester_id: int) -> str:
        guild_id = guild.id
        player = self.get_player(guild)
        if player is None or not player.is_connected():
            raise ValueError("I'm not connected to a voice channel right now.")
        current = player.current
        if current is None:
            raise ValueError("Nothing is currently playing to loop.")
        if guild_id in self.current_loop_items:
            self.current_loop_items.pop(guild_id, None)
            return f"Looping disabled for **{current.title}**."
        self.current_loop_items[guild_id] = QueueItem(track=current, requested_by_id=requester_id, loop=True)
        return f"Looping enabled for **{current.title}**."

    async def toggle_pause(self, guild: nextcord.Guild) -> str:
        player = self.get_player(guild)
        if player is None or not player.is_connected():
            raise ValueError("I'm not connected to a voice channel right now.")
        current = player.current
        if current is None:
            raise ValueError("Nothing is currently playing.")
        paused = bool(getattr(player, "paused", False))
        await player.pause(not paused)
        return f"{'Paused' if not paused else 'Resumed'} **{current.title}**."

    def shuffle_queue(self, guild: nextcord.Guild) -> str:
        queue = self.get_queue(guild.id)
        if len(queue) < 2:
            raise ValueError("You need at least two queued songs to shuffle the queue.")
        shuffled = list(queue)
        random.shuffle(shuffled)
        queue.clear()
        queue.extend(shuffled)
        return "Shuffled the queued songs."

    async def skip_current(self, guild: nextcord.Guild) -> str:
        player = self.get_player(guild)
        if player is None or not player.is_connected():
            raise ValueError("I'm not connected to a voice channel right now.")
        current = player.current
        if current is None:
            raise ValueError("Nothing is currently playing.")
        self.current_loop_items.pop(guild.id, None)
        await player.stop()
        return f"Skipped **{current.title}**."

    async def stop_playback(self, guild: nextcord.Guild) -> str:
        player = self.get_player(guild)
        if player is None or not player.is_connected():
            raise ValueError("I'm not connected to a voice channel right now.")
        guild_id = guild.id
        self.cancel_idle_disconnect(guild_id)
        self.get_queue(guild_id).clear()
        self.current_loop_items.pop(guild_id, None)
        self.text_channels.pop(guild_id, None)
        self.voice_channels.pop(guild_id, None)
        try:
            await player.stop()
        except Exception:
            pass
        await player.disconnect(force=True)
        self.queues.pop(guild_id, None)
        return "Stopped playback, cleared the queue, and left voice chat."

    async def start_local_lavalink(self):
        if lavalink_is_ready():
            return

        java_executable = find_java_executable()
        if not java_executable:
            raise RuntimeError("Java 17+ is not installed or could not be found.")
        if not LAVALINK_JAR.exists():
            raise RuntimeError(f"Lavalink.jar is missing at {LAVALINK_JAR}.")

        LAVALINK_STDOUT_LOG.parent.mkdir(parents=True, exist_ok=True)
        stdout_handle = open(LAVALINK_STDOUT_LOG, "a", encoding="utf-8")
        stderr_handle = open(LAVALINK_STDERR_LOG, "a", encoding="utf-8")
        self.lavalink_process = subprocess.Popen(
            [java_executable, "-jar", str(LAVALINK_JAR.name)],
            cwd=str(LAVALINK_DIR),
            stdout=stdout_handle,
            stderr=stderr_handle,
            creationflags=CREATE_NO_WINDOW,
        )

        for _ in range(60):
            if lavalink_is_ready():
                return
            if self.lavalink_process.poll() is not None:
                raise RuntimeError(
                    f"Local Lavalink exited early with code {self.lavalink_process.returncode}."
                )
            await asyncio.sleep(1)

        raise RuntimeError("Local Lavalink did not become ready in time.")

    async def ensure_lavalink_node(self):
        async with self.startup_lock:
            if self.startup_complete and mafic.NodePool.nodes:
                return

            await self.start_local_lavalink()
            if not mafic.NodePool.nodes:
                await self.node_pool.create_node(
                    host=LAVALINK_HOST,
                    port=LAVALINK_PORT,
                    label="local",
                    password=LAVALINK_PASSWORD,
                )
            self.startup_complete = True

    async def get_or_connect_player(
        self,
        guild: nextcord.Guild,
        voice_channel: nextcord.VoiceChannel | nextcord.StageChannel,
    ) -> mafic.Player:
        existing = guild.voice_client
        if isinstance(existing, mafic.Player):
            if existing.channel and existing.channel.id != voice_channel.id:
                self.cancel_idle_disconnect(guild.id)
                await existing.disconnect(force=True)
            else:
                await self.self_deafen_player(guild)
                return existing

        player = await voice_channel.connect(cls=mafic.Player)
        await self.self_deafen_player(guild)
        return player

    async def ensure_stage_speaker(
        self,
        guild: nextcord.Guild,
        voice_channel: nextcord.VoiceChannel | nextcord.StageChannel,
    ):
        if not isinstance(voice_channel, nextcord.StageChannel):
            return

        me = guild.me or guild.get_member(self.bot.user.id if self.bot.user else 0)
        if me is None:
            try:
                me = await guild.fetch_member(self.bot.user.id) if self.bot.user else None
            except Exception:
                me = None

        if me is None:
            return

        try:
            await me.edit(suppress=False)
            return
        except Exception:
            pass

        try:
            await me.request_to_speak()
        except Exception:
            pass

    async def play_next_for_player(self, player: mafic.Player):
        guild_id = player.guild.id
        self.cancel_idle_disconnect(guild_id)
        if player.current is not None:
            return

        queue = self.get_queue(guild_id)
        if not queue:
            self.schedule_idle_disconnect(guild_id)
            return

        item = queue.popleft()
        if item.loop:
            self.current_loop_items[guild_id] = item
        else:
            self.current_loop_items.pop(guild_id, None)
        await player.play(item.track)

    @commands.Cog.listener()
    async def on_ready(self):
        try:
            await self.ensure_lavalink_node()
        except Exception as exc:
            print(f"Failed to initialize Lavalink: {exc}")

    @commands.Cog.listener()
    async def on_track_start(self, event: mafic.TrackStartEvent[mafic.Player]):
        player = event.player
        guild = player.guild
        guild_id = guild.id
        self.cancel_idle_disconnect(guild_id)
        if guild_id in self.suppressed_loop_start_embeds:
            self.suppressed_loop_start_embeds.discard(guild_id)
            return
        text_channel_id = self.text_channels.get(guild_id)
        voice_channel = player.channel
        if text_channel_id is None or voice_channel is None:
            return

        channel = guild.get_channel(text_channel_id)
        if channel is None:
            try:
                channel = await guild.fetch_channel(text_channel_id)
            except Exception:
                channel = None
        if channel is None:
            return

        try:
            await channel.send(
                embed=self.build_now_playing_embed(
                    event.track,
                    voice_channel,
                    queued_remaining=len(self.get_queue(guild_id)),
                    looping=guild_id in self.current_loop_items,
                )
            )
        except Exception:
            pass

    @commands.Cog.listener()
    async def on_track_end(self, event: mafic.TrackEndEvent[mafic.Player]):
        guild_id = event.player.guild.id
        loop_item = self.current_loop_items.get(guild_id)
        if event.reason is mafic.EndReason.FINISHED and loop_item is not None:
            self.cancel_idle_disconnect(guild_id)
            self.suppressed_loop_start_embeds.add(guild_id)
            await event.player.play(loop_item.track)
            return

        if event.reason in (mafic.EndReason.FINISHED, mafic.EndReason.LOAD_FAILED):
            await self.play_next_for_player(event.player)
            return

        if event.reason is mafic.EndReason.STOPPED and self.get_queue(guild_id):
            await self.play_next_for_player(event.player)
            return

        if event.player.current is None and not self.get_queue(guild_id):
            self.schedule_idle_disconnect(guild_id)

    @commands.Cog.listener()
    async def on_track_exception(self, event: mafic.TrackExceptionEvent[mafic.Player]):
        guild = event.player.guild
        channel_id = self.text_channels.get(guild.id)
        if channel_id:
            channel = guild.get_channel(channel_id)
            if channel is None:
                try:
                    channel = await guild.fetch_channel(channel_id)
                except Exception:
                    channel = None
            if channel is not None:
                try:
                    await channel.send(
                        f"Playback failed for **{event.track.title}**. Skipping to the next track."
                    )
                except Exception:
                    pass
        await self.play_next_for_player(event.player)

    @commands.Cog.listener()
    async def on_message(self, message: nextcord.Message):
        if message.author.bot or message.guild is None:
            return

        content = str(message.content or "").strip()
        if not content.startswith("?"):
            return

        body = content[1:].strip()
        if not body:
            return

        command, _, remainder = body.partition(" ")
        action = command.strip().lower()
        argument = remainder.strip()
        if action not in {"play", "loop", "pause", "shuffle", "skip", "stop", "view"}:
            return

        await self.ensure_lavalink_node()
        guild = message.guild
        player = self.get_player(guild)

        try:
            if action == "view":
                await message.channel.send(embed=self.build_queue_embed(guild.id, player))
                return

            member = message.author if isinstance(message.author, nextcord.Member) else None
            if member is None:
                return

            if action == "play":
                if not argument:
                    await message.channel.send("Provide a YouTube URL when using `?play`.")
                    return
                voice_channel = getattr(getattr(member, "voice", None), "channel", None)
                if voice_channel is None:
                    await message.channel.send("Join a voice channel first, then try again.")
                    return
                response = await self.enqueue_track(
                    guild,
                    requester_id=member.id,
                    text_channel_id=message.channel.id,
                    voice_channel=voice_channel,
                    url=argument,
                    loop=False,
                )
                await message.channel.send(response)
                return

            if action == "loop" and argument:
                voice_channel = getattr(getattr(member, "voice", None), "channel", None)
                if voice_channel is None:
                    await message.channel.send("Join a voice channel first, then try again.")
                    return
                response = await self.enqueue_track(
                    guild,
                    requester_id=member.id,
                    text_channel_id=message.channel.id,
                    voice_channel=voice_channel,
                    url=argument,
                    loop=True,
                )
                await message.channel.send(response)
                return

            if action == "loop":
                await message.channel.send(await self.toggle_current_loop(guild, member.id))
                return

            if action == "pause":
                await message.channel.send(await self.toggle_pause(guild))
                return

            if action == "shuffle":
                await message.channel.send(self.shuffle_queue(guild))
                return

            if action == "skip":
                await message.channel.send(await self.skip_current(guild))
                return

            if action == "stop":
                await message.channel.send(await self.stop_playback(guild))
                return
        except Exception as exc:
            await message.channel.send(str(exc))
            return

    @nextcord.slash_command(
        name="stream",
        description="Manage voice playback, queue, looping, pausing, and shuffle for YouTube tracks.",
    )
    async def stream(
        self,
        interaction: Interaction,
        action: str = SlashOption(
            name="action",
            description="Choose whether to play, loop, pause, shuffle, skip, stop, or view the queue.",
            required=True,
            choices={
                "Play - queue or start a song": "play",
                "Loop - repeat current or submitted song": "loop",
                "Pause - pause or resume playback": "pause",
                "Shuffle - randomize the queued songs": "shuffle",
                "Skip - move to the next song": "skip",
                "Stop - clear queue and leave voice": "stop",
                "View - show current queue": "view",
            },
        ),
        url: Optional[str] = SlashOption(
            name="url",
            description="Optional YouTube URL. Use with Play to queue normally, or with Loop to queue that song on repeat.",
            required=False,
        ),
    ):
        if interaction.guild is None:
            await interaction.response.send_message(
                "This command can only be used in a server.",
                ephemeral=True,
            )
            return

        await self.ensure_lavalink_node()

        guild = interaction.guild
        guild_id = guild.id
        player = self.get_player(guild)

        if action == "view":
            await interaction.response.send_message(
                embed=self.build_queue_embed(guild_id, player),
                ephemeral=True,
            )
            return

        if action == "play" and not url:
            await interaction.response.send_message(
                "Provide a YouTube URL when using `play`.",
                ephemeral=True,
            )
            return

        if action in {"play", "loop"} and url:
            voice_channel = await self.get_target_voice_channel(interaction)
            if voice_channel is None:
                await interaction.response.send_message(
                    "Join a voice channel first, then try again.",
                    ephemeral=True,
                )
                return

            await interaction.response.defer(ephemeral=True)

            try:
                response = await self.enqueue_track(
                    guild,
                    requester_id=interaction.user.id,
                    text_channel_id=interaction.channel_id,
                    voice_channel=voice_channel,
                    url=url,
                    loop=(action == "loop"),
                )
            except Exception as exc:
                await interaction.followup.send(
                    f"{exc}",
                    ephemeral=True,
                )
                return
            await interaction.followup.send(response, ephemeral=True)
            return

        if action == "loop":
            try:
                response = await self.toggle_current_loop(guild, interaction.user.id)
            except Exception as exc:
                await interaction.response.send_message(str(exc), ephemeral=True)
                return
            await interaction.response.send_message(response, ephemeral=True)
            return

        if action == "pause":
            try:
                response = await self.toggle_pause(guild)
            except Exception as exc:
                await interaction.response.send_message(str(exc), ephemeral=True)
                return
            await interaction.response.send_message(response, ephemeral=True)
            return

        if action == "shuffle":
            try:
                response = self.shuffle_queue(guild)
            except Exception as exc:
                await interaction.response.send_message(str(exc), ephemeral=True)
                return
            await interaction.response.send_message(response, ephemeral=True)
            return

        if action == "skip":
            try:
                response = await self.skip_current(guild)
            except Exception as exc:
                await interaction.response.send_message(str(exc), ephemeral=True)
                return
            await interaction.response.send_message(response, ephemeral=True)
            return

        if action == "stop":
            try:
                response = await self.stop_playback(guild)
            except Exception as exc:
                await interaction.response.send_message(str(exc), ephemeral=True)
                return
            await interaction.response.send_message(response, ephemeral=True)
            return


def setup(bot: commands.Bot):
    bot.add_cog(StreamCog(bot))
