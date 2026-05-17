import streamlit as st
import multiplayer
import os
import json
import time
from datetime import datetime
from babel.dates import format_datetime

def load_translations():
    """Load translations from JSON files in the locales directory."""
    locales_dir = os.path.join(os.path.dirname(__file__), "locales")
    translations = {}
    
    # Map filenames to language names used in the UI
    lang_map = {
        "en.json": "🇺🇸 English",
        "fr.json": "🇫🇷 Français",
        "es.json": "🇪🇸 Español",
        "it.json": "🇮🇹 Italiano",
        "de.json": "🇩🇪 Deutsch"
    }
    
    for filename, lang_name in lang_map.items():
        file_path = os.path.join(locales_dir, filename)
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                translations[lang_name] = json.load(f)
        except Exception as e:
            st.error(f"Error loading translation file {filename}: {e}")
            # Fallback for critical keys if file loading fails
            translations[lang_name] = {"title": "Multiplayer Frontend", "error_prefix": "Error"}
            
    return translations

# Load translations once
LANGUAGES = load_translations()

def get_language_name(browser_locale: str) -> str:
    """Map ISO locale code to language name."""
    locale_mapping = {
        "fr": "🇫🇷 Français",
        "es": "🇪🇸 Español",
        "it": "🇮🇹 Italiano",
        "de": "🇩🇪 Deutsch",
        "en": "🇺🇸 English"
    }
    short_locale = browser_locale.split("-")[0] if browser_locale else "en"
    return locale_mapping.get(short_locale, "🇺🇸 English")

def main():
    frontend_title = os.environ.get("FRONTEND_TITLE", "Multiplayer Frontend")
    st.set_page_config(page_title=frontend_title, layout="wide")

    # Detect browser language
    browser_locale = st.context.locale if st.context.locale else "en"
    default_lang_name = get_language_name(browser_locale)

    # Initialize language in session state
    if "selected_lang" not in st.session_state:
        st.session_state.selected_lang = default_lang_name
    
    # Auto-refresh logic (every 60 seconds)
    if "last_refresh" not in st.session_state:
        st.session_state.last_refresh = time.time()
    
    current_time = time.time()
    if current_time - st.session_state.last_refresh > 60:
        st.session_state.last_refresh = current_time
        # Invalidate data cache to force refresh from server
        st.session_state.pop("cached_groups", None)
        st.session_state.pop("cached_games", None)
        st.session_state.pop("cached_users", None)
        st.session_state.pop("cached_all_players", None)
        st.session_state.pop("cached_server_info", None)
        st.session_state.pop("cached_all_server_games", None)
    
    # Language selector in sidebar
    with st.sidebar:
        # We use the session state value for the index
        lang_options = list(LANGUAGES.keys())
        default_index = lang_options.index(st.session_state.selected_lang)
        
        selected_lang = st.selectbox(
            "Language / Langue / Idioma / Lingua / Sprache",
            lang_options,
            index=default_index,
            key="lang_selector"
        )
        
        # Update session state if changed
        st.session_state.selected_lang = selected_lang
        t = LANGUAGES[selected_lang]
        st.divider()

    # Interface for the server - Need variables before top layout
    default_host = os.environ.get("SERVER_HOST", "localhost")
    default_port = int(os.environ.get("SERVER_PORT", 65432))
    default_pass = os.environ.get("SERVER_PASSWORD", "")

    # Discovery logic
    if "discovered_servers" not in st.session_state:
        st.session_state.discovered_servers = []

    with st.sidebar:
        st.header(t["server"])
        
        # Discovery button
        if st.button(t["discover"]):
            with st.spinner(t["connecting"] + "..."):
                servers = multiplayer.GameClient.discover_servers(timeout=2)
                # Always include default local server (as tuple to match discover_servers return)
                # Use translated "default" name
                default_entry = ("127.0.0.1", 65432, t["default"])
                st.session_state.discovered_servers = [default_entry] + servers
            
        # Display discovered servers
        if st.session_state.discovered_servers:
            st.write(f"### {t['servers_found']}")
            for i, srv in enumerate(st.session_state.discovered_servers):
                # srv is (host, port, name)
                host, port, name = srv
                
                # If it's the default server (first entry), update its name if language changed
                if i == 0 and host == "127.0.0.1" and port == 65432:
                    name = t["default"]
                    
                srv_label = f"{name} ({host}:{port})"
                if st.button(srv_label, key=f"srv_{host}_{port}_{i}"):
                    st.session_state.server_host_input = host
                    st.session_state.server_port_input = int(port)
                    st.rerun()
            st.divider()

        # Initialize input values in session state if not present
        if "server_host_input" not in st.session_state:
            st.session_state.server_host_input = default_host
        if "server_port_input" not in st.session_state:
            st.session_state.server_port_input = default_port

        server_host = st.text_input(t["host"], key="server_host_input")
        server_port = st.number_input(t["port"], key="server_port_input", step=1)
        server_pass = st.text_input(t["server_password"], value=default_pass, type="password")

        # Disconnect button (Server level)
        if "client" in st.session_state:
            if not st.session_state.confirm_server_disconnect:
                if st.button(t["disconnect"], key="disconnect_server_btn"):
                    st.session_state.confirm_server_disconnect = True
                    st.rerun()
            else:
                st.warning(t["disconnect_warning"])
                cd1, cd2 = st.columns(2)
                with cd1:
                    def perform_disconnect():
                        st.session_state.pop("client", None)
                        st.session_state.auth_user = ""
                        st.session_state.auth_pass = ""
                        st.session_state.confirm_server_disconnect = False

                    if st.button(t["confirm"], key="confirm_server_disconnect_btn", type="primary"):
                        perform_disconnect()
                        st.rerun()
                with cd2:
                    if st.button(t["cancel"], key="cancel_server_disconnect_btn"):
                        st.session_state.confirm_server_disconnect = False
                        st.rerun()

    top_col1, top_col2 = st.columns([3, 1])
    with top_col1:
        st.title(frontend_title)
    
    with top_col2:
        if "client" in st.session_state:
            client = st.session_state.client
            # Check if we are logged into an account
            is_logged_in = False
            if hasattr(client, 'auth_user') and client.auth_user:
                is_logged_in = True
            
            if is_logged_in:
                with st.expander(f"{t['account_prefix']}: {client.auth_user}"):
                    # Password change section
                    st.subheader(t["change_password"])
                    new_pass = st.text_input(t["new_password"], type="password", key="new_pass")
                    confirm_pass = st.text_input(t["confirm_password"], type="password", key="confirm_pass")
                    if st.button(t["change_password"], key="change_pass_btn"):
                        if new_pass != confirm_pass:
                            st.error(t["passwords_not_matching"])
                        elif not new_pass:
                            st.warning(t["missing_credentials"])
                        else:
                            try:
                                # Standard way to update self account if authorized on server
                                # We need a ServerAdmin instance if GameClient doesn't have update_persistent_player
                                # but actually multiplayer.ServerAdmin inherits from GameClient and has it.
                                # However, our current 'client' might be a GameClient.
                                admin_client = multiplayer.ServerAdmin(
                                    host=server_host,
                                    port=server_port,
                                    auth_user=client.auth_user,
                                    auth_password=client.auth_password
                                )
                                admin_client.update_persistent_player(client.auth_user, password=new_pass)
                                st.success(t["password_changed"])
                                # Update current client password in session state
                                client.auth_password = new_pass
                                st.session_state.auth_pass = new_pass
                                st.rerun()
                            except Exception as e:
                                st.error(f"{t['error_prefix']}: {e}")
                    
                    st.divider()
                    
                    # Account deletion section
                    st.subheader(t["delete_account"])
                    
                    if "confirm_delete" not in st.session_state:
                        st.session_state.confirm_delete = False
                        
                    if not st.session_state.confirm_delete:
                        if st.button(t["delete_account"], key="delete_acc_btn", type="primary"):
                            st.session_state.confirm_delete = True
                            st.rerun()
                    else:
                        st.warning(t["delete_account_warning"])
                        c1, c2 = st.columns(2)
                        with c1:
                            if st.button(t["confirm"], key="confirm_del_btn", type="primary"):
                                try:
                                    admin_client = multiplayer.ServerAdmin(
                                        host=server_host,
                                        port=server_port,
                                        auth_user=client.auth_user,
                                        auth_password=client.auth_password
                                    )
                                    admin_client.remove_persistent_player(client.auth_user)
                                    st.success(t["account_deleted"])
                                    
                                    # Logout from account after deletion
                                    new_client = multiplayer.GameClient(
                                        host=server_host,
                                        port=server_port,
                                        password=server_pass
                                    )
                                    st.session_state.client = new_client
                                    st.session_state.auth_user = ""
                                    st.session_state.auth_pass = ""
                                    st.session_state.confirm_delete = False
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"{t['error_prefix']}: {e}")
                                    st.session_state.confirm_delete = False
                        with c2:
                            if st.button(t["cancel"], key="cancel_del_btn"):
                                st.session_state.confirm_delete = False
                                st.rerun()

                    st.divider()

                    if st.button(t["disconnect"], key="logout_acc_btn"):
                        # To logout from account but stay on server, we need to recreate the client without auth
                        try:
                            # Revert to a basic client
                            new_client = multiplayer.GameClient(
                                host=server_host,
                                port=server_port,
                                password=server_pass
                            )
                            st.session_state.client = new_client
                            st.session_state.auth_user = ""
                            st.session_state.auth_pass = ""
                            st.rerun()
                        except Exception as e:
                            st.error(f"{t['error_prefix']}: {e}")
            else:
                with st.expander(t["login"]):
                    with st.form("login_form"):
                        st.session_state.auth_user = st.text_input(t["auth_user"], value=st.session_state.auth_user, key="login_user")
                        st.session_state.auth_pass = st.text_input(t["auth_password"], value=st.session_state.auth_pass, type="password", key="login_pass")
                        
                        btn_col1, btn_col2 = st.columns(2)
                        with btn_col1:
                            login_submit = st.form_submit_button(t["connect"])
                        with btn_col2:
                            create_submit = st.form_submit_button(t["no_account_yet"])

                        if login_submit:
                            if not st.session_state.auth_user or not st.session_state.auth_pass:
                                st.warning(t["missing_credentials"])
                            else:
                                try:
                                    # Create the new client with credentials
                                    # We use ServerAdmin if we have a persistent account, 
                                    # it will handle permissions based on user role.
                                    new_client = multiplayer.ServerAdmin(
                                        host=server_host,
                                        port=server_port,
                                        admin_password=server_pass,
                                        auth_user=st.session_state.auth_user,
                                        auth_password=st.session_state.auth_pass
                                    )
                                    
                                    # Validate the credentials immediately
                                    try:
                                        new_client.list_games()
                                    except multiplayer.AuthenticationError as e:
                                        # Re-raise to be caught by the outer except block
                                        raise e
                                    
                                    # Update the session client
                                    st.session_state.client = new_client
                                    st.rerun()
                                except multiplayer.AuthenticationError as e:
                                    error_msg = str(e)
                                    if "Invalid server password" in error_msg:
                                        st.error(t["invalid_server_password"])
                                    elif "invalid_password" in error_msg:
                                        st.error(t["auth_invalid_password"])
                                    elif "account_not_found" in error_msg:
                                        st.error(t["auth_account_not_found"])
                                    elif "account_closed" in error_msg:
                                        st.error(t["account_closed"])
                                    elif "Invalid persistent player password" in error_msg or "Persistent player account not found" in error_msg:
                                        # Legacy or other authentication error
                                        st.error(t["login_failed"])
                                    else:
                                        st.error(t["auth_error"])
                                except Exception as e:
                                    st.error(f"{t['error_prefix']}: {e}")

                        if create_submit:
                            if not st.session_state.auth_user or not st.session_state.auth_pass:
                                st.warning(t["missing_credentials"])
                            else:
                                try:
                                    # Create a temporary client to perform the registration
                                    temp_client = multiplayer.GameClient(
                                        host=server_host, 
                                        port=server_port,
                                        password=server_pass
                                    )
                                    temp_client.create_account(st.session_state.auth_user, st.session_state.auth_pass)
                                    st.success(t["account_created"])
                                except Exception as e:
                                    error_msg = str(e)
                                    if "UserAlreadyExistsError" in error_msg:
                                        st.error(t["user_exists"])
                                    else:
                                        st.error(f"{t['error_prefix']}: {e}")

    lib_version = getattr(multiplayer, '__version__', t["unknown"])
    st.success(f"{t['lib_loaded']} (version: {lib_version})")

    # Initialize credentials with empty strings to avoid UnboundLocalError
    if "auth_user" not in st.session_state:
        st.session_state.auth_user = ""
    if "auth_pass" not in st.session_state:
        st.session_state.auth_pass = ""
    if "confirm_server_disconnect" not in st.session_state:
        st.session_state.confirm_server_disconnect = False
    if "group_to_delete" not in st.session_state:
        st.session_state.group_to_delete = None

    with st.sidebar:
        if "client" in st.session_state:
            # Show server details if admin
            if isinstance(st.session_state.client, multiplayer.ServerAdmin):
                try:
                    # Verify if truly admin
                    if "cached_server_info" not in st.session_state:
                        st.session_state.cached_server_info = st.session_state.client.get_server_info()
                    server_info = st.session_state.cached_server_info
                    
                    st.divider()
                    st.subheader(t["server_details"])
                    
                    # Use a fragment to auto-update the server info every 10 seconds
                    @st.fragment(run_every=30)
                    def show_server_uptime():
                        try:
                            # Use cached info if available, but for uptime we might want it fresh.
                            # However, calling it every 10s was too much.
                            # We can use the cached_server_info if it's recent enough, or just fetch it here.
                            # To avoid slowing down the rest of the app, we fetch it ONLY inside the fragment.
                            info = st.session_state.client.get_server_info()
                            
                            # Server Name
                            s1, s2 = st.columns([3, 1])
                            with s1:
                                if st.session_state.get("editing_server_name"):
                                    new_name = st.text_input(t["server_name"], value=info.get("name", ""), label_visibility="collapsed")
                                    if st.button(t["save"], key="save_name_btn"):
                                        st.session_state.client.set_server_name(new_name)
                                        st.session_state.pop("cached_server_info", None)
                                        st.session_state.pop("cached_all_server_games", None)
                                        st.session_state.editing_server_name = False
                                        st.rerun()
                                else:
                                    server_name = info.get("name")
                                    if server_name:
                                        st.write(f"**{t['server_name']}:** {server_name}")
                            with s2:
                                if st.button(t["edit"], key="edit_name_btn"):
                                    st.session_state.editing_server_name = not st.session_state.get("editing_server_name")
                                    st.rerun()

                            uptime_sec = info.get("uptime", 0)
                            hours = int(uptime_sec // 3600)
                            minutes = int((uptime_sec % 3600) // 60)
                            seconds = int(uptime_sec % 60)
                            uptime_str = f"{hours}h {minutes:02d}m {seconds:02d}s"
                            st.write(f"**{t['uptime']}:** {uptime_str}")
                            st.write(f"**{t['connected_clients']}:** {info.get('connected_clients', 0)}")
                            
                            # Persistent Players Active
                            p1, p2 = st.columns([3, 1])
                            with p1:
                                is_active = info.get('persistent_players_active')
                                st.write(f"**{t['persistent_players_active']}:** {'✅' if is_active else '❌'}")
                            with p2:
                                if st.button(t["edit"], key="edit_pp_btn"):
                                    st.session_state.client.set_persistent_players_enabled(not is_active)
                                    st.session_state.pop("cached_server_info", None)
                                    st.rerun()
                            
                            # Logging Active
                            l1, l2 = st.columns([3, 1])
                            with l1:
                                is_logging = info.get('logging_active')
                                st.write(f"**{t['logging_active']}:** {'✅' if is_logging else '❌'}")
                            with l2:
                                if st.button(t["edit"], key="edit_log_btn"):
                                    st.session_state.client.set_logging_enabled(not is_logging)
                                    st.session_state.pop("cached_server_info", None)
                                    st.rerun()

                            # Discoverable (Hidden inverse)
                            d1, d2 = st.columns([3, 1])
                            with d1:
                                is_hidden = info.get('hidden', False)
                                is_discoverable = not is_hidden
                                st.write(f"**{t['discoverable']}:** {'✅' if is_discoverable else '❌'}")
                            with d2:
                                if st.button(t["edit"], key="edit_hidden_btn"):
                                    st.session_state.client.set_server_hidden(not is_hidden)
                                    st.session_state.pop("cached_server_info", None)
                                    st.rerun()

                        except Exception:
                            # If fragment fails, try to use cached info to at least show something
                            info = st.session_state.get("cached_server_info", {})
                            if info:
                                uptime_sec = info.get("uptime", 0)
                                hours = int(uptime_sec // 3600)
                                minutes = int((uptime_sec % 3600) // 60)
                                seconds = int(uptime_sec % 60)
                                uptime_str = f"{hours}h {minutes:02d}m {seconds:02d}s"
                                st.write(f"**{t['uptime']}:** {uptime_str}")
                            else:
                                st.write(f"**{t['uptime']}:** {t['unknown']}")

                    show_server_uptime()
                    st.write(f"**{t['tls_active']}:** {'✅' if server_info.get('use_tls') else '❌'}")

                    # Manage Groups section
                    st.divider()
                    st.subheader(t["manage_groups"])
                    
                    # 1. List existing groups with delete option
                    try:
                        if "cached_groups" not in st.session_state:
                            st.session_state.cached_groups = st.session_state.client.list_groups()
                        all_groups = st.session_state.cached_groups
                        for gid, grp in all_groups.items():
                            g_col1, g_col2 = st.columns([4, 1])
                            with g_col1:
                                g_logo = grp.attributes.get("logo", "🎲")
                                st.write(f"{g_logo} {grp.name}")
                            with g_col2:
                                if st.button("🗑️", key=f"del_grp_{gid}"):
                                    st.session_state.group_to_delete = gid
                                    st.rerun()
                        
                        if st.session_state.get("group_to_delete"):
                            gid = st.session_state.group_to_delete
                            g_name = all_groups[gid].name
                            st.warning(f"{t['delete_group_warning']} ({g_name})")
                            gd_col1, gd_col2 = st.columns(2)
                            with gd_col1:
                                if st.button(t["confirm"], key="conf_del_grp"):
                                    st.session_state.client.remove_group(gid)
                                    st.session_state.group_to_delete = None
                                    st.session_state.pop("cached_groups", None)
                                    st.session_state.pop("cached_games", None)
                                    st.session_state.pop("cached_all_server_games", None)
                                    st.success(t["group_deleted"])
                                    st.rerun()
                            with gd_col2:
                                if st.button(t["cancel"], key="canc_del_grp"):
                                    st.session_state.group_to_delete = None
                                    st.rerun()
                    except Exception as e:
                        st.error(f"Error listing groups: {e}")

                    # 2. Create new group form
                    with st.expander(t["create_group"]):
                        with st.form("create_group_form"):
                            new_g_name = st.text_input(t["group_name"])
                            
                            # Emoji list
                            emojis = ["🎲", "🎮", "🕹️", "🃏", "👾", "🧩", "🎯", "🎨", "🎭", "🎬", "🎤", "🎧", "🎼", "🎹", "🥁", "🎷", "🎺", "🎸", "🎻"]
                            new_g_logo = st.selectbox(t["group_logo"], options=emojis)
                            
                            # Group Admin selection
                            try:
                                # list_all_players returns the player map directly if successful, or raises exception
                                if "cached_all_players" not in st.session_state:
                                    st.session_state.cached_all_players = st.session_state.client.list_all_players()
                                player_map = st.session_state.cached_all_players
                                if isinstance(player_map, dict):
                                    # Only persistent players can be group admins
                                    persistent_player_names = {p['name'] for p in player_map.values() if p.get('is_persistent')}
                                    player_options = [t["none"]] + sorted(list(persistent_player_names))
                                else:
                                    player_options = [t["none"]]
                                
                                new_g_admin = st.selectbox(t["group_admin"], options=player_options)
                            except Exception:
                                player_options = [t["none"]]
                                new_g_admin = st.selectbox(t["group_admin"], options=player_options)
                                
                            submit_create_grp = st.form_submit_button(t["create_group"])
                            
                            if submit_create_grp:
                                if not new_g_name:
                                    st.error("Group name is required")
                                else:
                                    try:
                                        # If admin selected, we might need to handle it.
                                        # The server API might expect a password for the group admin.
                                        # Or perhaps we just create the group and then assign the admin?
                                        # GameClient.create_group(name, admin_password=None, **attributes)
                                        # If we specify an admin name, maybe it goes in attributes or handled separately?
                                        # The requirement says "il peut définir optionnellement un administrateur de groupe à choisir parmi les comptes de joueurs."
                                        
                                        attrs = {"logo": new_g_logo}
                                        if new_g_admin != t["none"]:
                                            attrs["admin_user"] = new_g_admin
                                        
                                        st.session_state.client.create_group(new_g_name, **attrs)
                                        st.session_state.pop("cached_groups", None)
                                        st.session_state.pop("cached_games", None)
                                        st.session_state.pop("cached_all_server_games", None)
                                        st.success(t["group_created"])
                                        st.rerun()
                                    except Exception as e:
                                        st.error(f"Error creating group: {e}")

                except (multiplayer.AuthenticationError, Exception) as e:
                    # Not an admin or error getting info
                    if "Invalid persistent player password" in str(e):
                        # Show error in the auth section instead of here
                        pass
                    pass
            
            # Show online users
            st.divider()
            st.subheader(t["online_users"])
            if "client" in st.session_state:
                try:
                    if "cached_users" not in st.session_state:
                        st.session_state.cached_users = st.session_state.client.list_users()
                    users = st.session_state.cached_users
                    if users:
                        for user in users:
                            st.write(f"👤 {user}")
                    else:
                        st.info(t["no_users"])
                except Exception as e:
                    if "Invalid persistent player password" in str(e):
                        st.info(t["no_users"])
                    else:
                        st.error(f"{t['error_listing_users']}: {e}")
            else:
                st.info(t["connect_to_see"])

        else:
            if st.button(t["connect"]):
                try:
                    # Initial connection is always as Player (GameClient)
                    client = multiplayer.GameClient(
                        host=server_host, 
                        port=server_port,
                        password=server_pass,
                        auth_user=st.session_state.auth_user if st.session_state.auth_user else None,
                        auth_password=st.session_state.auth_pass if st.session_state.auth_pass else None
                    )
                    
                    # Validate connection immediately by calling a simple method.
                    # list_games() now requires server_password if set on the server.
                    client.list_games()
                    
                    st.session_state.client = client
                    st.rerun()
                except multiplayer.AuthenticationError as e:
                    error_msg = str(e)
                    if "Invalid server password" in error_msg:
                        st.error(t["invalid_server_password"])
                    elif "Persistent player account is closed" in error_msg:
                        st.error(t["account_closed"])
                    elif "Invalid persistent player password" in error_msg or "Persistent player account not found" in error_msg:
                        st.error(t["login_failed"])
                    else:
                        st.error(t["auth_error"])
                except multiplayer.ConnectionError:
                    st.error(t["connection_error"])
                except Exception as e:
                    st.error(f"Error: {e}")
        
        st.divider()
        
    st.subheader(t["status"])
    if "client" in st.session_state:
        st.success(f"{t['connected']} {server_host}:{server_port}")
    else:
        st.info(t["not_connected"])

    st.subheader(t["active_games"])
    if "client" in st.session_state:
        try:
            # Get groups to identify names and logos
            # Cache the groups list in session state
            if "cached_groups" not in st.session_state:
                st.session_state.cached_groups = st.session_state.client.list_groups()
            groups = st.session_state.cached_groups
            
            group_metadata = {} # group_id -> (group_name, logo)
            available_groups = []
            
            for gid, grp in groups.items():
                g_name = grp.name
                g_logo = grp.attributes.get("logo", "🎲")
                available_groups.append(g_name)
                group_metadata[gid] = (g_name, g_logo)

            # Filter UI
            filter_options = [t["filter_all"]] + sorted(available_groups) + [t["group_none"]]
            selected_filter = st.selectbox(t["filter_by_group"], options=filter_options, label_visibility="collapsed")

            # Cache the games list in session state
            if "cached_games" not in st.session_state:
                st.session_state.cached_games = st.session_state.client.list_games()
            games = st.session_state.cached_games
            if games:
                # Filter games based on selection
                filtered_games = {}
                for gid, g_info in games.items():
                    # Use the group_id provided by the server in list_games
                    g_id = g_info.get("group_id")
                    g_group_name, _ = group_metadata.get(g_id, (None, None))
                    
                    if selected_filter == t["filter_all"]:
                        filtered_games[gid] = g_info
                    elif selected_filter == t["group_none"] and g_group_name is None:
                        filtered_games[gid] = g_info
                    elif selected_filter == g_group_name:
                        filtered_games[gid] = g_info

                if not filtered_games:
                    st.info(t["no_games"])
                else:
                    # Display games in a grid (3 columns)
                    game_cols = st.columns(3)
                    for i, (game_id, game_info) in enumerate(filtered_games.items()):
                        with game_cols[i % 3]:
                            state = game_info.get('state', 'unknown')
                            
                            # Get group logo
                            g_id = game_info.get("group_id")
                            _, group_logo = group_metadata.get(g_id, (None, "🎲"))
                            
                            # Map state to translated string
                            # The state might be a string (from JSON) or an Enum member name/value
                            state_str = str(state).lower()
                            if "." in state_str:  # Handle Enum string representation like GameState.PENDING
                                state_str = state_str.split(".")[-1]
                            
                            status_key = f"status_{state_str}"
                            display_status = t.get(status_key, state_str)
                            
                            # Color coding based on status
                            colors = {
                                "pending": "#2563EB",    # Blue
                                "in_progress": "#16A34A", # Green
                                "pausing": "#EA580C",    # Orange
                                "finished": "#DC2626",   # Red
                                "unknown": "#4B5563"     # Gray
                            }
                            bg_color = colors.get(state_str, colors["unknown"])
                            
                            # Check if joining is possible
                            max_players = game_info.get('max_players')
                            current_players = len(game_info.get('players', []))
                            max_observers = game_info.get('max_observers')
                            current_observers = len(game_info.get('observers', []))
                            
                            # Display remaining slots
                            players_text = f"{t['players']}: "
                            if max_players is None:
                                players_text += t["infinite"]
                            else:
                                players_text += f"{max_players - current_players}"
                                
                            observers_text = f"{t['observers']}: "
                            if max_observers is None:
                                observers_text += t["infinite"]
                            else:
                                observers_text += f"{max_observers - current_observers}"

                            # Custom CSS for the game box
                            st.markdown(
                                f"""
                                <div style="
                                    background-color: {bg_color};
                                    padding: 15px;
                                    border-radius: 10px;
                                    margin-bottom: 10px;
                                    color: white;
                                    text-align: center;
                                    border: 1px solid rgba(255,255,255,0.1);
                                ">
                                    <div style="font-size: 1.2em; font-weight: bold; margin-bottom: 5px;">
                                        {game_info.get('name', game_id)}
                                    </div>
                                    <div style="font-size: 2em; margin: 10px 0;">{group_logo}</div>
                                    <div style="font-size: 0.9em; margin-bottom: 5px; text-transform: uppercase; letter-spacing: 1px;">
                                        {display_status}
                                    </div>
                                    <div style="font-size: 0.8em; opacity: 0.9;">
                                        {players_text} | {observers_text}
                                    </div>
                                </div>
                                """,
                                unsafe_allow_html=True
                            )
                            
                            # Action buttons
                            b1, b2 = st.columns(2)
                            
                            can_play = state != "finished" and (max_players is None or current_players < max_players)
                            can_observe = state != "finished" and (max_observers is None or current_observers < max_observers)

                            with b1:
                                if can_play:
                                    st.button(t["play"], key=f"play_{game_id}", use_container_width=True)
                            with b2:
                                if can_observe:
                                    st.button(t["observe"], key=f"observe_{game_id}", use_container_width=True)
            else:
                st.info(t["no_games"])
        except Exception as e:
            error_msg = str(e)
            if "Persistent player account not found" in error_msg or "Invalid persistent player password" in error_msg:
                st.info(t["no_games"])
            else:
                st.error(f"Error listing games: {e}")
    else:
        st.info(t["not_connected"])

    # Finished Games section for Admins
    if "client" in st.session_state and isinstance(st.session_state.client, multiplayer.ServerAdmin):
        try:
            # Check if the user is truly a server admin using cached info
            is_truly_admin = False
            try:
                if "cached_server_info" not in st.session_state:
                    st.session_state.cached_server_info = st.session_state.client.get_server_info()
                is_truly_admin = True
            except Exception:
                pass

            if is_truly_admin:
                st.divider()
                st.subheader(t["finished_games"])
                if "cached_all_server_games" not in st.session_state:
                    st.session_state.cached_all_server_games = st.session_state.client.list_all_server_games()
                games = st.session_state.cached_all_server_games
                finished_games = {gid: ginfo for gid, ginfo in games.items() if str(ginfo.get('state', '')).lower().endswith('finished')}
                
                if finished_games:
                    for gid, ginfo in finished_games.items():
                        name = ginfo.get('name', gid)

                        @st.dialog(name)
                        def show_game_details(game_info):
                            # Date
                            end_time = game_info.get('end_time')
                            if end_time:
                                try:
                                    dt = datetime.fromisoformat(end_time)
                                    locale_code = "en"
                                    if selected_lang == "Français":
                                        locale_code = "fr"
                                    elif selected_lang == "Español":
                                        locale_code = "es"
                                    formatted_time = format_datetime(dt, format="medium", locale=locale_code)
                                    st.write(f"**{t['ended_at']}:** {formatted_time}")
                                except Exception:
                                    st.write(f"**{t['ended_at']}:** {end_time}")

                            # Duration
                            start_time = game_info.get('start_time')
                            if start_time and end_time:
                                try:
                                    dt_start = datetime.fromisoformat(start_time)
                                    dt_end = datetime.fromisoformat(end_time)
                                    duration = dt_end - dt_start
                                    
                                    # Format duration
                                    seconds = int(duration.total_seconds())
                                    hours = seconds // 3600
                                    minutes = (seconds % 3600) // 60
                                    remaining_seconds = seconds % 60
                                    
                                    duration_str = ""
                                    if hours > 0:
                                        duration_str += f"{hours}h "
                                    if minutes > 0 or hours > 0:
                                        duration_str += f"{minutes:02d}m "
                                    duration_str += f"{remaining_seconds:02d}s"
                                    
                                    st.write(f"**{t['duration']}:** {duration_str}")
                                except Exception:
                                    pass

                            # Players
                            st.write(f"**{t['players_list']}:**")
                            players = game_info.get('players', [])
                            if players:
                                for p in players:
                                    st.write(f"- {p}")
                            else:
                                st.write("-")

                            # Result
                            st.write(f"**{t['game_result']}:**")
                            custom_state = game_info.get('custom_state', {})
                            if custom_state:
                                # Try to display in a nice way if it's a dict
                                if isinstance(custom_state, dict):
                                    for k, v in custom_state.items():
                                        st.write(f"- {k}: {v}")
                                else:
                                    st.write(f"- {custom_state}")
                            else:
                                st.write("-")

                            if st.button(t["close"]):
                                st.rerun()

                        # Use 'end_time' from server response
                        end_time = ginfo.get('end_time')
                        formatted_time = ""
                        if end_time:
                            try:
                                dt = datetime.fromisoformat(end_time)
                                locale_code = "en"
                                if selected_lang == "Français":
                                    locale_code = "fr"
                                elif selected_lang == "Español":
                                    locale_code = "es"
                                formatted_time = format_datetime(dt, format="short", locale=locale_code)
                            except Exception:
                                formatted_time = end_time
                        
                        label = f"🏁 {name}"
                        if formatted_time:
                            label += f" — {formatted_time}"
                        
                        if st.button(label, key=f"details_{gid}"):
                            show_game_details(ginfo)
                else:
                    st.info(t["no_finished_games"])
        except Exception as e:
            st.error(f"Error listing finished games: {e}")

if __name__ == "__main__":
    main()
                 