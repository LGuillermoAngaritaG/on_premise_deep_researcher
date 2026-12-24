import json
import os
import time

import pytest

from deep_researcher import model
from deep_researcher.model import BadAnswer, Model, NoModel, Stopped, tidy_address

SCHEMA = {"type": "object"}


def ask(server, *answers, on_object=None, **k):
    server.answers = list(answers)
    return Model(server.address, "small-model", 5).ask(("x",), "system", "user", SCHEMA, on_object, **k)


def test_an_answer_arrives_piece_by_piece(model_server):
    seen = []
    text = json.dumps({"sentences": [{"text": "One [a] {b}.", "evidence": [1]}, {"text": "Two.", "evidence": []}]})
    assert ask(model_server, text, on_object=lambda i, o: seen.append((i, o["text"]))) == json.loads(text)
    assert seen == [(0, "One [a] {b}."), (1, "Two.")]
    assert model_server.asked[0]["response_format"]["type"] == "json_schema"


def test_thinking_and_code_fences_are_taken_off(model_server):
    assert ask(model_server, '<think>{"a": 0} hmm</think>```json\n{"a": 1}\n```') == {"a": 1}


def test_a_server_that_does_not_know_the_extra_settings_still_works(model_server):
    model_server.refuse_extras = True
    assert ask(model_server, '{"a": 1}') == {"a": 1}
    assert "response_format" not in model_server.asked[-1]


def test_a_broken_answer_is_asked_again_once(model_server):
    assert ask(model_server, "Sure! Here it is", '{"a": 1}') == {"a": 1}
    with pytest.raises(BadAnswer):
        ask(model_server, "no", "no")


def test_problems_are_said_in_words(model_server):
    with pytest.raises(NoModel, match="out of memory"):
        ask(model_server, None)
    with pytest.raises(NoModel, match="does not answer"):
        Model("http://127.0.0.1:9/v1", "x", 1).ask(("x",), "", "", SCHEMA)
    with pytest.raises(Stopped):
        ask(model_server, "{}", stop=lambda: True)


def test_names_leave_out_embedding_models(model_server):
    assert model.names(model_server.address) == ["small-model"]


@pytest.mark.parametrize("given, want", [("localhost:11434", "http://localhost:11434/v1"), ("http://a:1/v1/", "http://a:1/v1"), ("https://x.com/api/v3/chat/completions", "https://x.com/api/v3"), ("", "")])
def test_an_address_can_be_written_in_a_short_way(given, want):
    assert tidy_address(given) == want


def test_where_a_model_runs():
    assert model.where("http://localhost:1/v1") == "here"
    assert model.where("http://192.168.1.20:1/v1") == "network"
    assert model.where("http://8.8.8.8/v1") == "outside"


def test_a_model_that_is_being_downloaded_is_seen_with_its_size(tmp_path, monkeypatch):
    monkeypatch.setattr(model.Path, "home", lambda: tmp_path)
    for name in ("OLLAMA_MODELS", "LLAMA_CACHE", "HF_HUB_CACHE", "HF_HOME"):
        monkeypatch.delenv(name, raising=False)
    assert model.arriving() is None
    blobs = tmp_path / ".cache/huggingface/hub/models--x/blobs"
    blobs.mkdir(parents=True)
    file = blobs / "abc.downloadInProgress"
    file.write_bytes(b"x" * 30_000_000)
    assert model.arriving() == {"gb": 0.03, "moving": True}
    old = time.time() - 60
    os.utime(file, (old, old))
    assert model.arriving() == {"gb": 0.03, "moving": False}
