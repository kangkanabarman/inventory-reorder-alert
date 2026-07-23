# Stock Restock Checker

Morning warehouse job: read `stock.csv`, compare each item’s quantity to its
reorder threshold, and produce a clear restock report.

## Run

```bash
python3 restock_checker.py
```

Optional paths:

```bash
python3 restock_checker.py -i stock.csv -o restock_report.csv
```

## Outputs

- Console report with Critical / Low priority
- Simulated email alert (subject + body)
- `restock_report.csv` for the flagged items

## Sample data

`stock.csv` includes healthy items, low stock, zero stock, a missing quantity,
and a malformed row so edge-case handling is easy to demo.
