import json
from pathlib import Path
from tempfile import TemporaryDirectory

from etl.config import ETLConfig
from etl.pipeline import export_documents


def test_export_only_writes_utf8_provenance_without_database(tmp_path):
    source = tmp_path / "nguon-kiem-thu.txt"
    source.write_text(
        "CHƯƠNG I\nĐoạn văn kiểm thử có dấu tiếng Việt: Hà Nội và ký tự đặc biệt.\n",
        encoding="utf-8",
    )
    export_dir = tmp_path / "export"
    config = ETLConfig(
        project_root=Path(__file__).resolve().parents[2],
        pdf_dir=tmp_path,
        db_url="postgresql://export-only/export-only",
        output_dir=tmp_path,
    )

    summary = export_documents(config, single_file=source, export_dir=export_dir)

    output = export_dir / "nguon-kiem-thu.json"
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert summary["total"] == 1
    assert payload["metadata"]["file_name"] == "nguon-kiem-thu.txt"
    assert payload["pages"][0]["file_page"] == 1
    assert "Hà Nội" in payload["pages"][0]["body"]
    assert "Hà Nội" in output.read_text(encoding="utf-8")


def test_export_refuses_overwrite():
    with TemporaryDirectory() as temp:
        root = Path(temp)
        source = root / "nguon.txt"
        source.write_text("Nội dung kiểm thử.", encoding="utf-8")
        export_dir = root / "export"
        export_dir.mkdir()
        (export_dir / "nguon.json").write_text("{}", encoding="utf-8")
        config = ETLConfig(
            project_root=Path(__file__).resolve().parents[2],
            pdf_dir=root,
            db_url="postgresql://export-only/export-only",
            output_dir=root,
        )

        try:
            export_documents(config, single_file=source, export_dir=export_dir)
        except FileExistsError:
            pass
        else:
            raise AssertionError("Export must not overwrite existing output.")
