"""Clean IDMC records while retaining source roles and location uncertainty."""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "data/raw/idmc-events.csv"
OUTPUT = ROOT / "data/cleaned"
OUTPUT.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(INPUT, dtype={"id": "string", "event_id": "string"})
print("Original shape:", df.shape)

columns = {
    "id": "source_id",
    "event_id": "event_id",
    "event_name": "event_name",
    "displacement_date": "event_date",
    "displacement_start_date": "start_date",
    "displacement_end_date": "end_date",
    "role": "role",
    "qualifier": "qualifier",
    "figure": "displacement_figure",
    "displacement_type": "displacement_type",
    "combined_type": "combined_type",
    "locations_name": "location_names",
    "locations_accuracy": "location_accuracy",
    "locations_type": "location_type",
    "latitude": "latitude",
    "longitude": "longitude",
    "description": "description",
    "sources": "source_names",
}
df = df[list(columns)].rename(columns=columns).copy()

for col in df.select_dtypes(include=["object", "string"]).columns:
    df[col] = df[col].astype("string").str.strip().replace("", pd.NA)

for col in ["event_date", "start_date", "end_date"]:
    df[col] = pd.to_datetime(df[col], errors="raise").dt.strftime("%Y-%m-%d")

required = ["source_id", "event_id", "event_date", "start_date", "end_date",
            "role", "displacement_figure", "location_names"]
if df[required].isna().any().any():
    raise ValueError("Missing required fields")
if df["source_id"].duplicated().any():
    raise ValueError("Duplicate IDMC record IDs")
if not df["role"].isin(["Recommended figure", "Triangulation"]).all():
    raise ValueError("Unexpected IDMC role")
if (df["start_date"] > df["end_date"]).any():
    raise ValueError("Invalid displacement date range")

figures = pd.to_numeric(df["displacement_figure"], errors="raise")
if figures.isna().any() or (figures < 0).any() or (figures % 1 != 0).any():
    raise ValueError("Invalid displacement figures")
df["displacement_figure"] = figures.astype("int64")

for col, limit in [("latitude", 90), ("longitude", 180)]:
    values = pd.to_numeric(df[col], errors="raise")
    if (values.abs() > limit).any():
        raise ValueError(f"Invalid coordinates: {col}")
    df[col] = values

df["has_camp_mention"] = df["location_names"].str.contains(
    r"\bcamp\b", case=False, regex=True, na=False
)
df["is_target_camp"] = df["location_names"].str.contains(
    r"\b(?:Jenin|Tulkarm|Nur Shams)\s+(?:Refugee\s+)?Camp\b",
    case=False, regex=True, na=False
)
df["is_recommended"] = df["role"].eq("Recommended figure")

df.insert(0, "incident_id", "IDMC-" + df["source_id"])
df.insert(1, "source", "idmc")
df = df.sort_values(["event_date", "source_id"]).reset_index(drop=True)

df.to_csv(OUTPUT / "idmc_clean.csv", index=False, encoding="utf-8")
df.to_json(OUTPUT / "idmc_clean.jsonl", orient="records", lines=True, force_ascii=False)

print("\nCleaning completed successfully!")
print("Clean shape:", df.shape)
print("\nRecords by role:")
print(df["role"].value_counts())
print("Records mentioning camps:", df["has_camp_mention"].sum())
print("Records mentioning target camps:", df["is_target_camp"].sum())
print("\nMissing values:")
print(df.isna().sum())
