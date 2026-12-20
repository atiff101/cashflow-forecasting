These tests use real Companies House filings, compared with numbers read by eye
from the accounts.

To add one:

1. Copy a filing out of a monthly ZIP into this folder (keep its file name).
2. Open it in your browser and find the balance sheet.
3. Add one line per number to `expected.csv`:
   `file,period_end,field,expected`
   - `field` is a column of the `figures` table, e.g. `cash`, `net_current_assets`
   - `period_end` is the balance sheet date, `YYYY-MM-DD`
   - `expected` is the number as shown, without commas; brackets mean negative,
     so `(1,500)` for net current liabilities is `-1500`
4. Run `pytest tests/test_real_filings.py -v`.

Two are already here, checked against the printed balance sheets on 17 Dec 2026:

- `Prod224_2608_13728924_20251130.html` Dazzyl's UK Ltd: small company,
  abridged FRS 102 accounts, full balance sheet for both years
- `Prod224_2608_13714036_20231231.html` North Star Holdings Group Ltd: filed on
  the Companies House web form, 13-month periods, most lines shown as 0

Add about eight more, with different shapes: a micro-entity, a small
company with full accounts, one with net liabilities, a dormant company, a CIC,
one from 2017 in the old format.

Companies House accounts data is public under the Open Government Licence, so
it's fine to keep these files in the repository.
