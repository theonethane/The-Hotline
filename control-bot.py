import asyncio
import atexit
import ctypes
import json
import os
import sys
import time
from pathlib import Path
import nextcord
from nextcord.ext import commands

GUILD_ID = 1488146586713325689
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
RUNTIME_DIR = Path(r"C:\Control Bot\runtime")
HEARTBEAT_FILE = RUNTIME_DIR / "bot_heartbeat.json"
INSTANCE_LOCK_FILE = RUNTIME_DIR / "control-bot.instance.json"
HIDDEN_APPLICATION_COMMANDS = [
    "bug-fix",
    "jump",
    "stride",
    "hide",
    "shove",
    "investigate",
    "interact",
    "improvise",
    "breathe",
    "block",
    "dodge",
    "clash",
    "punish",
    "duel",
    "jab",
    "prep",
    "cast",
    "charge",
    "skirmish",
    "finisher",
]

intents = nextcord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(
    intents=intents,
    default_guild_ids=[GUILD_ID],
)


def _process_is_running(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _heartbeat_matches_pid(pid: int) -> bool:
    if pid <= 0 or not HEARTBEAT_FILE.exists():
        return False
    try:
        payload = json.loads(HEARTBEAT_FILE.read_text(encoding="utf-8"))
    except Exception:
        return False
    heartbeat_pid = int(payload.get("pid", 0) or 0)
    heartbeat_timestamp = int(payload.get("timestamp", 0) or 0)
    if heartbeat_pid != pid:
        return False
    if heartbeat_timestamp <= 0:
        return False
    return (int(time.time()) - heartbeat_timestamp) <= 180


def _release_instance_lock():
    try:
        if not INSTANCE_LOCK_FILE.exists():
            return
        payload = json.loads(INSTANCE_LOCK_FILE.read_text(encoding="utf-8"))
        if int(payload.get("pid", 0) or 0) != os.getpid():
            return
        INSTANCE_LOCK_FILE.unlink(missing_ok=True)
    except Exception:
        pass


def acquire_instance_lock() -> bool:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "pid": os.getpid(),
        "script": os.path.abspath(__file__),
        "timestamp": int(time.time()),
    }
    while True:
        try:
            fd = os.open(str(INSTANCE_LOCK_FILE), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                existing = json.loads(INSTANCE_LOCK_FILE.read_text(encoding="utf-8"))
            except Exception:
                existing = {}
            existing_pid = int(existing.get("pid", 0) or 0)
            if existing_pid and _process_is_running(existing_pid) and _heartbeat_matches_pid(existing_pid):
                print(f"Another control-bot.py instance is already running with PID {existing_pid}. Exiting duplicate startup.")
                return False
            try:
                INSTANCE_LOCK_FILE.unlink(missing_ok=True)
            except OSError:
                print("A stale control-bot instance lock exists and could not be removed. Exiting startup.")
                return False
            continue
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2)
            atexit.register(_release_instance_lock)
            return True
        except Exception:
            try:
                os.close(fd)
            except OSError:
                pass
            _release_instance_lock()
            raise


def write_heartbeat(status: str = "running"):
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "status": status,
        "pid": os.getpid(),
        "timestamp": int(time.time()),
        "script": os.path.abspath(__file__),
        "bot_user_id": getattr(getattr(bot, "user", None), "id", None),
    }
    HEARTBEAT_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")


async def heartbeat_loop():
    while not bot.is_closed():
        write_heartbeat("running")
        await asyncio.sleep(60)


async def cleanup_duplicate_application_commands(command_name: str):
    application_id = getattr(bot, "application_id", None) or getattr(bot._connection, "application_id", None)
    if not application_id:
        return

    try:
        global_commands = await bot.http.get_global_commands(application_id)
    except Exception as exc:
        print(f"Failed fetching global application commands: {exc}")
        global_commands = []

    for command in global_commands:
        if command.get("name") == command_name:
            try:
                await bot.http.delete_global_command(application_id, int(command["id"]))
                print(f"Deleted stale global /{command_name} command ({command['id']})")
            except Exception as exc:
                print(f"Failed deleting stale global /{command_name} command ({command.get('id')}): {exc}")

    try:
        guild_commands = await bot.http.get_guild_commands(application_id, GUILD_ID)
    except Exception as exc:
        print(f"Failed fetching guild application commands: {exc}")
        guild_commands = []

    matching_guild_commands = [command for command in guild_commands if command.get("name") == command_name]
    if len(matching_guild_commands) <= 1:
        return

    matching_guild_commands.sort(key=lambda payload: int(payload["id"]))
    stale_commands = matching_guild_commands[:-1]
    for command in stale_commands:
        try:
            await bot.http.delete_guild_command(application_id, GUILD_ID, int(command["id"]))
            print(f"Deleted stale guild /{command_name} command ({command['id']})")
        except Exception as exc:
            print(f"Failed deleting stale guild /{command_name} command ({command.get('id')}): {exc}")


async def delete_application_commands_by_name(command_name: str):
    application_id = getattr(bot, "application_id", None) or getattr(bot._connection, "application_id", None)
    if not application_id:
        return

    try:
        global_commands = await bot.http.get_global_commands(application_id)
    except Exception as exc:
        print(f"Failed fetching global application commands for /{command_name}: {exc}")
        global_commands = []

    for command in global_commands:
        if command.get("name") != command_name:
            continue
        try:
            await bot.http.delete_global_command(application_id, int(command["id"]))
            print(f"Deleted global /{command_name} command ({command['id']})")
        except Exception as exc:
            print(f"Failed deleting global /{command_name} command ({command.get('id')}): {exc}")

    try:
        guild_commands = await bot.http.get_guild_commands(application_id, GUILD_ID)
    except Exception as exc:
        print(f"Failed fetching guild application commands for /{command_name}: {exc}")
        guild_commands = []

    for command in guild_commands:
        if command.get("name") != command_name:
            continue
        try:
            await bot.http.delete_guild_command(application_id, GUILD_ID, int(command["id"]))
            print(f"Deleted guild /{command_name} command ({command['id']})")
        except Exception as exc:
            print(f"Failed deleting guild /{command_name} command ({command.get('id')}): {exc}")

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")
    write_heartbeat("ready")

    if not hasattr(bot, "_synced_once"):
        try:
            app = await bot.application_info()
            bot._connection.application_id = app.id
            await cleanup_duplicate_application_commands("stream")
            for command_name in HIDDEN_APPLICATION_COMMANDS:
                await delete_application_commands_by_name(command_name)
            await bot.sync_application_commands(guild_id=GUILD_ID)
            print(f"Synced application commands to guild {GUILD_ID}")
        except Exception as e:
            print(f"Sync failed: {e}")

        bot._synced_once = True

    if not hasattr(bot, "_heartbeat_task"):
        bot._heartbeat_task = asyncio.create_task(heartbeat_loop())

def load_cogs():
    if not os.path.isdir("./cogs"):
        print("Could not find ./cogs folder.")
        return

    excluded_files = {
        "post_storage.py",
        "mission_review_storage.py",
        "dawn_basic_action_cogs.py",
    }

    for filename in os.listdir("./cogs"):
        if filename.endswith(".py") and not filename.startswith("_") and filename not in excluded_files:
            extension = f"cogs.{filename[:-3]}"
            print(f"Loading extension: {extension}")
            try:
                bot.load_extension(extension)
                print(f"Loaded extension: {extension}")
            except Exception as e:
                print(f"Failed loading {extension}: {e}")

if __name__ == "__main__":
    if not acquire_instance_lock():
        raise SystemExit(0)
    from character_storage import bootstrap_character_data
    from reference_storage import bootstrap_reference_data
    from story_arc_storage import bootstrap_story_arc_data
    load_cogs()
    bootstrap_reference_data()
    bootstrap_character_data()
    bootstrap_story_arc_data()
    write_heartbeat("starting")
    token = BOT_TOKEN.strip() if BOT_TOKEN.strip() else os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("Set BOT_TOKEN in your environment or put it in BOT_TOKEN above.")
    try:
        bot.run(token)
    finally:
        write_heartbeat("stopped")
