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

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT_FILE = PROJECT_ROOT / "backend" / "text_files" / "HostelCRM_import_data.xlsx"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "backend" / "text_files" / "json_out"


def _safe_sheet_filename(sheet_name: str) -> str:
    """Return a filename that is valid on Windows while keeping the sheet name."""
    invalid_chars = '<>:"/\\|?*'
    return "".join("_" if char in invalid_chars else char for char in sheet_name).strip() or "sheet"


def parse_excel_to_json(excel_path=DEFAULT_INPUT_FILE, output_dir=DEFAULT_OUTPUT_DIR):
    excel_path = Path(excel_path)
    output_dir = Path(output_dir)
    if not excel_path.exists():
        raise FileNotFoundError(f"Файл Excel не найден: {excel_path}")
    output_dir.mkdir(parents=True, exist_ok=True)

    with pd.ExcelFile(excel_path, engine="openpyxl") as excel:
        sheet_names = excel.sheet_names
        for sheet_name in sheet_names:
            df = pd.read_excel(excel, sheet_name=sheet_name)
            df.columns = [str(col).strip() for col in df.columns]
            df = df.dropna(how="all")

            # Преобразуем даты в ISO-строки, NaN/NaT — в null.
            records = [
                {col: serialize_value(val) for col, val in row.items()}
                for row in df.to_dict(orient="records")
            ]
            out_file = output_dir / f"{_safe_sheet_filename(sheet_name)}.json"
            with out_file.open("w", encoding="utf-8") as output:
                json.dump(records, output, ensure_ascii=False, indent=4)
            print(f"Лист «{sheet_name}»: {len(records)} строк -> {out_file}")


if __name__ == "__main__":
    parse_excel_to_json()




