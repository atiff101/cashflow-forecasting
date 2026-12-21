import platform
import importlib
import sys

OK, FAIL, WARN = "[ OK ]", "[FAIL]", "[WARN]"
problems = 0


def report(status, message, hint=None):
    global problems
    if status == FAIL:
        problems += 1
    print(f"{status} {message}")
    if hint and status != OK:
        print(f"       -> {hint}")


def check_python():
    version = sys.version_info
    status = OK if version >= (3, 11) else FAIL
    report(status, f"Python {platform.python_version()}  ({sys.executable})",
           "Use Python 3.11 or newer: activate the cashflow environment (Part 5)")


def check_packages():
    packages = ["lxml", "pandas", "numpy", "pyodbc", "sqlalchemy", "statsmodels",
                "sklearn", "matplotlib", "pytest"]
    for name in packages:
        try:
            module = importlib.import_module(name)
            report(OK, f"{name} {getattr(module, '__version__', '')}")
        except ImportError:
            report(FAIL, f"{name} is not installed",
                   "pip install -r requirements.txt  (with the cashflow environment active)")
    try:
        import chcash
        report(OK, f"chcash {chcash.__version__} (this project's code)")
    except ImportError:
        report(FAIL, "can't import chcash", "pip install -e .  (from the project folder)")


def check_database():
    try:
        import pyodbc
        from chcash import config
        from chcash.db import get_connection
    except ImportError:
        report(FAIL, "skipping the database checks: pyodbc or chcash is missing")
        return

    drivers = pyodbc.drivers()
    if config.ODBC_DRIVER in drivers:
        report(OK, f"{config.ODBC_DRIVER} is installed")
    else:
        report(FAIL, f"{config.ODBC_DRIVER} not found (found: {', '.join(drivers) or 'none'})",
               "Install ODBC Driver 18 for SQL Server (x64): Part 4")
        return

    try:
        conn = get_connection(database="master")
    except pyodbc.Error as error:
        report(FAIL, f"can't connect to SQL Server on {config.SQL_SERVER}: {error.args[-1][:200]}",
               "Is SQL Server running? In the terminal: sc.exe query MSSQLSERVER  (Part 2)")
        return
    version = conn.cursor().execute("SELECT @@VERSION;").fetchone()[0].splitlines()[0]
    report(OK, f"connected to {config.SQL_SERVER}: {version}")

    exists = conn.cursor().execute("SELECT DB_ID(?);", config.SQL_DATABASE).fetchone()[0]
    conn.close()
    if not exists:
        report(FAIL, f"database {config.SQL_DATABASE} doesn't exist yet",
               "Run sql/01_create_database.sql in SSMS (Part 7.6)")
        return
    report(OK, f"database {config.SQL_DATABASE} exists")

    conn = get_connection()
    tables = {row[0] for row in conn.cursor().execute("SELECT name FROM sys.tables;")}
    expected = {"companies", "filings", "figures", "load_log"}
    if expected <= tables:
        n_zips = conn.cursor().execute("SELECT COUNT(*) FROM dbo.load_log;").fetchone()[0]
        report(OK, f"tables {', '.join(sorted(expected))} exist; {n_zips} ZIP(s) loaded so far")
    else:
        report(FAIL, f"missing tables: {', '.join(sorted(expected - tables))}",
               "Run sql/02_create_tables.sql in SSMS (Part 7.6)")
    conn.close()


def check_data():
    try:
        from chcash import config
    except ImportError:
        return
    zips = sorted(config.DATA_DIR.glob("*.zip"))
    if zips:
        size_gb = sum(z.stat().st_size for z in zips) / 1e9
        report(OK, f"{len(zips)} ZIP file(s) in {config.DATA_DIR} ({size_gb:,.1f} GB)")
    else:
        report(WARN, f"no ZIP files in {config.DATA_DIR} yet",
               "Move the monthly ZIPs there when you've downloaded them")


if __name__ == "__main__":
    print("Checking the project set-up\n")
    check_python()
    check_packages()
    check_database()
    check_data()
    print()
    print("All good!" if problems == 0 else f"{problems} problem(s) to fix (see the hints above).")
    sys.exit(1 if problems else 0)