"""Plate & Pulse at /mcp (Command Center standard cc/1). Run from app/: python -m pytest tests -q"""
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plate_pulse import server

TOKEN = "tok"


@pytest.fixture
def client(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("LLU_EMAIL=me@example.com\nLLU_PASSWORD=hunter2\n# keep me\n", encoding="utf-8")
    monkeypatch.setenv("PP_ENV_FILE", str(env))
    monkeypatch.setenv("CC_MCP_TOKEN", TOKEN)
    for k in ("LLU_EMAIL", "LLU_PASSWORD", "LLU_REGION"):
        monkeypatch.delenv(k, raising=False)
    app = server.create_app(tmp_path / "data", start_libre=False)
    c = TestClient(app, client=("127.0.0.1", 5))
    c.env = env
    return c


def call(c, name, args=None, token=TOKEN):
    r = c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                             "params": {"name": name, "arguments": args or {}}},
               headers={"Authorization": f"Bearer {token}"})
    if r.status_code != 200:
        return r.status_code
    res = r.json()["result"]
    if res["isError"]:
        return res["content"][0]["text"]
    return res.get("structuredContent", json.loads(res["content"][0]["text"]))


def test_token_and_this_pc_only(client, tmp_path):
    assert call(client, "cc_info", token="wrong") == 401
    assert call(client, "cc_info")["id"] == "plate-pulse"
    phone = TestClient(client.app, client=("192.168.1.20", 5))
    assert phone.post("/mcp", json={}, headers={"Authorization": f"Bearer {TOKEN}"}).status_code in (401, 403)


def test_password_never_comes_back(client):
    got = call(client, "cc_settings_get")["values"]
    assert got["LLU_PASSWORD"] == {"set": True} and got["LLU_EMAIL"] == "me@example.com"
    raw = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                    "params": {"name": "cc_settings_get"}},
                      headers={"Authorization": f"Bearer {TOKEN}"}).text
    assert "hunter2" not in raw


def test_settings_set(client):
    r = call(client, "cc_settings_set", {"changes": {"LLU_REGION": "EU", "water_goal": 2500}})
    assert sorted(r["applied"]) == ["LLU_REGION", "water_goal"] and r["restart_needed"]
    text = client.env.read_text(encoding="utf-8")
    assert "LLU_REGION=EU" in text and "LLU_PASSWORD=hunter2" in text and "# keep me" in text
    assert call(client, "cc_settings_get")["values"]["water_goal"] == 2500
    assert "LLU_REGION" in call(client, "cc_settings_set", {"changes": {"LLU_REGION": "XX"}})["errors"]


def test_status_jobs_and_ask(client):
    assert call(client, "cc_status")["state"] in ("ok", "warn")
    assert [j["id"] for j in call(client, "cc_jobs")["jobs"]] == ["sync_glucose"]
    assert "answer" in call(client, "ask", {"question": "what did I eat today"})
