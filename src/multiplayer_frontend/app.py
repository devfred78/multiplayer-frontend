import streamlit as st
import multiplayer

def main():
    st.set_page_config(page_title="Multiplayer Frontend", layout="wide")
    
    st.title("🎮 Multiplayer Frontend")
    
    st.success(f"Multiplayer library loaded (version: {getattr(multiplayer, '__version__', 'unknown')})")

    # Interface simulation for the server
    with st.sidebar:
        st.header("Configuration")
        server_host = st.text_input("Server host", "localhost")
        server_port = st.number_input("Port", value=8000)
        connect_btn = st.button("Connect")

    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("Server Status")
        if connect_btn:
            st.info(f"Attempting to connect to {server_host}:{server_port}...")
            # Here we would call a function from the multiplayer library
            # e.g.: client = multiplayer.Client(server_host, server_port)
        else:
            st.write("Not connected")

    with col2:
        st.subheader("Online Users")
        st.write("Connect to see users.")

if __name__ == "__main__":
    main()
