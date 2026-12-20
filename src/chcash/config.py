import os
from pathlib import Path

# The project folder (two levels up from src/chcash/config.py)
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Where the monthly ZIP files live. Git ignores everything in data/.
DATA_DIR = Path(os.environ.get("CHCASH_DATA_DIR", PROJECT_ROOT / "data" / "raw"))

# SQL Server: "localhost" is the default instance on this laptop.
# A named instance would be written like localhost\SQLEXPRESS.
SQL_SERVER = os.environ.get("CHCASH_SQL_SERVER", "localhost")
SQL_DATABASE = os.environ.get("CHCASH_SQL_DATABASE", "CompaniesHouse")
ODBC_DRIVER = os.environ.get("CHCASH_ODBC_DRIVER", "ODBC Driver 18 for SQL Server")