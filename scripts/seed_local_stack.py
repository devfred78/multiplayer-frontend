"""Seed the local stack with accounts, a group and games in various states.

The script updates the JSON persistence file used by `run_local_stack.py` with
a reproducible test data set:

* five accounts named ``user1`` to ``user5``, whose password is their username;
* a group administered by ``user1`` and ``user2``;
* ten games in that group, covering the four game states (``pending``,
  ``in_progress``, ``pausing`` and ``finished``).

The identifiers are derived from fixed labels, so running the script again
updates the same records instead of creating duplicates. The matching frontend
preferences (illustrations and games created by each account) are added too.

Example:
    uv run python scripts/seed_local_stack.py
"""

from __future__ import annotations

import argparse
import json
import uuid
from pathlib import Path
from typing import Any

import bcrypt

SCRIPTS = Path(__file__).resolve().parent
DATA_DIR = SCRIPTS / "local_stack_data"

# Five accounts; the first two administer the seeded group.
USERNAMES = ("user1", "user2", "user3", "user4", "user5")
ADMIN_USERNAMES = ("user1", "user2")
GROUP_NAME = "Groupe de test"

# Stable identifiers, so the seed can be applied repeatedly.
NAMESPACE = uuid.UUID("6b1c2f3d-4e5a-4f6b-8c9d-0e1f2a3b4c5d")


def identifier(label: str) -> str:
    """Returns the stable UUID associated with a seed label."""
    return str(uuid.uuid5(NAMESPACE, label))


# (name, state, player indexes, observer indexes, illustration, password)
GAME_SPECS: tuple[tuple[str, str, tuple[int, ...], tuple[int, ...], str, str | None], ...] = (
    ("Partie en attente 1", "pending", (), (), "checkers_blue.svg", "pwd"),
    ("Partie en attente 2", "pending", (0,), (), "checkers_green.svg", None),
    ("Partie en attente 3", "pending", (1, 2), (), "chess_yellow.svg", None),
    ("Partie en cours 1", "in_progress", (0, 1), (4,), "chess_blue.svg", "pwd"),
    ("Partie en cours 2", "in_progress", (2, 3), (), "backgammon_red.svg", None),
    ("Partie en cours 3", "in_progress", (4, 0), (), "chess_green.svg", None),
    ("Partie en pause 1", "pausing", (1, 2), (), "checkers_red.svg", "pwd"),
    ("Partie en pause 2", "pausing", (3, 4), (), "checkers_grey.svg", None),
    ("Partie terminée 1", "finished", (0, 1), (), "Poker.png", None),
    ("Partie terminée 2", "finished", (2, 3), (), "Tarot.png", None),
)


def build_parser() -> argparse.ArgumentParser:
    """Builds the command-line parser of the script."""
    parser = argparse.ArgumentParser(
        description="Seed the local stack with test users, a group and games."
    )
    parser.add_argument(
        "--persistence-file",
        type=Path,
        default=DATA_DIR / "server" / "multiplayer.json",
        help="JSON file persisting the server data (default: "
        "scripts/local_stack_data/server/multiplayer.json)",
    )
    parser.add_argument(
        "--data-config",
        type=Path,
        default=DATA_DIR / "frontend" / "frontend-data.json",
        help="frontend data configuration file (default: "
        "scripts/local_stack_data/frontend/frontend-data.json)",
    )
    return parser


def read_json(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    """Loads a JSON object, creating it from `default` when absent."""
    if not path.is_file():
        return dict(default)
    content = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(content, dict):
        raise TypeError(f"Expected a JSON object in '{path}'.")
    return content


def write_json(path: Path, content: dict[str, Any]) -> None:
    """Writes a JSON object with the formatting used by the local stack."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(content, indent=2, ensure_ascii=True) + "\n", encoding="utf-8"
    )


def seed_server(persistence_file: Path) -> dict[str, Any]:
    """Adds the users, players, group and games to the server persistence file.

    Args:
        persistence_file (Path): The JSON file persisting the server data.

    Returns:
        dict[str, Any]: The updated persistence content.
    """
    content = read_json(
        persistence_file,
        {
            "Player": {},
            "User": {},
            "Game": {},
            "GameGroup": {},
            "PlayerFactoryTemplate": {},
            "GameFactoryTemplate": {},
        },
    )
    sections = {
        name: content.setdefault(name, {})
        for name in (
            "Player",
            "User",
            "Game",
            "GameGroup",
            "PlayerFactoryTemplate",
            "GameFactoryTemplate",
        )
    }

    group_id = identifier("group:test")
    player_ids = tuple(identifier(f"player:{name}") for name in USERNAMES)
    game_ids = tuple(identifier(f"game:{index:02d}") for index in range(len(GAME_SPECS)))

    for index, username in enumerate(USERNAMES):
        user_id = identifier(f"user:{username}")
        is_admin = username in ADMIN_USERNAMES
        sections["User"][user_id] = {
            "id": user_id,
            "username": username,
            "hash": bcrypt.hashpw(username.encode(), bcrypt.gensalt()).decode(),
            "email": "",
            "role": "group_admin" if is_admin else "player",
            "groups_id": [group_id] if is_admin else [],
            "players_id": [player_ids[index]],
        }
        sections["Player"][player_ids[index]] = {
            "id": player_ids[index],
            "name": username,
            "static_state": {},
            "dynamic_state": {},
        }

    sections["GameGroup"][group_id] = {
        "id": group_id,
        "name": GROUP_NAME,
        "hash": None,
        "games": list(game_ids),
        "parameters": {"illustration": "game_group_default.png"},
        "game_factory": None,
    }

    creators = content.setdefault("__server_config__", {}).setdefault(
        "game_creators", {}
    )
    for index, (name, state, players, observers, illustration, password) in enumerate(GAME_SPECS):
        game_id = game_ids[index]
        sections["Game"][game_id] = {
            "id": game_id,
            "name": name,
            "min_players": 0,
            "max_players": 2,
            "max_observers": 10,
            "hash": bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode() if password else None,
            "observer_hash": None,
            "turn_based": state != "pending",
            "players": [player_ids[number] for number in players],
            "observers": [player_ids[number] for number in observers],
            "game_state": state,
            "static_state": {},
            "dynamic_state": {"illustration": illustration},
            "player_factory": None,
        }
        creators[game_id] = ADMIN_USERNAMES[index % len(ADMIN_USERNAMES)]

    write_json(persistence_file, content)
    return content


def seed_frontend(data_config: Path) -> dict[str, Any]:
    """Adds the matching illustrations and account preferences to the frontend.

    Args:
        data_config (Path): The data configuration file of the frontend.

    Returns:
        dict[str, Any]: The updated configuration content.
    """
    content = read_json(data_config, {"version": 1, "accounts": {}, "groups": {}, "games": {}})
    accounts = content.setdefault("accounts", {})
    groups = content.setdefault("groups", {})
    games = content.setdefault("games", {})

    group_id = identifier("group:test")
    groups[group_id] = {"illustration": "game_group_default.png"}

    game_ids = tuple(identifier(f"game:{index:02d}") for index in range(len(GAME_SPECS)))
    for index, (_, _, _, _, illustration, _) in enumerate(GAME_SPECS):
        games[game_ids[index]] = {"illustration": illustration}

    for username in USERNAMES:
        account = accounts.setdefault(username, {})
        account["language"] = "fr"
        account["show_finished_games"] = True
        account["uuid"] = identifier(f"account:{username}")
        created = account.setdefault("created_games", [])
        for index in range(len(GAME_SPECS)):
            game_id = game_ids[index]
            if (
                username == ADMIN_USERNAMES[index % len(ADMIN_USERNAMES)]
                and game_id not in created
            ):
                created.append(game_id)

    write_json(data_config, content)
    return content


def main(argv: list[str] | None = None) -> int:
    """Seeds the local stack and prints a summary of the created data."""
    arguments = build_parser().parse_args(argv)
    seed_server(arguments.persistence_file)
    seed_frontend(arguments.data_config)
    print(f"Seeded {len(USERNAMES)} users, 1 group and {len(GAME_SPECS)} games.")
    print(f"Server data: {arguments.persistence_file}")
    print(f"Frontend data: {arguments.data_config}")
    print("Credentials: " + ", ".join(f"{name}/{name}" for name in USERNAMES))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
