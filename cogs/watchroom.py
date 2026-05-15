import asyncio
import json
import os
import re
import secrets
import time
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, urlparse

import nextcord
from aiohttp import web
from nextcord import Interaction, SlashOption
from nextcord.ext import commands


WATCHROOM_HOST = os.getenv("WATCHROOM_HOST", "0.0.0.0").strip() or "0.0.0.0"
WATCHROOM_PORT = int(os.getenv("WATCHROOM_PORT", "8787") or 8787)
WATCHROOM_BASE_URL = (
    os.getenv("WATCHROOM_BASE_URL", "https://watchroom.blurple-waffle.space").strip()
    or "https://watchroom.blurple-waffle.space"
)
WATCHROOM_STATE_PATH = Path(r"C:\Control Bot\runtime\watchrooms.json")
WATCHROOM_COLOR = 0x5865F2


def _now_ts() -> float:
    return float(time.time())


def _coerce_int(value, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return int(default)


def _extract_youtube_video_id(raw_url: str) -> str:
    text = str(raw_url or "").strip()
    if not text:
        return ""
    parsed = urlparse(text)
    host = (parsed.netloc or "").lower()
    path = parsed.path or ""
    if "youtu.be" in host:
        return path.strip("/").split("/", 1)[0].strip()
    if "youtube.com" in host or "www.youtube.com" in host or "m.youtube.com" in host:
        if path == "/watch":
            query = parse_qs(parsed.query or "")
            return str((query.get("v") or [""])[0]).strip()
        if path.startswith("/embed/"):
            return path.split("/embed/", 1)[1].split("/", 1)[0].strip()
        if path.startswith("/shorts/"):
            return path.split("/shorts/", 1)[1].split("/", 1)[0].strip()
    return ""


def _watchroom_page(room_id: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Watchroom {room_id}</title>
  <style>
    :root {{
      --bg: #0f1221;
      --panel: #171b2f;
      --panel-2: #202744;
      --text: #eef1ff;
      --muted: #a9b2d0;
      --accent: #5865f2;
      --accent-2: #7c87ff;
      --border: rgba(255,255,255,0.08);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: Inter, Segoe UI, Arial, sans-serif;
      background:
        radial-gradient(circle at top, rgba(88,101,242,0.20), transparent 35%),
        linear-gradient(180deg, #0d1020 0%, #0f1221 100%);
      color: var(--text);
      min-height: 100vh;
    }}
    .wrap {{
      width: min(1100px, calc(100vw - 32px));
      margin: 24px auto 40px;
    }}
    .hero {{
      background: linear-gradient(180deg, rgba(88,101,242,0.18), rgba(88,101,242,0.06));
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 20px 22px;
      margin-bottom: 18px;
      box-shadow: 0 20px 50px rgba(0,0,0,0.25);
    }}
    .eyebrow {{
      color: var(--accent-2);
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.12em;
      text-transform: uppercase;
      margin-bottom: 6px;
    }}
    h1 {{
      margin: 0;
      font-size: 32px;
      line-height: 1.1;
    }}
    .sub {{
      margin-top: 10px;
      color: var(--muted);
      font-size: 14px;
    }}
    .grid {{
      display: grid;
      grid-template-columns: 1fr 320px;
      gap: 18px;
    }}
    .panel {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 18px;
      overflow: hidden;
      box-shadow: 0 18px 44px rgba(0,0,0,0.20);
    }}
    .player-shell {{
      aspect-ratio: 16 / 9;
      background: #0a0d18;
      display: flex;
      align-items: center;
      justify-content: center;
    }}
    #player {{
      width: 100%;
      height: 100%;
    }}
    .empty {{
      padding: 28px;
      text-align: center;
      color: var(--muted);
      font-size: 15px;
    }}
    .side {{
      padding: 18px;
      background: linear-gradient(180deg, var(--panel), var(--panel-2));
    }}
    .stat {{
      padding: 12px 0;
      border-bottom: 1px solid var(--border);
    }}
    .stat:last-child {{ border-bottom: none; }}
    .label {{
      font-size: 11px;
      text-transform: uppercase;
      letter-spacing: 0.12em;
      color: var(--muted);
      margin-bottom: 5px;
      font-weight: 700;
    }}
    .value {{
      font-size: 16px;
      line-height: 1.35;
      word-break: break-word;
    }}
    .pill {{
      display: inline-block;
      padding: 4px 10px;
      border-radius: 999px;
      background: rgba(88,101,242,0.18);
      color: #dce0ff;
      font-size: 12px;
      font-weight: 700;
    }}
    .footer {{
      margin-top: 18px;
      color: var(--muted);
      font-size: 13px;
      text-align: center;
    }}
    @media (max-width: 900px) {{
      .grid {{
        grid-template-columns: 1fr;
      }}
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <section class="hero">
      <div class="eyebrow">Synced Watchroom</div>
      <h1 id="room-title">Loading room...</h1>
      <div class="sub">This page stays synced to the room state managed from Discord.</div>
    </section>
    <section class="grid">
      <div class="panel">
        <div class="player-shell">
          <div id="player"></div>
          <div id="empty-state" class="empty" style="display:none;">No video loaded yet. Use <strong>/watchroom</strong> in Discord to load one.</div>
        </div>
      </div>
      <aside class="panel side">
        <div class="stat">
          <div class="label">Room</div>
          <div class="value" id="room-id">{room_id}</div>
        </div>
        <div class="stat">
          <div class="label">Status</div>
          <div class="value"><span id="status-pill" class="pill">Loading...</span></div>
        </div>
        <div class="stat">
          <div class="label">Video</div>
          <div class="value" id="video-label">Waiting for video</div>
        </div>
        <div class="stat">
          <div class="label">Position</div>
          <div class="value" id="position-label">0:00</div>
        </div>
        <div class="stat">
          <div class="label">Updated</div>
          <div class="value" id="updated-label">-</div>
        </div>
      </aside>
    </section>
    <div class="footer">Leave this page open. It will auto-sync every couple of seconds.</div>
  </div>
  <script src="https://www.youtube.com/iframe_api"></script>
  <script>
    const roomId = {json.dumps(room_id)};
    let player = null;
    let playerReady = false;
    let currentVideoId = "";
    let latestState = null;

    function formatSeconds(value) {{
      const total = Math.max(0, Math.floor(Number(value || 0)));
      const minutes = Math.floor(total / 60);
      const seconds = total % 60;
      return `${{minutes}}:${{String(seconds).padStart(2, "0")}}`;
    }}

    function setStatus(text) {{
      document.getElementById("status-pill").textContent = text;
    }}

    function updateSidebar(state) {{
      document.getElementById("room-title").textContent = state.room_name || `Watchroom ${{roomId}}`;
      document.getElementById("video-label").textContent = state.video_url || "Waiting for video";
      const position = state.is_playing
        ? (Number(state.position_seconds || 0) + Math.max(0, (Date.now() / 1000) - Number(state.state_updated_at || 0)))
        : Number(state.position_seconds || 0);
      document.getElementById("position-label").textContent = formatSeconds(position);
      document.getElementById("updated-label").textContent = new Date(Number(state.state_updated_at || 0) * 1000).toLocaleString();
      setStatus(state.is_playing ? "Playing" : (state.video_id ? "Paused" : "Idle"));
    }}

    function showEmptyState(show) {{
      document.getElementById("empty-state").style.display = show ? "block" : "none";
      document.getElementById("player").style.display = show ? "none" : "block";
    }}

    function ensurePlayerVideo(state) {{
      if (!playerReady || !state.video_id) return;
      if (currentVideoId !== state.video_id) {{
        currentVideoId = state.video_id;
        if (state.is_playing) {{
          player.loadVideoById({{ videoId: state.video_id, startSeconds: Number(state.position_seconds || 0) }});
        }} else {{
          player.cueVideoById({{ videoId: state.video_id, startSeconds: Number(state.position_seconds || 0) }});
        }}
      }}
    }}

    function syncPlayback(state) {{
      if (!playerReady || !state.video_id) return;
      const targetTime = state.is_playing
        ? (Number(state.position_seconds || 0) + Math.max(0, (Date.now() / 1000) - Number(state.state_updated_at || 0)))
        : Number(state.position_seconds || 0);
      const currentTime = Number(player.getCurrentTime ? player.getCurrentTime() : 0);
      if (Math.abs(currentTime - targetTime) > 2.0) {{
        player.seekTo(targetTime, true);
      }}
      const playerState = player.getPlayerState ? player.getPlayerState() : -1;
      if (state.is_playing) {{
        if (playerState !== window.YT.PlayerState.PLAYING) {{
          player.playVideo();
        }}
      }} else {{
        if (playerState === window.YT.PlayerState.PLAYING || playerState === window.YT.PlayerState.BUFFERING) {{
          player.pauseVideo();
        }}
      }}
    }}

    async function fetchState() {{
      try {{
        const response = await fetch(`/watchroom-api/room/${{roomId}}`, {{ cache: "no-store" }});
        if (!response.ok) {{
          throw new Error(`HTTP ${{response.status}}`);
        }}
        const payload = await response.json();
        latestState = payload;
        updateSidebar(payload);
        if (!payload.video_id) {{
          currentVideoId = "";
          showEmptyState(true);
          return;
        }}
        showEmptyState(false);
        ensurePlayerVideo(payload);
        syncPlayback(payload);
      }} catch (error) {{
        setStatus("Offline");
      }}
    }}

    window.onYouTubeIframeAPIReady = function () {{
      player = new window.YT.Player("player", {{
        videoId: "",
        playerVars: {{
          autoplay: 0,
          controls: 1,
          rel: 0,
          modestbranding: 1
        }},
        events: {{
          onReady: function () {{
            playerReady = true;
            if (latestState) {{
              ensurePlayerVideo(latestState);
              syncPlayback(latestState);
            }}
          }}
        }}
      }});
    }};

    fetchState();
    setInterval(fetchState, 2000);
  </script>
</body>
</html>"""


class WatchroomCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.rooms: dict[str, dict] = {}
        self.guild_default_rooms: dict[str, str] = {}
        self.web_app: Optional[web.Application] = None
        self.web_runner: Optional[web.AppRunner] = None
        self.web_site: Optional[web.TCPSite] = None
        self.web_started = False
        self.web_lock = asyncio.Lock()
        self._load_state()

    def cog_unload(self):
        if self.web_runner is not None:
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    loop.create_task(self._shutdown_web_server())
            except Exception:
                pass

    def _load_state(self) -> None:
        try:
            raw = json.loads(WATCHROOM_STATE_PATH.read_text(encoding="utf-8"))
        except Exception:
            raw = {}
        self.rooms = {
            str(key): dict(value)
            for key, value in dict(raw.get("rooms", {}) or {}).items()
            if isinstance(value, dict)
        }
        self.guild_default_rooms = {
            str(key): str(value)
            for key, value in dict(raw.get("guild_default_rooms", {}) or {}).items()
            if str(value).strip()
        }

    def _save_state(self) -> None:
        WATCHROOM_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "rooms": self.rooms,
            "guild_default_rooms": self.guild_default_rooms,
        }
        WATCHROOM_STATE_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _room_link(self, room_id: str) -> str:
        return f"{WATCHROOM_BASE_URL.rstrip('/')}/watchroom/{room_id}"

    def _default_room_for_guild(self, guild_id: int) -> Optional[dict]:
        room_id = self.guild_default_rooms.get(str(guild_id), "")
        return self.rooms.get(room_id) if room_id else None

    def _resolve_room(self, guild_id: int, room_id: str = "") -> Optional[dict]:
        if room_id:
            room = self.rooms.get(str(room_id).strip())
            if room and _coerce_int(room.get("guild_id")) == int(guild_id):
                return room
            return None
        return self._default_room_for_guild(guild_id)

    def _sync_now_position(self, room: dict) -> float:
        position = float(room.get("position_seconds", 0) or 0)
        if bool(room.get("is_playing")):
            updated = float(room.get("state_updated_at", _now_ts()) or _now_ts())
            position += max(0.0, _now_ts() - updated)
        return position

    async def _handle_room_page(self, request: web.Request) -> web.Response:
        room_id = str(request.match_info.get("room_id", "")).strip()
        if not room_id or room_id not in self.rooms:
            raise web.HTTPNotFound(text="Watchroom not found.")
        return web.Response(text=_watchroom_page(room_id), content_type="text/html")

    async def _handle_room_state(self, request: web.Request) -> web.Response:
        room_id = str(request.match_info.get("room_id", "")).strip()
        room = self.rooms.get(room_id)
        if not room:
            raise web.HTTPNotFound(text="Watchroom not found.")
        payload = dict(room)
        payload["position_seconds"] = self._sync_now_position(room)
        return web.json_response(payload)

    async def _start_web_server(self) -> None:
        async with self.web_lock:
            if self.web_started:
                return
            app = web.Application()
            app.router.add_get("/watchroom/{room_id}", self._handle_room_page)
            app.router.add_get("/watchroom-api/room/{room_id}", self._handle_room_state)
            runner = web.AppRunner(app)
            await runner.setup()
            site = web.TCPSite(runner, WATCHROOM_HOST, WATCHROOM_PORT)
            await site.start()
            self.web_app = app
            self.web_runner = runner
            self.web_site = site
            self.web_started = True

    async def _shutdown_web_server(self) -> None:
        async with self.web_lock:
            if self.web_runner is not None:
                try:
                    await self.web_runner.cleanup()
                except Exception:
                    pass
            self.web_app = None
            self.web_runner = None
            self.web_site = None
            self.web_started = False

    def _build_room_embed(self, room: dict, *, title: str = "Watchroom") -> nextcord.Embed:
        link = self._room_link(str(room.get("room_id", "")).strip())
        position_text = self._format_seconds(self._sync_now_position(room))
        lines = [
            f"**Room ID:** `{room.get('room_id', '')}`",
            f"**Link:** {link}",
            f"**Status:** `{'Playing' if room.get('is_playing') else 'Paused' if room.get('video_id') else 'Idle'}`",
            f"**Position:** `{position_text}`",
        ]
        if str(room.get("video_url", "")).strip():
            lines.append(f"**Video:** {room.get('video_url')}")
        embed = nextcord.Embed(
            title=title,
            description="\n".join(lines),
            color=WATCHROOM_COLOR,
        )
        return embed

    def _format_seconds(self, seconds_value: float) -> str:
        total = max(0, int(seconds_value or 0))
        minutes = total // 60
        seconds = total % 60
        return f"{minutes}:{seconds:02d}"

    @commands.Cog.listener()
    async def on_ready(self):
        try:
            await self._start_web_server()
        except Exception as exc:
            print(f"Failed to start watchroom web server: {exc}")

    @nextcord.slash_command(
        name="watchroom",
        description="Create and control a synced browser watchroom for shared video viewing.",
    )
    async def watchroom(
        self,
        interaction: Interaction,
        action: str = SlashOption(
            name="action",
            description="Choose whether to create, play, pause, seek, check, or close a watchroom.",
            required=True,
            choices={
                "Create Room": "create",
                "Play / Load Video": "play",
                "Pause": "pause",
                "Seek": "seek",
                "Status": "status",
                "Close Room": "close",
            },
        ),
        url: Optional[str] = SlashOption(
            name="url",
            description="YouTube link to load into the room when using Play / Load Video.",
            required=False,
        ),
        seconds: Optional[int] = SlashOption(
            name="seconds",
            description="Seek position in seconds when using Seek.",
            required=False,
        ),
        room_id: Optional[str] = SlashOption(
            name="room_id",
            description="Optional room ID. If omitted, the current guild's default room is used.",
            required=False,
        ),
    ):
        if interaction.guild is None:
            await interaction.response.send_message("`/watchroom` can only be used in a server.", ephemeral=True)
            return

        await self._start_web_server()

        guild_id = interaction.guild.id
        normalized_action = str(action or "").strip().lower()
        requested_room_id = str(room_id or "").strip()

        if normalized_action == "create":
            room_token = secrets.token_urlsafe(6).replace("-", "").replace("_", "")[:8]
            room_name = f"{interaction.guild.name} Watchroom"
            room = {
                "room_id": room_token,
                "room_name": room_name,
                "guild_id": guild_id,
                "created_by": interaction.user.id,
                "created_at": _now_ts(),
                "state_updated_at": _now_ts(),
                "video_url": "",
                "video_id": "",
                "position_seconds": 0,
                "is_playing": False,
            }
            self.rooms[room_token] = room
            self.guild_default_rooms[str(guild_id)] = room_token
            self._save_state()
            await interaction.response.send_message(
                embed=self._build_room_embed(room, title="Watchroom Created"),
                ephemeral=False,
            )
            return

        room = self._resolve_room(guild_id, requested_room_id)
        if room is None:
            await interaction.response.send_message(
                "No watchroom is active for this server yet. Run `/watchroom` with `Create Room` first.",
                ephemeral=True,
            )
            return

        if normalized_action == "status":
            await interaction.response.send_message(
                embed=self._build_room_embed(room, title="Watchroom Status"),
                ephemeral=True,
            )
            return

        if normalized_action == "close":
            closing_id = str(room.get("room_id", "")).strip()
            self.rooms.pop(closing_id, None)
            if self.guild_default_rooms.get(str(guild_id)) == closing_id:
                self.guild_default_rooms.pop(str(guild_id), None)
            self._save_state()
            await interaction.response.send_message(
                f"Closed watchroom `{closing_id}`.",
                ephemeral=True,
            )
            return

        if normalized_action == "play":
            if url:
                video_id = _extract_youtube_video_id(url)
                if not video_id:
                    await interaction.response.send_message(
                        "Right now the first watchroom version only supports YouTube links.",
                        ephemeral=True,
                    )
                    return
                room["video_url"] = str(url).strip()
                room["video_id"] = video_id
                room["position_seconds"] = 0
            elif not str(room.get("video_id", "")).strip():
                await interaction.response.send_message(
                    "Give me a YouTube URL the first time you use Play / Load Video.",
                    ephemeral=True,
                )
                return
            else:
                room["position_seconds"] = self._sync_now_position(room)
            room["is_playing"] = True
            room["state_updated_at"] = _now_ts()
            self._save_state()
            await interaction.response.send_message(
                embed=self._build_room_embed(room, title="Watchroom Updated"),
                ephemeral=True,
            )
            return

        if normalized_action == "pause":
            room["position_seconds"] = self._sync_now_position(room)
            room["is_playing"] = False
            room["state_updated_at"] = _now_ts()
            self._save_state()
            await interaction.response.send_message(
                embed=self._build_room_embed(room, title="Watchroom Paused"),
                ephemeral=True,
            )
            return

        if normalized_action == "seek":
            if seconds is None:
                await interaction.response.send_message(
                    "Provide `seconds` when using Seek.",
                    ephemeral=True,
                )
                return
            room["position_seconds"] = max(0, int(seconds))
            room["state_updated_at"] = _now_ts()
            self._save_state()
            await interaction.response.send_message(
                embed=self._build_room_embed(room, title="Watchroom Seeked"),
                ephemeral=True,
            )
            return

        await interaction.response.send_message("Unknown watchroom action.", ephemeral=True)


def setup(bot: commands.Bot):
    bot.add_cog(WatchroomCog(bot))
