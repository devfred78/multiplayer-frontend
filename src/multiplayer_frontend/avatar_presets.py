"""Board game portraits identified by a stable preset:color:piece key."""

from functools import lru_cache
from urllib.parse import quote

from .banner_colors import PALETTES

PIECES = {
    "pawn": "M26 79V71Q41 60 41 45A16 16 0 1 1 59 45Q59 60 74 71V79ZM35 48H65M26 70H74",
    "rook": "M23 20H34V31H44V20H56V31H66V20H77V39L68 45L71 68L77 73V80H23V73L29 68L32 45L23 39ZM32 45H68M29 68H71M46 60V54A4 4 0 0 1 54 54V60Z",
    "knight": "M24 79V70Q26 55 49 47L34 50L20 42L39 22L38 12L52 20Q82 22 74 70V79ZM24 70H74M54 28Q68 37 63 55M42 33H44",
    "crown": "M25 69L16 32L37 47L50 20L63 47L84 32L75 69V77H25ZM25 67H75M50 44L56 52L50 60L44 52Z",
    "meeple": "M38 36C25 9 75 9 62 36Q89 40 84 54L66 53L78 80H59L50 66L41 80H22L34 53L16 54Q11 40 38 36Z",
    "die": "M30 20H70Q80 20 80 30V70Q80 80 70 80H30Q20 80 20 70V30Q20 20 30 20Z",
    "domino": "M31 14H69V86H31ZM31 50H69",
    "ace": "M26 16H74V84H26ZM50 68C8 34 45 29 50 42C55 29 92 34 50 68Z",
    "gem": "M13 40L31 22H69L87 40L50 80ZM13 40H87M50 80L34 40L50 22L66 40Z",
    "shield": "M50 14L80 26V47Q80 69 50 86Q20 69 20 47V26ZM50 30L55 42L68 43L58 52L61 65L50 58L39 65L42 52L32 43L45 42Z",
}
_PIPS = {
    "die": [(34, 34), (66, 34), (50, 50), (34, 66), (66, 66)],
    "domino": [(42, 24), (58, 40), (42, 59), (50, 68), (58, 77)],
}


@lru_cache(maxsize=50)
def preset_url(key: str | None) -> str | None:
    """Resolve only known combinations to self-contained vector images."""
    prefix, _, rest = (key or "").partition(":")
    color, _, piece = rest.partition(":")
    if prefix != "preset" or color not in PALETTES or piece not in PIECES:
        return None
    dark, light = PALETTES[color]
    pips = "".join(
        f'<circle cx="{x}" cy="{y}" r="4" fill="{dark}"/>'
        for x, y in _PIPS.get(piece, [])
    )
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 100 100">
    <radialGradient id="glow" cy="30%" r="80%">
      <stop stop-color="{light}"/><stop offset="1" stop-color="{dark}"/>
    </radialGradient>
    <rect width="100" height="100" fill="url(#glow)"/>
    <circle cx="50" cy="50" r="45" stroke="#fff" opacity=".35" fill="none"/>
    <g transform="rotate(-9 50 50)">
      <path d="{PIECES[piece]}" fill="{dark}" transform="translate(1 4)"/>
      <path d="{PIECES[piece]}" fill="#fff1c5" fill-rule="evenodd" stroke="{dark}"
            stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>
      {pips}
    </g></svg>"""
    return "data:image/svg+xml," + quote(svg)
