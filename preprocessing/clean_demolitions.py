"""
Clean demolition data
"""
import pandas as pd
from pathlib import Path
import hashlib

ROOT = Path(__file__).resolve().parents[1]

INPUT = ROOT / "data/raw/demolition-data.xlsx"
OUTPUT = ROOT / "data/cleaned"

OUTPUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(INPUT)

print("Original shape:", df.shape)

df = df.rename(columns={
    "Date_of_Incident": "event_date",
    "Governorate": "governorate",
    "GPS_Coordinates": "gps_coordinates",
    "Total_Structures": "structures_count",
    "Total_Displaced": "displaced_count",
    "Men_Displaced": "men_displaced",
    "Women_Displaced": "women_displaced",
    "Children_Displaced": "children_displaced",
    "Incident_Description": "description"
})

df["event_date"] = pd.to_datetime(
    df["event_date"], errors="raise"
).dt.strftime("%Y-%m-%d")

text_columns = [
    "governorate",
    "gps_coordinates",
    "description"
]

for col in text_columns:
    df[col] = df[col].astype("string").str.strip()
    df[col] = df[col].replace("", pd.NA)

numeric_columns = [
    "structures_count",
    "displaced_count",
    "men_displaced",
    "women_displaced",
    "children_displaced"
]

for col in numeric_columns:
    values = pd.to_numeric(df[col], errors="raise")

    if values.isna().any() or (values < 0).any():
        raise ValueError(f"Invalid values in {col}")

    if (values % 1 != 0).any():
        raise ValueError(f"Non-integer values in {col}")

    df[col] = values.astype("int64")

if df[["event_date", "governorate"]].isna().any().any():
    raise ValueError("Missing date or governorate")

valid = df["displaced_count"] == (
    df["men_displaced"]
    + df["women_displaced"]
    + df["children_displaced"]
)

if not valid.all():
    raise ValueError("Inconsistent displacement counts")

df = df.drop_duplicates().copy()

df["incident_id"] = df.apply(
    lambda row: "DEM-" + hashlib.sha256(
        row.to_json().encode("utf-8")
    ).hexdigest(),
    axis=1
)

df["source"] = "ocha_via_savealmak"

df = df[[
    "incident_id",
    "source",
    "event_date",
    "governorate",
    "gps_coordinates",
    "structures_count",
    "displaced_count",
    "men_displaced",
    "women_displaced",
    "children_displaced",
    "description"
]]

df = df.sort_values("event_date").reset_index(drop=True)

df.to_csv(
    OUTPUT / "demolitions_clean.csv",
    index=False,
    encoding="utf-8"
)

df.to_json(
    OUTPUT / "demolitions_clean.jsonl",
    orient="records",
    lines=True,
    force_ascii=False
)

print("\nCleaning completed successfully!")
print("Clean shape:", df.shape)
print("Total structures:", df["structures_count"].sum())
print("Total displaced:", df["displaced_count"].sum())
print("Missing GPS:", df["gps_coordinates"].isna().sum())
print("Missing descriptions:", df["description"].isna().sum())

print("\nMissing values:")
print(df.isna().sum())
