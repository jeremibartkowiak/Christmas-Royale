"""Katalog przedmiotów, rzadkości w stylu CS:GO oraz skrzynek (Cases)."""
from __future__ import annotations

import os
import random
from dataclasses import dataclass

# Rzadkość -> (etykieta, kolor ramki w stylu CS:GO, waga losowania ze skrzynki)
RARITIES: dict[str, tuple[str, tuple[int, int, int], float]] = {
    "common": ("Common", (130, 155, 195), 50.0),
    "rare": ("Rare", (75, 105, 255), 28.0),
    "epic": ("Epic", (145, 70, 255), 14.0),
    "legendary": ("Legendary", (225, 65, 200), 6.0),
    "mythic": ("Mythic", (255, 195, 50), 2.0),
}


@dataclass(frozen=True)
class ItemDef:
    id: str
    name: str
    kind: str  # "player_skin" | "weapon_skin" | "case"
    rarity: str  # klucz z RARITIES
    color: tuple[int, int, int]
    price: int | None = None  # cena w Tokens w sklepie (None = tylko ze skrzynki)
    weapon_name: str = ""  # dla weapon_skin: "Pistol" / "Sniper" / "Assault Rifle"
    case_pool: tuple[str, ...] = ()  # dla case: lista id możliwych dropów
    image_path: str | None = None  # opcjonalna grafika .png (np. skrzynki z assets/elements/cases/)
    open_image_path: str | None = None  # otwarta wersja skrzynki podczas losowania

    @property
    def rarity_label(self) -> str:
        return RARITIES[self.rarity][0]

    @property
    def rarity_color(self) -> tuple[int, int, int]:
        return RARITIES[self.rarity][1]


# Tymczasowa lista skinów i skrzynek (greybox bez .png, do decyzji Użytkownika)
ITEM_LIST: tuple[ItemDef, ...] = (
    # Skiny gracza (placeholder: kolor kwadratu gracza - wypadają ze skrzynek)
    ItemDef("skin_elf", "Elf Green", "player_skin", "common", (65, 195, 95)),
    ItemDef("skin_candy", "Candy Cane", "player_skin", "rare", (230, 75, 95)),
    ItemDef("skin_frost", "Frosty Cyan", "player_skin", "epic", (75, 215, 240)),
    ItemDef("skin_cranberry", "Sprite Cranberry", "player_skin", "legendary", (195, 30, 75)),
    ItemDef("skin_golden_santa", "Golden Santa", "player_skin", "mythic", (255, 210, 60)),

    # Skiny broni (kolorują .png - wypadają ze skrzynek)
    ItemDef("pistol_mint", "Glock-17 | Mint", "weapon_skin", "common", (120, 230, 180), weapon_name="Glock-17"),
    ItemDef("pistol_crimson", "Glock-17 | Crimson", "weapon_skin", "epic", (220, 55, 70), weapon_name="Glock-17"),
    ItemDef("ar_arctic", "AK-47 | Arctic", "weapon_skin", "rare", (200, 225, 245), weapon_name="AK-47"),
    ItemDef("ar_blaze", "AK-47 | Blaze", "weapon_skin", "legendary", (255, 120, 40), weapon_name="AK-47"),
    ItemDef("sniper_emerald", "AWP | Emerald", "weapon_skin", "epic", (50, 200, 120), weapon_name="AWP"),
    ItemDef("sniper_asiimov", "AWP | Asiimov", "weapon_skin", "mythic", (255, 145, 35), weapon_name="AWP"),

    # Skrzynki (Case to też item!)
    ItemDef(
        "case_1", "Case 1", "case", "common", (130, 155, 195), price=300,
        case_pool=("skin_elf", "pistol_mint", "skin_candy", "ar_arctic"),
        image_path=os.path.join("assets", "elements", "cases", "toolbox_1_closed.png"),
        open_image_path=os.path.join("assets", "elements", "cases", "toolbox_1_open.png"),
    ),
    ItemDef(
        "case_2", "Case 2", "case", "common", (140, 185, 130), price=450,
        case_pool=("skin_elf", "pistol_mint", "skin_candy", "ar_arctic", "skin_frost"),
        image_path=os.path.join("assets", "elements", "cases", "toolbox_2_closed.png"),
        open_image_path=os.path.join("assets", "elements", "cases", "toolbox_2_open.png"),
    ),
    ItemDef(
        "case_3", "Case 3", "case", "rare", (75, 105, 255), price=600,
        case_pool=("skin_candy", "ar_arctic", "skin_frost", "pistol_crimson", "sniper_emerald"),
        image_path=os.path.join("assets", "elements", "cases", "toolbox_3_closed.png"),
        open_image_path=os.path.join("assets", "elements", "cases", "toolbox_3_open.png"),
    ),
    ItemDef(
        "case_4", "Case 4", "case", "rare", (95, 175, 220), price=800,
        case_pool=("ar_arctic", "skin_frost", "pistol_crimson", "sniper_emerald", "ar_blaze"),
        image_path=os.path.join("assets", "elements", "cases", "toolbox_4_closed.png"),
        open_image_path=os.path.join("assets", "elements", "cases", "toolbox_4_open.png"),
    ),
    ItemDef(
        "case_5", "Case 5", "case", "epic", (145, 70, 255), price=1100,
        case_pool=("skin_frost", "pistol_crimson", "sniper_emerald", "skin_cranberry", "ar_blaze"),
        image_path=os.path.join("assets", "elements", "cases", "toolbox_5_closed.png"),
        open_image_path=os.path.join("assets", "elements", "cases", "toolbox_5_open.png"),
    ),
    ItemDef(
        "case_6", "Case 6", "case", "legendary", (225, 65, 200), price=1500,
        case_pool=("pistol_crimson", "sniper_emerald", "skin_cranberry", "ar_blaze", "skin_golden_santa", "sniper_asiimov"),
        image_path=os.path.join("assets", "elements", "cases", "toolbox_6_closed.png"),
        open_image_path=os.path.join("assets", "elements", "cases", "toolbox_6_open.png"),
    ),
    ItemDef(
        "case_christmas", "Red Case", "case", "rare", (190, 55, 65), price=500,
        case_pool=("skin_elf", "pistol_mint", "skin_candy", "ar_arctic", "skin_frost", "ar_blaze", "skin_golden_santa"),
        image_path=os.path.join("assets", "elements", "cases", "toolbox_red.png"),
        open_image_path=os.path.join("assets", "elements", "cases", "toolbox_red_open.png"),
    ),
    ItemDef(
        "case_meme", "VIP Case", "case", "epic", (145, 70, 220), price=1000,
        case_pool=("pistol_mint", "ar_arctic", "pistol_crimson", "sniper_emerald", "skin_cranberry", "sniper_asiimov"),
        image_path=os.path.join("assets", "elements", "cases", "toolbox_vip_closed.png"),
        open_image_path=os.path.join("assets", "elements", "cases", "toolbox_vip_open.png"),
    ),
)

ITEMS: dict[str, ItemDef] = {item.id: item for item in ITEM_LIST}
SHOP_ITEMS: list[ItemDef] = [item for item in ITEM_LIST if item.price is not None]


def roll_case_item(case_id: str) -> ItemDef:
    """Losuje przedmiot ze skrzynki zgodnie z wagami rzadkości."""
    case_def = ITEMS[case_id]
    pool = [ITEMS[item_id] for item_id in case_def.case_pool]
    weights = [RARITIES[item.rarity][2] for item in pool]
    return random.choices(pool, weights=weights, k=1)[0]
