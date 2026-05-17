import os
import time
import socket
import pytest
from multiplayer.server import GameServer
from multiplayer.client import GameClient, ServerAdmin

def get_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('', 0))
        return s.getsockname()[1]

@pytest.fixture(scope="module")
def server_setup():
    # Setup
    port = get_free_port()
    host = "127.0.0.1"
    admin_password = "test_admin_pass"
    data_dir = os.path.join("tests", "server_data")
    if not os.path.exists(data_dir):
        os.makedirs(data_dir)
    
    persistence_path = os.path.join(data_dir, f"temp_test_data_{port}.json")
    
    server = GameServer(
        host=host,
        port=port,
        admin_password=admin_password,
        persistence_type="json",
        persistence_path=persistence_path
    )
    
    import threading
    server_thread = threading.Thread(target=server.start, daemon=True)
    server_thread.start()
    
    # Wait for server to start
    time.sleep(1)
    
    yield {
        "host": host,
        "port": port,
        "admin_password": admin_password,
        "persistence_path": persistence_path
    }
    
    # Teardown
    server.stop()
    time.sleep(0.5)
    if os.path.exists(persistence_path):
        try:
            os.remove(persistence_path)
        except OSError:
            pass

def test_account_lifecycle(server_setup):
    host = server_setup["host"]
    port = server_setup["port"]
    admin_password = server_setup["admin_password"]
    
    username = "testuser"
    password = "initial_password"
    new_password = "updated_password"
    
    # 1. Test Creation
    client = GameClient(host=host, port=port)
    client.create_account(username, password)
    
    # 2. Test Connection (Login)
    # We create a new client with credentials to simulate login
    auth_client = GameClient(host=host, port=port, auth_user=username, auth_password=password)
    # To verify login, we can try to list games (should not raise AuthError)
    auth_client.list_games()
    
    # 3. Test Password Modification
    # According to multiplayer implementation, update_persistent_player is on ServerAdmin
    admin = ServerAdmin(host=host, port=port, admin_password=admin_password)
    admin.update_persistent_player(username, password=new_password)
    
    # Verify login with old password fails
    failed_client = GameClient(host=host, port=port, auth_user=username, auth_password=password)
    with pytest.raises(Exception):
        failed_client.list_games()
    # Note: Depending on server implementation it might be AuthenticationError
    
    # Verify login with new password works
    success_client = GameClient(host=host, port=port, auth_user=username, auth_password=new_password)
    success_client.list_games()
    
    # 4. Test Deconnection (Client side simulation)
    # In our frontend, deconnection is just clearing session state.
    # In terms of API, we just stop using the client or create a new one without auth.
    GameClient(host=host, port=port)
    # Anonymous list_games might work depending on server settings, but it won't be the same session.
    
    # 5. Test Account Deletion
    admin.remove_persistent_player(username)
    
    # Verify login with new password now fails
    final_failed_client = GameClient(host=host, port=port, auth_user=username, auth_password=new_password)
    with pytest.raises(Exception):
        final_failed_client.list_games()
