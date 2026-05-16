import subprocess
import time
import sys
import os
import argparse

def run_all():
    parser = argparse.ArgumentParser(description="Run multiplayer server and frontend.")
    parser.add_argument("--host", default="127.0.0.1", help="Server host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=65432, help="Server port (default: 65432)")
    parser.add_argument("--password", help="Server password")
    
    args = parser.parse_args()

    # Paths
    multiplayer_server_script = os.path.join("..", "multiplayer", "src", "multiplayer", "run_server.py")
    frontend_app = os.path.join("src", "multiplayer_frontend", "app.py")
    persistence_dir = os.path.join("tests", "server_data")
    persistence_path = os.path.join(persistence_dir, "server_data.json")

    # Ensure persistence directory exists
    if not os.path.exists(persistence_dir):
        os.makedirs(persistence_dir)

    # Start multiplayer server
    print(f"🚀 Starting multiplayer server on {args.host}:{args.port}...")
    server_cmd = [
        sys.executable, multiplayer_server_script, 
        "--host", args.host, 
        "--port", str(args.port),
        "--admin-password", "admin",
        "--persistence", "json",
        "--persistence-path", persistence_path,
        "--name", "test-multiplayer"
    ]
    if args.password:
        server_cmd.extend(["--password", args.password])
        
    server_process = subprocess.Popen(
        server_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    # Wait a bit for the server to start
    time.sleep(2)

    if server_process.poll() is not None:
        print("❌ Failed to start multiplayer server.")
        stdout, stderr = server_process.communicate()
        print(f"STDOUT: {stdout}")
        print(f"STDERR: {stderr}")
        sys.exit(1)

    print(f"✅ Multiplayer server started on {args.host}:{args.port}")

    # Start streamlit frontend
    print("🚀 Starting multiplayer frontend...")
    frontend_process = None
    try:
        # Prepare environment variables for frontend
        env = os.environ.copy()
        env["SERVER_HOST"] = args.host
        env["SERVER_PORT"] = str(args.port)
        if args.password:
            env["SERVER_PASSWORD"] = args.password

        # We use 'uv run streamlit run' if available, otherwise just 'streamlit run'
        # Since the user uses uv, we'll try uv first
        cmd = ["uv", "run", "streamlit", "run", frontend_app]
        
        frontend_process = subprocess.Popen(cmd, env=env)
        
        print("\n---")
        print("Both servers are running!")
        print(f"Multiplayer Server: {args.host}:{args.port}")
        print("Frontend: Check the Streamlit URL above (usually http://localhost:8501)")
        print("Press Ctrl+C to stop both servers.")
        print("---\n")

        # Wait for processes
        while True:
            if server_process.poll() is not None:
                print("⚠️ Multiplayer server stopped unexpectedly.")
                break
            if frontend_process.poll() is not None:
                print("⚠️ Frontend stopped.")
                break
            time.sleep(1)

    except KeyboardInterrupt:
        print("\n🛑 Stopping servers...")
    finally:
        if frontend_process and frontend_process.poll() is None:
            frontend_process.terminate()
        
        if server_process.poll() is None:
            server_process.terminate()
            
        print("👋 Done.")

if __name__ == "__main__":
    run_all()
