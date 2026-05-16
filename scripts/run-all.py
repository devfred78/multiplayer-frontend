import subprocess
import time
import sys
import os
import signal

def run_all():
    # Paths
    multiplayer_server_script = os.path.join("..", "multiplayer", "src", "multiplayer", "run_server.py")
    frontend_app = os.path.join("src", "multiplayer_frontend", "app.py")

    # Start multiplayer server
    print("🚀 Starting multiplayer server...")
    server_process = subprocess.Popen(
        [sys.executable, multiplayer_server_script, "--host", "127.0.0.1", "--port", "65432"],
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

    print("✅ Multiplayer server started on 127.0.0.1:65432")

    # Start streamlit frontend
    print("🚀 Starting multiplayer frontend...")
    frontend_process = None
    try:
        # We use 'uv run streamlit run' if available, otherwise just 'streamlit run'
        # Since the user uses uv, we'll try uv first
        cmd = ["uv", "run", "streamlit", "run", frontend_app]
        
        frontend_process = subprocess.Popen(cmd)
        
        print("\n---")
        print("Both servers are running!")
        print("Multiplayer Server: 127.0.0.1:65432")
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
