from __future__ import annotations

import pytest

from workctl import config as cfg


def test_discovery_precedence_env_then_user_then_fallback(tmp_path, vault, monkeypatch):
    monkeypatch.setenv("WORK_HOME", str(vault))
    assert cfg.discover_vault() == vault

    monkeypatch.delenv("WORK_HOME")
    cfg.USER_CONFIG.write_text(f'vault = "{vault}"\n')
    assert cfg.discover_vault() == vault


def test_discovery_fails_loudly_when_nothing_resolves(tmp_path, monkeypatch):
    monkeypatch.delenv("WORK_HOME", raising=False)
    monkeypatch.setattr(cfg, "FALLBACK_VAULT", tmp_path / "work-vault")
    with pytest.raises(cfg.ConfigError):
        cfg.discover_vault()


def test_explicit_path_must_be_a_vault(tmp_path):
    with pytest.raises(cfg.ConfigError):
        cfg.discover_vault(str(tmp_path))


def test_add_area_validates_prefix(fresh_vault):
    with pytest.raises(cfg.ConfigError):
        cfg.add_area(fresh_vault, "hiring", "hir")  # not upper-case
    with pytest.raises(cfg.ConfigError):
        cfg.add_area(fresh_vault, "hiring", "TOOLONG")


def test_add_area_rejects_duplicate_prefix(fresh_vault):
    cfg.add_area(fresh_vault, "hiring", "HIR")
    with pytest.raises(cfg.ConfigError):
        cfg.add_area(fresh_vault, "recruiting", "HIR")


def test_add_repo_area_installs_self_excluding_gitignore(fresh_vault, tmp_path):
    repo = tmp_path / "some-repo"
    repo.mkdir()
    area = cfg.add_area(fresh_vault, "api", "API", repo=str(repo))
    gi = repo / ".work" / ".gitignore"
    assert gi.read_text() == "*\n"
    assert cfg.tasks_path(fresh_vault, area) == repo / ".work" / "tasks.md"


def test_load_config_rejects_bad_prefix(fresh_vault):
    (fresh_vault / "config.toml").write_text(
        'default_area = "general"\n\n[areas.general]\ntype = "area"\nprefix = "lower"\n'
    )
    with pytest.raises(cfg.ConfigError):
        cfg.load_config(fresh_vault)
