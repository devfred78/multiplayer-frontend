import os
import glob
import pytest

@pytest.fixture(scope="session", autouse=True)
def cleanup_temp_files():
    # Setup: None
    yield
    # Teardown: Cleanup after all tests in the session
    data_dir = os.path.join("tests", "server_data")
    if os.path.exists(data_dir):
        patterns = [
            os.path.join(data_dir, "temp_test_data_*.json.tmp"),
            os.path.join(data_dir, "temp_config_test_*.json")
        ]
        for pattern in patterns:
            for f in glob.glob(pattern):
                try:
                    os.remove(f)
                except OSError:
                    pass
