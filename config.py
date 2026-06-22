# config.py
import os
from dotenv import load_dotenv
import oracledb

# Load .env file
load_dotenv()

# Get values from .env
DB_USER = os.getenv('DB_USER')
DB_PASSWORD = os.getenv('DB_PASSWORD')
DB_DSN = os.getenv('DB_DSN')

# Safety: Check if .env is loaded
if not DB_USER or not DB_PASSWORD or not DB_DSN:
    raise ValueError("Missing DB config in .env file! Check DB_USER, DB_PASSWORD, DB_DSN")

# Initialize Oracle Client (Thick Mode) — THIS FIXES DPY-3010
oracledb.init_oracle_client(
    lib_dir=r"C:\Users\adhis\instantclient-basic-windows.x64-23.9.0.25.07\instantclient_23_9"
)

# Final DB config
DB_CONFIG = {
    'user': DB_USER.upper(),      # Oracle uses uppercase: ADHI
    'password': DB_PASSWORD,
    'dsn': DB_DSN
}