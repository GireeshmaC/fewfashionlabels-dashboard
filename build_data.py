"""Turn the downloaded files into data.js, which index.html reads.

Run:  python build_data.py
Needs raw/cpi.csv, raw/spending.csv, raw/real_growth.csv, raw/shows.csv
Optional: raw/original.csv (looks per house), raw/transactions_train.csv (H&M)
"""
import json
from pathlib import Path
import pandas as pd

RAW, DATA = Path("raw"), Path("data")
FIRST_YEAR, LAST_YEAR = 2010, 2025
YEARS = list(range(FIRST_YEAR, LAST_YEAR + 1))

# Vogue Runway spelling -> tier. Add a house here to add a row to the chart.
HOUSES = {
    "LOUIS VUITTON": "Luxury", "CHRISTIAN DIOR": "Luxury", "GUCCI": "Luxury",
    "SAINT LAURENT": "Luxury", "HERMÈS": "Luxury", "RALPH LAUREN": "Luxury",
    "COACH": "Mid-range", "TORY BURCH": "Mid-range", "TOMMY HILFIGER": "Mid-range",
    "J.CREW": "Mid-range", "BANANA REPUBLIC": "Mid-range",
}


def fred(name):
    """A FRED CSV has a date column and one value column."""
    df = pd.read_csv(RAW / name)
    df.columns = ["date", "value"]
    df["year"] = pd.to_datetime(df["date"]).dt.year
    values = df.dropna().set_index("year")["value"]
    return [round(float(values[y]), 3) if y in values.index else None for y in YEARS]


def revenue():
    df = pd.read_csv(DATA / "revenue.csv")
    out = []
    for name, g in df.groupby("company", sort=False):
        values = g.set_index("year")["revenue_bn"]
        out.append({
            "name": name, "tier": g["tier"].iloc[0], "currency": g["currency"].iloc[0],
            "values": [float(values[y]) if y in values.index else None for y in YEARS],
        })
    return out


def runway(name):
    """Rows per house and season year: collections in shows.csv, looks in original.csv."""
    df = pd.read_csv(RAW / name, usecols=["designer", "show"])
    df = df[df["designer"].isin(HOUSES)].copy()
    df["year"] = df["show"].str.extract(r"\b((?:19|20)\d{2})\b", expand=False).astype(float)
    counts = df.groupby(["designer", "year"]).size()
    return [{"name": h.title(), "tier": t,
             "values": [int(counts.get((h, y), 0)) for y in YEARS]}
            for h, t in HOUSES.items()]


def hm():
    """New H&M articles per month, using an article's first sale as its launch date."""
    first, price_sum, price_n = {}, {}, {}
    cols = ["t_dat", "article_id", "price"]
    for chunk in pd.read_csv(RAW / "transactions_train.csv", usecols=cols, chunksize=2_000_000):
        for article, day in chunk.groupby("article_id")["t_dat"].min().items():
            if article not in first or day < first[article]:
                first[article] = day
        by_month = chunk.groupby(chunk["t_dat"].str[:7])["price"].agg(["sum", "count"])
        for month, row in by_month.iterrows():
            price_sum[month] = price_sum.get(month, 0) + row["sum"]
            price_n[month] = price_n.get(month, 0) + row["count"]
    launches = pd.Series(first).str[:7].value_counts().sort_index()
    # Everything already on sale looks "new" when the file starts, so drop 3 months.
    months = sorted(price_n)[3:]
    prices = [price_sum[m] / price_n[m] for m in months]
    return {"months": months, "launches": [int(launches.get(m, 0)) for m in months],
            "price": [round(100 * p / prices[0], 1) for p in prices]}


data = {
    "years": YEARS,
    "revenue": revenue(),
    "drivers": pd.read_csv(DATA / "drivers.csv").to_dict("records"),
    "cpi": fred("cpi.csv"),
    "spending": fred("spending.csv"),
    "realGrowth": fred("real_growth.csv"),
    "collections": runway("shows.csv"),
}
if (RAW / "original.csv").exists():
    data["looks"] = runway("original.csv")
if (RAW / "transactions_train.csv").exists():
    data["hm"] = hm()

Path("data.js").write_text(
    "window.FASHION = " + json.dumps(data, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
print("data.js written:", ", ".join(data))
