"""Thông báo ngừng ghi trực tiếp vào schema app từ dbt marts.

Theo quyết định kiến trúc: đường Python (`etl/`) là luồng ETL chính ghi vào `raw.*` và `app.*`;
`dbt/` chỉ dùng để kiểm thử (`dbt test`) và báo cáo độ phủ (`dbt build` trên `dbt_staging`/`dbt_marts`).
"""
import sys


def main() -> int:
    print(
        "[INFO] ingestion/publish.py đã tắt chức năng ghi vào schema app. "
        "Vui lòng dùng đường Python ETL (`./run_pipeline.sh` hoặc `python3 -m etl.cli`)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
