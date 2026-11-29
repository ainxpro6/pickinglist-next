import pandas as pd

REQUIRED_COLUMNS = ["Nama produk", "Nama varian", "SKU", "Total Kuantitas"]


def clean_data(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = df.columns.astype(str).str.strip()

    # Case-insensitive column lookup while preserving canonical names
    lower_to_actual = {col.lower(): col for col in df.columns}
    missing = [col for col in REQUIRED_COLUMNS if col.lower() not in lower_to_actual]
    if missing:
        raise ValueError(
            f"Format Excel tidak sesuai. Kolom tidak ditemukan: {', '.join(missing)}"
        )

    rename_map = {lower_to_actual[col.lower()]: col for col in REQUIRED_COLUMNS}
    df_filtered = df[[lower_to_actual[col.lower()] for col in REQUIRED_COLUMNS]].rename(columns=rename_map)

    for text_col in ["Nama produk", "Nama varian", "SKU"]:
        df_filtered[text_col] = df_filtered[text_col].fillna("").astype(str).str.strip()

    df_filtered["Total Kuantitas"] = (
        pd.to_numeric(df_filtered["Total Kuantitas"], errors="coerce")
        .fillna(0)
        .astype(int)
    )

    df_unique = df_filtered.drop_duplicates()
    df_unique = df_unique.rename(columns={"Total Kuantitas": "Qty"})
    df_sorted = df_unique.sort_values(by="Qty", ascending=False)
    return df_sorted


def main(file_obj):
    df = pd.read_excel(file_obj)
    cleaned_df = clean_data(df)
    return cleaned_df.to_dict("records")
