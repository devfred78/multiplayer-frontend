import os
import time
import socket
from multiplayer.server import GameServer
from multiplayer.client import ServerAdmin

def get_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('', 0))
        return s.getsockname()[1]

def test_server_config_persistence():
    # Setup
    port = get_free_port()
    host = "127.0.0.1"
    admin_password = "test_admin_pass"
    data_dir = os.path.join("tests", "server_data")
    if not os.path.exists(data_dir):
        os.makedirs(data_dir)
    
    persistence_path = os.path.join(data_dir, f"temp_config_test_{port}.json")
    if os.path.exists(persistence_path):
        os.remove(persistence_path)
    
    # 1. Start server with initial name
    initial_name = "Initial Server Name"
    server = GameServer(
        host=host,
        port=port,
        admin_password=admin_password,
        name=initial_name,
        persistence_type="json",
        persistence_path=persistence_path
    )
    
    import threading
    server_thread = threading.Thread(target=server.start, daemon=True)
    server_thread.start()
    time.sleep(1)
    
    try:
        # 2. Change server name via admin client
        new_name = "Updated Server Name"
        admin = ServerAdmin(host=host, port=port, admin_password=admin_password)
        
        # Check current info
        info = admin.get_server_info()
        assert info['name'] == initial_name
        
        # Update name
        admin.set_server_name(new_name)
        
        # Verify update (immediate)
        info = admin.get_server_info()
        assert info['name'] == new_name
        
        # 3. Stop server and restart to check persistence
        server.stop()
        time.sleep(1)
        
        # Restart server with DIFFERENT initial name in constructor (persistence should win)
        server2 = GameServer(
            host=host,
            port=port,
            admin_password=admin_password,
            name="Wrong Name",
            persistence_type="json",
            persistence_path=persistence_path
        )
        server_thread2 = threading.Thread(target=server2.start, daemon=True)
        server_thread2.start()
        time.sleep(1)
        
        try:
            admin2 = ServerAdmin(host=host, port=port, admin_password=admin_password)
            info2 = admin2.get_server_info()
            assert info2['name'] == new_name, f"Expected {new_name}, got {info2['name']}"
        finally:
            server2.stop()
            time.sleep(0.5)
            
    finally:
        server.stop()
        time.sleep(0.5)
        if os.path.exists(persistence_path):
            try:
                os.remove(persistence_path)
            except OSError:
                pass
