import streamlit as st
import multiplayer
import os

# Translation dictionary
LANGUAGES = {
    "English": {
        "title": "🎮 Multiplayer Frontend",
        "lib_loaded": "Multiplayer library loaded",
        "unknown": "unknown",
        "config": "Configuration",
        "host": "Server host",
        "port": "Port",
        "server_password": "Server Password",
        "connect": "Connect",
        "disconnect": "Disconnect",
        "role": "Role",
        "player": "Player",
        "admin": "Administrator",
        "admin_password": "Admin Password",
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
        "create_account": "Create persistent account",
        "username": "Username",
        "password": "Password",
        "account_created": "Account created successfully!",
        "user_exists": "User already exists",
        "logout_account": "Logout from account",
    },
    "Français": {
        "title": "🎮 Interface Multijoueur",
        "lib_loaded": "Bibliothèque multijoueur chargée",
        "unknown": "inconnu",
        "config": "Configuration",
        "host": "Hôte du serveur",
        "port": "Port",
        "server_password": "Mot de passe serveur",
        "connect": "Se connecter",
        "disconnect": "Se déconnecter",
        "role": "Rôle",
        "player": "Joueur",
        "admin": "Administrateur",
        "admin_password": "Mot de passe Admin",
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
        "create_account": "Créer un compte persistant",
        "username": "Nom d'utilisateur",
        "password": "Mot de passe",
        "account_created": "Compte créé avec succès !",
        "user_exists": "L'utilisateur existe déjà",
        "logout_account": "Se déconnecter du compte",
    },
    "Español": {
        "title": "🎮 Interfaz Multijugador",
        "lib_loaded": "Biblioteca multijugador cargada",
        "unknown": "desconocido",
        "config": "Configuración",
        "host": "Host del servidor",
        "port": "Puerto",
        "server_password": "Contraseña del servidor",
        "connect": "Conectar",
        "disconnect": "Desconectar",
        "role": "Rol",
        "player": "Jugador",
        "admin": "Administrador",
        "admin_password": "Contraseña Admin",
        "login_section": "Iniciar sesión",
        "auth_user": "Usuario de la cuenta",
        "auth_password": "Contraseña de la cuenta",
        "status": "Estado del servidor",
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
        "create_account": "Crear cuenta persistente",
        "username": "Nombre de usuario",
        "password": "Contraseña",
        "account_created": "¡Cuenta creada con éxito!",
        "user_exists": "El usuario ya existe",
        "logout_account": "Cerrar sesión de la cuenta",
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

    st.title(t["title"])
    
    lib_version = getattr(multiplayer, '__version__', t["unknown"])
    st.success(f"{t['lib_loaded']} (version: {lib_version})")

    # Initialize credentials with empty strings to avoid UnboundLocalError
    auth_user = ""
    auth_pass = ""
    admin_password = ""

    # Interface for the server
    with st.sidebar:
        st.header(t["config"])
        default_host = os.environ.get("SERVER_HOST", "localhost")
        default_port = int(os.environ.get("SERVER_PORT", 65432))
        default_pass = os.environ.get("SERVER_PASSWORD", "")

        server_host = st.text_input(t["host"], default_host)
        server_port = st.number_input(t["port"], value=default_port)
        server_pass = st.text_input(t["server_password"], value=default_pass, type="password")
        
        role = st.radio(t["role"], [t["player"], t["admin"]])
        
        if "client" in st.session_state:
            # Persistent account login
            with st.expander(t["login_section"]):
                auth_user = st.text_input(t["auth_user"], key="login_user")
                auth_pass = st.text_input(t["auth_password"], type="password", key="login_pass")
                if st.button(t["logout_account"]):
                    # To "logout", we just clear the auth fields in session state
                    # and we might need to recreate the client without auth if we want to stay connected to the server
                    # but usually logout means disconnecting or switching user.
                    # Simplest for now: clear auth session state if we had any, 
                    # but here auth_user/auth_pass are local variables.
                    # Actually, if the client was created with auth, we need to recreate it.
                    if "client" in st.session_state:
                        del st.session_state.client
                        st.rerun()

            admin_password = ""
            if role == t["admin"]:
                admin_password = st.text_input(t["admin_password"], type="password")
                
            st.button(t["disconnect"], on_click=lambda: st.session_state.pop("client", None))
            # No need for connect_btn assignment here as we use on_click or handle it below
            connect_btn = False 
        else:
            connect_btn = st.button(t["connect"])
        
        st.divider()
        
        if "client" in st.session_state:
            # Persistent account creation
            with st.expander(t["create_account"]):
                new_user = st.text_input(t["username"], key="new_user")
                new_pass = st.text_input(t["password"], type="password", key="new_pass")
                if st.button(t["create_account"], key="create_acc_btn"):
                    try:
                        # Create a temporary client to perform the registration
                        temp_client = multiplayer.GameClient(host=server_host, port=server_port)
                        temp_client.create_account(new_user, new_pass)
                        st.success(t["account_created"])
                    except Exception as e:
                        error_msg = str(e)
                        if "UserAlreadyExistsError" in error_msg:
                            st.error(t["user_exists"])
                        else:
                            st.error(f"Error: {e}")

    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader(t["status"])
        if connect_btn or "client" in st.session_state:
            try:
                if "client" not in st.session_state:
                    # Use admin_password for ServerAdmin if role is admin
                    # otherwise use server_pass for GameClient
                    # BUT both can also use auth_user/auth_password
                    
                    actual_pass = admin_password if role == t["admin"] and admin_password else server_pass

                    if role == t["admin"]:
                        client = multiplayer.ServerAdmin(
                            host=server_host, 
                            port=server_port, 
                            admin_password=actual_pass,
                            auth_user=auth_user if auth_user else None,
                            auth_password=auth_pass if auth_pass else None
                        )
                    else:
                        client = multiplayer.GameClient(
                            host=server_host, 
                            port=server_port,
                            password=actual_pass,
                            auth_user=auth_user if auth_user else None,
                            auth_password=auth_pass if auth_pass else None
                        )
                    st.session_state.client = client
                
                client = st.session_state.client
                st.success(f"{t['connected']} {server_host}:{server_port}")
                
                if isinstance(client, multiplayer.ServerAdmin):
                    st.markdown(f"### {t['server_info']}")
                    try:
                        info = client.get_server_info()
                        st.json(info)
                    except Exception as e:
                        st.error(f"Error fetching info: {e}")
                
            except multiplayer.AuthenticationError:
                st.error(t["auth_error"])
                if "client" in st.session_state:
                    del st.session_state.client
            except multiplayer.ConnectionError:
                st.error(t["connection_error"])
                if "client" in st.session_state:
                    del st.session_state.client
            except Exception as e:
                st.error(f"Error: {e}")
                if "client" in st.session_state:
                    del st.session_state.client
        else:
            st.write(t["not_connected"])

    with col2:
        st.subheader(t["active_games"])
        if "client" in st.session_state:
            try:
                games = st.session_state.client.list_games()
                if games:
                    for gid, gdata in games.items():
                        st.write(f"**{gid}**: {gdata.get('name', t['unknown'])} ({gdata.get('state', t['unknown'])})")
                else:
                    st.write(t["no_games"])
            except Exception as e:
                st.error(f"Error listing games: {e}")
        else:
            st.write(t["connect_to_see"])

if __name__ == "__main__":
    main()
                   