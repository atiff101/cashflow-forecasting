"""chcash: forecasting cash flow and failure risk for UK small companies
from Companies House accounts (BSc Data Science and Computing project, Birkbeck).

Modules
-------
config   project settings (data folder, SQL Server name, database name)
tags     which XBRL tags feed each database field
parser   reads one accounts document into figures
archive  reads documents straight from the monthly ZIP files
db       connects to SQL Server
load     command-line tool: parse ZIPs and load them into SQL Server
"""

__version__ = "0.1.0"