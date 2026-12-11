"""Generate a synthetic affiliate-network export (seeded, so it is repeatable).

Writes two files next to this script:
    affiliate_network_report.csv  one row per partner per day (what an affiliate network export looks like)
    partner_terms.csv             contract terms per partner (commission rate, fixed fee, cookie window)

All names are fictional. No person-level data: the export is already aggregated per partner per day.
Planted patterns, so the pipeline has something to find:
    P09 TechDeals Forum    high order reversals and commission paid above contract rate
    P06 CampusBuzz Network conversion rate far above every other partner (possible cookie stuffing)
    P10 NightOwl Traffic   click spike on 18-20 Nov with no matching orders (possible bot traffic)
    P05 PriceCompare Hub   revenue falling in the last week
    P02 DealDhamaka Coupons mostly existing customers (last-click coupon capture)
"""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
random.seed(20261211)

# id, name, type, daily clicks, conversion rate, average order value (INR), reversal rate,
# new-customer share, contract commission rate, actual commission rate, fixed monthly fee (INR), cookie days
PARTNERS = [
    ("P01", "SaveMore Cashback", "cashback", 2600, 0.034, 820, 0.07, 0.30, 0.08, 0.08, 25000, 30),
    ("P02", "DealDhamaka Coupons", "coupon", 3100, 0.041, 760, 0.06, 0.12, 0.06, 0.06, 0, 7),
    ("P03", "SnackStories Blog", "content", 900, 0.028, 980, 0.03, 0.64, 0.10, 0.10, 0, 30),
    ("P04", "FitFoodie Creator", "influencer", 1400, 0.022, 1120, 0.04, 0.71, 0.12, 0.12, 40000, 14),
    ("P05", "PriceCompare Hub", "comparison", 1800, 0.026, 890, 0.05, 0.38, 0.07, 0.07, 15000, 30),
    ("P06", "CampusBuzz Network", "sub_network", 700, 0.118, 640, 0.09, 0.22, 0.08, 0.08, 0, 30),
    ("P07", "MomsKitchen Creator", "influencer", 1100, 0.025, 1240, 0.03, 0.68, 0.12, 0.12, 30000, 14),
    ("P08", "LoyaltyPoints Club", "loyalty", 1500, 0.031, 870, 0.05, 0.18, 0.07, 0.07, 20000, 30),
    ("P09", "TechDeals Forum", "coupon", 1300, 0.036, 710, 0.27, 0.15, 0.06, 0.085, 0, 7),
    ("P10", "NightOwl Traffic", "sub_network", 1000, 0.012, 690, 0.12, 0.25, 0.07, 0.07, 0, 30),
]

START = date(2026, 11, 1)
DAYS = 30


def day_factor(d: date) -> float:
    f = 1.0 + (0.18 if d.weekday() >= 5 else 0.0)          # weekends
    if date(2026, 11, 8) <= d <= date(2026, 11, 12):        # festive sale week
        f *= 1.45
    return f


def main() -> None:
    report = []
    for pid, name, ptype, clicks0, cr, aov, rev_rate, new_share, _contract, actual_rate, _fee, _cookie in PARTNERS:
        for i in range(DAYS):
            d = START + timedelta(days=i)
            f = day_factor(d) * random.uniform(0.85, 1.15)
            clicks = int(clicks0 * f)
            day_cr = cr * random.uniform(0.85, 1.15)
            if pid == "P05" and i >= 23:                      # declining comparison partner
                clicks = int(clicks * 0.55)
            if pid == "P10" and 17 <= i <= 19:                # bot spike: clicks up, orders flat
                orders = int(clicks * day_cr)
                clicks *= 6
            else:
                orders = int(clicks * day_cr)
            gross = round(orders * aov * random.uniform(0.9, 1.1), 2)
            reversed_orders = int(round(orders * rev_rate * random.uniform(0.7, 1.3)))
            reversed_orders = min(reversed_orders, orders)
            reversed_rev = round(gross * (reversed_orders / orders), 2) if orders else 0.0
            approved_rev = round(gross - reversed_rev, 2)
            commission = round(approved_rev * actual_rate, 2)
            new_orders = int(round((orders - reversed_orders) * new_share * random.uniform(0.85, 1.15)))
            report.append({
                "date": d.isoformat(), "partner_id": pid, "partner_name": name, "partner_type": ptype,
                "clicks": clicks, "orders": orders, "gross_revenue_inr": gross,
                "reversed_orders": reversed_orders, "reversed_revenue_inr": reversed_rev,
                "approved_revenue_inr": approved_rev, "commission_inr": commission,
                "new_customer_orders": new_orders,
            })
    with (HERE / "affiliate_network_report.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(report[0]))
        w.writeheader()
        w.writerows(report)
    with (HERE / "partner_terms.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["partner_id", "partner_name", "partner_type", "contract_commission_rate", "fixed_fee_inr",
                    "cookie_window_days"])
        for p in PARTNERS:
            w.writerow([p[0], p[1], p[2], p[8], p[10], p[11]])
    print(f"Wrote {len(report)} report rows and {len(PARTNERS)} partner terms to {HERE}")


if __name__ == "__main__":
    main()
