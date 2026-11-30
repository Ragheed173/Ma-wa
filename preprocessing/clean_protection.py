
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

INPUT = ROOT / "data/raw/protection-data.xlsx"
OUTPUT = ROOT / "data/cleaned"

OUTPUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(INPUT)

print("Original shape:", df.shape)

df = df[[
    "SiND ID",
    "Date",
    "Admin 1",
    "Camp Name",
    "Protection Event Context",
    "Number of Attacks on Camps Reporting Destruction",
    "Number of Attacks on Camps Reporting Damaged"
]].rename(columns={
    "SiND ID": "source_id",
    "Date": "event_date",
    "Admin 1": "region",
    "Camp Name": "camp_name",
    "Protection Event Context": "event_context",
    "Number of Attacks on Camps Reporting Destruction":
        "destruction_reports",
    "Number of Attacks on Camps Reporting Damaged":
        "damage_reports"
})

text_columns = [
    "region",
    "camp_name",
    "event_context"
]

for col in text_columns:
    df[col] = df[col].astype("string").str.strip()
    df[col] = df[col].replace("", pd.NA)

df = df[df["region"].isin([
    "West Bank",
    "East Jerusalem"
])].copy()

print("After region filtering:", df.shape)

df["event_date"] = pd.to_datetime(
    df["event_date"],
    errors="raise"
).dt.strftime("%Y-%m-%d")

numeric_columns = [
    "destruction_reports",
    "damage_reports"
]

for col in numeric_columns:
    values = pd.to_numeric(df[col], errors="raise")

    print(f"Negative values in {col}:", (values < 0).sum())

    values = values.mask(values < 0, pd.NA)

    df[col] = values.astype("Int64")

required_columns = [
    "source_id",
    "event_date",
    "region"
]

if df[required_columns].isna().any().any():
    raise ValueError("Missing required fields")

df["source_id"] = df["source_id"].astype("string").str.strip()

if df["source_id"].duplicated().any():
    raise ValueError("Duplicate source IDs detected")

target_camps = [
    "Jenin Camp",
    "Tulkarm Camp",
    "Nur Shams Camp"
]

df["is_target_camp"] = df["camp_name"].isin(target_camps)

df["incident_id"] = "PRO-" + df["source_id"]

df["source"] = "insecurity_insight"

df = df[[
    "incident_id",
    "source",
    "source_id",
    "event_date",
    "region",
    "camp_name",
    "event_context",
    "destruction_reports",
    "damage_reports",
    "is_target_camp"
]]

df = df.sort_values("event_date").reset_index(drop=True)

df.to_csv(
    OUTPUT / "protection_clean.csv",
    index=False,
    encoding="utf-8"
)

df.to_json(
    OUTPUT / "protection_clean.jsonl",
    orient="records",
    lines=True,
    force_ascii=False
)

print("\nCleaning completed successfully!")
print("Clean shape:", df.shape)

print("\nRecords by region:")
print(df["region"].value_counts())

print("\nTarget camp records:")
target_df = df[df["is_target_camp"]]

print(target_df["camp_name"].value_counts())

print("\nTotal target camp records:", len(target_df))

print("\nTarget camps summary:")
print(
    target_df.groupby("camp_name")[
        ["destruction_reports", "damage_reports"]
    ].sum()
)

print("\nMissing values:")
print(df.isna().sum())
