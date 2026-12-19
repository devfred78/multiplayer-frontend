"""Seamless board game artwork shared by the header and settings preview."""

from functools import lru_cache
from urllib.parse import quote

_PALETTES = {
    "blue": ("#102f60", "#168db6"),
    "green": ("#063e40", "#26a574"),
    "purple": ("#342057", "#9756c6"),
    "red": ("#630f35", "#db4653"),
    "orange": ("#883317", "#ef942e"),
}


@lru_cache
def banner_style(color: str) -> str:
    """Scale a repeating vector scene to the full height of its container."""
    dark, light = _PALETTES[color]
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 160" width="800" height="160">
    <defs>
      <linearGradient id="felt" x2="0" y2="1">
        <stop stop-color="{light}"/><stop offset="1" stop-color="{dark}"/>
      </linearGradient>
      <linearGradient id="gold" x2=".8" y2="1">
        <stop stop-color="#fff4ac"/><stop offset="1" stop-color="#f69924"/>
      </linearGradient>
      <pattern id="board" width="80" height="40" patternUnits="userSpaceOnUse">
        <path d="M0 20 40 0 80 20 40 40Z" fill="white" opacity=".075"/>
      </pattern>
      <g id="pawn">
        <ellipse cy="4" rx="33" ry="10" fill="#10132b" opacity=".35"/>
        <path d="M-28 0Q-29-9-20-13Q-8-24-10-43A20 20 0 1 1 10-43Q8-24 20-13Q29-9 28 0Q0 12-28 0"/>
        <path d="M-24-8Q0 1 24-8M-12-40Q0-35 12-40" fill="none" stroke="{dark}" stroke-opacity=".35" stroke-width="4"/>
        <ellipse cx="-7" cy="-67" rx="7" ry="4" fill="white" opacity=".65" transform="rotate(-34 -7 -67)"/>
      </g>
      <g id="die">
        <rect x="-35" y="-26" width="70" height="70" rx="14" fill="#10132b" opacity=".32"/>
        <rect x="-35" y="-29" width="70" height="70" rx="14" fill="#d9b88c"/>
        <rect x="-35" y="-35" width="70" height="70" rx="14" fill="#fff6df"/>
        <g fill="{dark}">
          <circle r="6"/><circle cx="-18" cy="-18" r="6"/><circle cx="18" cy="-18" r="6"/>
          <circle cx="-18" cy="18" r="6"/><circle cx="18" cy="18" r="6"/>
        </g>
      </g>
      <g id="card">
        <rect x="-32" y="-46" width="64" height="96" rx="7" fill="#122034" opacity=".35"/>
        <rect x="-32" y="-50" width="64" height="96" rx="7" fill="#fff8dd"/>
        <rect x="-26" y="-44" width="52" height="84" rx="4"/>
        <path d="M0-29 18-2 0 25-18-2Z" fill="url(#gold)"/>
        <path d="M0-29V25L18-2Z" fill="#fff" opacity=".4"/>
      </g>
    </defs>
    <path fill="url(#felt)" d="M0 0H800V160H0Z"/>
    <path fill="url(#board)" d="M0 0H800V160H0Z"/>
    <path d="M0 80C100 80 110 165 200 112S320 10 400 80 525 155 600 80 710 80 800 80"
          fill="none" stroke="#ffe6a2" opacity=".7" stroke-width="4" stroke-linecap="round" stroke-dasharray="3 12"/>
    <use href="#pawn" transform="translate(74 123)" fill="url(#gold)"/>
    <use href="#pawn" transform="translate(128 96) scale(.72)" fill="#fff1d1"/>
    <use href="#card" transform="translate(260 78) rotate(-19)" fill="{dark}"/>
    <use href="#card" transform="translate(294 85) rotate(9)" fill="#c3414f"/>
    <use href="#die" transform="translate(400 79) rotate(-15)"/>
    <use href="#pawn" transform="translate(510 108) scale(.8)" fill="#ff8266"/>
    <use href="#pawn" transform="translate(562 128) scale(1.17)" fill="url(#gold)"/>
    <use href="#die" transform="translate(680 65) rotate(22) scale(.72)"/>
    <use href="#die" transform="translate(728 99) rotate(-10) scale(.87)"/>
    </svg>"""
    return f"background: {dark} url('data:image/svg+xml,{quote(svg)}') center / auto 100% repeat-x"
