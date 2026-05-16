import streamlit as st
import multiplayer

def main():
    st.set_page_config(page_title="Multiplayer Frontend", layout="wide")
    
    st.title("🎮 Multiplayer Frontend")
    
    st.success(f"Bibliothèque `multiplayer` chargée (version: {getattr(multiplayer, '__version__', 'inconnue')})")

    # Simulation d'interface pour le serveur
    with st.sidebar:
        st.header("Configuration")
        server_host = st.text_input("Hôte du serveur", "localhost")
        server_port = st.number_input("Port", value=8000)
        connect_btn = st.button("Se connecter")

    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("État du serveur")
        if connect_btn:
            st.info(f"Tentative de connexion à {server_host}:{server_port}...")
            # Ici on appellerait une fonction de la lib multiplayer
            # ex: client = multiplayer.Client(server_host, server_port)
        else:
            st.write("Non connecté")

    with col2:
        st.subheader("Utilisateurs en ligne")
        st.write("Connectez-vous pour voir les utilisateurs.")

if __name__ == "__main__":
    main()
