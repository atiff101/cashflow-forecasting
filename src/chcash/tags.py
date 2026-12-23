"""Which XBRL tags feed each field in the database.

Companies House filings use two families of tag names:

* the FRC taxonomies (2014 onwards), used by almost all filings since 2016
* the older UK GAAP 2009 taxonomy, used by about 42% of filings in 2017

The same figure can therefore appear under different names. Each field below
lists the tags to try, in order. The first one found in a filing is used.

Each tag also has a dimension rule. A "dimension" is extra context attached to
a figure, for example "Creditors" with the member "WithinOneYear". Most fields
want the plain total, with no dimension at all (UNDIM). Creditors are split
into within / after one year using one of two dimensions, so those fields
accept either dimension (CURRENT / NONCURRENT).

These names were checked against 1,500 random filings from the August 2026 and
September 2017 monthly files (17 Dec 2026).
"""

# Dimension rules
UNDIM = "undimensioned"              # no dimension at all
CURRENT = "current"                  # due within one year
NONCURRENT = "noncurrent"            # due after one year
UNDIM_OR_CURRENT = "undim_or_current"

# Dimension members that mean "due within one year" / "due after one year".
# Filings use either dimension, or both together.
CURRENT_MEMBERS = {
    ("MaturitiesOrExpirationPeriodsDimension", "WithinOneYear"),
    ("FinancialInstrumentCurrentNon-currentDimension", "CurrentFinancialInstruments"),
}
NONCURRENT_MEMBERS = {
    ("MaturitiesOrExpirationPeriodsDimension", "AfterOneYear"),
    ("FinancialInstrumentCurrentNon-currentDimension", "Non-currentFinancialInstruments"),
}

# field name in the database -> list of (tag local name, dimension rule), in priority order
FIELD_TAGS = {
    # ---- balance sheet ----
    "cash": [("CashBankOnHand", UNDIM), ("CashBankInHand", UNDIM)],
    "debtors": [("Debtors", UNDIM), ("Debtors", CURRENT)],
    "stocks": [("TotalInventories", UNDIM), ("StocksInventory", UNDIM), ("Stocks", UNDIM)],
    "current_assets": [("CurrentAssets", UNDIM)],
    "prepayments_not_in_current_assets": [
        ("PrepaymentsAccruedIncomeNotExpressedWithinCurrentAssetSubtotal", UNDIM)],
    "share_capital_unpaid": [("CalledUpShareCapitalNotPaidNotExpressedAsCurrentAsset", UNDIM)],
    "fixed_assets": [("FixedAssets", UNDIM)],
    "creditors_within_one_year": [("Creditors", CURRENT), ("CreditorsDueWithinOneYear", UNDIM)],
    "creditors_after_one_year": [("Creditors", NONCURRENT), ("CreditorsDueAfterOneYear", UNDIM)],
    # "Creditors" with no dimension: the split is unknown, so keep it separate.
    "creditors_unsplit": [("Creditors", UNDIM)],
    "accruals_not_in_creditors": [("AccruedLiabilitiesNotExpressedWithinCreditorsSubtotal", UNDIM)],
    "net_current_assets": [("NetCurrentAssetsLiabilities", UNDIM)],
    "total_assets_less_current_liabilities": [("TotalAssetsLessCurrentLiabilities", UNDIM)],
    "provisions": [
        ("ProvisionsForLiabilitiesBalanceSheetSubtotal", UNDIM),
        ("ProvisionsForLiabilitiesCharges", UNDIM),
        ("TaxationIncludingDeferredTaxationBalanceSheetSubtotal", UNDIM),
    ],
    "net_assets": [
        ("NetAssetsLiabilities", UNDIM),
        ("NetAssetsLiabilitiesIncludingPensionAssetLiability", UNDIM),
    ],
    "equity": [("Equity", UNDIM), ("ShareholderFunds", UNDIM)],
    # ---- profit and loss (only ~2-5% of small companies publish these) ----
    "turnover": [("TurnoverRevenue", UNDIM), ("TurnoverGrossOperatingRevenue", UNDIM)],
    "profit_loss": [("ProfitLoss", UNDIM), ("ProfitLossForPeriod", UNDIM)],
    # ---- other ----
    "employees": [("AverageNumberEmployeesDuringPeriod", UNDIM)],
}

# Fields that describe the balance sheet. A period needs at least one of these
# to count as a real balance sheet date (rather than, say, the start date of an
# equity reconciliation).
BALANCE_SHEET_FIELDS = [
    "cash", "debtors", "stocks", "current_assets", "fixed_assets",
    "creditors_within_one_year", "creditors_after_one_year", "creditors_unsplit",
    "net_current_assets", "total_assets_less_current_liabilities",
    "provisions", "net_assets", "equity",
]
FIGURE_FIELDS = list(FIELD_TAGS)
FIXED_ASSET_PARTS = ["PropertyPlantEquipment", "IntangibleAssets",
                     "InvestmentsFixedAssets", "InvestmentProperty"]

# Text facts kept about each filing: tag local name -> column name
TEXT_TAGS = {
    "EntityCurrentLegalOrRegisteredName": "company_name",
    "NameProductionSoftware": "software",
}

# Dimension members that describe the filing: dimension -> column name
FILING_DIMENSIONS = {
    "AccountingStandardsDimension": "accounting_standard",   # Micro-entities, SmallEntities, FRS102, ...
    "AccountsTypeDimension": "accounts_type",                # FullAccounts, FilletedAccounts, AbridgedAccounts
    "AccountsStatusDimension": "audit_status",               # AuditExempt-NoAccountantsReport, Audited, ...
    "LegalFormEntityDimension": "legal_form",                # PrivateLimitedCompanyLtd, LLP, ...
}


def dims_match(dims, rule):
    """Return True if a fact's dimensions (a frozenset of (dimension, member)) fit the rule."""
    if rule == UNDIM:
        return not dims
    if rule == CURRENT:
        return bool(dims) and dims <= CURRENT_MEMBERS
    if rule == NONCURRENT:
        return bool(dims) and dims <= NONCURRENT_MEMBERS
    if rule == UNDIM_OR_CURRENT:
        return not dims or dims <= CURRENT_MEMBERS
    raise ValueError(f"unknown dimension rule: {rule}")