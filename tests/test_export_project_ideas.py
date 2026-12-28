import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import export_project_ideas as exporter

AWKWARD = 'braces {x}, quotes """ and accents é'


def test_rust_starter_prints_braces_and_unicode_literally():
    code = exporter.starter_code("t", "rust", AWKWARD)
    assert 'println!("{}", "TODO: implement braces {x}, quotes \\"\\"\\" and accents é");' in code


def test_python_starter_with_quotes_in_title_compiles():
    ast.parse(exporter.starter_code(AWKWARD, "python", AWKWARD))


def test_json_quoted_languages_keep_unicode():
    for language in ("javascript", "typescript", "go"):
        assert "é" in exporter.starter_code("t", language, AWKWARD)


def test_output_inside_source_is_not_reimported(tmp_path):
    output = (tmp_path / "out").resolve()
    output.mkdir()
    (output / "README.md").write_text("# generated", encoding="utf-8")
    (tmp_path / "idea.md").write_text("# idea", encoding="utf-8")
    assert [p.name for p in exporter.iter_markdown_files(tmp_path, output)] == ["idea.md"]


def test_overwrite_keeps_same_titled_ideas_separate(tmp_path):
    output = tmp_path / "out"
    written = set()
    results = []
    for name in ("one.md", "two.md"):
        source = tmp_path / name
        source.write_text("# Same", encoding="utf-8")
        results.append(exporter.export_idea(source, output, True, written))
    assert results[0] != results[1]
