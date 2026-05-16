import streamlit as st
import multiplayer

# Translation dictionary
LANGUAGES = {
    "English": {
        "title": "🎮 Multiplayer Frontend",
        "lib_loaded": "Multiplayer library loaded",
        "unknown": "unknown",
        "config": "Configuration",
        "host": "Server host",
        "port": "Port",
        "connect": "Connect",
        "status": "Server Status",
        "connecting": "Attempting to connect to",
        "not_connected": "Not connected",
        "online_users": "Online Users",
        "connect_to_see": "Connect to see users.",
    },
    "Français": {
        "title": "🎮 Interface Multijoueur",
        "lib_loaded": "Bibliothèque multijoueur chargée",
        "unknown": "inconnu",
        "config": "Configuration",
        "host": "Hôte du serveur",
        "port": "Port",
        "connect": "Se connecter",
        "status": "État du serveur",
        "connecting": "Tentative de connexion à",
        "not_connected": "Non connecté",
        "online_users": "Utilisateurs en ligne",
        "connect_to_see": "Connectez-vous pour voir les utilisateurs.",
    },
    "Español": {
        "title": "🎮 Interfaz Multijugador",
        "lib_loaded": "Biblioteca multijugador cargada",
        "unknown": "desconocido",
        "config": "Configuración",
        "host": "Host del servidor",
        "port": "Puerto",
        "connect": "Conectar",
        "status": "Estado del servidor",
        "connecting": "Intentando conectar a",
        "not_connected": "No conectado",
        "online_users": "Usuarios en línea",
        "connect_to_see": "Conéctate para ver los usuarios.",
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
    
    version = getattr(multiplayer, '__version__', t["unknown"])
    st.success(f"{t['lib_loaded']} (version: {version})")

    # Interface simulation for the server
    with st.sidebar:
        st.header(t["config"])
        server_host = st.text_input(t["host"], "localhost")
        server_port = st.number_input(t["port"], value=8000)
        connect_btn = st.button(t["connect"])

    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader(t["status"])
        if connect_btn:
            st.info(f"{t['connecting']} {server_host}:{server_port}...")
            # Here we would call a function from the multiplayer library
            # e.g.: client = multiplayer.Client(server_host, server_port)
        else:
            st.write(t["not_connected"])

    with col2:
        st.subheader(t["online_users"])
        st.write(t["connect_to_see"])

if __name__ == "__main__":
    main()
