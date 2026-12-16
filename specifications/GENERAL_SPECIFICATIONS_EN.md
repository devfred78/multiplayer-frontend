# General specifications for the development of multiplayer-frontend

This document provides instructions for developing multiplayer-frontend. It describes the coding conventions, dependencies, and technical specifications required to ensure compatibility and consistency between the application's various modules.

## Purpose of multiplayer-frontend

The purpose of multiplayer-frontend is to provide a user interface for players to play online games with other players. It must be easy to use and understand for players of all skill levels.

More specifically, it is a browser-accessible interface to a server from the [multiplayer](https://github.com/devfred78/multiplayer) library. This server is responsible for managing connections, communications, and player data. It may run on the same machine as multiplayer-frontend, or on a different machine accessible through the local network or the web.

## Coding specifications

### Comment and docstring conventions

- All comments must be written in English.
- Modules, classes, and functions must have docstrings written in English and follow the PEP 257 convention and Google style.

### Naming conventions

- Variable, function, and method names must be descriptive (in English) and use snake_case.
- Class names must use CamelCase.
- Constant names must be uppercase.
- Module names must use snake_case.
- Private method names must be prefixed with an underscore (_).
- Private class variables must be prefixed with two underscores (__).
- Variables must be declared first in each code block.

### Exception conventions

- Keep the number of custom exception classes to a minimum.
- Group related errors in a separate module to facilitate maintenance.
- Name exceptions in English and use the PascalCase convention with the suffix "Error".
- Inherit from the `Exception` class (or an appropriate subclass) from the `builtins` module. Do not derive directly from `BaseException`.
- Chain exceptions with `raise ... from ...` to preserve the original cause.
- Structure code with `try/except/else/finally` for effective error and resource handling, whenever possible, according to the following pattern:

```
try:
    # Code that may raise exceptions
except SpecificError as e:
    # Targeted handling
except Exception as e:
    # Generic fallback (avoids masking all errors)
else:
    # Code to execute if no exception is raised
finally:
    # Code to execute regardless of whether exceptions occurred (file, connection, and other cleanup...)
```

- Error messages must be exclusively in English.
- Error messages must be explicit and, where relevant, must also provide the input values that caused the error.
- Exceptions must be logged with the `logging` module: `logging.exception("Message")`.
- Exceptions must be mentioned in the docstring (`:raises:` or `Raises:`). The conditions that trigger them must be described.
- The use of `assert` must be reserved for checking internal invariants, not for validating user input.
- Do not use exceptions for normal flow control (for example, to exit a loop), because the exception mechanism is more expensive than standard control structures.

### Other conventions

- All properties of type "ID" (identifiers) must be alphanumeric strings and must be generated uniquely at instantiation using the `uuid.uuid4()` function from the `uuid` module. They must be read-only.
- All coded objects must have a set of unit tests to ensure they work correctly. These tests must cover all possible use cases of the objects and must be automated. They must be runnable with `pytest`.
- The `pyproject.toml` file must comply with the TOML format specification and the instructions described [here](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/), and must contain the information required to manage the project with `uv`.
- Documentation files must be written in Markdown and must be updated regularly along with changes made to the code.

### Code organization

In general, code files must be structured to make the code easy to understand and maintain. Files must be divided into logical sections, and each section must be well documented.

Unless specifically stated otherwise, the objects to be implemented (functions, classes, and so on) are described according to the expected effect from the user's point of view. The developer is free to add any intermediate objects or files considered necessary to achieve this final effect.

Files are organized according to the format of a Python project managed by `uv`, which follows the standard Python project structure (with the `pyproject.toml` file), adding a few specific files such as `uv.lock`.

Thus, source files are in the `src/multiplayer_frontend` directory, unit tests are in `tests/`, distribution files are in `dist/`, and some more complex test scripts are in `scripts/`. `pyproject.toml`, `uv.lock`, `README.md`, and all other documentation and configuration files are located at the project root.

Images are located in the `images/` directory. Player avatars are in the `avatars/` subdirectory, while group illustrations are in the `illustrations/` subdirectory.

### Avatar organization

The `avatars` directory contains the `manifest.json` file, the `avatar_default.svg` file, and the `masters`, `backgrounds`, `characters` and `users` directories.

#### `users` directory

This directory holds the personal images uploaded by the users. Each account has a subdirectory named after its UUID: the frontend assigns that UUID on the first upload and keeps it in `frontend-data.json`, since the server protocol exposes no identifier for accounts. The file is named `avatar.jpg` or `avatar.png` according to its actual format, and the value stored in `frontend-data.json` is `users/<UUID>/avatar.jpg` (or `.png`).

An accepted image is in JPEG or PNG format, square or not, and does not exceed the maximum size fixed by the administrator in the frontend settings (10 MB by default; this is a local setting of the server profile in use, stored in its `frontend-server.json`). Right after the upload, a cropping window opens: it shows the original image with a movable and resizable square frame (the frame always stays square). The avatar image is generated only when the user applies, so moving the frame stays responsive. The `Apply` and `Cancel` buttons end the operation. The original image, temporarily written to the frontend file system, is deleted in every case at the end of the operation; only the cropped image is kept as the avatar. Uploading a new image deletes the previous one, even when its extension changes. Choosing a catalog avatar or deleting the account also removes the uploaded image that is no longer needed.

#### `avatar_default.svg` file

This vector SVG file represents a neutral avatar illustration depicting a dark gray character silhouette against a clean misty urban skyline background. It serves three essential purposes in the frontend:
1. **Temporary / additional player:** Represent an additional player created temporarily by a client (for example when a single client hosts multiple players).
2. **Default avatar:** Be used as the default avatar if the user has not chosen an avatar.
3. **Fallback mechanism:** Act as a fallback illustration if the frontend encounters an issue loading the avatar (unavailable catalog, missing asset, or loading error).

#### Avatar rendering and administrator badge

When rendering the avatar image of a user, if that user is a server administrator, the text "ADMIN" is overlaid at the bottom of the image in white on a red background, in such a way that it is clearly recognizable even on the 32-pixel variant.

#### `masters` directory

This directory contains all the master files for avatars and backgrounds, which will be provided in various resolutions across the other directories. Each file is a square PNG file with dimensions of 1024x1024 pixels or larger.

Avatar file names follow this convention: `avatar_<archetype_name>_<reference>_<gender>_<race>_<optional_specificity>.png`. For example, `avatar_warrior_001_M_elfe.png`.

- Archetype name: the avatar type (for example, its profession or function). The format is open, and having multiple avatars with the same archetype is entirely possible and even recommended. Required.
- Reference: a 3-digit number used to identify an avatar within a given archetype. Required.
- Gender: the avatar's gender. Possible values are: `M` for male, `F` for female, `NA` for not applicable or unspecified. Required.
- Race: the avatar's race in a broad sense, meaning it can possibly include ethnic origin (for example human, elf, dwarf, etc., but also Western, Asian, African, etc.). The format is open, with the option to use `NA` for not applicable or unspecified. Required.
- Optional specificity: a clarification regarding a specific characteristic of the avatar within the archetype. The format is open. Optional.

Background file names follow this convention: `background_<archetype_name>_<reference>_<optional_specificity>.png`. For example, `background_blue_002_sea.png`.

- Archetype name: the background type (for example, its main color). The format is open, and having multiple backgrounds with the same archetype is entirely possible and even recommended. Required.
- Reference: a 3-digit number used to identify a background within a given archetype. Required.
- Optional specificity: a clarification regarding a specific characteristic of the background within the archetype. The format is open. Optional.

#### `characters` directory

This directory contains a set of subdirectories whose names correspond to the archetypes of the characters they contain (for example: `warrior`, `mage`, `archer`, etc.).
Inside each of these archetype subdirectories are subdirectories whose names correspond to the avatar's reference number (for example: `001`, `002`, `003`, etc.).
Inside each of these reference subdirectories are WEBP format files: `32.webp`, `64.webp`, `128.webp`, `256.webp`, `512.webp`, `1024.webp`. Each name represents the image size (square) in pixels. These are the variations of the avatar in different resolutions, all generated from the PNG master stored in the `masters` directory described in the previous section. These variations are used to display the avatar in the optimal resolution depending on the context and the client web application.

#### `backgrounds` directory

This directory contains a set of subdirectories whose names correspond to the archetypes of the backgrounds they contain (for example: `forest`, `desert`, `city`, etc.).
Inside each of these archetype subdirectories are subdirectories whose names correspond to the background's reference number (for example: `001`, `002`, `003`, etc.).
Inside each of these reference subdirectories are WEBP format files: `32.webp`, `64.webp`, `128.webp`, `256.webp`, `512.webp`, `1024.webp`. Each name represents the image size (square) in pixels. These are the variations of the background in different resolutions, all generated from the PNG master stored in the `masters` directory described in the previous section. These variations are used to display the background in the optimal resolution depending on the context and the client web application.

#### `manifest.json` file

This file contains a list of all files and directories present in the `characters` and `backgrounds` directories. It is used to allow the client web application to load the required files according to its needs. It follows the following format:

````json
{
  "version": 1,
  "characters_archetypes": [
    {
      "id_name": "<unique archetype name assigned to the relevant characters>",
      "default_display_name": "<archetype name displayed on screen, in the default language>"
    },
    {
      ... (same elements for subsequent character archetypes)
    },
    ... (for each character archetype)
  ],
  "backgrounds_archetypes": [
    {
      "id_name": "<unique archetype name assigned to the relevant backgrounds>",
      "default_display_name": "<archetype name displayed on screen, in the default language>"
    },
    {
      ... (same elements for subsequent background archetypes)
    },
    ... (for each background archetype)
  ],
  "characters": [
    {
      "archetype_id": "<archetype ID assigned to the character>",
      "reference": "<3-digit character reference>",
      "gender": "<character gender (M, F, or NA)>",
      "race": "<character race, in the default language>",
      "specificities": "<character specificities, in the default language (can be an empty string)>",
      "master_file": "<character master file>",
      "variants": [
        "32": {
          "file": "<file name corresponding to this variant (for example: 32.webp)>",
          "width": <width in pixels for this variant (for example: 32)>,
          "height": <height in pixels for this variant (for example: 32)>
        },
        "64": {
          ... (same elements for subsequent variants)
        },
        ... (when variants exist: "128", "256", ...)
      ]
    },
    {
      ... (same elements for subsequent characters)
    },
    ... (for each character)
  ],
  "backgrounds": [
    {
      "archetype_id": "<archetype ID assigned to the background>",
      "reference": "<3-digit background reference>",
      "specificities": "<background specificities, in the default language (can be an empty string)>",
      "master_file": "<background master file>",
      "variants": [
        "32": {
          "file": "<file name corresponding to this variant (for example: 32.webp)>",
          "width": <width in pixels for this variant (for example: 32)>,
          "height": <height in pixels for this variant (for example: 32)>
        },
        "64": {
          ... (same elements for subsequent variants)
        },
        ... (when variants exist: "128", "256", ...)
      ]
    },
    {
      ... (same elements for subsequent backgrounds)
    },
    ... (for each background)
  ]
}
````

The `manifest.json` file aggregates all information needed to produce and assign an avatar to a user. Names in the default language are in English, and are used if no translation exists in the frontend language files.

## Implementation specifications

Communication between multiplayer-frontend and the multiplayer server uses the [protocol defined in the multiplayer library documentation](https://github.com/devfred78/multiplayer/blob/main/PROTOCOLE.md). This protocol is implemented in the objects of the `client` module of the multiplayer library, particularly in the `GameClient` class. Using this module is therefore required to develop multiplayer-frontend.

Frontend characteristics are saved in three kinds of JSON files: `frontend-server.json` holds the connection to the multiplayer server and the preferences of the server (language, site name, site icon, maximum avatar size), `frontend-settings.json` holds the set of available languages (and the index of the server profiles, see "Server profiles") and `frontend-data.json` holds the accounts, groups and games. The connection, the preferences and the data belong to a server profile, whereas the set of available languages is shared by all the profiles. Each file is read when the frontend starts (or created if it does not exist), and updated whenever the characteristics it holds are modified. A former single `frontend.json` file is migrated automatically into these three files and archived. The rest of this document specifies which characteristics are saved.

## Functional specifications

### Definitions

### Client access levels

A client that connects to the multiplayer server (for example, the frontend) is assigned a current access level. This level determines which requests the client is authorized to use.
Each client starts at the lowest access level. It may then obtain a higher level by successfully completing the authentication or authorization operations provided by the protocol.
Access levels are hierarchical: a client with a given level may use requests at that level and at all lower levels.
The access levels are as follows.

- "Open" or `OPEN`: Every client has this level by default. This level only allows public operations, for example:
     - Discovering a server
     - Viewing certain public information
     - Starting an authentication procedure
     - Accessing information explicitly exposed without restriction
- "Basic" or `BASE`: This level is granted when a client has met the general access requirements for the multiplayer server, such as providing the server password if one is required. If no server password is configured, this level is considered equivalent to `OPEN`.
- "Player" or `PLAYER`: Access reserved for authenticated players. This level allows the client to act as an identified player. It may notably allow the client to:
     - Join a game as a player
     - Leave a game
     - Perform game actions
     - Access information related to its own games
     - Receive notifications associated with its games
- "Group administrator" or `GROUP_ADMIN`: Access reserved for group administrators. This level allows administrative operations limited to groups for which the client has the required rights. This level does not imply full access to server administration. It may notably allow the client to:
     - Create, modify, or delete games in an administered group
     - Manage certain group settings
     - View administrative information limited to the authorized scope
- "Server administrator" or `ADMIN`: Server administrator access. This level provides access to global server administration operations. It may notably allow the client to:
     - Manage users
     - Manage all groups and games
     - Modify the server configuration
     - Trigger a backup or persistent reload
     - View global status information
     - Shut down the server cleanly

#### User role

A user's role is a characteristic that defines the rights and permissions of an authenticated user on the multiplayer server. It may be used to control access to multiplayer server features or to customize the user interface according to the user's role.

A multiplayer user may have the following roles:
- "Player" or `PLAYER`: a standard player who may join and participate in games
- "Group administrator" or `GROUP_ADMIN`: a player who may manage games within the groups assigned to them. This role includes the permissions of the "Player" role.
- "Server administrator" or `ADMIN`: a user with full administrative access to the server. This role includes the "Group administrator" role.

These roles correspond to the client access levels that require authentication. Therefore, the client's access level depends on the role of the connected user.

### Languages

The user interface is available in the following languages:
- English
- French

The set of available languages is saved in the `frontend-settings.json` file, shared by all the profiles.

For each language, user interface texts are saved in a JSON file whose name follows the `frontend_<language>.lng` format.

The default language is English. Once connected, the user may choose their language. This choice is saved in the `frontend-server.json` file of the profile of the server in use. On the next connection, the user interface is automatically displayed in the selected language.

### User interface

The window is divided into four areas:
- The server information area, located at the top left of the window, as a collapsible rectangular area;
- The menu area, located on the left side of the window, as a fixed-size sidebar;
- The connection area, located at the top right of the window, as a collapsible rectangular area;
- The main area, which occupies the rest of the window.

#### Server information area

The server information area displays the characteristics of the multiplayer server to which the frontend is connected. If the frontend is not connected to a server, this area is hidden.
The displayed characteristics are:
- Server name
- Server IP address (`ADMIN` only)
- A `Save` button to request an immediate persistence save on the server (`ADMIN` only)
- A `Disconnect` button to disconnect the frontend from the server (`ADMIN` only)
- A `Restart` button to restart the server (`ADMIN` only)
- Number of users connected to the server
- A `Change server` button to leave the server and choose another one (all access levels)

> The `Disconnect`, `Restart` and `Change server` buttons open a confirmation window before performing the action. The confirmation of `Change server` tells how many other windows use the frontend, since they all share its single connection and switch to the new server as well.

#### Menu area

The choices available in the menu area depend on the role of the connected user. The main area's mode changes according to these choices. The menu choices are:
- Home
- User management (`ADMIN` only)
- Player creation template (`ADMIN` only, when the server offers the player creation templates, that is to say the `player_factory` feature of the revision 2.1 of the protocol)
- Game creation template (`ADMIN` only, when the server offers the game creation templates, that is to say the `game_factory` feature of the revision 2.1 of the protocol)
- Server settings (`ADMIN` only)

#### Connection area

The connection area is a small area one line high, with a width depending on what is displayed in it.

Before connection, it simply displays "not connected" (or the equivalent in the selected language).

After connection, it displays the connected user's name and a small image representing the user's avatar.

When the user moves the mouse over this area, it expands downward to display the following elements:
- If the user is not connected:
     - A username input field
     - A password input field
     - A login button
     - An account creation button (if allowed by the server configuration)

> Clicking the account creation button opens a window with the following input fields:
> - Username
> - Password
> - Password confirmation
> - Email (optional)
> - A drop-down list for choosing the user's language. Each item in this list is displayed with a small flag followed by the language name in the user's current language. For example, for English, the flag is the English flag and the language name is "English" if the user is currently configured in English, or "Anglais" if the user is currently configured in French.
> - An "Avatar" button allowing the user to choose their avatar. When this button is pressed, a highlighted rectangular area is displayed with 2 sub-areas, allowing the user to choose the background on the one hand, and the character on the other hand, through a set of thumbnails. There is also a preview area allowing visualization of the background + character result, in a larger format than the thumbnails of the 2 selection areas, each time the user selects, by clicking on a thumbnail, a background or a character. This choice is saved in the `frontend-data.json` file.

- If the user is connected:
     - The user's name
     - The user's avatar (64-pixel image by default)
     - The user's role
     - The user's currently selected language
     - A profile editing button
     - A logout button

> Clicking the profile editing button opens a window with the following input fields:
> - Password
> - Password confirmation
> - Email (optional)
> - A drop-down list for choosing the user's language
> - An "Avatar" button for choosing the user's avatar, either from the catalog backgrounds and characters or by uploading a personal square JPEG or PNG image and then cropping the area to keep in the window that opens right after the upload
> - A "Save changes" button for saving changes made to the input fields:
>     - The new password is sent to the multiplayer server
>     - The new email address is sent to the multiplayer server
>     - The new language is saved in the `frontend-server.json` file of the profile in use
>     - The new avatar is saved in the `frontend-data.json` file; when an image was uploaded, it is written to `images/avatars/users/<UUID>/` and replaces the previous image

#### Main area in "Home" mode

The organization of the main area depends on the client's access level and the authenticated user's role. There is also a special state in which the frontend is not connected to the multiplayer server, which is notably the case when the frontend is launched for the first time.

##### Elements common to all access levels

###### Groups

Groups are represented as blue squares with:
- The group name at the top center of the square.
- A padlock at the top left of the square if the group is password-protected.
- A template pictogram at the top right of the square if the group was created with a game creation template (`has_game_factory` field of the group list).
- The number of games in the group at the bottom of the square.
- An illustration representing the group in the center of the square (64-pixel image by default).

Clicking a group directly opens an area below where the group is presented and its games are displayed. If the group is password-protected and its password has not been accepted during this session, a window first asks for that password.

The opened area contains, from top to bottom:
- The group illustration, its name and the list of its administrators (avatar and name). The administrators are shown to every client, including at the `BASE` level, since every client may read the list of the accounts and the groups they administer.
- The actions available on the group: a `Create a game` button (if the server configuration allows the client to create games), which opens the game creation window with the group already chosen and fixed; and, when the client administers the group (access level `GROUP_ADMIN` and group assigned to the account) or administers the server (`ADMIN`), an `Edit group` button, plus a `Delete the group` button for server administrators.
- The table of the games of the group, preceded by three filter checkboxes: `Created by me`, `I'm a player` and `I observe`. Without any ticked filter, every visible game is listed; otherwise a game is listed when it matches at least one ticked filter. The filters are kept for each group when the page is redrawn or after a new login. When no game matches, a message says so.

The table has one row per game, colored according to the state of the game (see "Games" for the colors), and the columns `Game` (illustration and name, followed by a padlock when the game is password-protected and by a pause icon when it is paused), `Creator` (username of the creator, when known), `Players` (minimum required number, current number and maximum number, for example "2 > 3 > 5"; "∞" when there is no maximum), and `Observers` (current and maximum numbers). Clicking a row opens the details of the game right below it (see "Games").

The `Edit group` button opens a window for managing the group:
     - Group name
     - Group password
     - Group illustration
     - Game creation template (offered when the server provides the `game_factory` feature): see below
     - Ban a user from the group
     - Remove a user's ban from the group
     - Delete the group (`ADMIN` only)

> In the `Edit group` window, the game creation template is presented as a drop-down list of the game creation templates of the server, presented by their name, completed with the "None" choice (which removes the template from the group). The list is preselected on the current template of the group, which the server gives in the group list (`game_factory_template_id` field of the `GROUP_LIST_RESPONSE` response), or on "None" when the group has no template. When the group holds a game factory but its template is no longer available (template deleted since the group was created, or identifier not provided by the server), the list is preselected on a "Current template (unchanged)" choice, the group keeping its copy of the options of this template. The current template may have been modified since it was assigned to the group; the group nonetheless keeps the options it had at that time, so leaving that same template selected in the list is not sent to the server. This field can only be changed as long as the group holds no game: otherwise, it is disabled and a message explains why. Choosing another template replaces the game factory of the group by a factory built from a copy of the options of this template (`GROUP_FACTORY_SET` request); choosing "None" removes it. The users preparing a game in this group then see their creation form updated. When the server refuses the change (for example because a game has just been created in the group, `GROUP_HAS_GAMES` code), its error message is displayed and the template of the group is left unchanged.

###### Games

Games are listed in a table, either inside an opened group (see "Groups") or in the "Games without a group" area. Each row is colored according to the state of the game and shows the illustration and the name of the game (followed by a padlock when it is password-protected and by a pause icon when it is paused), its creator, its numbers of players and observers.

The color of a row depends on the state of the game:
- Green: the game is waiting for players
- Yellow: the game is in progress and spectators may still join
- Orange: the game is in progress and no spectator may join
- Red: the game is over, but players may still view the game

The "Games without a group" area is collapsible: its title is followed by an arrow button, and a click on the title or on the button expands or collapses the list of orphan games, shown in the same table. The area is collapsed by default.

> Finished games are hidden by default. Every authenticated user can display them with the "Show finished games" switch at the top of the window, and the choice is remembered for their account. A user connected at the `BASE` level has no switch, and finished games are never displayed.

Clicking a row of a table of games opens an area below it, made of three parts: a header with the game illustration (darkened and overlaid with a pause icon when the game is paused), its name (followed by a gold padlock when the game is password-protected), its state, the numbers of players and spectators, and the minimum number of players required to start the game when there is one; the list of the players and spectators, each one displayed on a light background with their avatar, name and role; and the actions possible according to the permissions granted by the server at the `BASE` level and according to the game's state:
- `Play`: join the game as a player
- `Spectate`: join the game as a spectator
- `Manage`: display the game's management options. This button is displayed only if the user created the game or is an administrator of the game's group or of the server.
- `Delete the game`: permanently delete a finished game or a game which has not started yet. This button is only displayed for a finished game when deletion of finished games is enabled, and for a pending game when deletion of pending games is enabled; in both cases the user must belong to the actors authorized by the matching exclusive choice of the server settings (server administrator, administrator of the game's group, creator of the game). It asks for confirmation and is not available when the server has not enabled deletion. The `Manage` button of a finished game is still displayed but disabled.

> A user may take part in several games simultaneously, as a player as well as a spectator. Since a given `Player` object of the server can only take part in a single game, the frontend uses a distinct `Player` object for each participation: it reuses a `Player` object of the user taking part in no game (for example after leaving a game), and creates a new one, named after the user, when there is none. When the user is authenticated, each of those objects is attached to their account through the `players_id` attribute, which lets the participations be found again at the next connections.

> The players and spectators of a game are visible to everyone when the server setting allowing it is enabled (see "Server settings" mode). Otherwise, only the server administrators, the administrators of the group of the game (who behave like administrators restricted to the games of their groups) and the creator of the game can see them; the other users see a message explaining that the list is not available to them. The `Ban` button next to a participant is only displayed to a user allowed to manage the game.

> In the list of the players of a game created with a player creation template, each player displays the values they chose for the first two visible options of the form that do not hold their name, next to their name; hidden options are never displayed.

> When the game was created with a player creation template, the area opened below the game says so, and the `Play` button first opens a player creation form built from the options of the template: a checkbox, a number, a list of choices or a text field per option, pre-filled with the value proposed by the server. The options marked as hidden are left out of the form, and the server gives them their proposed value. For an option with a unique value, the values already taken by the other players of the game are left out of the lists of choices and refused by the other fields; the form is updated live when other players join or leave the game (`GAME_FACTORY_UPDATED` notification), and the user is warned when a value they chose has just been taken. Submitting the form creates a new `Player` object holding the chosen values and makes it join the game in a single operation (`GAME_FACTORY_JOIN` request). Since the server reserves this form to authenticated users, the `Play` button of such a game is not offered at the `BASE` level.

> The `Play` and `Spectate` buttons redirect to a module that manages the game, depending on the game type.
> Since these modules have not yet been implemented, this version of the frontend only displays a window containing "Simulated player addition" or "Simulated spectator addition", without any other effect at this stage.
> Implementing these modules is planned for a later stage of frontend development.

> The `Manage` button opens a window for managing the game. The following options are available:
> - Start the game: only possible once the game gathers the minimum number of players set at its creation. Until then, the button is disabled and a message gives the required and current numbers of players.
> - Ban a spectator from the game
> - Ban a player from the game: depending on the game type, the game may continue without impact, be interrupted, or end with another player's victory (for example, in a two-player game). The game's behavior following a player ban is managed at the multiplayer server level.
> - Stop the current game: the game is stopped permanently.
> - Pause the current game: the game is interrupted temporarily.
> - Resume the current game: the game resumes after an interruption.

###### Creating a game in a group with a game creation template

When the group chosen in the game creation window (`New game` button, or `Create a game` button of an opened group) was created with a game creation template, that is to say it holds a game factory (`GameFactory` object of the `multiplayer` library), the creation form adapts to the options of this factory, which the frontend retrieves from the server (`GROUP_FACTORY_GET` request) as soon as the group is selected:
- The form shows the name of the game creation template of the group, found from the identifier provided by the server (`template_id` field of the `GROUP_FACTORY_GET_RESPONSE` response). When this template is no longer available, the form simply says that the group uses a game creation template.
- Each visible option of the factory is presented by a field built according to its type (checkbox, number, list of choices or text field), along with its description, and pre-filled with the value proposed by the server. The options marked as hidden are left out of the form, and the server gives them their proposed value.
- The standard fields of the form (game name, password, minimum number of players, maximum number of players, maximum number of spectators, turn-based, player creation template) are replaced by the fields of the options of the factory: when it creates a game from the factory of a group, the server only keeps the values of the factory, the attributes of the game missing from it taking their default value. Only the game illustration, kept by the frontend, is still offered.
- When the group is protected by a password the frontend does not know yet, this password is asked before the form is read; when the user gives up, a button lets them read it again.
- For an option holding the player creation template of the game, the choices are presented under the name of the player creation templates, not under their identifier.
- For an option with a unique value, the values already taken by the other games of the group are left out of the lists of choices and refused by the other fields; the form is updated live when games are added to or removed from the group (`GAME_CREATION_FACTORY_UPDATED` notification), and the user is warned when a value they chose has just been taken.
- The `Create` button creates the game and adds it to the group in a single operation, sending the values presented to the user, including the proposed values they did not change (`game_factory_values` field of the `GAME_CREATE` request). The values are checked by the frontend before they are sent (required value, bounds, increment, value already taken by another game of the group), the message naming the option concerned. When the server still refuses the creation (for example because a value has just been taken), its error message is displayed and the form is read again, so that the values that became unavailable show in it.

When the chosen group has no game creation template, or when the game is created without a group, the standard form is displayed unchanged.

##### Frontend not connected to the multiplayer server

The following elements are displayed:
- The following input fields:
     - Server address
     - Server port, pre-filled with the multiplayer server's default value
     - Server password (optional)
- The following checkbox:
     - TLS 1.3 secure connection
- The following buttons:
     - Connect
     - Search for a server on the local network

Clicking the `Connect` button attempts to connect the frontend to the multiplayer server using the values entered in the input fields and the checkbox.
- If the connection succeeds, the frontend is connected to the multiplayer server. This information is saved in the `frontend-server.json` file so it can be used when the frontend restarts to reconnect directly to the multiplayer server.
- If the connection fails, the frontend displays an error message indicating the reason for the failure.

Clicking the `Search for a server on the local network` button attempts to find a multiplayer server on the local network using the automatic discovery function.
- If at least one server is found, a window appears with the names of the servers found, their addresses, their ports, and whether or not they are TLS 1.3 secured. Clicking a server's row attempts to connect the frontend to that server. If a password is required, a second window appears to ask the user for the password.
     - If the connection succeeds, the frontend is connected to the multiplayer server. This information is saved in the `frontend-server.json` file so it can be used when the frontend restarts to reconnect directly to the multiplayer server.
     - If the connection fails, the frontend displays an error message indicating the reason for the failure.
- If no server is found after one minute, the frontend displays a message indicating that no server was found.

Every successful connection brings the frontend to the `BASE` level.

Below the connection form, the list of the servers already used (see "Server profiles") is displayed, when there is at least one. For each server, it shows its name and its address, and offers a button to use it again (the frontend connects with the address and the server password stored in its profile, without typing anything), a button to rename it and, except for the server currently in use, a button to forget it. Forgetting a server asks for a confirmation, then deletes its profile and everything stored locally for it (accounts customisation, groups, games, uploaded avatars); the multiplayer server itself is not affected. In the window listing the servers found on the local network, the servers already known are flagged.

##### Server profiles

The frontend can work with several multiplayer servers, but only one at a time: it disconnects from a server before connecting to another. Everything the frontend stores for a server (its connection, the customisation of the accounts, the groups, the games, the uploaded avatars) belongs to a profile, and is found again when the frontend connects back to that server, whatever happened with the other servers meanwhile.

- A server is recognised by its permanent identifier (`instance_id`, announced by servers of protocol revision 2.4 or later before any authentication), not by its address: a server which changes of address, port or name keeps its profile, and a server reinstalled without its data (hence with a new identifier) gets a new profile. A server which announces no identifier is recognised by its address.
- The first connection to a server creates its profile. The profile used until then (the one holding the data stored by the former versions of the frontend) is taken over by the first server it is used with, when its address matches, or when it has never been used.
- The language, the site name, the site icon and the maximum avatar size are settings of the frontend itself, but each profile has its own: they are customised independently for each server and stored in its `frontend-server.json` file. A new profile starts with the language in use and the default value of the other settings. A personal site icon is stored per profile (`site-icon-<profile identifier>.png`) and deleted with it. Only the set of available languages is shared by all the profiles.
- At start-up, the frontend reconnects to the server of the profile it used last.
- The frontend has a single connection to the multiplayer server, shared by every browser window: changing of server concerns all of them. The windows open on the frontend notice the change and reload themselves, dropping what they showed (open windows, forms being filled) as it concerned the former server; a message tells the user which server is now in use.
- The first profile keeps the files of the former versions; each other profile has a `profiles/<identifier>/` directory next to the `frontend-settings.json` file, holding its own `frontend-server.json` and `frontend-data.json` files. The uploaded avatars stay in `images/avatars/users/`, in a subdirectory named after the UUID of the account, which is unique.

##### Frontend at `BASE` access level

This is the unauthenticated server access level. It allows users to browse the server without authenticating. It is available by default when no user is connected. At this level, the frontend's main area is organized as follows:
- The server name is displayed at the top of the page as a title.
- A `New game` button for creating a new game (if allowed by the server configuration).
- A "Server groups" area displaying the server's groups.
- A "Games without a group" area displaying orphan games, if they are allowed by the server configuration.

Clicking the `New game` button opens a window displaying the options for creating a new game:
- Group selection (when the chosen group was created with a game creation template, the following fields adapt to the options of this template: see "Creating a game in a group with a game creation template")
- Game name
- Password (optional)
- Game illustration (optional)
- Minimum number of players required to start the game (0 for no minimum; it cannot exceed the maximum number of players)
- Maximum number of players
- Maximum number of spectators
- Player creation template (optional, offered when the server defines at least one template)
- A `Create` button for creating the game

##### Frontend at `PLAYER` access level

This is the server access level authenticated as a user with the `PLAYER` role. At this level, the frontend's main area is organized as follows:
- The server name is displayed at the top of the page as a title.
- A `New game` button for creating a new game.
- A "Server groups" area displaying the server's groups.
- A "Games without a group" area displaying orphan games, if they are allowed by the server configuration.

Clicking the `New game` button opens a window displaying the options for creating a new game:
- Group selection (when the chosen group was created with a game creation template, the following fields adapt to the options of this template: see "Creating a game in a group with a game creation template")
- Game name
- Password (optional)
- Game illustration (optional)
- Minimum number of players required to start the game (0 for no minimum; it cannot exceed the maximum number of players)
- Maximum number of players
- Maximum number of spectators
- Player creation template (optional, offered when the server defines at least one template)
- A `Create` button for creating the game

##### Frontend at `GROUP_ADMIN` access level

This is the server access level authenticated as a user with the `GROUP_ADMIN` role. At this level, the frontend's main area is organized as follows:
- The server name is displayed at the top of the page as a title.
- A `New game` button for creating a new game.
- A "Server groups" area displaying the server's groups.
- A "Games without a group" area displaying orphan games, if they are allowed by the server configuration.

Clicking the `New game` button opens a window displaying the options for creating a new game:
- Group selection (when the chosen group was created with a game creation template, the following fields adapt to the options of this template: see "Creating a game in a group with a game creation template")
- Game name
- Password (optional)
- Game illustration (optional)
- Minimum number of players required to start the game (0 for no minimum; it cannot exceed the maximum number of players)
- Maximum number of players
- Maximum number of spectators
- Player creation template (optional, offered when the server defines at least one template)
- A `Create` button for creating the game

##### Frontend at `ADMIN` access level

This is the server access level authenticated as a user with the `ADMIN` role. At this level, the frontend's main area is organized as follows:
- The server name is displayed at the top of the page as a title.
- A `New game` button for creating a new game.
- A `New group` button for creating a new group.
- A "Server groups" area displaying the server's groups.
- A "Games without a group" area displaying orphan games, if they are allowed by the server configuration.

Clicking the `New game` button opens a window displaying the options for creating a new game:
- Group selection (when the chosen group was created with a game creation template, the following fields adapt to the options of this template: see "Creating a game in a group with a game creation template")
- Game name
- Password (optional)
- Game illustration (optional)
- Minimum number of players required to start the game (0 for no minimum; it cannot exceed the maximum number of players)
- Maximum number of players
- Maximum number of spectators
- Player creation template (optional, offered when the server defines at least one template)
- A `Create` button for creating the game

Clicking the `New group` button opens an area displaying the options for creating a new group:
- Group name
- Password (optional)
- Group illustration (optional)
- Group administrators: a multiple-choice list of the server's users (by default, the administrator user who creates the group)
- Game creation template (optional, offered when the server provides the `game_factory` feature and defines at least one game creation template): a drop-down list of the game creation templates of the server, presented by their name, with the "None" choice by default
- A `Create` button for creating the group

> The chosen game creation template is sent to the server when the group is created (`game_factory_template_id` field of the `GROUP_CREATE` request). The group then receives a game factory built from a copy of the options of the template: a later change or deletion of the template has no effect on the group. All the games created afterwards in this group are created through the form built from these options (see "Creating a game in a group with a game creation template"). The template can then be replaced or removed from the `Edit group` window, as long as the group holds no game.

#### Main area in "User management" mode

This mode, accessible only to the server administrator, allows user accounts to be managed. It is accessible by clicking the `User management` button in the menu area. It displays:
- A `Create a user` button, which opens the same window as the account creation from the connection area, with in addition the choice of the role of the account: player (the default) or server administrator. This creation remains possible when account creation is forbidden in the server settings.
- The list of the accounts registered on the server, with the avatar (32-pixel image by default) and the role of each of them. Each account of the list offers:
  - An `Edit` button, which opens a window used to change the password (left empty to keep it), the role, the language and the avatar of the account. The name of the account is displayed there without being editable, as the protocol of the multiplayer server does not allow an account to be renamed.
  - A `Delete` button, which deletes the account after confirmation. The customisations of the account stored by the frontend (language, avatar...) are deleted with it.
- The administrator may neither change their own role nor delete their own account, so that the server is never left without an administrator.

#### Main area in "Player creation template" mode

This mode, only available to the server administrator, manages the player creation templates of the server. It is reached by clicking the `Player creation template` button of the menu area, which is only offered when the server provides this feature. A template defines the options of the form filled by each user joining, as a player, a game created from this template (see the creation of a game). The mode displays:
- A `New template` button, opening the editing window of an empty template.
- The list of the templates of the server, with their number of options. Each template of the list offers:
  - An `Edit` button, opening the editing window of the template. The changes only apply to the games created from the template afterwards.
  - A `Delete` button, deleting the template after confirmation. The games already created from the template keep their form.

The editing window of a template holds the name of the template and the list of its options, which can be added, removed and reordered. Each option has:
- Its type: checkbox, number, list of choices or text
- Its name, which becomes the key under which the value is stored in the player (two options therefore cannot share the same name)
- Where its value is stored in the player: the name of the player (text or list options only), its static state or its dynamic state
- A checkbox telling whether a value may only be held by a single player of the game
- A checkbox telling whether the option is hidden from the player creation form (unchecked by default)
- A description (optional)
- The parameters of its type: minimum, maximum and increment for a number; possible choices (one per line) for a list
- A default value (optional, the first available value being used otherwise), which may use the runtime constants of the `multiplayer` library (`%%USERNAME%%`, `%%RANDOM_NUMBER%%`, `%%RANDOM_CHOICE%%`...)

The consistency of each option is checked by the frontend before the template is sent; the other rules (use of the runtime constants, default value outside the possible values...) are checked by the multiplayer server, whose error message is then displayed.

#### Main area in "Game creation template" mode

This mode, only available to the server administrator, manages the game creation templates of the server (`GameFactoryTemplate` objects of the `multiplayer` library). It is reached by clicking the `Game creation template` button of the menu area, which is only offered when the server provides this feature. A template defines the options of the form filled by each user creating a game in a group created from this template (see the creation of a group, and the creation of a game in a group with a game creation template). This mode works the same way as the "Player creation template" mode, and displays:
- A `New template` button, opening the editing window of an empty template.
- The list of the game creation templates of the server, with their number of options. Each template of the list offers:
  - An `Edit` button, opening the editing window of the template. The changes only apply to the groups created from the template afterwards.
  - A `Delete` button, deleting the template after confirmation. The groups already created from the template keep their game creation form.

The editing window of a template holds the name of the template and the list of its options, which can be added, removed and reordered. Each option has:
- Its type: checkbox, number, list of choices or text
- Its name, which becomes the key under which the value is stored in the static or dynamic state of the game (two options therefore cannot share the same name)
- Where its value is stored in the game: an attribute of the game, its static state or its dynamic state. The attributes of the game offered, and the option types they accept, are the following:
  - Game name: text or list
  - Minimum number of players, maximum number of players, maximum number of spectators: integer number (integer minimum, maximum and increment)
  - Turn-based: checkbox
  - Player creation template of the game: text or list. For a list, the possible choices are selected among the player creation templates of the server, presented by their name; the identifier of the template is what is sent to the server.
  - Game password, spectator password: text

  A given attribute of the game can only be associated with a single option of the template. Every attribute of the game is offered whatever the type already chosen for the option: choosing an attribute that does not accept that type switches the option to the type it accepts (for example a number for the maximum number of players, a checkbox for the turn-based character).
- A checkbox telling whether a value may only be held by a single game of the group (the value becomes available again as soon as the game holding it is removed from the group)
- A "hidden option" checkbox (unchecked by default) telling whether the option is hidden from the game creation form. A hidden option always receives its default value (or, failing that, its first available value), which the creator of the game cannot change: the server ignores any value provided for it. Associated with an attribute of the game, it imposes that attribute on every game of the group, for example the turn-based character or the maximum number of players.
- A description (optional)
- The parameters of its type: minimum, maximum and increment for a number; possible choices (one per line) for a list
- A default value (optional, the first available value being used otherwise), which may use the runtime constants of the `multiplayer` library (`%%USERNAME%%`, `%%GROUPNAME%%`, `%%RANDOM_NUMBER%%`, `%%RANDOM_CHOICE%%`...). The `%%GAMENAME%%` constant is replaced by an empty string, as no game exists yet when it is evaluated. For an option with a unique value associated with the game name, a variable default value is recommended, for example `Game_%%RANDOM_NUMBER%%`.

The consistency of each option (compatibility between the type of the option and the chosen attribute of the game, attribute associated with several options, integer values for the numbers of players and spectators...) is checked by the frontend before the template is sent; the other rules (use of the runtime constants, default value outside the possible values...) are checked by the multiplayer server, whose error message is then displayed. The game creation templates are exchanged with the server through the `FACTORY_TEMPLATE_*` requests of the protocol, with the `game_factory` template type.

#### Main area in "Server settings" mode

This mode, accessible only to the server administrator, allows the settings of the frontend and those of the multiplayer server to be configured. It is accessible by clicking the `Server settings` button in the menu area. The page shows two separate sections, each with its own save button. In the server section, every checkbox has a short label and an information badge: hovering the badge opens a small window detailing the meaning and the effects of the setting. The window always stays inside the visible part of the browser, opening above the badge when there is not enough room below it.

The `Frontend settings` section contains the site name and the site icon shown in the browser navigation bar, and the maximum size of an uploaded avatar, in megabytes (10 by default): these settings are local to the frontend, specific to the server profile in use, and are saved in its `frontend-server.json`. The site name is left empty by default: the browser then shows the name of the connected multiplayer server, or `frontend` when the frontend is disconnected. Setting a name replaces this automatic name. The site icon is chosen in a panel of ten preset icons arranged in two rows of five; the default icon is the dice. A personal ICO, BMP, JPEG or PNG image may be uploaded instead, with the same maximum size as an avatar, and must be cropped to a square as for an avatar. It has its own `Save frontend settings` button.

The `Multiplayer server settings` section is divided into six groups:
- `Identification`: server name and server password.
- `Persistence`: an `Enable persistence` checkbox activates or deactivates persistence on the server and reveals an exclusive choice between `Periodic save` and `Immediate save` (the save file is written after every change to a serialized object), presented as a switch placed between the two labels, the selected one being highlighted. Periodic saving uses a periodicity in seconds (3600 by default). Enabling persistence uses the format chosen at server startup (JSON by default) and records its path in the save file, so persistence is restored on the next start.
- `Guest access`: account creation (if forbidden, only the server administrator may create accounts), game creation, playing a game and observing a game for clients connected at the `BASE` level, that is, without an authenticated user.
- `Finished games`: an `Allow deletion of finished games` checkbox allows or forbids the permanent deletion of finished games. When ticked, it reveals a radio form with three mutually exclusive choices: `By the server administrator only`, `By the server administrator and the administrator of the group`, `By the server administrator, the administrator of the group and the creator of the game`. The first choice is selected by default and corresponds to authorization level `0` on the server; the other two correspond to levels `1` and `2`. Deleting a finished game is sent to the server through the `GAME_DELETE` request (protocol revision 2.2); a running game can never be deleted and pending games use their own setting.
- `Pending games`: an `Allow deletion of pending games` checkbox and the same exclusive choice of authorized actors, applied to games which have not started yet. Deleting a pending game is sent through the `GAME_DELETE_PENDING` request (protocol revision 2.3).
- `Miscellaneous`: orphan games, that is, games without a group, and making the participants (players and spectators) of the games visible to everyone, or only to the server administrators, the administrators of the group of each game and the creator of each game (default).

A `Save server settings` button sends the changes to the multiplayer server.

All the server changes must be sent to the multiplayer server to take effect. The site name, the site icon reference and the maximum avatar size are only recorded in the `frontend-server.json` file of the profile in use; a personal icon is stored in the images directory.
The server configuration state displayed on this page is retrieved from the multiplayer server.

### User authentication and account management

User accounts are managed and stored by the multiplayer server. More specifically, the multiplayer server manages:
- The account name
- The password
- The email address
- The role

This information is **not stored** by the frontend. Therefore, authentication requires the frontend to query the multiplayer server to verify that the login information is valid. Similarly, changes made to the password and email address must be sent to the multiplayer server to take effect.

However, the frontend stores user customization details for the user interface, such as the language and avatar. This information is stored in the `frontend-data.json` file of the profile of the server in use. The unique account name is used to distinguish the customization details for each account; two servers having an account of the same name therefore do not share them, since each server has its own profile.
