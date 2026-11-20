import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env if present
env_path = Path(__file__).resolve().parent.parent.parent / ".env"
load_dotenv(dotenv_path=env_path)

# Sandbox Defaults
ATHENA_CLIENT_ID = os.getenv("ATHENA_CLIENT_ID", "")
ATHENA_CLIENT_SECRET = os.getenv("ATHENA_CLIENT_SECRET", "")
ATHENA_PRACTICE_ID = os.getenv("ATHENA_PRACTICE_ID", "195900")

# Base URLs (Strictly Preview/Sandbox)
ATHENA_BASE_URL = os.getenv("ATHENA_BASE_URL", "https://api.preview.platform.athenahealth.com")
ATHENA_AUTH_URL = os.getenv("ATHENA_AUTH_URL", "https://api.preview.platform.athenahealth.com/oauth2/v1/token")
