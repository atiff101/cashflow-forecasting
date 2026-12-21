"""Connecting to SQL Server."""

from urllib.parse import quote_plus

from . import config


def connection_string(database=None):
    """ODBC connection string for the local SQL Server.

    Trusted_Connection=yes      log in with your Windows account (no password needed)
    TrustServerCertificate=yes  ODBC Driver 18 encrypts every connection, and a local
                                SQL Server uses a self-signed certificate, so tell the
                                driver to accept it. Fine on your own laptop; don't do
                                this for a server on the internet.
    """
    return (
        f"DRIVER={{{config.ODBC_DRIVER}}};"
        f"SERVER={config.SQL_SERVER};"
        f"DATABASE={database or config.SQL_DATABASE};"
        "Trusted_Connection=yes;"
        "TrustServerCertificate=yes;"
    )


def get_connection(database=None, autocommit=False):
    """A pyodbc connection. Remember to call conn.commit() after inserts."""
    import pyodbc  # imported here so the parser and tests don't need pyodbc
    return pyodbc.connect(connection_string(database), autocommit=autocommit)


def get_engine(database=None):
    """A SQLAlchemy engine, for pandas.read_sql() and DataFrame.to_sql()."""
    from sqlalchemy import create_engine
    url = "mssql+pyodbc:///?odbc_connect=" + quote_plus(connection_string(database))
    return create_engine(url, fast_executemany=True)