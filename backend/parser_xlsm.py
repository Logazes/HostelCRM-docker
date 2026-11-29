import pandas as pd
from pathlib import Path
import json
from datetime import datetime, date


def serialize_value(val):
    if pd.isna(val):
        return None
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    return val

def parse_excel_to_json(excel_path: str, output_dir: str = "json_out"):
    with pd.ExcelFile(excel_path, engine="openpyxl") as excel:
        sheet_names = excel.sheet_names

    for sheet_name in sheet_names:
        df = pd.read_excel(excel_path, sheet_name=sheet_name)
        df.columns = [str(col).strip() for col in df.columns]
        df = df.dropna(how="all")

        # Преобразуем каждую ячейку: даты -> ISO-строки, NaN/NaT -> None
        records = [
            {col: serialize_value(val) for col, val in row.items()}
            for row in df.to_dict(orient="records")
        ]
        out_file = Path(output_dir) / f"{sheet_name}.json"
        with out_file.open("w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=4)


if __name__ == "__main__":
    parse_excel_to_json("text_files/book_for_project.xlsx", "text_files")




