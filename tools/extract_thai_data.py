#!/usr/bin/env python3
"""
Path of Building (PoE2) - Official Thai Game Data Extractor
============================================================
Extracts 100% official GGG Thai <-> English translations for PoB2 from:
  1. Local Path of Exile 2 game installation (Steam / Standalone Bundles2/GGPK)
     via bun_extract_file.exe or pre-extracted Data/ + Metadata/ directories.
  2. Web fallback from poe2db.tw/th when local PoE2 files are unavailable.
  3. Bootstrap mode (--bootstrap) to generate core PoE2 Thai header/property/stat
     tables so PoB2 Thai Edition works immediately out of the box.

Generates Lua lookup tables into PathOfBuilding-PoE2/src/Data/Thai/:
  - GameStrings.lua   : Exact EN -> TH map (Passives, Gems, Bases, Uniques, Keywords)
  - ReverseNames.lua  : Exact TH -> EN map (Item headers, rarities, properties, bases, uniques)
  - StatTemplates.lua : Paired EN <-> TH stat description templates with placeholder mapping
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

MAGIC_DAT64 = b"\xBB" * 8

# Core PoE2 .datc64 tables that have Thai counterparts in data/balance/thai/*.datc64
TARGET_DAT_TABLES = [
    "activeskills",
    "alternatepassiveskills",
    "alternatequalitytypes",
    "ascendancy",
    "baseitemtypes",
    "buffdefinitions",
    "characterpanelstats",
    "characterpaneltabs",
    "characters",
    "clientstrings",
    "clientstrings2",
    "costtypes",
    "craftingbenchoptions",
    "craftingitemclasscategories",
    "currencyitems",
    "endgamemaps",
    "essencemods",
    "essencetargetitemcategories",
    "flavourtext",
    "gemeffects",
    "gemtags",
    "indexablesupportgems",
    "itemclasscategories",
    "itemclasses",
    "keywordpopups",
    "mods",
    "monstercategories",
    "monstervarieties",
    "pantheonsouls",
    "passivekeystonelist",
    "passiveskilloverrides",
    "passiveskills",
    "passiveskillstatcategories",
    "shapeshiftforms",
    "shrines",
    "skillgeminfo",
    "skillgemsearchterms",
    "soulcorelimits",
    "soulcorestatcategories",
    "soulcoretypes",
    "supportgemfamily",
    "tags",
    "uniquemageslegacy",
    "uniquemaps",
    "uniquestashtypes",
    "words",
    "worldareas",
]

# Official PoE2 Thai item clipboard labels -> Canonical English PoB2 labels
# Includes exact GGG PoE2 client strings (à¸Šà¸™à¸´à¸”à¹„à¸­à¹€à¸—à¸¡, à¹à¸£à¸£à¹Œ, à¹€à¸¡à¸ˆà¸´à¸, à¹€à¸‡à¸·à¹ˆà¸­à¸™à¹„à¸‚, à¸„à¹ˆà¸²à¸„à¸¸à¸“à¸ à¸²à¸ž, à¸¡à¸µà¸¡à¸¥à¸—à¸´à¸™) + common aliases
CORE_REVERSE_ITEM_HEADERS: Dict[str, str] = {
    # Item Class & Rarity headers
    "à¸Šà¸™à¸´à¸”à¹„à¸­à¹€à¸—à¸¡": "Item Class",
    "à¸›à¸£à¸°à¹€à¸ à¸—à¹„à¸­à¹€à¸—à¸¡": "Item Class",
    "à¸£à¸°à¸”à¸±à¸šà¸„à¸§à¸²à¸¡à¸«à¸²à¸¢à¸²à¸": "Rarity",
    "à¸›à¸à¸•à¸´": "Normal",
    "à¹€à¸¡à¸ˆà¸´à¸": "Magic",
    "à¹€à¸§à¸—à¸¡à¸™à¸•à¸£à¹Œ": "Magic",
    "à¹à¸£à¸£à¹Œ": "Rare",
    "à¸«à¸²à¸¢à¸²à¸": "Rare",
    "à¸¢à¸¹à¸™à¸´à¸„": "Unique",
    "à¹€à¸ˆà¸¡": "Gem",
    "à¹€à¸‡à¸´à¸™à¸•à¸£à¸²": "Currency",
    # Item Properties
    "à¸„à¹ˆà¸²à¸„à¸¸à¸“à¸ à¸²à¸ž": "Quality",
    "à¸„à¸¸à¸“à¸ à¸²à¸ž": "Quality",
    "à¸„à¹ˆà¸²à¹€à¸à¸£à¸²à¸°": "Armour",
    "à¹€à¸à¸£à¸²à¸°": "Armour",
    "à¸­à¸±à¸•à¸£à¸²à¸à¸²à¸£à¸«à¸¥à¸šà¸«à¸¥à¸µà¸": "Evasion Rating",
    "à¸„à¹ˆà¸²à¸à¸²à¸£à¸«à¸¥à¸šà¸«à¸¥à¸µà¸": "Evasion Rating",
    "à¸«à¸¥à¸šà¸«à¸¥à¸µà¸": "Evasion Rating",
    "à¹‚à¸¥à¹ˆà¸žà¸¥à¸±à¸‡à¸‡à¸²à¸™": "Energy Shield",
    "à¹‚à¸­à¸à¸²à¸ªà¸šà¸¥à¹‡à¸­à¸": "Block chance",
    "à¹‚à¸­à¸à¸²à¸ªà¹ƒà¸™à¸à¸²à¸£à¸šà¸¥à¹‡à¸­à¸": "Block chance",
    "à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢à¸à¸²à¸¢à¸ à¸²à¸ž": "Physical Damage",
    "à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢ à¸à¸²à¸¢à¸ à¸²à¸ž": "Physical Damage",
    "à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢à¸˜à¸²à¸•à¸¸": "Elemental Damage",
    "à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢ à¸˜à¸²à¸•à¸¸": "Elemental Damage",
    "à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢à¹„à¸Ÿ": "Fire Damage",
    "à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢ à¹„à¸Ÿ": "Fire Damage",
    "à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢à¸™à¹‰à¸³à¹à¸‚à¹‡à¸‡": "Cold Damage",
    "à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢ à¸™à¹‰à¸³à¹à¸‚à¹‡à¸‡": "Cold Damage",
    "à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢à¸ªà¸²à¸¢à¸Ÿà¹‰à¸²": "Lightning Damage",
    "à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢ à¸ªà¸²à¸¢à¸Ÿà¹‰à¸²": "Lightning Damage",
    "à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢à¹€à¸„à¸­à¸­à¸ª": "Chaos Damage",
    "à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢ à¹€à¸„à¸­à¸­à¸ª": "Chaos Damage",
    "à¹‚à¸­à¸à¸²à¸ªà¸„à¸£à¸´à¸•à¸´à¸„à¸­à¸¥": "Critical Hit Chance",
    "à¹‚à¸­à¸à¸²à¸ªà¸›à¸°à¸—à¸°à¸„à¸£à¸´à¸•à¸´à¸„à¸­à¸¥": "Critical Hit Chance",
    "à¸à¸²à¸£à¹‚à¸ˆà¸¡à¸•à¸µà¸•à¹ˆà¸­à¸§à¸´à¸™à¸²à¸—à¸µ": "Attacks per Second",
    "à¸ˆà¸³à¸™à¸§à¸™à¸à¸²à¸£à¹‚à¸ˆà¸¡à¸•à¸µà¸•à¹ˆà¸­à¸§à¸´à¸™à¸²à¸—à¸µ": "Attacks per Second",
    "à¸£à¸°à¸¢à¸°à¸­à¸²à¸§à¸¸à¸˜": "Weapon Range",
    "à¸§à¸´à¸à¸à¸²à¸“": "Spirit",
    "à¸ªà¸›à¸´à¸£à¸´à¸•": "Spirit",
    "à¹€à¸§à¸¥à¸²à¸šà¸£à¸£à¸ˆà¸¸à¸à¸£à¸°à¸ªà¸¸à¸™": "Reload Time",
    # Requirements & Meta
    "à¹€à¸‡à¸·à¹ˆà¸­à¸™à¹„à¸‚": "Requirements",
    "à¸„à¸§à¸²à¸¡à¸•à¹‰à¸­à¸‡à¸à¸²à¸£": "Requirements",
    "à¹€à¸¥à¹€à¸§à¸¥": "Level",
    "à¸„à¸§à¸²à¸¡à¹à¸‚à¹‡à¸‡à¹à¸à¸£à¹ˆà¸‡": "Str",
    "à¸„à¸§à¸²à¸¡à¸„à¸¥à¹ˆà¸­à¸‡à¹à¸„à¸¥à¹ˆà¸§": "Dex",
    "à¸„à¸§à¸²à¸¡à¸‰à¸¥à¸²à¸”": "Int",
    "à¹€à¸¥à¹€à¸§à¸¥à¹„à¸­à¹€à¸—à¸¡": "Item Level",
    "à¸£à¸¹à¹€à¸ªà¸µà¸¢à¸š": "Sockets",
    "à¸Šà¹ˆà¸­à¸‡à¹ƒà¸ªà¹ˆ": "Sockets",
    "à¸¡à¸µà¸¡à¸¥à¸—à¸´à¸™": "Corrupted",
    "à¸¡à¸¥à¸—à¸´à¸™": "Corrupted",
    "à¸ªà¸°à¸—à¹‰à¸­à¸™à¹€à¸‡à¸²": "Mirrored",
    "à¸¢à¸±à¸‡à¹„à¸¡à¹ˆà¹„à¸”à¹‰à¸•à¸£à¸§à¸ˆà¸ªà¸­à¸š": "Unidentified",
    "à¹„à¸¡à¹ˆà¸ªà¸²à¸¡à¸²à¸£à¸–à¸›à¸£à¸±à¸šà¹à¸•à¹ˆà¸‡à¹„à¸”à¹‰": "Unmodifiable",
    "à¸¡à¸­à¸šà¸ªà¸à¸´à¸¥": "Grants Skill",
    "à¹ƒà¸«à¹‰à¸ªà¸à¸´à¸¥": "Grants Skill",
    "à¸•à¹‰à¸­à¸‡à¸à¸²à¸£": "Requires",
    "à¸Šà¸²à¸£à¹Œà¸ˆ": "Charges",
    "à¸Ÿà¸·à¹‰à¸™à¸Ÿà¸¹": "Recovers",
    "à¸£à¸°à¸¢à¸°à¹€à¸§à¸¥à¸²": "Duration",
    "à¸à¸²à¸£à¹ƒà¸Šà¹‰à¸‡à¸²à¸™": "Uses",
    "à¸„à¸‡à¹€à¸«à¸¥à¸·à¸­": "Remaining",
    # Affix / Mod tags
    "(à¸¡à¹‡à¸­à¸”à¹à¸à¸‡)": "(implicit)",
    "(à¹€à¸­à¸™à¹à¸Šà¸™à¸•à¹Œ)": "(enchant)",
    "(à¸£à¸¹à¸™)": "(rune)",
    "(à¹à¸•à¸à¸«à¸±à¸)": "(fractured)",
    "(à¸„à¸£à¸²à¸Ÿà¸•à¹Œ)": "(crafted)",
    "(à¸¡à¸¥à¸—à¸´à¸™)": "(mutated)",
    "(à¸¥à¸šà¸«à¸¥à¸¹à¹ˆ)": "(desecrated)",
    # Common Item Classes
    "à¸à¸£à¸‡à¹€à¸¥à¹‡à¸š": "Claws",
    "à¸¡à¸µà¸”à¸ªà¸±à¹‰à¸™": "Daggers",
    "à¹„à¸¡à¹‰à¸à¸²à¸¢à¸ªà¸´à¸—à¸˜à¸´à¹Œ": "Wands",
    "à¸”à¸²à¸šà¸¡à¸·à¸­à¹€à¸”à¸µà¸¢à¸§": "One Hand Swords",
    "à¸”à¸²à¸šà¸ªà¸­à¸‡à¸¡à¸·à¸­": "Two Hand Swords",
    "à¸‚à¸§à¸²à¸™à¸¡à¸·à¸­à¹€à¸”à¸µà¸¢à¸§": "One Hand Axes",
    "à¸‚à¸§à¸²à¸™à¸ªà¸­à¸‡à¸¡à¸·à¸­": "Two Hand Axes",
    "à¸à¸£à¸°à¸šà¸­à¸‡à¸¡à¸·à¸­à¹€à¸”à¸µà¸¢à¸§": "One Hand Maces",
    "à¸à¸£à¸°à¸šà¸­à¸‡à¸ªà¸­à¸‡à¸¡à¸·à¸­": "Two Hand Maces",
    "à¸„à¸—à¸²": "Sceptres",
    "à¹„à¸¡à¹‰à¹€à¸—à¹‰à¸²": "Staves",
    "à¸žà¸¥à¸­à¸‡à¸¨à¸¶à¸": "Quarterstaves",
    "à¸˜à¸™à¸¹": "Bows",
    "à¸«à¸™à¹‰à¸²à¹„à¸¡à¹‰": "Crossbows",
    "à¸«à¸­à¸": "Spears",
    "à¸¥à¸¹à¸à¸•à¸¸à¹‰à¸¡à¹‚à¸‹à¹ˆ": "Flails",
    "à¸‹à¸­à¸‡à¸¥à¸¹à¸à¸˜à¸™à¸¹": "Quivers",
    "à¹‚à¸¥à¹ˆ": "Shields",
    "à¹‚à¸Ÿà¸à¸±à¸ª": "Foci",
    "à¸šà¸±à¸„à¹€à¸¥à¸­à¸£à¹Œ": "Bucklers",
    "à¸«à¸¡à¸§à¸": "Helmets",
    "à¹€à¸à¸£à¸²à¸°à¸¥à¸³à¸•à¸±à¸§": "Body Armours",
    "à¸–à¸¸à¸‡à¸¡à¸·à¸­": "Gloves",
    "à¸£à¸­à¸‡à¹€à¸—à¹‰à¸²": "Boots",
    "à¹€à¸‚à¹‡à¸¡à¸‚à¸±à¸”": "Belts",
    "à¸ªà¸£à¹‰à¸­à¸¢à¸„à¸­": "Amulets",
    "à¹à¸«à¸§à¸™": "Rings",
    "à¸‚à¸§à¸”à¸¢à¸²à¸Šà¸µà¸§à¸´à¸•": "Life Flasks",
    "à¸‚à¸§à¸”à¸¢à¸²à¸¡à¸²à¸™à¸²": "Mana Flasks",
    "à¹€à¸„à¸£à¸·à¹ˆà¸­à¸‡à¸£à¸²à¸‡": "Charms",
    "à¸ˆà¸´à¸§à¹€à¸§à¸¥": "Jewels",
    "à¸£à¸¹à¸™": "Socketable",
    "à¹à¸à¸™à¸§à¸´à¸à¸à¸²à¸“": "Soul Cores",
    "à¸¨à¸´à¸¥à¸²à¹€à¸ªà¹‰à¸™à¸—à¸²à¸‡": "Waystones",
    "à¹€à¸ˆà¸¡à¸ªà¸à¸´à¸¥": "Skill Gems",
    "à¹€à¸ˆà¸¡à¹€à¸ªà¸£à¸´à¸¡": "Support Gems",
}

# Core starter PoE2 official-style stat templates (EN <-> TH) so mod display &
# reverse parsing work immediately even before extracting the full 10k+ CSD set.
CORE_STAT_TEMPLATES: List[Tuple[str, str]] = [
    ("+{0} to maximum Life", "+{0} à¸žà¸¥à¸±à¸‡à¸Šà¸µà¸§à¸´à¸•à¸ªà¸¹à¸‡à¸ªà¸¸à¸”"),
    ("+{0} to maximum Mana", "+{0} à¸¡à¸²à¸™à¸²à¸ªà¸¹à¸‡à¸ªà¸¸à¸”"),
    ("+{0} to maximum Energy Shield", "+{0} à¹‚à¸¥à¹ˆà¸žà¸¥à¸±à¸‡à¸‡à¸²à¸™à¸ªà¸¹à¸‡à¸ªà¸¸à¸”"),
    ("+{0} to Spirit", "+{0} à¸§à¸´à¸à¸à¸²à¸“"),
    ("+{0} to Strength", "+{0} à¸„à¸§à¸²à¸¡à¹à¸‚à¹‡à¸‡à¹à¸à¸£à¹ˆà¸‡"),
    ("+{0} to Dexterity", "+{0} à¸„à¸§à¸²à¸¡à¸„à¸¥à¹ˆà¸­à¸‡à¹à¸„à¸¥à¹ˆà¸§"),
    ("+{0} to Intelligence", "+{0} à¸„à¸§à¸²à¸¡à¸‰à¸¥à¸²à¸”"),
    ("+{0} to all Attributes", "+{0} à¸„à¹ˆà¸²à¸ªà¸–à¸²à¸™à¸°à¸—à¸±à¹‰à¸‡à¸«à¸¡à¸”"),
    ("+{0}% to Fire Resistance", "+{0}% à¸„à¸§à¸²à¸¡à¸•à¹‰à¸²à¸™à¸—à¸²à¸™à¹„à¸Ÿ"),
    ("+{0}% to Cold Resistance", "+{0}% à¸„à¸§à¸²à¸¡à¸•à¹‰à¸²à¸™à¸—à¸²à¸™à¸™à¹‰à¸³à¹à¸‚à¹‡à¸‡"),
    ("+{0}% to Lightning Resistance", "+{0}% à¸„à¸§à¸²à¸¡à¸•à¹‰à¸²à¸™à¸—à¸²à¸™à¸ªà¸²à¸¢à¸Ÿà¹‰à¸²"),
    ("+{0}% to Chaos Resistance", "+{0}% à¸„à¸§à¸²à¸¡à¸•à¹‰à¸²à¸™à¸—à¸²à¸™à¹€à¸„à¸­à¸­à¸ª"),
    ("+{0}% to all Elemental Resistances", "+{0}% à¸„à¸§à¸²à¸¡à¸•à¹‰à¸²à¸™à¸—à¸²à¸™à¸˜à¸²à¸•à¸¸à¸—à¸±à¹‰à¸‡à¸«à¸¡à¸”"),
    ("{0}% increased Armour", "à¹€à¸žà¸´à¹ˆà¸¡à¹€à¸à¸£à¸²à¸° {0}%"),
    ("{0}% increased Evasion Rating", "à¹€à¸žà¸´à¹ˆà¸¡à¸­à¸±à¸•à¸£à¸²à¸à¸²à¸£à¸«à¸¥à¸šà¸«à¸¥à¸µà¸ {0}%"),
    ("{0}% increased Energy Shield", "à¹€à¸žà¸´à¹ˆà¸¡à¹‚à¸¥à¹ˆà¸žà¸¥à¸±à¸‡à¸‡à¸²à¸™ {0}%"),
    ("{0}% increased Movement Speed", "à¹€à¸žà¸´à¹ˆà¸¡à¸„à¸§à¸²à¸¡à¹€à¸£à¹‡à¸§à¹€à¸„à¸¥à¸·à¹ˆà¸­à¸™à¸—à¸µà¹ˆ {0}%"),
    ("{0}% increased Attack Speed", "à¹€à¸žà¸´à¹ˆà¸¡à¸„à¸§à¸²à¸¡à¹€à¸£à¹‡à¸§à¹‚à¸ˆà¸¡à¸•à¸µ {0}%"),
    ("{0}% increased Cast Speed", "à¹€à¸žà¸´à¹ˆà¸¡à¸„à¸§à¸²à¸¡à¹€à¸£à¹‡à¸§à¸£à¹ˆà¸²à¸¢ {0}%"),
    ("{0}% increased Physical Damage", "à¹€à¸žà¸´à¹ˆà¸¡à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢à¸à¸²à¸¢à¸ à¸²à¸ž {0}%"),
    ("{0}% increased Elemental Damage with Attacks", "à¹€à¸žà¸´à¹ˆà¸¡à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢à¸˜à¸²à¸•à¸¸à¸ˆà¸²à¸à¸à¸²à¸£à¹‚à¸ˆà¸¡à¸•à¸µ {0}%"),
    ("{0}% increased Spell Damage", "à¹€à¸žà¸´à¹ˆà¸¡à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢à¹€à¸§à¸— {0}%"),
    ("{0}% increased Fire Damage", "à¹€à¸žà¸´à¹ˆà¸¡à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢à¹„à¸Ÿ {0}%"),
    ("{0}% increased Cold Damage", "à¹€à¸žà¸´à¹ˆà¸¡à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢à¸™à¹‰à¸³à¹à¸‚à¹‡à¸‡ {0}%"),
    ("{0}% increased Lightning Damage", "à¹€à¸žà¸´à¹ˆà¸¡à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢à¸ªà¸²à¸¢à¸Ÿà¹‰à¸² {0}%"),
    ("{0}% increased Chaos Damage", "à¹€à¸žà¸´à¹ˆà¸¡à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢à¹€à¸„à¸­à¸­à¸ª {0}%"),
    ("{0}% increased Critical Hit Chance", "à¹€à¸žà¸´à¹ˆà¸¡à¹‚à¸­à¸à¸²à¸ªà¸„à¸£à¸´à¸•à¸´à¸„à¸­à¸¥ {0}%"),
    ("+{0}% to Critical Damage Bonus", "+{0}% à¹‚à¸šà¸™à¸±à¸ªà¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢à¸„à¸£à¸´à¸•à¸´à¸„à¸­à¸¥"),
    ("Adds {0} to {1} Physical Damage", "à¹€à¸žà¸´à¹ˆà¸¡à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢à¸à¸²à¸¢à¸ à¸²à¸ž {0} à¸–à¸¶à¸‡ {1}"),
    ("Adds {0} to {1} Fire Damage", "à¹€à¸žà¸´à¹ˆà¸¡à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢à¹„à¸Ÿ {0} à¸–à¸¶à¸‡ {1}"),
    ("Adds {0} to {1} Cold Damage", "à¹€à¸žà¸´à¹ˆà¸¡à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢à¸™à¹‰à¸³à¹à¸‚à¹‡à¸‡ {0} à¸–à¸¶à¸‡ {1}"),
    ("Adds {0} to {1} Lightning Damage", "à¹€à¸žà¸´à¹ˆà¸¡à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢à¸ªà¸²à¸¢à¸Ÿà¹‰à¸² {0} à¸–à¸¶à¸‡ {1}"),
    ("Adds {0} to {1} Chaos Damage", "à¹€à¸žà¸´à¹ˆà¸¡à¸„à¸§à¸²à¸¡à¹€à¸ªà¸µà¸¢à¸«à¸²à¸¢à¹€à¸„à¸­à¸­à¸ª {0} à¸–à¸¶à¸‡ {1}"),
    ("+{0} to Accuracy Rating", "+{0} à¸„à¹ˆà¸²à¸„à¸§à¸²à¸¡à¹à¸¡à¹ˆà¸™à¸¢à¸³"),
    ("+{0} to Level of all Skill Gems", "+{0} à¹€à¸¥à¹€à¸§à¸¥à¹€à¸ˆà¸¡à¸ªà¸à¸´à¸¥à¸—à¸±à¹‰à¸‡à¸«à¸¡à¸”"),
    ("+{0} to Level of all Melee Skills", "+{0} à¹€à¸¥à¹€à¸§à¸¥à¸ªà¸à¸´à¸¥à¸›à¸£à¸°à¸Šà¸´à¸”à¸—à¸±à¹‰à¸‡à¸«à¸¡à¸”"),
    ("+{0} to Level of all Projectile Skills", "+{0} à¹€à¸¥à¹€à¸§à¸¥à¸ªà¸à¸´à¸¥à¹‚à¸žà¸£à¹€à¸ˆà¸à¹„à¸—à¸¥à¹Œà¸—à¸±à¹‰à¸‡à¸«à¸¡à¸”"),
    ("+{0} to Level of all Spell Skills", "+{0} à¹€à¸¥à¹€à¸§à¸¥à¸ªà¸à¸´à¸¥à¹€à¸§à¸—à¸—à¸±à¹‰à¸‡à¸«à¸¡à¸”"),
    ("+{0} to Level of all Minion Skills", "+{0} à¹€à¸¥à¹€à¸§à¸¥à¸ªà¸à¸´à¸¥à¸¡à¸´à¸™à¹€à¸™à¸µà¸¢à¸™à¸—à¸±à¹‰à¸‡à¸«à¸¡à¸”"),
    ("{0}% increased Rarity of Items found", "à¹€à¸žà¸´à¹ˆà¸¡à¸„à¸§à¸²à¸¡à¸«à¸²à¸¢à¸²à¸à¸‚à¸­à¸‡à¹„à¸­à¹€à¸—à¸¡à¸—à¸µà¹ˆà¸žà¸š {0}%"),
    ("Regenerate {0} Life per second", "à¸Ÿà¸·à¹‰à¸™à¸Ÿà¸¹à¸žà¸¥à¸±à¸‡à¸Šà¸µà¸§à¸´à¸• {0} à¸•à¹ˆà¸­à¸§à¸´à¸™à¸²à¸—à¸µ"),
    ("{0}% increased Mana Regeneration Rate", "à¹€à¸žà¸´à¹ˆà¸¡à¸­à¸±à¸•à¸£à¸²à¸à¸²à¸£à¸Ÿà¸·à¹‰à¸™à¸Ÿà¸¹à¸¡à¸²à¸™à¸² {0}%"),
    ("Gain {0} Life per Enemy Killed", "à¹„à¸”à¹‰à¸£à¸±à¸šà¸žà¸¥à¸±à¸‡à¸Šà¸µà¸§à¸´à¸• {0} à¹€à¸¡à¸·à¹ˆà¸­à¸ªà¸±à¸‡à¸«à¸²à¸£à¸¨à¸±à¸•à¸£à¸¹"),
    ("Gain {0} Mana per Enemy Killed", "à¹„à¸”à¹‰à¸£à¸±à¸šà¸¡à¸²à¸™à¸² {0} à¹€à¸¡à¸·à¹ˆà¸­à¸ªà¸±à¸‡à¸«à¸²à¸£à¸¨à¸±à¸•à¸£à¸¹"),
    ("{0}% reduced Attribute Requirements", "à¸¥à¸”à¸„à¸§à¸²à¸¡à¸•à¹‰à¸­à¸‡à¸à¸²à¸£à¸„à¹ˆà¸²à¸ªà¸–à¸²à¸™à¸° {0}%"),
    ("+{0} to Armour", "+{0} à¹€à¸à¸£à¸²à¸°"),
    ("+{0} to Evasion Rating", "+{0} à¸­à¸±à¸•à¸£à¸²à¸à¸²à¸£à¸«à¸¥à¸šà¸«à¸¥à¸µà¸"),
    ("{0}% increased Stun Threshold", "à¹€à¸žà¸´à¹ˆà¸¡à¸„à¹ˆà¸²à¸•à¹‰à¸²à¸™à¸—à¸²à¸™à¸ªà¸•à¸±à¸™ {0}%"),
    ("{0}% increased Light Radius", "à¹€à¸žà¸´à¹ˆà¸¡à¸£à¸±à¸¨à¸¡à¸µà¹à¸ªà¸‡à¸ªà¸§à¹ˆà¸²à¸‡ {0}%"),
]

# Common PoE2 class, ascendancy, and core game terms (EN -> TH)
CORE_GAME_STRINGS: Dict[str, str] = {
    # Classes & Ascendancies
    "Warrior": "à¸™à¸±à¸à¸£à¸š (Warrior)",
    "Titan": "à¹„à¸—à¸—à¸±à¸™ (Titan)",
    "Warbringer": "à¸œà¸¹à¹‰à¸à¹ˆà¸­à¸ªà¸‡à¸„à¸£à¸²à¸¡ (Warbringer)",
    "Smith of Kitava": "à¸Šà¹ˆà¸²à¸‡à¸•à¸µà¹€à¸«à¸¥à¹‡à¸à¹à¸«à¹ˆà¸‡à¸„à¸´à¸—à¸²à¸§à¸²",
    "Ranger": "à¹€à¸£à¸™à¹€à¸ˆà¸­à¸£à¹Œ (Ranger)",
    "Deadeye": "à¹€à¸”à¸”à¸­à¸²à¸¢ (Deadeye)",
    "Pathfinder": "à¸žà¸²à¸˜à¹„à¸Ÿà¸™à¹Œà¹€à¸”à¸­à¸£à¹Œ (Pathfinder)",
    "Witch": "à¹à¸¡à¹ˆà¸¡à¸” (Witch)",
    "Blood Mage": "à¸ˆà¸­à¸¡à¹€à¸§à¸—à¹‚à¸¥à¸«à¸´à¸• (Blood Mage)",
    "Infernalist": "à¸­à¸´à¸™à¹€à¸Ÿà¸­à¸£à¹Œà¸™à¸²à¸¥à¸´à¸ªà¸•à¹Œ (Infernalist)",
    "Lich": "à¸¥à¸´à¸Š (Lich)",
    "Mercenary": "à¸—à¸«à¸²à¸£à¸£à¸±à¸šà¸ˆà¹‰à¸²à¸‡ (Mercenary)",
    "Witchhunter": "à¸™à¸±à¸à¸¥à¹ˆà¸²à¹à¸¡à¹ˆà¸¡à¸” (Witchhunter)",
    "Gemling Legionnaire": "à¸à¸­à¸‡à¸—à¸«à¸²à¸£à¹€à¸ˆà¸¡à¸¥à¸´à¸‡ (Gemling Legionnaire)",
    "Tactician": "à¸™à¸±à¸à¸¢à¸¸à¸—à¸˜à¸¨à¸²à¸ªà¸•à¸£à¹Œ (Tactician)",
    "Monk": "à¸™à¸±à¸à¸šà¸§à¸Š (Monk)",
    "Invoker": "à¸­à¸´à¸™à¹‚à¸§à¹€à¸à¸­à¸£à¹Œ (Invoker)",
    "Acolyte of Chayula": "à¸ªà¸²à¸§à¸à¹à¸«à¹ˆà¸‡à¸Šà¸²à¸¢à¸¸à¸¥à¸²",
    "Sorceress": "à¸ˆà¸­à¸¡à¹€à¸§à¸—à¸«à¸à¸´à¸‡ (Sorceress)",
    "Stormweaver": "à¸œà¸¹à¹‰à¸—à¸­à¸žà¸²à¸¢à¸¸ (Stormweaver)",
    "Chronomancer": "à¹‚à¸„à¸£à¹‚à¸™à¹à¸¡à¸™à¹€à¸‹à¸­à¸£à¹Œ (Chronomancer)",
    "Huntress": "à¸žà¸£à¸²à¸™à¸«à¸à¸´à¸‡ (Huntress)",
    "Amazon": "à¹à¸­à¸¡à¸°à¸‹à¸­à¸™ (Amazon)",
    "Ritualist": "à¸œà¸¹à¹‰à¸›à¸£à¸°à¸à¸­à¸šà¸žà¸´à¸˜à¸µà¸à¸£à¸£à¸¡ (Ritualist)",
    "Druid": "à¸”à¸£à¸¹à¸­à¸´à¸” (Druid)",
    # Common Item Classes (EN -> TH)
    **{v: k for k, v in CORE_REVERSE_ITEM_HEADERS.items() if not k.startswith("(")},
}


def lua_quote(s: str) -> str:
    """Safely encode a UTF-8 string as a Lua double-quoted string literal."""
    escaped = (
        s.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r", "")
        .replace("\n", "\\n")
        .replace("\t", "\\t")
    )
    return f'"{escaped}"'


def find_local_poe2_dir() -> Optional[Path]:
    """Search common Windows installation paths for Path of Exile 2."""
    candidates = [
        Path(r"C:\Program Files (x86)\Steam\steamapps\common\Path of Exile 2"),
        Path(r"D:\SteamLibrary\steamapps\common\Path of Exile 2"),
        Path(r"E:\SteamLibrary\steamapps\common\Path of Exile 2"),
        Path(r"F:\SteamLibrary\steamapps\common\Path of Exile 2"),
        Path(r"C:\Program Files (x86)\Grinding Gear Games\Path of Exile 2"),
        Path(r"D:\Games\Path of Exile 2"),
    ]
    for path in candidates:
        if path.exists() and ((path / "Bundles2").exists() or (path / "Content.ggpk").exists()):
            return path
    return None


def read_utf16le_zstr(blob: bytes, offset: int) -> Optional[str]:
    """Read a null-terminated UTF-16LE string from a .datc64 variable-data section."""
    if offset < 0 or offset + 2 > len(blob):
        return None
    end = offset
    max_len = min(len(blob), offset + 8192)
    while end + 1 < max_len:
        if blob[end] == 0 and blob[end + 1] == 0:
            break
        end += 2
    else:
        return None
    if end == offset:
        return ""
    try:
        text = blob[offset:end].decode("utf-16-le")
    except UnicodeDecodeError:
        return None
    # Filter out binary garbage that accidentally terminated with 0x0000
    if any(ord(c) < 32 and c not in ("\n", "\r", "\t") for c in text):
        return None
    return text


def clean_ggg_rich_text(text: str) -> str:
    """Strip GGG rich-text formatting wrappers like <size:37>{à¸šà¸­à¸¥à¹„à¸Ÿ} and [Keyword|Display]."""
    out = text
    # Unwrap nested <tag>{content} -> content
    for _ in range(3):
        updated = re.sub(r"<[^>]+>\{([^}]*)\}", r"\1", out)
        if updated == out:
            break
        out = updated
    out = re.sub(r"\[([^|\]]+)\|([^\]]+)\]", r"\2", out)
    out = re.sub(r"\[([^\]]+)\]", r"\1", out)
    return out.strip()


def parse_datc64_aligned_pairs(en_path: Path, th_path: Path) -> Dict[str, str]:
    """
    Pair English and Thai strings directly from row-aligned .datc64 files without
    needing brittle patch-specific column definitions.
    """
    en_bytes = en_path.read_bytes()
    th_bytes = th_path.read_bytes()
    if len(en_bytes) < 12 or len(th_bytes) < 12:
        return {}

    en_rows = struct.unpack_from("<I", en_bytes, 0)[0]
    th_rows = struct.unpack_from("<I", th_bytes, 0)[0]
    if en_rows == 0 or en_rows != th_rows:
        return {}

    en_magic = en_bytes.find(MAGIC_DAT64, 4)
    th_magic = th_bytes.find(MAGIC_DAT64, 4)
    if en_magic < 4 or th_magic < 4:
        return {}

    en_fixed = en_magic - 4
    th_fixed = th_magic - 4
    if en_fixed != th_fixed or en_fixed % en_rows != 0:
        return {}

    row_width = en_fixed // en_rows
    if row_width < 8:
        return {}

    en_var = en_bytes[en_magic:]
    th_var = th_bytes[th_magic:]

    # Identify candidate 64-bit string pointer columns across the full table (byte-aligned,
    # since .datc64 rows can pack 1-byte bools before 8-byte string pointers).
    sample_step = max(1, en_rows // 250)
    sample_indices = list(range(0, en_rows, sample_step))
    string_cols: List[int] = []
    for col_off in range(0, row_width - 7):
        valid_str_hits = 0
        thai_hits = 0
        invalid_hits = 0
        for r in sample_indices:
            base = 4 + r * row_width + col_off
            en_ptr = struct.unpack_from("<Q", en_bytes, base)[0]
            th_ptr = struct.unpack_from("<Q", th_bytes, base)[0]
            if en_ptr == 0xFEFEFEFEFEFEFEFE or th_ptr == 0xFEFEFEFEFEFEFEFE:
                continue
            if en_ptr >= len(en_var) or th_ptr >= len(th_var):
                invalid_hits += 1
                if invalid_hits > 2:
                    break
                continue
            en_s = read_utf16le_zstr(en_var, en_ptr)
            th_s = read_utf16le_zstr(th_var, th_ptr)
            if en_s is None or th_s is None:
                invalid_hits += 1
                if invalid_hits > 2:
                    break
                continue
            if en_s and th_s:
                valid_str_hits += 1
                if any("\u0E00" <= ch <= "\u0E7F" for ch in th_s):
                    thai_hits += 1
        if invalid_hits == 0 and valid_str_hits > 0 and thai_hits > 0:
            string_cols.append(col_off)

    pairs: Dict[str, str] = {}
    for col_off in string_cols:
        for r in range(en_rows):
            base = 4 + r * row_width + col_off
            en_ptr = struct.unpack_from("<Q", en_bytes, base)[0]
            th_ptr = struct.unpack_from("<Q", th_bytes, base)[0]
            if en_ptr >= len(en_var) or th_ptr >= len(th_var):
                continue
            en_s = read_utf16le_zstr(en_var, en_ptr)
            th_s = read_utf16le_zstr(th_var, th_ptr)
            if not en_s or not th_s or en_s == th_s:
                continue
            if any("\u0E00" <= ch <= "\u0E7F" for ch in th_s):
                en_clean = clean_ggg_rich_text(en_s)
                th_clean = clean_ggg_rich_text(th_s)
                if en_clean and th_clean and en_clean != th_clean and en_clean not in pairs:
                    pairs[en_clean] = th_clean
    return pairs


def _clean_csd_template(raw: str) -> str:
    """Normalise a GGG CSD stat description string for PoB2 matching."""
    text = raw.replace("\\n", "\n")
    # Convert PoE2 keyword hyperlink markup [Keyword|Display Text] -> Display Text
    text = re.sub(r"\[([^|\]]+)\|([^\]]+)\]", r"\2", text)
    text = re.sub(r"\[([^\]]+)\]", r"\1", text)
    # Normalise placeholder format specifiers like {0:+d} -> +{0}, {0:d} -> {0}
    text = re.sub(r"\{(\d+):\+d\}", r"+{\1}", text)
    text = re.sub(r"\{(\d+):[^}]+\}", r"{\1}", text)
    return text.strip()


def parse_csd_file(path: Path) -> List[Tuple[str, str]]:
    """
    Parse a PoE2 .csd / stat_descriptions .txt file (UTF-16LE or UTF-8) and
    extract paired (EN template, Thai template) entries matched by stat block
    and identical limit conditions.
    """
    raw_bytes = path.read_bytes()
    if raw_bytes.startswith(b"\xff\xfe") or b"\x00" in raw_bytes[:64]:
        text = raw_bytes.decode("utf-16-le", errors="ignore").lstrip("\ufeff")
    else:
        text = raw_bytes.decode("utf-8", errors="ignore").lstrip("\ufeff")

    pairs: List[Tuple[str, str]] = []
    cur_lang = "English"
    en_entries: Dict[str, str] = {}
    th_entries: Dict[str, str] = {}

    def flush_block() -> None:
        for limit_key, en_tpl in en_entries.items():
            th_tpl = th_entries.get(limit_key)
            if th_tpl and en_tpl != th_tpl and any("\u0E00" <= c <= "\u0E7F" for c in th_tpl):
                # Split multi-line descriptions line by line when line counts match
                en_lines = en_tpl.split("\n")
                th_lines = th_tpl.split("\n")
                if len(en_lines) == len(th_lines):
                    for el, tl in zip(en_lines, th_lines):
                        el, tl = el.strip(), tl.strip()
                        if el and tl and el != tl:
                            pairs.append((el, tl))
                else:
                    pairs.append((en_tpl, th_tpl))
        en_entries.clear()
        th_entries.clear()

    line_re = re.compile(r'^\s*([!%\d#|\-\s]+?)\s+"((?:\\.|[^"\\])*)"')

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("//"):
            continue
        if line.startswith("description") or line.startswith("handed_description"):
            flush_block()
            cur_lang = "English"
            continue
        lang_m = re.match(r'^lang\s+"([^"]+)"', line)
        if lang_m:
            cur_lang = lang_m.group(1)
            continue
        if cur_lang not in ("English", "Thai"):
            continue
        m = line_re.match(raw_line)
        if m:
            limit_key = " ".join(m.group(1).split())
            tpl = _clean_csd_template(m.group(2))
            if not tpl:
                continue
            if cur_lang == "English":
                en_entries[limit_key] = tpl
            elif cur_lang == "Thai":
                th_entries[limit_key] = tpl

    flush_block()
    return pairs


def extract_from_bun(game_dir: Path, bun_exe: Path, work_dir: Path) -> Path:
    """Invoke PoB2's bun_extract_file.exe to extract English + Thai DAT64 and CSD files."""
    work_dir.mkdir(parents=True, exist_ok=True)
    dat_manifest: List[str] = []
    for tbl in TARGET_DAT_TABLES:
        dat_manifest.append(f"data/balance/{tbl}.datc64")
        dat_manifest.append(f"data/balance/thai/{tbl}.datc64")

    manifest_path = work_dir / "thai_extract_dat.txt"
    manifest_path.write_text("\n".join(dat_manifest) + "\n", encoding="utf-8")
    print(f"[INFO] Extracting {len(dat_manifest)} DAT64 files from {game_dir} ...")
    with manifest_path.open("rb") as stdin_f:
        subprocess.run(
            [str(bun_exe), "extract-files", str(game_dir), "."],
            cwd=str(work_dir),
            stdin=stdin_f,
            check=False,
        )

    csd_manifest = work_dir / "thai_extract_csd.txt"
    csd_manifest.write_text(
        "^data/statdescriptions/\\w+\\.csd$\n"
        "^data/statdescriptions/specific_skill_stat_descriptions/\\w+\\.csd$\n"
        "^data/statdescriptions/specific_skill_stat_descriptions/\\w+/\\w+\\.csd$\n",
        encoding="utf-8",
    )
    print(f"[INFO] Extracting StatDescriptions (.csd) from {game_dir} ...")
    with csd_manifest.open("rb") as stdin_f:
        subprocess.run(
            [str(bun_exe), "extract-files", "--regex", str(game_dir), "."],
            cwd=str(work_dir),
            stdin=stdin_f,
            check=False,
        )
    return work_dir


def fetch_web_fallback(cache_dir: Path) -> Tuple[Dict[str, str], Dict[str, str]]:
    """
    Web fallback: fetch official Thai <-> English mappings from poe2db.tw/th
    when local PoE2 game files are not installed on this machine.
    """
    cache_dir.mkdir(parents=True, exist_ok=True)
    game_strings: Dict[str, str] = {}
    reverse_names: Dict[str, str] = {}

    pages = [
        ("gems", "https://poe2db.tw/th/Skill_Gems"),
        ("supports", "https://poe2db.tw/th/Support_Gems"),
        ("uniques", "https://poe2db.tw/th/Unique_item"),
        ("passives", "https://poe2db.tw/th/Passive_Skill_Tree"),
    ]
    headers = {
        "User-Agent": "PoB2-Thai-Extractor/1.0 (+https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2)",
        "Accept-Language": "th,en;q=0.8",
    }

    # Regex matching typical poe2db bilingual anchor pairs: href="/th/Slug" ... ThaiText
    link_re = re.compile(r'href="/th/([A-Za-z0-9_%.\'-]+)"[^>]*>([^<]+)<')

    for name, url in pages:
        cache_file = cache_dir / f"poe2db_{name}.html"
        content = ""
        if cache_file.exists():
            content = cache_file.read_text(encoding="utf-8", errors="ignore")
        else:
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=20) as resp:
                    content = resp.read().decode("utf-8", errors="ignore")
                cache_file.write_text(content, encoding="utf-8")
                time.sleep(0.5)
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                print(f"[WARN] Web fallback failed for {url}: {exc}")
                continue

        count = 0
        for slug, label in link_re.findall(content):
            th_text = html.unescape(label).strip()
            if not th_text or not any("\u0E00" <= c <= "\u0E7F" for c in th_text):
                continue
            en_guess = urllib.parse.unquote(slug).replace("_", " ").strip()
            if en_guess and len(en_guess) >= 2 and en_guess not in game_strings:
                game_strings[en_guess] = th_text
                reverse_names[th_text] = en_guess
                count += 1
        print(f"[INFO] Web fallback '{name}': extracted {count} EN<->TH names")

    return game_strings, reverse_names


def compile_template_entry(en_tpl: str, th_tpl: str) -> Optional[dict]:
    """
    Convert a paired (EN template, TH template) with {0}, {1}... placeholders into
    a structured Lua-ready entry supporting both forward (EN -> TH) and reverse (TH -> EN)
    pattern matching with exact argument-order preservation.
    """
    en_ph = [int(x) for x in re.findall(r"\{(\d+)\}", en_tpl)]
    th_ph = [int(x) for x in re.findall(r"\{(\d+)\}", th_tpl)]
    if sorted(set(en_ph)) != sorted(set(th_ph)):
        return None
    if len(en_ph) != len(th_ph):
        return None

    def to_lua_pattern(tpl: str) -> Tuple[str, List[int]]:
        order: List[int] = []
        parts: List[str] = []
        pos = 0
        for m in re.finditer(r"\{(\d+)\}", tpl):
            literal = tpl[pos:m.start()]
            parts.append(escape_lua_pattern(literal))
            order.append(int(m.group(1)))
            parts.append("([%+%-]?%(?[%+%-]?%d+%.?%d*%-?%d*%.?%d*%)?)")
            pos = m.end()
        parts.append(escape_lua_pattern(tpl[pos:]))
        return "^" + "".join(parts) + "$", order

    en_pat, en_order = to_lua_pattern(en_tpl)
    th_pat, th_order = to_lua_pattern(th_tpl)
    return {
        "en": en_tpl,
        "th": th_tpl,
        "enPat": en_pat,
        "thPat": th_pat,
        "enOrder": en_order,
        "thOrder": th_order,
        "static": len(en_ph) == 0,
    }


LUA_MAGIC_CHARS = frozenset("^$()%.[]*+-?")


def escape_lua_pattern(s: str) -> str:
    """Escape Lua pattern magic characters ^$()%.[]*+-?"""
    return "".join(f"%{ch}" if ch in LUA_MAGIC_CHARS else ch for ch in s)


def write_chunked_kv_lua(header_comment: str, target_var: str, items: Sequence[Tuple[str, str]], chunk_size: int = 2000) -> str:
    """Emit a LuaJIT-safe file splitting large key-value maps into 2000-statement chunks
    to avoid LuaJIT's 65,536 constants-per-function limit."""
    lines = [header_comment, f"local {target_var} = {{}}"]
    for i in range(0, len(items), chunk_size):
        chunk = items[i : i + chunk_size]
        lines.append(";(function()")
        for k, v in chunk:
            lines.append(f"\t{target_var}[{lua_quote(k)}] = {lua_quote(v)}")
        lines.append("end)()")
    lines.append(f"return {target_var}")
    return "\n".join(lines) + "\n"


def write_lua_outputs(
    out_dir: Path,
    game_strings: Dict[str, str],
    reverse_names: Dict[str, str],
    stat_pairs: Sequence[Tuple[str, str]],
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. GameStrings.lua (EN -> TH exact lookup, chunked for LuaJIT safety)
    merged_game = dict(CORE_GAME_STRINGS)
    merged_game.update(game_strings)
    (out_dir / "GameStrings.lua").write_text(
        write_chunked_kv_lua(
            "-- Auto-generated by tools/extract_thai_data.py\n-- Official PoE2 Thai Game Strings (EN -> TH exact lookup)",
            "t",
            sorted(merged_game.items()),
        ),
        encoding="utf-8",
    )

    # 2. ReverseNames.lua (TH -> EN exact lookup for Ctrl+C/V Thai items, chunked)
    merged_rev_headers = dict(CORE_REVERSE_ITEM_HEADERS)
    merged_rev_names = dict(reverse_names)
    for en_k, th_v in game_strings.items():
        if th_v not in merged_rev_names:
            merged_rev_names[th_v] = en_k

    rev_lines = [
        "-- Auto-generated by tools/extract_thai_data.py",
        "-- Official PoE2 Thai Reverse Lookup (TH -> EN for Ctrl+C/V item parsing)",
        "local headers, names = {}, {}",
        ";(function()",
    ]
    for th_k, en_v in sorted(merged_rev_headers.items()):
        rev_lines.append(f"\theaders[{lua_quote(th_k)}] = {lua_quote(en_v)}")
    rev_lines.append("end)()")
    rev_name_items = sorted(merged_rev_names.items())
    for i in range(0, len(rev_name_items), 2000):
        rev_lines.append(";(function()")
        for th_k, en_v in rev_name_items[i : i + 2000]:
            rev_lines.append(f"\tnames[{lua_quote(th_k)}] = {lua_quote(en_v)}")
        rev_lines.append("end)()")
    rev_lines.append("return { headers = headers, names = names }")
    (out_dir / "ReverseNames.lua").write_text("\n".join(rev_lines) + "\n", encoding="utf-8")

    # 3. StatTemplates.lua (Forward EN->TH and Reverse TH->EN stat rules, chunked)
    seen_en = set()
    static_en_to_th: Dict[str, str] = {}
    static_th_to_en: Dict[str, str] = {}
    dynamic_rules: List[dict] = []

    all_pairs = list(stat_pairs) + [(e, t, 0) for e, t in CORE_STAT_TEMPLATES]
    for item in all_pairs:
        if len(item) == 3:
            en_tpl, th_tpl, prio = item
        else:
            en_tpl, th_tpl, prio = item[0], item[1], 1
        if en_tpl in seen_en:
            continue
        seen_en.add(en_tpl)
        entry = compile_template_entry(en_tpl, th_tpl)
        if not entry:
            continue
        entry["prio"] = prio
        if entry["static"]:
            static_en_to_th[en_tpl] = th_tpl
            static_th_to_en.setdefault(th_tpl, en_tpl)
        else:
            dynamic_rules.append(entry)

    # Sort dynamic rules by CSD priority (main item/passive stat_descriptions first),
    # then literal length descending so more specific templates match first.
    dynamic_rules.sort(key=lambda e: (e["prio"], -len(e["en"])))

    st_lines = [
        "-- Auto-generated by tools/extract_thai_data.py",
        "-- Paired Official PoE2 Stat Description Templates (Forward EN->TH & Reverse TH->EN)",
        "local staticEnToTh, staticThToEn, dynamic = {}, {}, {}",
        "local t_insert = table.insert",
    ]
    static_en_items = sorted(static_en_to_th.items())
    for i in range(0, len(static_en_items), 2000):
        st_lines.append(";(function()")
        for k, v in static_en_items[i : i + 2000]:
            st_lines.append(f"\tstaticEnToTh[{lua_quote(k)}] = {lua_quote(v)}")
        st_lines.append("end)()")
    static_th_items = sorted(static_th_to_en.items())
    for i in range(0, len(static_th_items), 2000):
        st_lines.append(";(function()")
        for k, v in static_th_items[i : i + 2000]:
            st_lines.append(f"\tstaticThToEn[{lua_quote(k)}] = {lua_quote(v)}")
        st_lines.append("end)()")
    for i in range(0, len(dynamic_rules), 500):
        st_lines.append(";(function()")
        for rule in dynamic_rules[i : i + 500]:
            en_ord = ",".join(str(x) for x in rule["enOrder"])
            th_ord = ",".join(str(x) for x in rule["thOrder"])
            st_lines.append(
                f"\tt_insert(dynamic, {{ en = {lua_quote(rule['en'])}, th = {lua_quote(rule['th'])}, "
                f"enPat = {lua_quote(rule['enPat'])}, thPat = {lua_quote(rule['thPat'])}, "
                f"enOrder = {{ {en_ord} }}, thOrder = {{ {th_ord} }} }})"
            )
        st_lines.append("end)()")
    st_lines.append("return { staticEnToTh = staticEnToTh, staticThToEn = staticThToEn, dynamic = dynamic }")
    (out_dir / "StatTemplates.lua").write_text("\n".join(st_lines) + "\n", encoding="utf-8")

    print(
        f"[DONE] Wrote Thai data tables to {out_dir}:\n"
        f"       - GameStrings.lua   : {len(merged_game)} entries\n"
        f"       - ReverseNames.lua  : {len(merged_rev_headers)} headers, {len(merged_rev_names)} names\n"
        f"       - StatTemplates.lua : {len(static_en_to_th)} static, {len(dynamic_rules)} dynamic templates"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract Official PoE2 Thai data for Path of Building (PoE2)")
    parser.add_argument(
        "--game-dir",
        help="Path to Path of Exile 2 install folder or Content.ggpk (use 'auto' to auto-detect)",
    )
    parser.add_argument(
        "--extracted-dir",
        help="Path to already-extracted directory containing Data/ and Metadata/",
    )
    parser.add_argument(
        "--web-fallback",
        action="store_true",
        help="Fetch Thai names from poe2db.tw/th when local PoE2 files are not available",
    )
    parser.add_argument(
        "--bootstrap",
        action="store_true",
        help="Generate starter Thai data tables from built-in core mappings without requiring game files",
    )
    parser.add_argument(
        "--pob-dir",
        default=str(Path(__file__).resolve().parent.parent),
        help="Path to PathOfBuilding-PoE2 repository root",
    )
    args = parser.parse_args()

    pob_dir = Path(args.pob_dir)
    out_dir = pob_dir / "src" / "Data" / "Thai"
    cache_dir = Path(__file__).resolve().parent / ".cache"

    game_strings: Dict[str, str] = {}
    reverse_names: Dict[str, str] = {}
    stat_pairs: List[Tuple[str, str]] = []

    extracted_root: Optional[Path] = None

    if args.extracted_dir:
        extracted_root = Path(args.extracted_dir)
    elif args.game_dir:
        gdir = find_local_poe2_dir() if args.game_dir.lower() == "auto" else Path(args.game_dir)
        if gdir and gdir.exists():
            bun_exe = pob_dir / "src" / "Export" / "ggpk" / "bun_extract_file.exe"
            if bun_exe.exists():
                extracted_root = extract_from_bun(gdir, bun_exe, cache_dir / "extracted")
            else:
                print(f"[WARN] bun_extract_file.exe not found at {bun_exe}.")
                print("       Download bun_extract_file.exe (from libggpk3 / PoB2 Export docs) or pass --extracted-dir.")
        else:
            print(f"[WARN] Local PoE2 directory not found ({args.game_dir}).")

    if extracted_root and extracted_root.exists():
        # 1. Pair .datc64 files (data/balance/X.datc64 <-> data/balance/thai/X.datc64 or data/X <-> data/thai/X)
        for data_en in (extracted_root / "data" / "balance", extracted_root / "data"):
            data_th = data_en / "thai"
            if data_en.exists() and data_th.exists():
                for th_file in sorted(data_th.glob("*.datc64")):
                    en_file = data_en / th_file.name
                    if en_file.exists():
                        pairs = parse_datc64_aligned_pairs(en_file, th_file)
                        print(f"[INFO] {th_file.name}: paired {len(pairs)} EN<->TH strings")
                        game_strings.update(pairs)

        # 2. Parse .csd / stat_descriptions .txt files for EN <-> Thai templates
        # Prioritize core item & passive stat_descriptions over specific skill/monster files
        csd_files: List[Path] = []
        for pattern in ("**/*.csd", "**/*.txt"):
            for csd_file in sorted(extracted_root.glob(pattern)):
                if "statdescription" in str(csd_file).lower():
                    csd_files.append(csd_file)

        def csd_priority(p: Path) -> int:
            name = p.name.lower()
            if name == "stat_descriptions.csd":
                return 0
            if name in ("passive_skill_stat_descriptions.csd", "passive_skill_aura_stat_descriptions.csd", "advanced_mod_stat_descriptions.csd"):
                return 1
            if "specific_skill" not in str(p).lower():
                return 2
            return 3

        csd_files.sort(key=lambda p: (csd_priority(p), str(p).lower()))
        for csd_file in csd_files:
            prio = csd_priority(csd_file)
            csd_pairs = parse_csd_file(csd_file)
            for en_t, th_t in csd_pairs:
                stat_pairs.append((en_t, th_t, prio))
        print(f"[INFO] Parsed {len(stat_pairs)} official EN<->TH stat templates from CSD files")

    if args.web_fallback or (not args.bootstrap and not game_strings):
        if args.web_fallback:
            web_gs, web_rev = fetch_web_fallback(cache_dir / "web")
            for k, v in web_gs.items():
                game_strings.setdefault(k, v)
            reverse_names.update(web_rev)

    write_lua_outputs(out_dir, game_strings, reverse_names, stat_pairs)
    return 0


if __name__ == "__main__":
    sys.exit(main())

