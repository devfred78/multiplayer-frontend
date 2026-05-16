import streamlit as st
import multiplayer
import os
from datetime import datetime
from babel.dates import format_datetime

# Translation dictionary
LANGUAGES = {
    "English": {
        "title": "🎮 Multiplayer Frontend",
        "lib_loaded": "Multiplayer library loaded",
        "unknown": "unknown",
        "server": "Server",
        "host": "Server host",
        "port": "Port",
        "server_password": "Server Password",
        "connect": "Connect",
        "disconnect": "Disconnect",
        "login_section": "Login to account",
        "auth_user": "Account Username",
        "auth_password": "Account Password",
        "status": "Server Status",
        "connecting": "Attempting to connect to",
        "connected": "Connected to",
        "connection_error": "Connection error",
        "auth_error": "Authentication error",
        "server_info": "Server Information",
        "version": "Version",
        "active_games": "Active Games",
        "no_games": "No active games found.",
        "not_connected": "Not connected",
        "online_users": "Online Users",
        "connect_to_see": "Connect to see users.",
        "no_account_yet": "No account yet? Create one",
        "login_failed": "Invalid username or password",
        "username": "Username",
        "password": "Password",
        "account_created": "Account created successfully!",
        "user_exists": "User already exists",
        "missing_credentials": "Please enter a username and password",
        "error_prefix": "Error",
        "login": "Login",
        "account_prefix": "Account",
        "change_password": "Change Password",
        "new_password": "New Password",
        "confirm_password": "Confirm Password",
        "passwords_not_matching": "Passwords do not match",
        "password_changed": "Password changed successfully!",
        "delete_account": "Delete Account",
        "delete_account_warning": "Are you sure you want to delete your account? This action is permanent.",
        "account_deleted": "Account deleted successfully",
        "confirm": "Confirm",
        "cancel": "Cancel",
        "uptime": "Uptime",
        "connected_clients": "Connected Clients",
        "tls_active": "TLS Active",
        "persistent_players_active": "Account Creation Active",
        "logging_active": "Logging Active",
        "server_details": "Server Details",
        "disconnect_warning": "Are you sure you want to disconnect from the server?",
        "error_listing_users": "Error listing users",
        "no_users": "No users online",
        "server_name": "Server Name",
        "edit": "Edit",
        "save": "Save",
        "discoverable": "Discoverable",
        "discover": "Discover",
        "default": "Default",
        "no_servers_found": "No servers found on local network",
        "servers_found": "Servers found",
        "play": "Play",
        "observe": "Observe",
        "status_pending": "Pending",
        "status_in_progress": "In Progress",
        "status_pausing": "Pausing",
        "status_finished": "Finished",
        "finished_games": "Finished Games",
        "ended_at": "Ended at",
        "no_finished_games": "No finished games found.",
        "details": "Details",
        "players_list": "Players",
        "game_result": "Result",
        "duration": "Duration",
        "close": "Close",
        "players": "Players",
        "observers": "Observers",
        "infinite": "infinite",
    },
    "Français": {
        "title": "🎮 Interface Multijoueur",
        "lib_loaded": "Bibliothèque multijoueur chargée",
        "unknown": "inconnu",
        "server": "Serveur",
        "host": "Hôte du serveur",
        "port": "Port",
        "server_password": "Mot de passe serveur",
        "connect": "Se connecter",
        "disconnect": "Se déconnecter",
        "login_section": "Connexion au compte",
        "auth_user": "Nom d'utilisateur compte",
        "auth_password": "Mot de passe compte",
        "status": "État du serveur",
        "connecting": "Tentative de connexion à",
        "connected": "Connecté à",
        "connection_error": "Erreur de connexion",
        "auth_error": "Erreur d'authentification",
        "server_info": "Informations Serveur",
        "version": "Version",
        "active_games": "Parties Actives",
        "no_games": "Aucune partie active trouvée.",
        "not_connected": "Non connecté",
        "online_users": "Utilisateurs en ligne",
        "connect_to_see": "Connectez-vous pour voir les utilisateurs.",
        "no_account_yet": "Pas encore de compte ? En créer un",
        "login_failed": "Nom d'utilisateur ou mot de passe incorrect",
        "username": "Nom d'utilisateur",
        "password": "Mot de passe",
        "account_created": "Compte créé avec succès !",
        "user_exists": "L'utilisateur existe déjà",
        "missing_credentials": "Veuillez entrer un nom d'utilisateur et un mot de passe",
        "error_prefix": "Erreur",
        "login": "Se connecter",
        "account_prefix": "Compte",
        "change_password": "Changer le mot de passe",
        "new_password": "Nouveau mot de passe",
        "confirm_password": "Confirmer le mot de passe",
        "passwords_not_matching": "Les mots de passe ne correspondent pas",
        "password_changed": "Mot de passe changé avec succès !",
        "delete_account": "Supprimer le compte",
        "delete_account_warning": "Êtes-vous sûr de vouloir supprimer votre compte ? Cette action est définitive.",
        "account_deleted": "Compte supprimé avec succès",
        "confirm": "Confirmer",
        "cancel": "Annuler",
        "uptime": "Temps d'activité",
        "connected_clients": "Clients connectés",
        "tls_active": "TLS Activé",
        "persistent_players_active": "Création de compte active",
        "logging_active": "Journalisation active",
        "server_details": "Détails du Serveur",
        "disconnect_warning": "Êtes-vous sûr de vouloir vous déconnecter du serveur ?",
        "error_listing_users": "Erreur lors de la récupération des utilisateurs",
        "no_users": "Aucun utilisateur en ligne",
        "server_name": "Nom du Serveur",
        "edit": "Modifier",
        "save": "Enregistrer",
        "discoverable": "Peut être découvert",
        "discover": "Découvrir",
        "default": "Défaut",
        "no_servers_found": "Aucun serveur trouvé sur le réseau local",
        "servers_found": "Serveurs trouvés",
        "play": "Jouer",
        "observe": "Observer",
        "status_pending": "En attente",
        "status_in_progress": "En cours",
        "status_pausing": "En pause",
        "status_finished": "Terminé",
        "finished_games": "Parties terminées",
        "ended_at": "Terminé le",
        "no_finished_games": "Aucune partie terminée trouvée.",
        "details": "Détails",
        "players_list": "Joueurs",
        "game_result": "Résultat",
        "duration": "Durée",
        "close": "Fermer",
        "players": "Joueurs",
        "observers": "Observateurs",
        "infinite": "infini",
    },
    "Español": {
        "title": "🎮 Interfaz Multijugador",
        "lib_loaded": "Biblioteca multijugador cargada",
        "unknown": "desconocido",
        "server": "Servidor",
        "host": "Host del servidor",
        "port": "Puerto",
        "server_password": "Contraseña del servidor",
        "connect": "Conectar",
        "disconnect": "Desconectar",
        "login_section": "Iniciar sesión",
        "auth_user": "Usuario de la cuenta",
        "auth_password": "Contraseña de la cuenta",
        "status": "Estado del serveur",
        "connecting": "Intentando conectar a",
        "connected": "Conectado a",
        "connection_error": "Error de conexión",
        "auth_error": "Error de autenticación",
        "server_info": "Información del Servidor",
        "version": "Versión",
        "active_games": "Partidas Activas",
        "no_games": "No se encontraron partidas activas.",
        "not_connected": "No conectado",
        "online_users": "Usuarios en línea",
        "connect_to_see": "Conéctate para ver los usuarios.",
        "no_account_yet": "¿Aún no tienes cuenta? Crea una",
        "login_failed": "Nombre de usuario o contraseña incorrectos",
        "username": "Nombre de usuario",
        "password": "Contraseña",
        "account_created": "¡Cuenta creada con éxito!",
        "user_exists": "El usuario ya existe",
        "missing_credentials": "Por favor, introduzca un nombre de usuario y una contraseña",
        "error_prefix": "Error",
        "login": "Iniciar sesión",
        "account_prefix": "Cuenta",
        "change_password": "Cambiar contraseña",
        "new_password": "Nueva contraseña",
        "confirm_password": "Confirmar contraseña",
        "passwords_not_matching": "Las contraseñas no coinciden",
        "password_changed": "¡Contraseña cambiada con éxito!",
        "delete_account": "Eliminar cuenta",
        "delete_account_warning": "¿Estás seguro de que deseas eliminar tu cuenta? Esta acción es permanente.",
        "account_deleted": "Cuenta eliminada con éxito",
        "confirm": "Confirmar",
        "cancel": "Cancelar",
        "uptime": "Tiempo de actividad",
        "connected_clients": "Clientes conectados",
        "tls_active": "TLS Activado",
        "persistent_players_active": "Creación de cuenta activa",
        "logging_active": "Registro activo",
        "server_details": "Detalles del Servidor",
        "disconnect_warning": "¿Estás seguro de que deseas desconectarte del servidor?",
        "error_listing_users": "Error al listar los usuarios",
        "no_users": "No hay usuarios en línea",
        "server_name": "Nombre del Servidor",
        "edit": "Modificar",
        "save": "Guardar",
        "discoverable": "Puede ser descubierto",
        "discover": "Descubrir",
        "default": "Por defecto",
        "no_servers_found": "No se encontraron servidores en la red local",
        "servers_found": "Servidores encontrados",
        "play": "Jugar",
        "observe": "Observar",
        "status_pending": "En espera",
        "status_in_progress": "En curso",
        "status_pausing": "En pausa",
        "status_finished": "Terminado",
        "finished_games": "Partidas Terminadas",
        "ended_at": "Terminado el",
        "no_finished_games": "No se encontraron partidas terminadas.",
        "details": "Detalles",
        "players_list": "Jugadores",
        "game_result": "Resultado",
        "duration": "Duración",
        "close": "Cerrar",
        "players": "Jugadores",
        "observers": "Observadores",
        "infinite": "infinito",
    }
}

def get_language_name(browser_locale: str) -> str:
    """Map ISO locale code to language name."""
    locale_mapping = {
        "fr": "Français",
        "es": "Español",
        "en": "English"
    }
    short_locale = browser_locale.split("-")[0] if browser_locale else "en"
    return locale_mapping.get(short_locale, "English")

def main():
    st.set_page_config(page_title="Multiplayer Frontend", layout="wide")

    # Detect browser language
    browser_locale = st.context.locale if st.context.locale else "en"
    default_lang_name = get_language_name(browser_locale)

    # Initialize language in session state
    if "selected_lang" not in st.session_state:
        st.session_state.selected_lang = default_lang_name
    
    # Language selector in sidebar
    with st.sidebar:
        # We use the session state value for the index
        lang_options = list(LANGUAGES.keys())
        default_index = lang_options.index(st.session_state.selected_lang)
        
        selected_lang = st.selectbox(
            "Language / Langue / Idioma",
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

    top_col1, top_col2 = st.columns([3, 1])
    with top_col1:
        st.title(t["title"])
    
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
                                    if "Invalid persistent player password" in error_msg or "Persistent player account not found" in error_msg:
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
                                    temp_client = multiplayer.GameClient(host=server_host, port=server_port)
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

    with st.sidebar:
        if "client" in st.session_state:
            # Show server details if admin
            if isinstance(st.session_state.client, multiplayer.ServerAdmin):
                try:
                    server_info = st.session_state.client.get_server_info()
                    st.divider()
                    st.subheader(t["server_details"])
                    
                    # Use a fragment to auto-update the server info every second
                    @st.fragment(run_every=1)
                    def show_server_uptime():
                        try:
                            # Re-fetch info to get latest uptime
                            info = st.session_state.client.get_server_info()
                            
                            # Server Name
                            s1, s2 = st.columns([3, 1])
                            with s1:
                                if st.session_state.get("editing_server_name"):
                                    new_name = st.text_input(t["server_name"], value=info.get("name", ""), label_visibility="collapsed")
                                    if st.button(t["save"], key="save_name_btn"):
                                        st.session_state.client.set_server_name(new_name)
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
                                    st.rerun()
                            
                            # Logging Active
                            l1, l2 = st.columns([3, 1])
                            with l1:
                                is_logging = info.get('logging_active')
                                st.write(f"**{t['logging_active']}:** {'✅' if is_logging else '❌'}")
                            with l2:
                                if st.button(t["edit"], key="edit_log_btn"):
                                    st.session_state.client.set_logging_enabled(not is_logging)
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
                                    st.rerun()

                        except Exception:
                            st.write(f"**{t['uptime']}:** {t['unknown']}")

                    show_server_uptime()
                    st.write(f"**{t['tls_active']}:** {'✅' if server_info.get('use_tls') else '❌'}")
                except (multiplayer.AuthenticationError, Exception) as e:
                    # Not an admin or error getting info
                    if "Invalid persistent player password" in str(e):
                        # Show error in the auth section instead of here
                        pass
                    pass

            if not st.session_state.confirm_server_disconnect:
                if st.button(t["disconnect"]):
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

        else:
            if st.button(t["connect"]):
                try:
                    # Initial connection is always as Player (GameClient)
                    # unless admin password is provided? 
                    # User said: "on se connecte systématiquement avec un rôle Joueur"
                    client = multiplayer.GameClient(
                        host=server_host, 
                        port=server_port,
                        password=server_pass,
                        auth_user=st.session_state.auth_user if st.session_state.auth_user else None,
                        auth_password=st.session_state.auth_pass if st.session_state.auth_pass else None
                    )
                    st.session_state.client = client
                    st.rerun()
                except multiplayer.AuthenticationError:
                    st.error(t["auth_error"])
                except multiplayer.ConnectionError:
                    st.error(t["connection_error"])
                except Exception as e:
                    st.error(f"Error: {e}")
        
        st.divider()
        
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader(t["status"])
        if "client" in st.session_state:
            st.success(f"{t['connected']} {server_host}:{server_port}")
        else:
            st.info(t["not_connected"])

        st.subheader(t["active_games"])
        if "client" in st.session_state:
            try:
                games = st.session_state.client.list_games()
                if games:
                    # Display games in a grid (2 columns)
                    game_cols = st.columns(2)
                    for i, (game_id, game_info) in enumerate(games.items()):
                        with game_cols[i % 2]:
                            state = game_info.get('state', 'unknown')
                            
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
                                    <div style="font-size: 2em; margin: 10px 0;">♟️</div>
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

    with col2:
        st.subheader(t["online_users"])
        if "client" in st.session_state:
            try:
                users = st.session_state.client.list_users()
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

    # Finished Games section for Admins
    if "client" in st.session_state and isinstance(st.session_state.client, multiplayer.ServerAdmin):
        st.divider()
        st.subheader(t["finished_games"])
        try:
            games = st.session_state.client.list_all_server_games()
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
                 