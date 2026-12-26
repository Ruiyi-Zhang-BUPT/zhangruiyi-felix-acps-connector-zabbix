from __future__ import annotations

from pathlib import Path

import pytest

from zabbix_acps.errors import ConnectorInputError
from zabbix_acps.service import ZabbixService

WIKI_ROOT = Path(__file__).resolve().parents[1] / "src/zabbix_acps/wiki"


def test_wiki_has_two_spaces_and_enough_pages():
    user = sorted((WIKI_ROOT / "user").glob("*.md"))
    tech = sorted((WIKI_ROOT / "tech").glob("*.md"))
    assert len(user) >= 5 and len(tech) >= 5
    for path in user + tech:
        text = path.read_text()
        assert text.startswith("# "), path
        assert len(text) > 200, path


def test_wiki_search_returns_ranked_hits_with_space(fake_zabbix, settings):
    svc = ZabbixService(settings)
    result = svc.invoke("zabbix.acps.wiki.search", {"query": "maintenance", "space": "all", "limit": 5})
    assert result["count"] >= 2
    assert len(result["results"]) <= 5
    for hit in result["results"]:
        assert {"path", "space", "title", "snippet", "score"} <= set(hit)
        assert hit["space"] in {"tech", "user"}
        assert path_parts_count(hit["path"]) >= 2
    # Ranked order is descending by score; title/heading matches exist in result set.
    scores = [h["score"] for h in result["results"]]
    assert scores == sorted(scores, reverse=True)


def path_parts_count(p: str) -> int:
    return len(Path(p).parts)


def test_wiki_search_filters_space(fake_zabbix, settings):
    svc = ZabbixService(settings)
    tech = svc.invoke("zabbix.acps.wiki.search", {"query": "RBAC", "space": "tech", "limit": 10})
    assert tech["count"] >= 1
    assert {h["space"] for h in tech["results"]} == {"tech"}
    user = svc.invoke("zabbix.acps.wiki.search", {"query": "RBAC", "space": "user", "limit": 10})
    assert {h["space"] for h in user["results"]} <= {"user"}


def test_wiki_read_returns_metadata_and_content(fake_zabbix, settings):
    svc = ZabbixService(settings)
    hits = svc.invoke("zabbix.acps.wiki.search", {"query": "maintenance", "limit": 1})["results"]
    page = svc.invoke("zabbix.acps.wiki.read", {"path": hits[0]["path"], "max_chars": 8000})
    assert page["path"] == hits[0]["path"]
    assert page["space"] == hits[0]["space"]
    assert page["title"]
    assert len(page["content"]) <= 8000
    assert page["truncated"] is False
    assert page["content"].lstrip().startswith("# ")


def test_wiki_read_truncates_long_pages(fake_zabbix, settings):
    svc = ZabbixService(settings)
    hit = svc.invoke("zabbix.acps.wiki.search", {"query": "Zabbix", "limit": 1})["results"][0]
    page = svc.invoke("zabbix.acps.wiki.read", {"path": hit["path"], "max_chars": 200})
    assert page["truncated"] is True
    assert len(page["content"]) == 200


@pytest.mark.parametrize("path", ["../README.md", "/etc/passwd", "user/../../x.md", "user/nope.md", "user/readme.txt"])
def test_wiki_read_rejects_unsafe_or_missing_paths(fake_zabbix, settings, path):
    svc = ZabbixService(settings)
    with pytest.raises(ConnectorInputError):
        svc.invoke("zabbix.acps.wiki.read", {"path": path})


def test_wiki_search_input_validation(fake_zabbix, settings):
    svc = ZabbixService(settings)
    for payload in ({"query": ""}, {"query": "x", "limit": 0}, {"query": "x", "limit": 21}, {"query": "x", "space": "secret"}):
        with pytest.raises(ConnectorInputError):
            svc.invoke("zabbix.acps.wiki.search", payload)
