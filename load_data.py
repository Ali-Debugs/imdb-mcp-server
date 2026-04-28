import sys
import glob
import sqlite3
from pathlib import Path

import pandas as pd

DB_PATH = Path(__file__).parent / "imdb.db"


def main() -> None:
    if DB_PATH.exists():
        print("Database already exists, skipping.")
        return

    csv_files = glob.glob(str(Path(__file__).parent / "imdb_top_1000*.csv"))
    if not csv_files:
        print(
            "No IMDb CSV found.\n"
            "Please download the dataset from:\n"
            "https://www.kaggle.com/datasets/harshitshankhdhar/imdb-dataset-of-top-1000-movies-and-tv-shows\n"
            "\nSave the CSV file in this folder, then run: python load_data.py"
        )
        sys.exit(1)

    csv_path = csv_files[0]
    df = pd.read_csv(csv_path)

    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]

    rename_map = {
        "series_title": "title",
        "released_year": "year",
        "imdb_rating": "rating",
        "no_of_votes": "votes",
    }
    df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})

    df["rating"] = pd.to_numeric(df["rating"], errors="coerce")
    df["year"] = pd.to_numeric(df["year"], errors="coerce")

    if "gross" in df.columns:
        df["gross"] = (
            df["gross"].astype(str).str.replace(",", "", regex=False)
        )
        df["gross"] = pd.to_numeric(df["gross"], errors="coerce")

    df = df[df["title"].notna()]

    conn = sqlite3.connect(DB_PATH)
    df.to_sql("movies", conn, if_exists="replace", index=False)
    conn.close()

    print(f"Loaded {len(df)} movies into imdb.db successfully.")


if __name__ == "__main__":
    main()
