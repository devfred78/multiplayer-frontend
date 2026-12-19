"""Original vector emblems for groups and board-game illustrations for games."""

from functools import lru_cache
from urllib.parse import quote

from .banner_colors import PALETTES

# Each drawing uses a 100-unit canvas. Ivory silhouettes, amber details and
# the dark ink of the selected palette remain legible at thumbnail sizes.
GROUPS = {
    "guild": """
        <circle cx="28" cy="39" r="10"/><circle cx="72" cy="39" r="10"/>
        <path d="M12 69Q12 51 28 51T44 69ZM56 69Q56 51 72 51T88 69Z"/>
        <circle cx="50" cy="31" r="13" fill="gold"/>
        <path d="M27 77Q27 48 50 48T73 77Z" fill="gold"/>
        <path d="M50 55L56 63 50 71 44 63Z"/>""",
    "castle": """
        <path d="M38 70V29L50 13 62 29V70Z" fill="gold"/>
        <path d="M17 77L20 43V30H27V38H34V30H41V46H59V30H66V38H73V30H80V43L83 77Z"/>
        <path d="M42 77V64A8 8 0 0 1 58 64V77M29 51V58M71 51V58M50 32V38" fill="ink"/>""",
    "banner": """
        <path d="M16 24H84M50 14V24M26 25V70L50 86 74 70V25Z"/>
        <path d="M34 25V65L50 76 66 65V25Z" fill="gold"/>
        <path d="M50 34L56 45 63 49 55 53 50 63 45 53 37 49 45 45Z"/>""",
    "camp": """
        <path d="M19 80L77 66M23 66L81 80" stroke="gold" stroke-width="7"/>
        <path d="M48 65Q14 62 31 32L39 44Q37 28 54 12Q53 29 64 37L71 29Q83 59 55 65Z" fill="gold"/>
        <path d="M48 65Q36 59 51 40Q68 60 54 65Z"/>""",
    "ship": """
        <path d="M16 60H84L71 77H30ZM50 58V14L68 20 50 26" fill="gold"/>
        <path d="M43 22L20 53H43ZM57 31L77 53H57Z"/>
        <path d="M20 78Q27 71 35 78T50 78T65 78T80 78" fill="none"/>""",
    "mountains": """
        <circle cx="62" cy="34" r="18" fill="gold"/>
        <path d="M12 73L40 20 56 50 65 39 88 73Z"/>
        <path d="M12 73L28 43 37 49 44 41 56 50 49 61 65 39 72 50 66 55 61 53 48 73Z" fill="gold"/>""",
    "tree": """
        <path d="M43 77L46 42H54L57 77ZM28 78H72" fill="gold"/>
        <path d="M35 60C9 62 12 32 30 33C29 7 71 7 70 33C88 32 91 62 65 60Q50 70 35 60Z"/>
        <path d="M50 72V32M50 57L32 42M50 49L66 36" fill="none"/>""",
    "trophy": """
        <path d="M31 31H16Q15 52 38 53M69 31H84Q85 52 62 53" fill="none" stroke-width="6"/>
        <path d="M28 21H72Q71 56 55 59V68L69 73V79H31V73L45 68V59Q29 56 28 21Z" fill="gold"/>
        <path d="M50 28L54 36 63 37 56 43 58 51 50 47 42 51 44 43 37 37 46 36Z"/>""",
    "tent": """
        <path d="M13 73L45 24H61L87 73Z" fill="gold"/>
        <path d="M13 73L45 24 71 73ZM45 24V10L65 16 45 22"/>
        <path d="M31 73L44 47 55 73Z" fill="ink"/>""",
    "roundtable": """
        <circle cx="50" cy="50" r="27" fill="gold"/>
        <circle cx="50" cy="16" r="8"/><circle cx="50" cy="84" r="8"/>
        <circle cx="16" cy="50" r="8"/><circle cx="84" cy="50" r="8"/>
        <rect x="37" y="37" width="26" height="26" rx="4"/>
        <path d="M44 44H45M55 55H56" stroke-width="6"/>""",
}

GAMES = {
    "dice": """
        <g transform="rotate(14 60 40)"><rect x="38" y="18" width="43" height="43" rx="8" fill="gold"/>
        <path d="M49 29H50M69 49H70M59 39H60" stroke-width="7"/></g>
        <g transform="rotate(-12 39 60)"><rect x="18" y="39" width="42" height="42" rx="8"/>
        <path d="M28 49H29M49 49H50M38 60H39M28 71H29M49 71H50" stroke-width="7"/></g>""",
    "cards": """
        <g transform="rotate(-18 45 57)"><rect x="22" y="19" width="40" height="56" rx="5" fill="gold"/>
        <path d="M30 30H36M33 27V33"/></g>
        <g transform="rotate(13 59 53)"><rect x="39" y="22" width="40" height="56" rx="5"/>
        <path d="M59 63C30 42 55 35 59 46C63 35 88 42 59 63Z" fill="gold"/></g>""",
    "chess": """
        <path d="M18 71V62H23L26 39 21 33V21H29V28H36V21H44V28H51V21H59V33L54 39 57 62H62V71ZM26 39H54M23 62H57"/>
        <path d="M45 79V70Q56 63 57 54A13 13 0 1 1 71 54Q71 63 82 70V79ZM52 56H76M45 70H82" fill="gold"/>""",
    "checkers": """
        <rect x="19" y="19" width="62" height="62" rx="4"/>
        <path d="M20 20H40V40H60V20H80V40H60V60H80V80H60V60H40V80H20V60H40V40H20Z" fill="ink" stroke="none"/>
        <circle cx="30" cy="30" r="8" fill="gold"/><circle cx="50" cy="50" r="8"/>
        <circle cx="70" cy="70" r="8" fill="gold"/>""",
    "race": """
        <path d="M24 76H67Q90 76 78 56L67 49H34Q10 49 22 30L34 25H55" fill="none" stroke-width="9"/>
        <path d="M24 76H67Q90 76 78 56L67 49H34Q10 49 22 30L34 25H55" fill="none" stroke="gold" stroke-dasharray="3 8"/>
        <path d="M56 37V13L80 22 56 31" fill="gold"/><circle cx="24" cy="76" r="9"/>""",
    "hourglass": """
        <path d="M27 23Q27 40 45 50Q27 60 27 77H73Q73 60 55 50Q73 40 73 23Z"/>
        <path d="M23 20H77M23 80H77" stroke-width="8"/>
        <path d="M35 34H65L50 48ZM32 74L50 60 68 74Z" fill="gold" stroke="none"/>
        <path d="M50 47V60" stroke="gold"/>""",
    "treasure": """
        <path d="M18 46V36Q18 23 32 23H68Q82 23 82 36V46Z"/>
        <path d="M18 46H82V76H18ZM29 23V76M71 23V76" fill="gold"/>
        <rect x="40" y="40" width="20" height="22" rx="3"/><path d="M50 49V54" stroke-width="6"/>""",
    "target": """
        <circle cx="46" cy="54" r="33"/><circle cx="46" cy="54" r="22" fill="gold"/>
        <circle cx="46" cy="54" r="10"/><path d="M46 54L80 20M65 35V22L76 11V24H89L78 35Z" fill="gold"/>""",
    "tiles": """
        <path d="M49 12L66 22V42L49 52 32 42V22Z" fill="gold"/>
        <path d="M30 45L47 55V75L30 85 13 75V55ZM68 45L85 55V75L68 85 51 75V55Z"/>
        <path d="M22 70L30 56 38 70ZM60 67L68 59 76 67M68 59V74M49 28V35" fill="gold"/>""",
    "swords": """
        <path d="M23 78L65 20 82 15 80 32 27 82ZM18 56L43 81" fill="gold"/>
        <path d="M77 78L35 20 18 15 20 32 73 82ZM82 56L57 81"/>
        <path d="M18 56L43 81M82 56L57 81" stroke-width="7"/>""",
}

CATALOGS = {"group": GROUPS, "game": GAMES}


@lru_cache(maxsize=100)
def illustration_preset(key: str | None) -> str | None:
    """Render only known catalog, palette and drawing combinations."""
    kind, _, rest = (key or "").partition(":")
    color, _, motif = rest.partition(":")
    art = CATALOGS.get(kind, {}).get(motif)
    if not art or color not in PALETTES:
        return None
    dark, light = PALETTES[color]
    art = art.replace('"ink"', f'"{dark}"').replace('"gold"', '"#ffbc47"')
    frame = ('<path d="M50 4L90 21V51Q90 79 50 96Q10 79 10 51V21Z"/>'
             if kind == "group" else '<rect x="6" y="6" width="88" height="88" rx="20"/>')
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="256" height="256">
    <defs><linearGradient id="sky" x2=".35" y2="1">
      <stop stop-color="{light}"/><stop offset="1" stop-color="{dark}"/>
    </linearGradient></defs>
    <rect width="100" height="100" fill="url(#sky)"/>
    <g fill="white" fill-opacity=".1" stroke="#fff6d9" stroke-opacity=".55" stroke-width="1.5">{frame}</g>
    <g stroke="{dark}" stroke-width="3.6" stroke-linejoin="round" stroke-linecap="round"
       fill="#fff5db">{art}</g></svg>"""
    return "data:image/svg+xml," + quote(svg)
