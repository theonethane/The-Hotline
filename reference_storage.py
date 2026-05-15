import os
import sqlite3
import json
import re
from contextlib import contextmanager
from functools import lru_cache

import openpyxl
from database_paths import BASE_DIR, CHARACTER_V2_DAWN_TECHNIQUES_DB, REFERENCE_DATA_DB


DB_PATH = REFERENCE_DATA_DB
WORKBOOK_PATH = os.path.join(str(BASE_DIR), "CONTROL Master Sheet.xlsx")
V2_TECHNIQUE_DB_PATH = CHARACTER_V2_DAWN_TECHNIQUES_DB

TECHNIQUES_SHEET_NAME = "Techniques"
BOONS_SHEET_NAME = "Outlooks/Boons"

STATUS_EFFECTS = [
    {
        "name": "Banished",
        "category": "Positive",
        "rule_text": "Non-Banished characters do not count as a target to you, you do not count as a target to them, and you can take up the same space as another object.",
        "removal_text": "Lose this Effect at the beginning of your Turn. When a character applies Banished, all other characters Banished by them lose it.",
    },
    {
        "name": "Hastened",
        "category": "Positive",
        "rule_text": "Your Speed is doubled. When moving in a way that does not rely on Speed, you may move twice as far.",
        "removal_text": "Removed at the end of your Turn unless otherwise stated.",
    },
    {
        "name": "Disappeared",
        "category": "Positive",
        "rule_text": "You are removed from the board.",
        "removal_text": "Lose this when you take any Action, start your Turn, or an enemy spends 2 AP to search for you. Afterward, reappear on any space that is not adjacent to a character; this does not count as movement.",
    },
    {
        "name": "Invisible",
        "category": "Positive",
        "rule_text": "You may lose this to Disappear as a free Action or Reaction.",
        "removal_text": "This is not removed at the end of your Turn.",
    },
    {
        "name": "Regenerating",
        "category": "Positive",
        "rule_text": "Restore 4 + [Tier] Health as you end your Turn.",
        "removal_text": "This is not removed at the end of your Turn.",
    },
    {
        "name": "Reinforced",
        "category": "Positive",
        "rule_text": "You gain [Tier] Armor.",
        "removal_text": "Removed at the end of your Turn unless otherwise stated.",
    },
    {
        "name": "Steady",
        "category": "Positive",
        "rule_text": "You cannot be moved unwillingly.",
        "removal_text": "Removed at the end of your Turn unless otherwise stated.",
    },
    {
        "name": "Strengthened",
        "category": "Positive",
        "rule_text": "Your Attacks deal [Tier / 2] additional damage.",
        "removal_text": "Removed at the end of your Turn unless otherwise stated.",
    },
    {
        "name": "Blighted",
        "category": "Negative",
        "rule_text": "Lose [Tier] Health after you use an Attack.",
        "removal_text": "This is not removed at the end of your Turn.",
    },
    {
        "name": "Dazed",
        "category": "Negative",
        "rule_text": "You start your Turn with 1 less AP.",
        "removal_text": "Removed at the end of your Turn unless otherwise stated.",
    },
    {
        "name": "Feared",
        "category": "Negative",
        "rule_text": "Your Attacks that target the character who applied Fear to you have [Tier] Disadvantage.",
        "removal_text": "Removed at the end of your Turn unless otherwise stated, and also when the Fearing character is Knocked Out.",
    },
    {
        "name": "Immobilized",
        "category": "Negative",
        "rule_text": "You cannot willingly move. You cannot benefit from Evasion.",
        "removal_text": "Removed at the end of your Turn unless otherwise stated.",
    },
    {
        "name": "Launched",
        "category": "Negative",
        "rule_text": "You cannot take your Turn immediately after being Launched if an ally could take one instead, and you cannot willingly move. When a Launched character is an Attack's target, the attacker may Spike them, giving [Tier] Advantage and removing Launched.",
        "removal_text": "Removed after you start your Turn.",
    },
    {
        "name": "Marked",
        "category": "Negative",
        "rule_text": "The first Attack that deals damage to you and can have its damage increased deals [Tier] additional damage and removes this.",
        "removal_text": "This is not removed at the end of your Turn.",
    },
    {
        "name": "Slowed",
        "category": "Negative",
        "rule_text": "Your Speed is halved. When moving in a way that does not rely on Speed, you may move half as far.",
        "removal_text": "Removed at the end of your Turn unless otherwise stated.",
    },
    {
        "name": "Shredded",
        "category": "Negative",
        "rule_text": "You cannot benefit from Armor.",
        "removal_text": "Removed at the end of your Turn unless otherwise stated.",
    },
    {
        "name": "Snared",
        "category": "Negative",
        "rule_text": "When this is applied, you are pulled adjacent to the ensnarer. While your ensnarer is on the board, you cannot willingly move; when they move, you are moved adjacent. You cannot benefit from Evasion.",
        "removal_text": "Removed when the ensnarer is no longer on the board, or as otherwise stated.",
    },
    {
        "name": "Taunted",
        "category": "Negative",
        "rule_text": "Your Attacks that do not target a character who applied Taunt to you have [Tier] Disadvantage.",
        "removal_text": "Removed at the end of your Turn unless otherwise stated, and also when the Taunting character is Knocked Out.",
    },
    {
        "name": "Weakened",
        "category": "Negative",
        "rule_text": "Your Attacks deal [Tier / 2] less damage.",
        "removal_text": "Removed at the end of your Turn unless otherwise stated.",
    },
]

BASIC_ACTIONS = [
    {"name": "Jump", "action_group": "Basic Actions", "category": "Movement", "cost": "AP Cost: 1", "description": "Move up to your Talent in a straight line, ignoring opponents and difficult terrain.", "details": ""},
    {"name": "Stride", "action_group": "Basic Actions", "category": "Movement", "cost": "AP Cost: 1", "description": "Move up to your Speed. You can save this movement and spend it after other Actions.", "details": ""},
    {"name": "Cast", "action_group": "Basic Actions", "category": "Attacks", "cost": "AP Cost: 1", "description": "Choose a target within 5 range and roll Spirit.", "details": "Reward: deal damage equal to Hits."},
    {"name": "Skirmish", "action_group": "Basic Actions", "category": "Attacks", "cost": "AP Cost: 1", "description": "Choose up to two adjacent targets and roll Body or Talent.", "details": "Reward: deal damage equal to Hits."},
    {"name": "Finisher", "action_group": "Basic Actions", "category": "Attacks", "cost": "AP Cost: 2", "description": "Choose an adjacent target, spend up to your Tension in Focus, and roll any Attribute with that much Advantage.", "details": "Reward: deal Hits plus Tension damage."},
    {"name": "Duel", "action_group": "Basic Actions", "category": "Attacks", "cost": "Influence Cost: 4 (reduced by Tension, minimum 1)", "description": "Remove yourself and an adjacent enemy from the board and resolve a duel when one participant starts their next Turn.", "details": "Reward: the loser takes the duel penalty described in DAWN, then the initiator places both duelists on edge spaces."},
    {"name": "Block", "action_group": "Basic Actions", "category": "Defense", "cost": "Reaction // Focus Cost: 2", "description": "When you are attacked, gain Body Armor for that attack and get pushed one space away from the attacker.", "details": ""},
    {"name": "Dodge", "action_group": "Basic Actions", "category": "Defense", "cost": "Reaction // Focus Cost: 2", "description": "When you are attacked, gain Talent/2 or Mind/2 Evasion, move 1 or 2 spaces, and stop forced movement from that attack.", "details": "You remain the target even if you move out of range."},
    {"name": "Clash", "action_group": "Basic Actions", "category": "Defense", "cost": "Reaction // Focus Cost: 2", "description": "When you are attacked, start an opposed roll with the attacker using 3 + Tier.", "details": "If you win, deal Spirit damage and reduce the incoming damage by the same amount."},
    {"name": "Punish", "action_group": "Basic Actions", "category": "Defense", "cost": "Reaction // Focus Cost: 2", "description": "When a target leaves adjacency with you, Swiftly use Skirmish on them at no cost.", "details": ""},
    {"name": "Breathe", "action_group": "Basic Actions", "category": "Utility", "cost": "AP Cost: 1", "description": "Gain one Focus.", "details": ""},
    {"name": "Charge", "action_group": "Basic Actions", "category": "Utility", "cost": "AP Cost: 2", "description": "Roll Spirit with Tension Advantage.", "details": "Reward: gain Hits Focus, minimum 2."},
    {"name": "Hide", "action_group": "Basic Actions", "category": "Utility", "cost": "AP Cost: 1", "description": "If you are on the board edge and did not start the Turn disappeared, you disappear.", "details": ""},
    {"name": "Shove", "action_group": "Basic Actions", "category": "Utility", "cost": "AP Cost: 1", "description": "Move an adjacent character one space.", "details": ""},
    {"name": "Investigate", "action_group": "Basic Actions", "category": "Utility", "cost": "AP Cost: 1", "description": "Mark an NPC in Mind range and have the Narrator reveal one key stat or rules element.", "details": "Examples include Health, Armor/Evasion, Speed, Passives, Actions, or Aces."},
    {"name": "Interact", "action_group": "Basic Actions", "category": "Utility", "cost": "AP Cost: 1", "description": "Use an adjacent object or objective.", "details": ""},
    {"name": "Improvise", "action_group": "Basic Actions", "category": "Utility", "cost": "AP Cost: 2", "description": "Create a 10 Health obstacle adjacent to you or apply a non-Banish Effect to an adjacent character.", "details": "If you remove an adjacent obstacle first, the cost drops to 1."},
]

BOND_ACTIONS = [
    {"name": "Help", "action_group": "Bond Actions", "category": "Bond Action", "cost": "1 Influence or 1 Strain", "description": "Give a Bond Tier Advantage on their current or next roll. A roll can only benefit from one Help at a time.", "details": "Tag prompts: Partner push forward together; Rival challenge them to do better; Student lead while they follow; Teacher show trust in their success."},
    {"name": "Protect", "action_group": "Bond Actions", "category": "Bond Action", "cost": "1 Influence or 1 Strain", "description": "Remove 1 Strain from a Bond.", "details": "Tag prompts: Partner defend or console them; Rival push against the force harming them; Student inspire them to protect themselves; Teacher take a risk to keep them safe."},
    {"name": "Study", "action_group": "Bond Actions", "category": "Bond Action", "cost": "1 Influence only", "description": "Explain a Bond's actions out loud. If they are a player, they gain 1 Influence; otherwise give that Influence to a listening player.", "details": "Tag prompts: Partner tell a glowing story; Rival begrudgingly acknowledge their skill; Student explain how you would do it; Teacher explain why you could not do what they are doing."},
    {"name": "Teach", "action_group": "Bond Actions", "category": "Bond Action", "cost": "1 Influence or 1 Strain", "description": "Choose a Skill you have at least one Rank in and teach it to a Bond. They may rank that Skill up by 1 for the rest of the Chapter.", "details": "Tag prompts: Partner reinforce a strength; Rival challenge a flaw; Student explain something they lack experience with; Teacher force them to think differently."},
    {"name": "Hate", "action_group": "Bond Actions", "category": "Antagonistic Bond Action", "cost": "1 Influence or 1 Strain", "description": "Enemy Bond only. Declare that you will no longer stand for your Enemy and gain Tier Advantage on your current roll.", "details": "If you later Abandon that Enemy at Rank 2 or higher, Abandon grants additional Influence."},
    {"name": "Abandon", "action_group": "Bond Actions", "category": "Antagonistic Bond Action", "cost": "1 Influence or 1 Strain", "description": "Remove a Bond because your perception of that character has changed, and gain Influence equal to its Rank.", "details": "You can only gain Influence by abandoning the same character once."},
]

SUPPLEMENT_TECHNIQUES = [
    {
        "name": "Superheavy Shooter",
        "archetype": "Powerhouse",
        "keywords": "Weapon, Body, Finishers",
        "level_1_name": "Overloaded Arms",
        "level_1_description": "Your Body Finishers can choose targets at the same range your Skirmishes can, to a minimum of two spaces away.",
        "level_2_name": "Over-over-overkill",
        "level_2_description": "Your Body Finishers can spend up to [Tier] additional Focus if its target(s) are at least 2 spaces away from you.",
        "level_3_name": "Ragnarok",
        "level_3_description": "If you trigger \"Both Barrels\" on a Body Finisher using \"Breacher\" it expands the area targeted to a 3x3 Zone centered on the original target, with the secondary targets receiving half damage. If you also triggered \"Titanic Heave\" from \"Dragonslayer\" it expands to a 5x5 Zone.",
        "clock_seg": "",
    },
    {
        "name": "Wild Guardian",
        "archetype": "Bulwark",
        "keywords": "Tanking, Body, Attacks",
        "level_1_name": "Gnashing Jaws",
        "level_1_description": "Your clashes have the value they deal, and reduced damage by increased by [Body]. When you Clash with a character with a higher Tier than you, gain Advantage equal to the difference.",
        "level_2_name": "Pack Tactics",
        "level_2_description": "When you resolve a Clash within 3 spaces of an ally, you may let one ally in that range move up to 3 spaces, dealing [Tier + 1] damage to any enemies who they move into adjacency with.",
        "level_3_name": "Fang Over Fang",
        "level_3_description": "Once per scene when you Clash with 4 or more tension, you may trigger \"Pack Tactics\" an unlimited number of times, so long as each use is on a different ally. Summons do not count as allies unless summoned using \"Battle Jockey\" or \"Mecha Pilot\", and the Guardian from \"Guard Caller\" counts as an ally.",
        "clock_seg": "",
    },
    {
        "name": "Frost-Fire Invoker",
        "archetype": "Ruiner",
        "keywords": "Casts, Spirit, Effects",
        "level_1_name": "Thermal Shock",
        "level_1_description": "When you deal a negative effect to an enemy, they receive one Volatile, a unique token that can only be interacted with using this Technique. Enemies receive two Volatile when you remove a negative effect from them. When an enemy reaches 4 Volatile, it triggers, removing their Volatile and dealing [Tier x 2] damage to them.",
        "level_2_name": "Half And Half",
        "level_2_description": "Up to twice per Turn, when you Cast and trigger two or more different Techniques, you may choose to only trigger one Technique to gain [Tier/2] Advantage and make the Cast Swift.",
        "level_3_name": "Frost-Fire Hurricane",
        "level_3_description": "If you use a Finisher on a character and trigger both \"Ashes to Ashes\" from Flame Heart and \"Shatter\" from Frost Veiler, you may use the effect of Shatter on all targets and the threshold for it increases to [Spirit + Tier].",
        "clock_seg": "",
    },
    {
        "name": "Grease Monkey",
        "archetype": "Altruist",
        "keywords": "Breathe, Mind, AOE",
        "level_1_name": "Tinker",
        "level_1_description": "When you choose this Technique you get 6 Functions, and can create 3 Builds with them, choosing up to 3 Functions per Build with no duplicates and no Builds with no function. When you Breathe, you can spend (4 - [Tension]) Focus to create one of your Builds adjacent to you that you have not yet made. Each Build is an obstacle with 20 Health and [Tier] Armor that triggers the functions you assigned to it at the end of your Turn.\n‣ Turret: Deal [Mind/2] damage to any enemy.\n‣ Medic: Heal adjacent allies by [Mind/2].\n‣ Battery: Get [Tier/2] Focus.\n‣ Pump: Strengthen adjacent allies.\n‣ Chill: Slow adjacent enemies.\n‣ Burn: Blight adjacent enemies.",
        "level_2_name": "Big Red Button",
        "level_2_description": "When you Charge, you command your Builds to trigger their effects.",
        "level_3_name": "Machine Spirits",
        "level_3_description": "If you have \"Replicator\" or \"Will-O-Wisp\", you can have your Builds additionally count as Echos and/or Spirit Flames.",
        "clock_seg": "",
    },
    {
        "name": "Skater",
        "archetype": "Vagabond",
        "keywords": "Movement, Spirit, Casts",
        "level_1_name": "Hoarfrost",
        "level_1_description": "When you Cast, you may spend 1 Focus to have it target enemies and spaces in a 5 space line starting in your space. Spaces you target with Cast turn Frosted, counting as difficult terrain for enemies.",
        "level_2_name": "Graceful Heel",
        "level_2_description": "When you enter or start movement in a Frosted space, you may choose to move in that same direction until you leave Frosted spaces or have your movement stopped by a character or object, resuming your movement after you do so.",
        "level_3_name": "Frozen Ghost",
        "level_3_description": "Your movement over Frosted spaces cannot be prevented by objects or characters, so long as you still end movement in an empty space. Crossing over an enemy Marks and Weakens them, crossing over an object lets you move an additional space once per object per move.",
        "clock_seg": "",
    },
    {
        "name": "Gremlin",
        "archetype": "Vagabond",
        "keywords": "Talent, Body, Effects",
        "level_1_name": "Go Feral",
        "level_1_description": "Start combat Scenes with [Body/Talent] additional Focus. At the end of your turn lose half of your current Focus (rounded up); if this results in you having more than 0 Focus you Ready yourself, if it results in you having less than 0 Focus you become Vicious instead and move 5 spaces in a line.",
        "level_2_name": "Wild Arts",
        "level_2_description": "When you have 0 Focus, you can spend Focus costs by letting the Narrator move you that many spaces instead, with the amount doubled if you are Vicious.",
        "level_3_name": "Pure Calamity",
        "level_3_description": "When you are Vicious, you count all characters as allies for the purpose of triggering its effect. When you gain any negative Effect, you may move up to 4 spaces towards another character.",
        "clock_seg": "",
    },
    {
        "name": "Confectioner",
        "archetype": "Altruist",
        "keywords": "Casts, Spirit, Effects",
        "level_1_name": "Sugar Sweet",
        "level_1_description": "When you deal damage (1 per target per action), gather one Sugar. When you Charge, you may Make Candy, spending all Sugar to roll [Tier+Sugar/2] dice and gaining a Candy for each die until you resolve your next attack.\n‣ Odd Result: Red Candy adds bonus damage equal to the number of Red Candy.\n‣ Even Result: Green Candy makes your attack target enemies in a line whose length equals your Green Candy.",
        "level_2_name": "Party Pack",
        "level_2_description": "Damage dealt by allies adjacent to you also adds to your Sugar. When Making Candy with adjacent allies, they help, giving 2 extra dice each.",
        "level_3_name": "Sweet Treat",
        "level_3_description": "When any ally makes an attack while you have a Candy buff, you may choose to apply the buff to their attack instead.",
        "clock_seg": "",
    },
    {
        "name": "Hoarder",
        "archetype": "Disruptor",
        "keywords": "Breathe, Mind, AOE",
        "level_1_name": "Loose Hold",
        "level_1_description": "When you move adjacent to a character you have not moved adjacent to this turn, you can bump into them, dropping a Package within 3 spaces in an unoccupied space of the Narrator's choosing. When you or an ally moves over a Package, they may pick it up and get Pumped. When an enemy moves over a Package they must pick it up and get Primed.",
        "level_2_name": "Handle With Care",
        "level_2_description": "When you start your Turn with Packages on the ground, they start Ticking Down. If an ally starts their turn next to a Package that's Ticking Down, it Pops, disappearing and getting all allies within 2 spaces Pumped. If an enemy starts their Turn next to one, it Pops, Slowing and Priming all enemies within 2 spaces.",
        "level_3_name": "Rummaging",
        "level_3_description": "Once per scene when you start your turn with no Packages on the ground and 3 or more Tension, you may spend 2 AP to place Packages in unoccupied spaces 2, 4, or 6 spaces away from you.",
        "clock_seg": "",
    },
    {
        "name": "Competitor",
        "archetype": "Vagabond",
        "keywords": "Support, Attacks, Movement",
        "level_1_name": "Anything You Can Do",
        "level_1_description": "When you deal damage using an attack, check if it's the highest damage you've tracked, then track it. If an ally you have a Bond with deals the same amount of damage or more with one of their attacks, Strengthen yourself and gain 3 Focus.",
        "level_2_name": "Instigator",
        "level_2_description": "When an ally triggers \"Anything You Can Do\", track the damage dealt. If you deal equal or more damage with an attack, you may invite them to Break Out immediately after at no cost. Allies who Break Out on or after your Turn may move up to 4 spaces.",
        "level_3_name": "Take You All On",
        "level_3_description": "You make your Quick Bonds at Rank 2, and may Quick Bond in combat in reaction to characters dealing damage with their attacks to retroactively trigger \"Anything You Can Do\". The first time you Break Out each Round, it's done at no cost so long as it was on or after the turn of a character you have a Rank 2 or higher Bond with.",
        "clock_seg": "",
    },
    {
        "name": "Desperado",
        "archetype": "Vagabond",
        "keywords": "Weapon, Body, Finishers",
        "level_1_name": "This Town Ain't Big Enough...",
        "level_1_description": "At the start of a combat and at the start of each Round, you may make an enemy your Target until you or it takes a Turn. When an enemy who isn't a Target takes its turn, gain one Heartbeat. At the start of your turn, spend all your Heartbeat and treat Tension as being that much higher for the Turn. If a Target takes its Turn, you gain [6 - Heartbeat] Focus.",
        "level_2_name": "Quick Draw",
        "level_2_description": "If you started your Turn while you had a Target, your next Talent Finisher that turn gains all additional effects based on your Tension.\n‣ 0+: You may target any character, teleporting the minimum distance needed to target them normally.\n‣ 3+: Targets are either Marked, Immobilized, Launched, or Weakened after the Talent Finisher.\n‣ 9+: If the target is defeated by the Finisher, gain Focus equal to the current Tension.",
        "level_3_name": "...For Any Of Us",
        "level_3_description": "\"This Town Ain't Big Enough...\" triggers twice each round if Tension is 4 or higher.",
        "clock_seg": "",
    },
    {
        "name": "Grenadier",
        "archetype": "Powerhouse",
        "keywords": "Weapon, Body, Finishers",
        "level_1_name": "Red Sticks And Sparks",
        "level_1_description": "You may Improvise for 1 AP. When Improvising, one of your options is to toss a Bomb in an adjacent space. Bombs are markers that move one space in the direction they were tossed when a character takes an action or ends a Turn, exploding when they move into a character or board edge and making the tosser Skirmish targets within one space of it.",
        "level_2_name": "Crackshot",
        "level_2_description": "When you target a Bomb with Skirmish, you may detonate it where it is or move it one space in any direction, changing the direction it moves to the direction you chose, and gaining 1 AP if it explodes.",
        "level_3_name": "Powder-Packed",
        "level_3_description": "Once per scene, when one of your Bombs explodes, you may say it was The Big One, letting you use a Body or Talent Finisher instead of a Skirmish targeting all characters within 2 spaces of it.",
        "clock_seg": "",
    },
]

BRAILLE_BLANK = "\u2800"
NBSP = "\u00A0"
ZERO_WIDTH_CHARS = ("\u200b", "\u200c", "\u200d", "\ufeff")


@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db():
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS techniques (
                name TEXT PRIMARY KEY,
                archetype TEXT NOT NULL DEFAULT '',
                keywords TEXT NOT NULL DEFAULT '',
                complexity TEXT NOT NULL DEFAULT '',
                level_1_name TEXT NOT NULL DEFAULT '',
                level_1_description TEXT NOT NULL DEFAULT '',
                level_2_name TEXT NOT NULL DEFAULT '',
                level_2_description TEXT NOT NULL DEFAULT '',
                level_3_name TEXT NOT NULL DEFAULT '',
                level_3_description TEXT NOT NULL DEFAULT '',
                clock_seg TEXT NOT NULL DEFAULT '',
                is_custom INTEGER NOT NULL DEFAULT 0,
                level_1_system_json TEXT NOT NULL DEFAULT '',
                level_2_system_json TEXT NOT NULL DEFAULT '',
                level_3_system_json TEXT NOT NULL DEFAULT '',
                incompatible_techniques_json TEXT NOT NULL DEFAULT ''
            )
            """
        )
        technique_columns = {str(row["name"]).strip().casefold() for row in cur.execute("PRAGMA table_info(techniques)")}
        if "complexity" not in technique_columns:
            cur.execute("ALTER TABLE techniques ADD COLUMN complexity TEXT NOT NULL DEFAULT ''")
        if "is_custom" not in technique_columns:
            cur.execute("ALTER TABLE techniques ADD COLUMN is_custom INTEGER NOT NULL DEFAULT 0")
        if "level_1_system_json" not in technique_columns:
            cur.execute("ALTER TABLE techniques ADD COLUMN level_1_system_json TEXT NOT NULL DEFAULT ''")
        if "level_2_system_json" not in technique_columns:
            cur.execute("ALTER TABLE techniques ADD COLUMN level_2_system_json TEXT NOT NULL DEFAULT ''")
        if "level_3_system_json" not in technique_columns:
            cur.execute("ALTER TABLE techniques ADD COLUMN level_3_system_json TEXT NOT NULL DEFAULT ''")
        if "incompatible_techniques_json" not in technique_columns:
            cur.execute("ALTER TABLE techniques ADD COLUMN incompatible_techniques_json TEXT NOT NULL DEFAULT ''")
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS boons (
                outlook TEXT NOT NULL,
                boon TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (outlook, boon)
            )
            """
        )
        cur.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_boons_outlook
            ON boons (outlook)
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS status_effects (
                name TEXT PRIMARY KEY,
                category TEXT NOT NULL DEFAULT '',
                rule_text TEXT NOT NULL DEFAULT '',
                removal_text TEXT NOT NULL DEFAULT ''
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS action_references (
                action_group TEXT NOT NULL,
                name TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT '',
                cost TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                details TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (action_group, name)
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS lookup_views (
                message_id INTEGER PRIMARY KEY,
                channel_id INTEGER NOT NULL DEFAULT 0,
                owner_id INTEGER NOT NULL DEFAULT 0,
                entry_type TEXT NOT NULL DEFAULT '',
                view_mode TEXT NOT NULL DEFAULT '',
                primary_key TEXT NOT NULL DEFAULT '',
                secondary_key TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.commit()


def _clean(value) -> str:
    if value is None:
        return ""
    text = str(value)
    text = text.replace(BRAILLE_BLANK, " ")
    text = text.replace(NBSP, " ")
    for char in ZERO_WIDTH_CHARS:
        text = text.replace(char, "")
    text = text.strip()
    if text.casefold() == "nan":
        return ""
    return text


def _load_workbook():
    if not os.path.exists(WORKBOOK_PATH):
        raise FileNotFoundError(f"Workbook not found: {WORKBOOK_PATH}")
    return openpyxl.load_workbook(WORKBOOK_PATH, data_only=True)


def _technique_complexity_overrides() -> dict[str, str]:
    if not os.path.exists(V2_TECHNIQUE_DB_PATH):
        return {}
    conn = sqlite3.connect(V2_TECHNIQUE_DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT display_name, complexity
            FROM dawn_reference_techniques
            """
        ).fetchall()
    except Exception:
        return {}
    finally:
        conn.close()
    overrides: dict[str, str] = {}
    for row in rows:
        name = _clean(row["display_name"]).casefold()
        raw_complexity = row["complexity"]
        complexity = "" if raw_complexity is None else str(raw_complexity).strip()
        if name and complexity:
            overrides[name] = complexity
    return overrides


def import_reference_data_from_workbook():
    init_db()
    workbook = _load_workbook()
    complexity_overrides = _technique_complexity_overrides()

    with get_connection() as conn:
        cur = conn.cursor()

        cur.execute("DELETE FROM techniques")
        techniques_sheet = workbook[TECHNIQUES_SHEET_NAME]
        technique_headers = {
            _clean(value): index
            for index, value in enumerate(next(techniques_sheet.iter_rows(min_row=1, max_row=1, values_only=True)))
            if _clean(value)
        }
        def row_value(row, header, fallback_index=None):
            header_index = technique_headers.get(header, fallback_index)
            if header_index is None or header_index >= len(row):
                return ""
            return _clean(row[header_index])
        for row in techniques_sheet.iter_rows(min_row=2, values_only=True):
            name = row_value(row, "Name", 0)
            if not name:
                continue
            complexity = row_value(row, "Complexity")
            if not complexity:
                complexity = complexity_overrides.get(name.casefold(), "")
            if not complexity:
                complexity = "0"
            cur.execute(
                """
                INSERT INTO techniques (
                    name,
                    archetype,
                    keywords,
                    complexity,
                    level_1_name,
                    level_1_description,
                    level_2_name,
                    level_2_description,
                    level_3_name,
                    level_3_description,
                    clock_seg,
                    is_custom,
                    level_1_system_json,
                    level_2_system_json,
                    level_3_system_json,
                    incompatible_techniques_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name,
                    row_value(row, "Archetype", 1),
                    row_value(row, "Keywords", 2),
                    complexity,
                    row_value(row, "Level 1", 3),
                    row_value(row, "Level 1 Description", 4),
                    row_value(row, "Level 2", 5),
                    row_value(row, "Level 2 Description", 6),
                    row_value(row, "Level 3", 7),
                    row_value(row, "Level 3 Description", 8),
                    row_value(row, "Clock Seg", 9),
                    0,
                    "",
                    "",
                    "",
                    "",
                ),
            )

        for technique in SUPPLEMENT_TECHNIQUES:
            technique_name = _clean(technique.get("name", ""))
            cur.execute(
                """
                INSERT OR REPLACE INTO techniques (
                    name,
                    archetype,
                    keywords,
                    complexity,
                    level_1_name,
                    level_1_description,
                    level_2_name,
                    level_2_description,
                    level_3_name,
                    level_3_description,
                    clock_seg,
                    is_custom,
                    level_1_system_json,
                    level_2_system_json,
                    level_3_system_json,
                    incompatible_techniques_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    technique_name,
                    _clean(technique.get("archetype", "")),
                    _clean(technique.get("keywords", "")),
                    _clean(technique.get("complexity", "")) or complexity_overrides.get(technique_name.casefold(), "") or "0",
                    _clean(technique.get("level_1_name", "")),
                    _clean(technique.get("level_1_description", "")),
                    _clean(technique.get("level_2_name", "")),
                    _clean(technique.get("level_2_description", "")),
                    _clean(technique.get("level_3_name", "")),
                    _clean(technique.get("level_3_description", "")),
                    _clean(technique.get("clock_seg", "")),
                    0,
                    "",
                    "",
                    "",
                    "",
                ),
            )

        if BOONS_SHEET_NAME in workbook.sheetnames:
            cur.execute("DELETE FROM boons")
            boons_sheet = workbook[BOONS_SHEET_NAME]
            for row in boons_sheet.iter_rows(min_row=2, values_only=True):
                outlook = _clean(row[0])
                boon = _clean(row[1])
                if not outlook or not boon:
                    continue
                cur.execute(
                    """
                    INSERT INTO boons (
                        outlook,
                        boon,
                        description
                    ) VALUES (?, ?, ?)
                    """,
                    (
                        outlook,
                        boon,
                        _clean(row[2]),
                    ),
                )

        cur.execute("DELETE FROM status_effects")
        for effect in STATUS_EFFECTS:
            cur.execute(
                """
                INSERT INTO status_effects (
                    name,
                    category,
                    rule_text,
                    removal_text
                ) VALUES (?, ?, ?, ?)
                """,
                (
                    _clean(effect["name"]),
                    _clean(effect["category"]),
                    _clean(effect["rule_text"]),
                    _clean(effect["removal_text"]),
                ),
            )

        cur.execute("DELETE FROM action_references")
        for action in BASIC_ACTIONS + BOND_ACTIONS:
            cur.execute(
                """
                INSERT INTO action_references (
                    action_group,
                    name,
                    category,
                    cost,
                    description,
                    details
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    _clean(action["action_group"]),
                    _clean(action["name"]),
                    _clean(action["category"]),
                    _clean(action["cost"]),
                    _clean(action["description"]),
                    _clean(action["details"]),
                ),
            )

        conn.commit()
    _invalidate_reference_caches()


def bootstrap_reference_data():
    init_db()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) AS count FROM techniques")
        techniques_count = int(cur.fetchone()["count"])
        cur.execute("SELECT COUNT(*) AS count FROM techniques WHERE trim(coalesce(complexity, '')) NOT IN ('', '0')")
        techniques_with_complexity = int(cur.fetchone()["count"])
        cur.execute("SELECT COUNT(*) AS count FROM boons")
        boons_count = int(cur.fetchone()["count"])
        cur.execute("SELECT COUNT(*) AS count FROM status_effects")
        effects_count = int(cur.fetchone()["count"])
        cur.execute("SELECT COUNT(*) AS count FROM action_references")
        actions_count = int(cur.fetchone()["count"])

    if (
        techniques_count == 0
        or techniques_with_complexity == 0
        or effects_count == 0
        or actions_count == 0
    ):
        import_reference_data_from_workbook()


def _invalidate_reference_caches():
    _list_techniques_from_db.cache_clear()
    _list_boons_from_db.cache_clear()
    _technique_lookup_map.cache_clear()
    _boon_lookup_map.cache_clear()


def _parse_json_value(raw_value, fallback):
    if isinstance(raw_value, (dict, list)):
        return raw_value
    text = str(raw_value or "").strip()
    if not text:
        return fallback
    try:
        parsed = json.loads(text)
    except Exception:
        return fallback
    return parsed


def _serialize_json_text(payload) -> str:
    try:
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    except Exception:
        return ""


def _normalize_level_system_payload(raw_value) -> dict:
    payload = _parse_json_value(raw_value, {})
    if not isinstance(payload, dict):
        payload = {}
    bonus_target = _clean(payload.get("bonus_target", "")).casefold()
    bonus_applies_to = _clean(payload.get("bonus_applies_to", "")).casefold()
    bonus_amount_source = _clean(payload.get("bonus_amount_source", "")).casefold()
    bonus_operator = _clean(payload.get("bonus_operator", "")).casefold()
    if bonus_target not in {"focus", "health", "armor", "evasion", "speed"}:
        bonus_target = ""
    if bonus_target == "health":
        bonus_applies_to = "maximum"
    elif bonus_target in {"armor", "evasion", "speed"}:
        bonus_applies_to = "base"
    elif bonus_applies_to == "base":
        bonus_applies_to = "starting"
    if bonus_applies_to not in {"base", "starting", "maximum"}:
        bonus_applies_to = ""
    if bonus_amount_source not in {"body", "talent", "spirit", "mind", "static"}:
        bonus_amount_source = ""
    if bonus_operator != "halved":
        bonus_operator = ""
    action_cost_resource = _clean(payload.get("action_cost_resource", ""))
    raw_resource_payload = payload.get("resource_payload_json", "")
    if isinstance(raw_resource_payload, (dict, list)):
        resource_payload_json = _serialize_json_text(raw_resource_payload)
    else:
        resource_payload_json = _clean(raw_resource_payload)
    return {
        "has_clock": bool(payload.get("has_clock")),
        "clock_name": _clean(payload.get("clock_name", "")),
        "clock_max": _clean(payload.get("clock_max", "")),
        "clock_starting_value": _clean(payload.get("clock_starting_value", "")),
        "has_alt_resource": bool(payload.get("has_alt_resource")),
        "resource_name": _clean(payload.get("resource_name", "")),
        "resource_starting_value": _clean(payload.get("resource_starting_value", "")),
        "resource_maximum_value": _clean(payload.get("resource_maximum_value", "")),
        "has_transformation": bool(payload.get("has_transformation")),
        "replaces_resource_key": _clean(payload.get("replaces_resource_key", "")),
        "resource_scope": _clean(payload.get("resource_scope", "")),
        "resource_payload_json": resource_payload_json,
        "resource_notes": _clean(payload.get("resource_notes", "")),
        "provides_bonus": bool(payload.get("provides_bonus")),
        "bonus_target": bonus_target,
        "bonus_applies_to": bonus_applies_to,
        "bonus_amount_source": bonus_amount_source,
        "bonus_amount_value": _clean(payload.get("bonus_amount_value", "")),
        "bonus_operator": bonus_operator,
        "has_custom_action": bool(payload.get("has_custom_action")),
        "action_name": _clean(payload.get("action_name", "")),
        "action_description": _clean(payload.get("action_description", "")),
        "action_cost_value": _clean(payload.get("action_cost_value", "")),
        "action_cost_resource": action_cost_resource,
    }


def _normalize_incompatible_techniques(raw_value) -> list[str]:
    parsed = _parse_json_value(raw_value, None)
    values = parsed if isinstance(parsed, list) else re.split(r"[\r\n,]+", str(raw_value or ""))
    seen: set[str] = set()
    normalized: list[str] = []
    for value in values:
        clean_value = _clean(value)
        if not clean_value:
            continue
        key = clean_value.casefold()
        if key in seen:
            continue
        seen.add(key)
        normalized.append(clean_value)
    return normalized


def _slugify_resource_key(*parts: object) -> str:
    text = "_".join(_clean(part) for part in parts if _clean(part))
    slug = re.sub(r"[^a-z0-9]+", "_", text.casefold()).strip("_")
    return slug or "technique_resource"


def _custom_resource_entries_from_levels(row: dict) -> list[dict]:
    technique_name = _clean(row.get("name", ""))
    entries: list[dict] = []
    for index, raw_payload in enumerate(
        (
            row.get("level_1_system_json", ""),
            row.get("level_2_system_json", ""),
            row.get("level_3_system_json", ""),
        ),
        start=1,
    ):
        payload = _normalize_level_system_payload(raw_payload)
        if payload.get("has_clock"):
            clock_name = _clean(payload.get("clock_name", "")) or technique_name or f"Technique Clock {index}"
            clock_max = _clean(payload.get("clock_max", ""))
            if clock_max:
                entries.append(
                    {
                        "level": index,
                        "resource_type": "tracker",
                        "resource_key": _slugify_resource_key(technique_name, clock_name, "clock"),
                        "display_name": clock_name,
                        "starting_value": _clean(payload.get("clock_starting_value", "")) or "0",
                        "maximum_value": clock_max,
                        "scope": "",
                        "payload": {
                            "tracker_style": "clock",
                            "always_show_max": True,
                        },
                    }
                )
        if payload.get("has_alt_resource") or payload.get("has_transformation"):
            resource_name = _clean(payload.get("resource_name", "")) or technique_name or f"Technique Resource {index}"
            resource_payload = _parse_json_value(payload.get("resource_payload_json", ""), {})
            if not isinstance(resource_payload, dict):
                resource_payload = {}
            resource_scope = _clean(payload.get("resource_scope", "")) or (
                "transformation" if payload.get("has_transformation") else ""
            )
            replaces_resource_key = _clean(payload.get("replaces_resource_key", ""))
            if payload.get("has_transformation") or "transform" in resource_scope.casefold():
                resource_payload["transformation_only"] = True
            entries.append(
                {
                    "level": index,
                    "resource_type": "alt_resource" if payload.get("has_alt_resource") else "meta",
                    "resource_key": _slugify_resource_key(technique_name, resource_name, "resource"),
                    "display_name": resource_name,
                    "replaces_resource_key": replaces_resource_key,
                    "starting_value": _clean(payload.get("resource_starting_value", "")),
                    "maximum_value": _clean(payload.get("resource_maximum_value", "")),
                    "scope": resource_scope,
                    "notes": _clean(payload.get("resource_notes", "")),
                    "payload": resource_payload,
                }
            )
    return entries


def _custom_resource_override_from_levels(row: dict) -> dict:
    technique_name = _clean(row.get("name", ""))
    selected_entry = None
    for entry in _custom_resource_entries_from_levels(row):
        resource_type = _clean(entry.get("resource_type", "")).casefold()
        payload = dict(entry.get("payload") or {}) if isinstance(entry.get("payload"), dict) else {}
        scope = _clean(entry.get("scope", "")).casefold()
        if resource_type == "alt_resource" or "transform" in scope or bool(payload.get("transformation_only")):
            selected_entry = entry
    if not selected_entry:
        return {}
    payload_info = dict(selected_entry.get("payload") or {}) if isinstance(selected_entry.get("payload"), dict) else {}
    selected_scope = _clean(selected_entry.get("scope", ""))
    selected_replaces_resource_key = _clean(selected_entry.get("replaces_resource_key", ""))
    return {
        "alt_resource": (
            "1"
            if _clean(selected_entry.get("resource_type", "")).casefold() == "alt_resource"
            or selected_replaces_resource_key
            or "transform" in selected_scope.casefold()
            or bool(payload_info.get("transformation_only"))
            else ""
        ),
        "resource_name": _clean(selected_entry.get("display_name", "")) or technique_name,
        "resource_starting_value": _clean(selected_entry.get("starting_value", "")),
        "resource_maximum_value": _clean(selected_entry.get("maximum_value", "")),
        "replaces_resource_key": selected_replaces_resource_key,
        "resource_scope": selected_scope,
        "resource_payload_json": _serialize_json_text(payload_info),
        "resource_notes": _clean(selected_entry.get("notes", "")),
    }


@lru_cache(maxsize=1)
def _v2_resource_system_overrides() -> dict[str, dict]:
    if not os.path.exists(V2_TECHNIQUE_DB_PATH):
        return {}
    conn = sqlite3.connect(V2_TECHNIQUE_DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT
                t.display_name AS technique_name,
                r.resource_type,
                r.replaces_resource_key,
                r.scope,
                r.display_name AS resource_name,
                r.starting_value,
                r.starting_value_formula,
                r.maximum_value,
                r.maximum_value_formula,
                r.payload_json,
                r.notes
            FROM dawn_reference_resource_systems r
            JOIN dawn_reference_techniques t
              ON t.technique_key = r.technique_key
            ORDER BY
                CASE
                    WHEN trim(coalesce(r.replaces_resource_key, '')) != '' THEN 0
                    WHEN lower(trim(coalesce(r.scope, ''))) LIKE '%transform%' THEN 1
                    ELSE 2
                END,
                r.level ASC,
                t.display_name COLLATE NOCASE
            """
        ).fetchall()
    except Exception:
        conn.close()
        return {}
    finally:
        try:
            conn.close()
        except Exception:
            pass
    overrides: dict[str, dict] = {}
    for row in rows:
        technique_name = _clean(row["technique_name"])
        if not technique_name:
            continue
        key = technique_name.casefold()
        if key in overrides:
            continue
        starting_value = _clean(row["starting_value"])
        if not starting_value:
            starting_value = _clean(row["starting_value_formula"])
        maximum_value = _clean(row["maximum_value"])
        if not maximum_value:
            maximum_value = _clean(row["maximum_value_formula"])
        replaces_resource_key = _clean(row["replaces_resource_key"])
        scope = _clean(row["scope"])
        payload_json = _clean(row["payload_json"])
        overrides[key] = {
            "alt_resource": "1" if replaces_resource_key or _clean(row["resource_type"]).casefold() == "alt_resource" else "",
            "resource_name": _clean(row["resource_name"]),
            "resource_starting_value": starting_value,
            "resource_maximum_value": maximum_value,
            "replaces_resource_key": replaces_resource_key,
            "resource_scope": scope,
            "resource_payload_json": payload_json,
            "resource_notes": _clean(row["notes"]),
        }
    return overrides


@lru_cache(maxsize=1)
def _list_techniques_from_db() -> tuple[dict, ...]:
    bootstrap_reference_data()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                name,
                archetype,
                keywords,
                complexity,
                level_1_name,
                level_1_description,
                level_2_name,
                level_2_description,
                level_3_name,
                level_3_description,
                clock_seg,
                is_custom,
                level_1_system_json,
                level_2_system_json,
                level_3_system_json,
                incompatible_techniques_json
            FROM techniques
            ORDER BY name COLLATE NOCASE
            """
        ).fetchall()
    resource_overrides = _v2_resource_system_overrides()
    normalized_rows = []
    for row in rows:
        normalized = dict(row)
        for field_name in (
            "name",
            "archetype",
            "keywords",
            "complexity",
            "level_1_name",
            "level_1_description",
            "level_2_name",
            "level_2_description",
            "level_3_name",
            "level_3_description",
            "clock_seg",
        ):
            normalized[field_name] = _clean(normalized.get(field_name, ""))
        normalized["is_custom"] = bool(int(normalized.get("is_custom", 0) or 0))
        normalized["level_1_system_json"] = _clean(normalized.get("level_1_system_json", ""))
        normalized["level_2_system_json"] = _clean(normalized.get("level_2_system_json", ""))
        normalized["level_3_system_json"] = _clean(normalized.get("level_3_system_json", ""))
        normalized["level_systems"] = [
            _normalize_level_system_payload(normalized.get("level_1_system_json", "")),
            _normalize_level_system_payload(normalized.get("level_2_system_json", "")),
            _normalize_level_system_payload(normalized.get("level_3_system_json", "")),
        ]
        normalized["incompatible_techniques"] = _normalize_incompatible_techniques(
            normalized.get("incompatible_techniques_json", "")
        )
        normalized["resource_entries"] = _custom_resource_entries_from_levels(normalized)
        override = resource_overrides.get(_clean(normalized.get("name", "")).casefold(), {})
        if not override:
            override = _custom_resource_override_from_levels(normalized)
        normalized["alt_resource"] = _clean(override.get("alt_resource", ""))
        normalized["resource_name"] = _clean(override.get("resource_name", ""))
        normalized["resource_starting_value"] = _clean(override.get("resource_starting_value", ""))
        normalized["resource_maximum_value"] = _clean(override.get("resource_maximum_value", ""))
        normalized["replaces_resource_key"] = _clean(override.get("replaces_resource_key", ""))
        normalized["resource_scope"] = _clean(override.get("resource_scope", ""))
        normalized["resource_payload_json"] = _clean(override.get("resource_payload_json", ""))
        normalized["resource_notes"] = _clean(override.get("resource_notes", ""))
        normalized["tagline"] = normalized.get("keywords", "")
        normalized["level_names"] = [
            normalized.get("level_1_name", "") or "Level I",
            normalized.get("level_2_name", "") or "Level II",
            normalized.get("level_3_name", "") or "Level III",
        ]
        normalized["details_by_level"] = [
            normalized.get("level_1_description", ""),
            normalized.get("level_2_description", ""),
            normalized.get("level_3_description", ""),
        ]
        normalized_rows.append(normalized)
    return tuple(normalized_rows)


@lru_cache(maxsize=1)
def _list_boons_from_db() -> tuple[dict, ...]:
    bootstrap_reference_data()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                outlook,
                boon,
                description
            FROM boons
            ORDER BY outlook COLLATE NOCASE, boon COLLATE NOCASE
            """
        ).fetchall()
    return tuple(dict(row) for row in rows)


@lru_cache(maxsize=1)
def _technique_lookup_map() -> dict[str, dict]:
    return {
        _clean(row.get("name", "")).casefold(): dict(row)
        for row in _list_techniques_from_db()
        if _clean(row.get("name", ""))
    }


@lru_cache(maxsize=1)
def _boon_lookup_map() -> dict[tuple[str, str], dict]:
    return {
        (_clean(row.get("outlook", "")).casefold(), _clean(row.get("boon", "")).casefold()): dict(row)
        for row in _list_boons_from_db()
        if _clean(row.get("outlook", "")) and _clean(row.get("boon", ""))
    }


def list_techniques() -> list[dict]:
    return [dict(row) for row in _list_techniques_from_db()]


def get_technique(name: str) -> dict | None:
    target = _clean(name).casefold()
    row = _technique_lookup_map().get(target)
    return dict(row) if row else None


def list_boons() -> list[dict]:
    return [dict(row) for row in _list_boons_from_db()]


def list_boons_for_outlook(outlook: str) -> list[dict]:
    target = _clean(outlook).casefold()
    return [row for row in list_boons() if _clean(row.get("outlook", "")).casefold() == target]


def get_boon(outlook: str, boon: str) -> dict | None:
    target_outlook = _clean(outlook).casefold()
    target_boon = _clean(boon).casefold()
    row = _boon_lookup_map().get((target_outlook, target_boon))
    return dict(row) if row else None


def list_status_effects() -> list[dict]:
    bootstrap_reference_data()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM status_effects
            ORDER BY category COLLATE NOCASE, name COLLATE NOCASE
            """
        ).fetchall()
    return [dict(row) for row in rows]


def get_status_effect(name: str) -> dict | None:
    bootstrap_reference_data()
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT *
            FROM status_effects
            WHERE lower(name) = lower(?)
            LIMIT 1
            """,
            (_clean(name),),
        ).fetchone()
    return dict(row) if row else None


def list_action_references(action_group: str) -> list[dict]:
    bootstrap_reference_data()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM action_references
            WHERE lower(action_group) = lower(?)
            ORDER BY category COLLATE NOCASE, name COLLATE NOCASE
            """,
            (_clean(action_group),),
        ).fetchall()
    return [dict(row) for row in rows]


def get_action_reference(action_group: str, name: str) -> dict | None:
    bootstrap_reference_data()
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT *
            FROM action_references
            WHERE lower(action_group) = lower(?) AND lower(name) = lower(?)
            LIMIT 1
            """,
            (_clean(action_group), _clean(name)),
        ).fetchone()
    return dict(row) if row else None


def update_technique(original_name: str, data: dict) -> bool:
    new_name = _clean(data.get("name", ""))
    if not new_name:
        return False
    existing = get_technique(new_name)
    if existing is not None and _clean(existing.get("name", "")).casefold() != _clean(original_name).casefold():
        return False
    bootstrap_reference_data()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE techniques
            SET
                name = ?,
                archetype = ?,
                keywords = ?,
                complexity = ?,
                level_1_name = ?,
                level_1_description = ?,
                level_2_name = ?,
                level_2_description = ?,
                level_3_name = ?,
                level_3_description = ?,
                clock_seg = ?,
                level_1_system_json = ?,
                level_2_system_json = ?,
                level_3_system_json = ?,
                incompatible_techniques_json = ?
            WHERE lower(name) = lower(?)
            """,
            (
                new_name,
                _clean(data.get("archetype", "")),
                _clean(data.get("keywords", "")),
                _clean(data.get("complexity", "")) or "0",
                _clean(data.get("level_1_name", "")),
                _clean(data.get("level_1_description", "")),
                _clean(data.get("level_2_name", "")),
                _clean(data.get("level_2_description", "")),
                _clean(data.get("level_3_name", "")),
                _clean(data.get("level_3_description", "")),
                _clean(data.get("clock_seg", "")),
                _serialize_json_text(_normalize_level_system_payload(data.get("level_1_system", ""))),
                _serialize_json_text(_normalize_level_system_payload(data.get("level_2_system", ""))),
                _serialize_json_text(_normalize_level_system_payload(data.get("level_3_system", ""))),
                _serialize_json_text(_normalize_incompatible_techniques(data.get("incompatible_techniques", ""))),
                _clean(original_name),
            ),
        )
        conn.commit()
        updated = cur.rowcount > 0
    if updated:
        _invalidate_reference_caches()
    return updated


def create_technique(data: dict) -> bool:
    name = _clean(data.get("name", ""))
    if not name or get_technique(name) is not None:
        return False
    bootstrap_reference_data()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO techniques (
                name, archetype, keywords, complexity,
                level_1_name, level_1_description,
                level_2_name, level_2_description,
                level_3_name, level_3_description,
                clock_seg, is_custom,
                level_1_system_json, level_2_system_json, level_3_system_json,
                incompatible_techniques_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name,
                _clean(data.get("archetype", "")),
                _clean(data.get("keywords", "")),
                _clean(data.get("complexity", "")) or "0",
                _clean(data.get("level_1_name", "")),
                _clean(data.get("level_1_description", "")),
                _clean(data.get("level_2_name", "")),
                _clean(data.get("level_2_description", "")),
                _clean(data.get("level_3_name", "")),
                _clean(data.get("level_3_description", "")),
                _clean(data.get("clock_seg", "")),
                1,
                _serialize_json_text(_normalize_level_system_payload(data.get("level_1_system", ""))),
                _serialize_json_text(_normalize_level_system_payload(data.get("level_2_system", ""))),
                _serialize_json_text(_normalize_level_system_payload(data.get("level_3_system", ""))),
                _serialize_json_text(_normalize_incompatible_techniques(data.get("incompatible_techniques", ""))),
            ),
        )
        conn.commit()
    _invalidate_reference_caches()
    return True


def delete_technique(name: str) -> bool:
    bootstrap_reference_data()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM techniques WHERE lower(name) = lower(?) AND coalesce(is_custom, 0) = 1",
            (_clean(name),),
        )
        conn.commit()
        deleted = cur.rowcount > 0
    if deleted:
        _invalidate_reference_caches()
    return deleted


def update_boon(original_outlook: str, original_boon: str, data: dict) -> bool:
    new_outlook = _clean(data.get("outlook", ""))
    new_boon = _clean(data.get("boon", ""))
    if not new_outlook or not new_boon:
        return False
    existing = get_boon(new_outlook, new_boon)
    if existing is not None and (
        _clean(existing.get("outlook", "")).casefold() != _clean(original_outlook).casefold()
        or _clean(existing.get("boon", "")).casefold() != _clean(original_boon).casefold()
    ):
        return False
    bootstrap_reference_data()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE boons
            SET outlook = ?, boon = ?, description = ?
            WHERE lower(outlook) = lower(?) AND lower(boon) = lower(?)
            """,
            (
                new_outlook,
                new_boon,
                _clean(data.get("description", "")),
                _clean(original_outlook),
                _clean(original_boon),
            ),
        )
        conn.commit()
        updated = cur.rowcount > 0
    if updated:
        _invalidate_reference_caches()
    return updated


def create_boon(data: dict) -> bool:
    outlook = _clean(data.get("outlook", ""))
    boon = _clean(data.get("boon", ""))
    if not outlook or not boon or get_boon(outlook, boon) is not None:
        return False
    bootstrap_reference_data()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO boons (outlook, boon, description)
            VALUES (?, ?, ?)
            """,
            (outlook, boon, _clean(data.get("description", ""))),
        )
        conn.commit()
    _invalidate_reference_caches()
    return True


def delete_boon(outlook: str, boon: str) -> bool:
    bootstrap_reference_data()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM boons WHERE lower(outlook) = lower(?) AND lower(boon) = lower(?)",
            (_clean(outlook), _clean(boon)),
        )
        conn.commit()
        deleted = cur.rowcount > 0
    if deleted:
        _invalidate_reference_caches()
    return deleted


def update_status_effect(original_name: str, data: dict) -> bool:
    bootstrap_reference_data()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE status_effects
            SET name = ?,
                category = ?,
                rule_text = ?,
                removal_text = ?
            WHERE lower(name) = lower(?)
            """,
            (
                _clean(data.get("name", "")),
                _clean(data.get("category", "")),
                _clean(data.get("rule_text", "")),
                _clean(data.get("removal_text", "")),
                _clean(original_name),
            ),
        )
        conn.commit()
        return cur.rowcount > 0


def create_status_effect(data: dict) -> bool:
    bootstrap_reference_data()
    with get_connection() as conn:
        cur = conn.cursor()
        try:
            cur.execute(
                """
                INSERT INTO status_effects (
                    name,
                    category,
                    rule_text,
                    removal_text
                ) VALUES (?, ?, ?, ?)
                """,
                (
                    _clean(data.get("name", "")),
                    _clean(data.get("category", "")),
                    _clean(data.get("rule_text", "")),
                    _clean(data.get("removal_text", "")),
                ),
            )
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False


def delete_status_effect(name: str) -> bool:
    bootstrap_reference_data()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM status_effects WHERE lower(name) = lower(?)",
            (_clean(name),),
        )
        conn.commit()
        return cur.rowcount > 0


def update_action_reference(original_group: str, original_name: str, data: dict) -> bool:
    bootstrap_reference_data()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE action_references
            SET action_group = ?,
                name = ?,
                category = ?,
                cost = ?,
                description = ?,
                details = ?
            WHERE lower(action_group) = lower(?) AND lower(name) = lower(?)
            """,
            (
                _clean(data.get("action_group", "")),
                _clean(data.get("name", "")),
                _clean(data.get("category", "")),
                _clean(data.get("cost", "")),
                _clean(data.get("description", "")),
                _clean(data.get("details", "")),
                _clean(original_group),
                _clean(original_name),
            ),
        )
        conn.commit()
        return cur.rowcount > 0


def create_action_reference(data: dict) -> bool:
    bootstrap_reference_data()
    with get_connection() as conn:
        cur = conn.cursor()
        try:
            cur.execute(
                """
                INSERT INTO action_references (
                    action_group,
                    name,
                    category,
                    cost,
                    description,
                    details
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    _clean(data.get("action_group", "")),
                    _clean(data.get("name", "")),
                    _clean(data.get("category", "")),
                    _clean(data.get("cost", "")),
                    _clean(data.get("description", "")),
                    _clean(data.get("details", "")),
                ),
            )
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False


def delete_action_reference(action_group: str, name: str) -> bool:
    bootstrap_reference_data()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM action_references WHERE lower(action_group) = lower(?) AND lower(name) = lower(?)",
            (_clean(action_group), _clean(name)),
        )
        conn.commit()
        return cur.rowcount > 0


def upsert_lookup_view(
    message_id: int,
    channel_id: int,
    owner_id: int,
    entry_type: str,
    view_mode: str,
    primary_key: str,
    secondary_key: str = "",
):
    init_db()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO lookup_views (
                message_id,
                channel_id,
                owner_id,
                entry_type,
                view_mode,
                primary_key,
                secondary_key
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(message_id) DO UPDATE SET
                channel_id = excluded.channel_id,
                owner_id = excluded.owner_id,
                entry_type = excluded.entry_type,
                view_mode = excluded.view_mode,
                primary_key = excluded.primary_key,
                secondary_key = excluded.secondary_key
            """,
            (
                int(message_id),
                int(channel_id or 0),
                int(owner_id or 0),
                _clean(entry_type),
                _clean(view_mode),
                _clean(primary_key),
                _clean(secondary_key),
            ),
        )
        conn.commit()


def delete_lookup_view(message_id: int):
    init_db()
    with get_connection() as conn:
        conn.execute("DELETE FROM lookup_views WHERE message_id = ?", (int(message_id),))
        conn.commit()


def list_lookup_views() -> list[dict]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM lookup_views
            ORDER BY message_id
            """
        ).fetchall()
    return [dict(row) for row in rows]
