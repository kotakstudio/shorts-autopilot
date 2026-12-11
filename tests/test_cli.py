import os
import pytest
from shorts_autopilot import cli


def setup(tmp_path, title="My Short"):
    cfgp = tmp_path / "config.yaml"
    cfgp.write_text("secrets_dir: %s\ntimezone: America/New_York\naccounts:\n  main: {}\n" % (tmp_path / "s"), encoding="utf-8")
    v = tmp_path / "vid"
    v.mkdir()
    (v / "a.mp4").write_bytes(b"x")
    (v / "meta.yaml").write_text(f"title: '{title}'\npublish_date: 2030-01-05\n", encoding="utf-8")
    return str(cfgp), str(v)


def test_help_lists_lite_commands(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    out = capsys.readouterr().out
    for c in ("login", "upload", "queue"):
        assert c in out


def test_upload_dry_run_prints_summary(tmp_path, capsys):
    c, v = setup(tmp_path)
    assert cli.main(["--config", c, "upload", v, "--account", "main", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "My Short" in out and "2030-01-05T19:00:00-05:00" in out and "main" in out and "dry run" in out.lower()


def test_errors_exit_code_2_without_traceback(tmp_path, capsys):
    c, v = setup(tmp_path, title="a <b>")
    assert cli.main(["--config", c, "upload", v, "--account", "main", "--dry-run"]) == 2
    err = capsys.readouterr().err
    assert "Traceback" not in err and "<" in err and len(err.strip().splitlines()) == 1


def test_missing_config_is_clean_error(tmp_path, capsys):
    assert cli.main(["--config", str(tmp_path / "nope.yaml"), "upload", "x", "--account", "main", "--dry-run"]) == 2
    assert "config.example.yaml" in capsys.readouterr().err


def test_upload_without_yes_asks_and_aborts(tmp_path, capsys, monkeypatch):
    c, v = setup(tmp_path)
    monkeypatch.setattr("builtins.input", lambda *_: "n")
    called = []
    monkeypatch.setattr(cli, "get_youtube", lambda *a, **k: called.append(1))
    assert cli.main(["--config", c, "upload", v, "--account", "main"]) == 1
    assert called == []


def test_thumbnail_only_sets_thumbnail(tmp_path, capsys, monkeypatch):
    from fakes import FakeYouTube
    c, v = setup(tmp_path)
    open(os.path.join(v, "youtube.json"), "w").write('{"id": "abc"}')
    open(os.path.join(v, "thumbnail.png"), "wb").write(b"x")
    yt = FakeYouTube()
    monkeypatch.setattr(cli, "get_youtube", lambda *a, **k: yt)
    assert cli.main(["--config", c, "upload", v, "--account", "main", "--thumbnail-only"]) == 0
    assert ("thumbnails.set", "abc") in yt.calls


def test_python_dash_m_entry_point():
    import subprocess, sys
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, "-m", "shorts_autopilot", "--version"], capture_output=True, text=True,
                       env=dict(os.environ, PYTHONPATH=os.path.join(root, "src")))
    assert r.returncode == 0 and "1.0.0" in r.stdout
