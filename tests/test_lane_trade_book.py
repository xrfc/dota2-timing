import http.client
import json
from threading import Thread

import pytest

from dota_items.workflow import lane_trade_book as book
from scripts import review_lane_trade as cli


@pytest.fixture
def publication(tmp_path, monkeypatch):
    # Synthetic, complete registration; the real cohort is bound separately by its digest.
    mids = list(range(1, 141))
    monkeypatch.setattr(book, "COHORT_SHA256", book.digest(book.encode(mids)))
    entry = {"id": "1-2-50", "match": 1, "hero": "a", "t": 50, "side": 2}
    enemies = [{"id": str(i), "status": "hidden", "last": None} for i in range(5)]
    frame = dict(t=50, heroes=[], creeps=[], enemies=enemies)
    case = dict(id=entry["id"], t=50, team=2, actor="a", frames=[frame])
    reveal = dict(id=entry["id"], start=50, end=58)
    sources = [dict(match=m, waves=int(m == 1), provenance={"match_id": m}) for m in mids]
    root = tmp_path / "public"
    root.mkdir()
    files = {name: b"asset" for name in book.SHARED}
    files.update(
        {
            "catalog.json": book.encode(
                dict(cases=[entry], matches_processed=140, matches_with_cases=1)
            ),
            "case/1-2-50.json": book.encode(case),
            "reveal/1-2-50.json": book.encode(reveal),
        }
    )
    for name, payload in files.items():
        path = root / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(payload)
    (tmp_path / "sources.json").write_bytes(book.encode(sources))
    (tmp_path / "receipt.json").write_bytes(
        book.encode(
            dict(
                schema=book.SCHEMA,
                files={k: book.digest(v) for k, v in files.items()},
                sources_sha256=book.digest(book.encode(sources)),
            )
        )
    )
    return tmp_path


def test_local_book_serves_deep_links_and_only_public_paths(publication):
    assert book.verify(publication)[1] == {"matches": 140, "with_cases": 1, "waves": 1}
    with cli.make_server(publication, 0) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port)
        try:
            for path, code in [
                ("/?case=1-2-50", 200),
                ("/?case=unknown", 404),
                ("/sources.json", 404),
                ("/receipt.json", 404),
                ("/case/1-2-50.json", 200),
                ("/reveal/1-2-50.json", 200),
            ]:
                connection.request("GET", path)
                response = connection.getresponse()
                assert response.status == code
                response.read()
            (publication / "public/case/1-2-50.json").write_bytes(b"changed")
            connection.request("GET", "/case/1-2-50.json")
            assert connection.getresponse().status == 409
        finally:
            connection.close()
            server.shutdown()
            thread.join()
    with pytest.raises(ValueError, match="冻结"):
        book.verify(publication)


def test_verify_rejects_a_hidden_enemy_on_map_and_a_future_sighting(publication):
    catalog = book.read_json(publication / "public/catalog.json")
    case = book.read_json(publication / "public/case/1-2-50.json")
    reveal = book.read_json(publication / "public/reveal/1-2-50.json")
    frame = case["frames"][0]
    frame["heroes"].append({"id": "0", "team": 3})
    with pytest.raises(ValueError, match="视野"):
        book._check_case(catalog["cases"][0], case, reveal)
    frame["heroes"].clear()
    frame["enemies"][0]["last"] = {"t": 51, "x": 0, "y": 0}
    with pytest.raises(ValueError, match="露头"):
        book._check_case(catalog["cases"][0], case, reveal)


def test_offline_book_rejects_substituted_match_list(publication):
    receipt = book.read_json(publication / "receipt.json")
    path = publication / "sources.json"
    rows = json.loads(path.read_bytes())
    rows[-1].update(match=141, provenance={"match_id": 141})
    path.write_bytes(book.encode(rows))
    receipt["sources_sha256"] = book.digest(path.read_bytes())
    (publication / "receipt.json").write_bytes(book.encode(receipt))
    with pytest.raises(ValueError, match="比赛集合"):
        book.verify(publication)
