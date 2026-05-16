from multiplayer_frontend.app import get_language_name, LANGUAGES

def test_get_language_name_fr():
    assert get_language_name("fr") == "🇫🇷 Français"
    assert get_language_name("fr-FR") == "🇫🇷 Français"

def test_get_language_name_es():
    assert get_language_name("es") == "🇪🇸 Español"
    assert get_language_name("es-ES") == "🇪🇸 Español"

def test_get_language_name_en():
    assert get_language_name("en") == "🇺🇸 English"
    assert get_language_name("en-US") == "🇺🇸 English"

def test_get_language_name_it():
    assert get_language_name("it") == "🇮🇹 Italiano"
    assert get_language_name("it-IT") == "🇮🇹 Italiano"

def test_get_language_name_de():
    assert get_language_name("de") == "🇩🇪 Deutsch"
    assert get_language_name("de-DE") == "🇩🇪 Deutsch"

def test_get_language_name_default():
    assert get_language_name("pt") == "🇺🇸 English"
    assert get_language_name("") == "🇺🇸 English"
    assert get_language_name(None) == "🇺🇸 English"

def test_languages_dict_structure():
    required_keys = [
        "title", "lib_loaded", "unknown", "server", "host", "port", 
        "server_password", "connect", "disconnect", 
        "login_section", "auth_user", "auth_password",
        "status", "connecting", "connected", "connection_error", 
        "auth_error", "server_info", "version", "active_games", 
        "no_games", "not_connected", "online_users", "connect_to_see",
        "no_account_yet", "login_failed", "username", "password", "account_created", "user_exists",
        "missing_credentials", "error_prefix", "login", "account_prefix",
        "change_password", "new_password", "confirm_password", "passwords_not_matching",
        "password_changed", "delete_account", "delete_account_warning", "account_deleted",
        "confirm", "cancel", "uptime", "connected_clients", "tls_active",
        "persistent_players_active", "logging_active", "server_details", "disconnect_warning",
        "error_listing_users", "no_users", "server_name", "edit", "save", "discoverable",
        "discover", "default", "no_servers_found", "servers_found", "play", "observe",
        "status_pending", "status_in_progress", "status_pausing", "status_finished",
        "finished_games", "ended_at", "no_finished_games",
        "details", "players_list", "game_result", "duration", "close",
        "players", "observers", "infinite",
        "filter_by_group", "filter_all", "group_none",
        "manage_groups", "create_group", "group_name", "group_logo", "group_admin",
        "delete_group_warning", "group_created", "group_deleted", "none"
    ]
    for lang, translations in LANGUAGES.items():
        assert lang in ["🇺🇸 English", "🇫🇷 Français", "🇪🇸 Español", "🇮🇹 Italiano", "🇩🇪 Deutsch"]
        for key in required_keys:
            assert key in translations
            assert isinstance(translations[key], str)
