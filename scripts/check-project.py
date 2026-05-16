import subprocess
import sys

def run_command(command, description):
    print(f"--- Running {description} ---")
    result = subprocess.run(command, shell=True)
    if result.returncode != 0:
        print(f"FAILED: {description} (exit code: {result.returncode})")
        return False
    print(f"SUCCESS: {description}")
    return True

def main():
    success = True
    
    # 1. Run Ruff check
    if not run_command("ruff check .", "Ruff linting"):
        success = False
        
    # 2. Run Pytest
    if not run_command("pytest", "Unit tests"):
        success = False
        
    if not success:
        print("\nProject check failed!")
        sys.exit(1)
        
    print("\nProject check passed!")
    sys.exit(0)

if __name__ == "__main__":
    main()
