USE CompaniesHouse;
GO

IF OBJECT_ID(N'dbo.companies', N'U') IS NULL
CREATE TABLE dbo.companies (
    company_number      CHAR(8)        NOT NULL,
    company_name        NVARCHAR(300)  NULL,
    company_status      NVARCHAR(50)   NULL,   -- e.g. Active, Liquidation (filled in later)
    sic_code_1          NVARCHAR(10)   NULL,
    incorporation_date  DATE           NULL,
    dissolution_date    DATE           NULL,
    CONSTRAINT pk_companies PRIMARY KEY (company_number)
);
GO

IF OBJECT_ID(N'dbo.filings', N'U') IS NULL
CREATE TABLE dbo.filings (
    filing_id           BIGINT IDENTITY(1, 1) NOT NULL,
    source_zip          NVARCHAR(200)  NOT NULL,  -- which monthly ZIP it came from
    document_name       NVARCHAR(400)  NOT NULL,  -- file name inside the ZIP
    company_number      CHAR(8)        NULL,
    made_up_date        DATE           NULL,      -- accounts made-up date (balance sheet date)
    period_start        DATE           NULL,
    company_name        NVARCHAR(300)  NULL,
    is_dormant          BIT            NULL,      -- NULL = the filing doesn't say
    accounting_standard NVARCHAR(100)  NULL,      -- Micro-entities, SmallEntities|FRS102, ...
    accounts_type       NVARCHAR(100)  NULL,      -- FullAccounts, FilletedAccounts, ...
    audit_status        NVARCHAR(100)  NULL,
    legal_form          NVARCHAR(100)  NULL,
    taxonomy            NVARCHAR(50)   NULL,      -- e.g. FRC 2025-01-01, UK GAAP 2009-09-01
    software            NVARCHAR(300)  NULL,      -- accounts software that produced the file
    n_facts             INT            NULL,      -- numbers found in the document
    n_conflicts         INT            NULL,      -- same fact given twice with different values
    parse_ok            BIT            NOT NULL,
    parse_error         NVARCHAR(300)  NULL,
    CONSTRAINT pk_filings PRIMARY KEY (filing_id),
    CONSTRAINT uq_filings_document UNIQUE (source_zip, document_name)
);
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_filings_company')
    CREATE INDEX ix_filings_company ON dbo.filings (company_number, made_up_date);
GO

IF OBJECT_ID(N'dbo.figures', N'U') IS NULL
CREATE TABLE dbo.figures (
    filing_id                              BIGINT        NOT NULL,
    period_end                             DATE          NOT NULL,
    period_role                            VARCHAR(7)    NOT NULL,  -- 'current' or 'prior'
    cash                                   FLOAT         NULL,
    debtors                                FLOAT         NULL,
    stocks                                 FLOAT         NULL,
    current_assets                         FLOAT         NULL,
    prepayments_not_in_current_assets      FLOAT         NULL,
    share_capital_unpaid                   FLOAT         NULL,
    fixed_assets                           FLOAT         NULL,
    creditors_within_one_year              FLOAT         NULL,
    creditors_after_one_year               FLOAT         NULL,
    creditors_unsplit                      FLOAT         NULL,
    accruals_not_in_creditors              FLOAT         NULL,
    net_current_assets                     FLOAT         NULL,
    total_assets_less_current_liabilities  FLOAT         NULL,
    provisions                             FLOAT         NULL,
    net_assets                             FLOAT         NULL,
    equity                                 FLOAT         NULL,
    turnover                               FLOAT         NULL,
    profit_loss                            FLOAT         NULL,
    employees                              FLOAT         NULL,
    CONSTRAINT pk_figures PRIMARY KEY (filing_id, period_end),
    CONSTRAINT fk_figures_filing FOREIGN KEY (filing_id) REFERENCES dbo.filings (filing_id)
);
GO

IF OBJECT_ID(N'dbo.load_log', N'U') IS NULL
CREATE TABLE dbo.load_log (
    zip_name            NVARCHAR(200)  NOT NULL,
    loaded_at           DATETIME2(0)   NOT NULL CONSTRAINT df_load_log_loaded_at DEFAULT SYSDATETIME(),
    n_documents         INT            NOT NULL,
    n_parsed            INT            NOT NULL,
    n_figure_rows       INT            NOT NULL,
    seconds             INT            NOT NULL,
    is_complete         BIT            NOT NULL,  -- 0 if loaded with --limit
    CONSTRAINT pk_load_log PRIMARY KEY (zip_name)
);
GO

-- Check: should list companies, figures, filings, load_log
SELECT name AS table_name, create_date
FROM sys.tables
ORDER BY name;
GO