from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_batch_file_uses_crlf_for_github_source_archives() -> None:
    content = (PROJECT_ROOT / "iniciar_webcash.bat").read_bytes()
    assert b"\r\n" in content
    assert b"\n" not in content.replace(b"\r\n", b"")


def test_gitattributes_preserves_batch_blob_line_endings() -> None:
    attributes = (PROJECT_ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "*.bat binary" in attributes
