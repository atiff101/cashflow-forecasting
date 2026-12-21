USE CompaniesHouse;
GO

-- 1. Which ZIPs are loaded, and how long each took
SELECT zip_name, n_documents, n_parsed, n_figure_rows, seconds, is_complete, loaded_at
FROM dbo.load_log
ORDER BY loaded_at;

-- 2. How many filings per made-up month
SELECT FORMAT(made_up_date, 'yyyy-MM') AS made_up_month, COUNT(*) AS filings
FROM dbo.filings
GROUP BY FORMAT(made_up_date, 'yyyy-MM')
ORDER BY made_up_month;

-- 3. Everything for one company (change the number)
DECLARE @company CHAR(8) = '00009918';
SELECT f.company_number, f.company_name, f.made_up_date, fg.period_role, fg.period_end,
       fg.cash, fg.current_assets, fg.creditors_within_one_year,
       fg.net_current_assets, fg.net_assets
FROM dbo.filings AS f
JOIN dbo.figures AS fg ON fg.filing_id = f.filing_id
WHERE f.company_number = @company
ORDER BY fg.period_end;

-- 4. How often each figure is present in current-year rows
SELECT COUNT(*)                         AS rows_total,
       COUNT(cash)                      AS has_cash,
       COUNT(current_assets)            AS has_current_assets,
       COUNT(net_current_assets)        AS has_net_current_assets,
       COUNT(creditors_within_one_year) AS has_creditors_within_one_year,
       COUNT(net_assets)                AS has_net_assets
FROM dbo.figures
WHERE period_role = 'current';

-- 5. Mix of accounting standards
SELECT accounting_standard, COUNT(*) AS filings
FROM dbo.filings
GROUP BY accounting_standard
ORDER BY filings DESC;

-- 6. Documents that failed to parse
SELECT TOP 50 source_zip, document_name, parse_error
FROM dbo.filings
WHERE parse_ok = 0;