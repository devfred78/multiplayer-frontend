"""Seed the local stack with accounts, groups and games in various states.

The script updates the JSON persistence file of a server of the local stack
with a reproducible test data set. Two data sets exist:

* ``default``, for the first server (``run_local_stack.py``, port 65432):
  five accounts named ``user1`` to ``user5``, whose password is their username,
  a group administered by ``user1`` and ``user2``, and ten games in that group
  covering the four game states (``pending``, ``in_progress``, ``pausing`` and
  ``finished``). The matching frontend preferences (illustrations and games
  created by each account) are added too;
* ``second``, for the second server: three other accounts (``alice``, ``bob``
  and ``carol``, whose password is their username), two groups and six games.
  Nothing overlaps with the first data set, so a change of server is visible
  at once.

Neither data set defines the ``admin`` account: the server creates it with its
default password (``admin``) when it starts.

The identifiers are derived from fixed labels, so running the script again
updates the same records instead of creating duplicates.

Example:
    uv run python scripts/seed_local_stack.py
    uv run python scripts/seed_local_stack.py --dataset second
"""

from __future__ import annotations

import argparse
import json
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import bcrypt

SCRIPTS = Path(__file__).resolve().parent
DATA_DIR = SCRIPTS / "local_stack_data"

# Stable identifiers, so the seed can be applied repeatedly.
NAMESPACE = uuid.UUID("6b1c2f3d-4e5a-4f6b-8c9d-0e1f2a3b4c5d")

# (name, state, player indexes, observer indexes, illustration, password)
GameSpec = tuple[str, str, tuple[int, ...], tuple[int, ...], str, str | None]


@dataclass(frozen=True)
class GroupSpec:
    """A group to create.

    Attributes:
        key (str): The label the identifier of the group derives from.
        name (str): The name of the group.
        administrators (tuple[str, ...]): The accounts administering it.
        games (tuple[int, ...]): The indexes, in the games of the data set, of
            the games of the group.
    """

    key: str
    name: str
    administrators: tuple[str, ...]
    games: tuple[int, ...]


@dataclass(frozen=True)
class Dataset:
    """A reproducible set of accounts, groups and games.

    Attributes:
        prefix (str): Prepended to every label before the identifiers are
            derived, so that two data sets never share an identifier. Empty for
            the first data set, which keeps the identifiers of former versions
            of the script.
        usernames (tuple[str, ...]): The accounts to create, whose password is
            their name.
        groups (tuple[GroupSpec, ...]): The groups to create.
        games (tuple[GameSpec, ...]): The games to create.
        creators (tuple[str, ...]): The accounts creating the games in turn.
    """

    prefix: str
    usernames: tuple[str, ...]
    groups: tuple[GroupSpec, ...]
    games: tuple[GameSpec, ...]
    creators: tuple[str, ...]

    def identifier(self, label: str) -> str:
        """Returns the stable UUID associated with a seed label."""
        return str(uuid.uuid5(NAMESPACE, f"{self.prefix}{label}"))

    def administrators(self) -> tuple[str, ...]:
        """Returns the accounts administering at least one group."""
        return tuple(
            name
            for name in self.usernames
            if any(name in group.administrators for group in self.groups)
        )


DEFAULT_DATASET = Dataset(
    prefix="",
    usernames=("user1", "user2", "user3", "user4", "user5"),
    groups=(
        GroupSpec(
            key="group:test",
            name="Groupe de test",
            administrators=("user1", "user2"),
            games=tuple(range(10)),
        ),
    ),
    games=(
        ("Partie en attente 1", "pending", (), (), "game:blue:checkers", "pwd"),
        ("Partie en attente 2", "pending", (0,), (), "game:green:checkers", None),
        ("Partie en attente 3", "pending", (1, 2), (), "game:orange:chess", None),
        ("Partie en cours 1", "in_progress", (0, 1), (4,), "game:blue:chess", "pwd"),
        ("Partie en cours 2", "in_progress", (2, 3), (), "game:red:race", None),
        ("Partie en cours 3", "in_progress", (4, 0), (), "game:green:chess", None),
        ("Partie en pause 1", "pausing", (1, 2), (), "game:red:checkers", "pwd"),
        ("Partie en pause 2", "pausing", (3, 4), (), "game:purple:checkers", None),
        ("Partie terminée 1", "finished", (0, 1), (), "game:red:cards", None),
        ("Partie terminée 2", "finished", (2, 3), (), "game:purple:cards", None),
    ),
    creators=("user1", "user2"),
)

SECOND_DATASET = Dataset(
    prefix="second:",
    usernames=("alice", "bob", "carol"),
    groups=(
        GroupSpec(
            key="group:evening",
            name="Soirée jeux",
            administrators=("alice", "bob"),
            games=(0, 1, 2, 3),
        ),
        GroupSpec(
            key="group:tournament",
            name="Tournoi d'échecs",
            administrators=("alice",),
            games=(4, 5),
        ),
    ),
    games=(
        ("Dames du soir", "pending", (0,), (), "game:blue:checkers", None),
        ("Backgammon entre amis", "in_progress", (1, 2), (0,), "game:red:race", None),
        ("Poker privé", "pausing", (0, 2), (), "game:red:cards", "pwd"),
        ("Tarot de la veille", "finished", (0, 1), (), "game:purple:cards", None),
        ("Ronde 1", "in_progress", (1, 2), (), "game:green:chess", None),
        ("Finale", "pending", (), (), "game:orange:chess", None),
    ),
    creators=("alice", "bob"),
)

DATASETS = {"default": DEFAULT_DATASET, "second": SECOND_DATASET}

# Kept for the scripts and the tests written for the first data set.
USERNAMES = DEFAULT_DATASET.usernames
ADMIN_USERNAMES = DEFAULT_DATASET.creators
GROUP_NAME = DEFAULT_DATASET.groups[0].name
GAME_SPECS = DEFAULT_DATASET.games


def identifier(label: str) -> str:
    """Returns the stable UUID associated with a label of the first data set."""
    return DEFAULT_DATASET.identifier(label)


def default_persistence_file(dataset_name: str) -> Path:
    """Returns the usual persistence file of the server using a data set.

    Args:
        dataset_name (str): The key of the data set in `DATASETS`.

    Returns:
        Path: The file used by `run_local_stack.py` for that server.
    """
    directory = "server" if dataset_name == "default" else "server2"
    return DATA_DIR / directory / "multiplayer.json"


def build_parser() -> argparse.ArgumentParser:
    """Builds the command-line parser of the script."""
    parser = argparse.ArgumentParser(
        description="Seed the local stack with test users, groups and games."
    )
    parser.add_argument(
        "--dataset",
        choices=sorted(DATASETS),
        default="default",
        help="data set to apply: 'default' for the first server, 'second' for "
        "the second one (default: default)",
    )
    parser.add_argument(
        "--persistence-file",
        type=Path,
        help="JSON file persisting the server data (default: "
        "scripts/local_stack_data/server/multiplayer.json, or server2/ for "
        "the second data set)",
    )
    parser.add_argument(
        "--data-config",
        type=Path,
        default=DATA_DIR / "frontend" / "frontend-data.json",
        help="frontend data configuration file, only used by the default data "
        "set (default: scripts/local_stack_data/frontend/frontend-data.json)",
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


def seed_server(
    persistence_file: Path, dataset: Dataset = DEFAULT_DATASET
) -> dict[str, Any]:
    """Adds the users, players, groups and games to the server persistence file.

    Args:
        persistence_file (Path): The JSON file persisting the server data.
        dataset (Dataset): The data set to apply. Defaults to the one of the
            first server.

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

    usernames = dataset.usernames
    group_ids = {group.key: dataset.identifier(group.key) for group in dataset.groups}
    player_ids = tuple(dataset.identifier(f"player:{name}") for name in usernames)
    game_ids = tuple(
        dataset.identifier(f"game:{index:02d}") for index in range(len(dataset.games))
    )

    for index, username in enumerate(usernames):
        user_id = dataset.identifier(f"user:{username}")
        administered = [
            group_ids[group.key]
            for group in dataset.groups
            if username in group.administrators
        ]
        sections["User"][user_id] = {
            "id": user_id,
            "username": username,
            "hash": bcrypt.hashpw(username.encode(), bcrypt.gensalt()).decode(),
            "email": "",
            "role": "group_admin" if administered else "player",
            "groups_id": administered,
            "players_id": [player_ids[index]],
        }
        sections["Player"][player_ids[index]] = {
            "id": player_ids[index],
            "name": username,
            "static_state": {},
            "dynamic_state": {},
        }

    for group in dataset.groups:
        group_id = group_ids[group.key]
        sections["GameGroup"][group_id] = {
            "id": group_id,
            "name": group.name,
            "hash": None,
            "games": [game_ids[number] for number in group.games],
            "parameters": {"illustration": "game_group_default.png"},
            "game_factory": None,
        }

    creators = content.setdefault("__server_config__", {}).setdefault(
        "game_creators", {}
    )
    for index, (name, state, players, observers, illustration, password) in enumerate(
        dataset.games
    ):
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
        creators[game_id] = dataset.creators[index % len(dataset.creators)]

    write_json(persistence_file, content)
    return content


def seed_frontend(
    data_config: Path, dataset: Dataset = DEFAULT_DATASET
) -> dict[str, Any]:
    """Adds the matching illustrations and account preferences to the frontend.

    Args:
        data_config (Path): The data configuration file of the frontend.
        dataset (Dataset): The data set to apply. Defaults to the one of the
            first server.

    Returns:
        dict[str, Any]: The updated configuration content.
    """
    content = read_json(data_config, {"version": 1, "accounts": {}, "groups": {}, "games": {}})
    accounts = content.setdefault("accounts", {})
    groups = content.setdefault("groups", {})
    games = content.setdefault("games", {})

    for group in dataset.groups:
        groups[dataset.identifier(group.key)] = {"illustration": "game_group_default.png"}

    game_ids = tuple(
        dataset.identifier(f"game:{index:02d}") for index in range(len(dataset.games))
    )
    for index, (_, _, _, _, illustration, _) in enumerate(dataset.games):
        games[game_ids[index]] = {"illustration": illustration}

    for username in dataset.usernames:
        account = accounts.setdefault(username, {})
        account["language"] = "fr"
        account["show_finished_games"] = True
        account["uuid"] = dataset.identifier(f"account:{username}")
        created = account.setdefault("created_games", [])
        for index in range(len(dataset.games)):
            game_id = game_ids[index]
            if (
                username == dataset.creators[index % len(dataset.creators)]
                and game_id not in created
            ):
                created.append(game_id)

    write_json(data_config, content)
    return content


def main(argv: list[str] | None = None) -> int:
    """Seeds the local stack and prints a summary of the created data."""
    arguments = build_parser().parse_args(argv)
    dataset = DATASETS[arguments.dataset]
    persistence_file = arguments.persistence_file or default_persistence_file(
        arguments.dataset
    )
    seed_server(persistence_file, dataset)
    print(
        f"Seeded {len(dataset.usernames)} users, {len(dataset.groups)} group(s) "
        f"and {len(dataset.games)} games."
    )
    print(f"Server data: {persistence_file}")
    if arguments.dataset == "default":
        seed_frontend(arguments.data_config, dataset)
        print(f"Frontend data: {arguments.data_config}")
    print(
        "Credentials: "
        + ", ".join(f"{name}/{name}" for name in dataset.usernames)
        + " (and the default admin/admin account of the server)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
