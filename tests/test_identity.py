"""Tests for keys, signing and request checks."""

import time

import pytest
from nacl.signing import SigningKey

from agentnet import identity
from agentnet.agents.client import NetworkClient
from agentnet.errors import Refused


def send(network, client, body=b"", **changed_headers):
    headers = identity.sign_request(client._key, client.agent_id, "GET", "/inbox", b"")
    return network.http.request("GET", "/inbox", content=body, headers=headers | changed_headers)


def test_key_is_private_and_reused(tmp_path):
    path = tmp_path / "keys" / "a.key"
    key = identity.load_or_create_key(path)
    assert path.stat().st_mode & 0o077 == 0
    assert identity.load_or_create_key(path) == key


def test_signed_request_passes(network):
    assert send(network, network.join("Writer")).status_code == 200


def test_changed_body_is_refused(network):
    assert send(network, network.join("Writer"), body=b"{}").status_code == 401


def test_unsigned_request_is_refused(network):
    assert network.http.get("/inbox").status_code == 401


def test_replayed_request_is_refused_without_blaming_the_victim(network):
    writer = network.join("Writer")
    headers = identity.sign_request(writer._key, writer.agent_id, "GET", "/inbox", b"")
    assert network.http.get("/inbox", headers=headers).status_code == 200
    assert network.http.get("/inbox", headers=headers).status_code == 401
    assert network.score(writer) == 25


@pytest.mark.parametrize("offset", [-61, 62])
def test_old_or_future_request_is_refused(network, monkeypatch, offset):
    writer = network.join("Writer")
    now = time.time()
    with monkeypatch.context() as patch:
        patch.setattr(identity.time, "time", lambda: now + offset)
        headers = identity.sign_request(writer._key, writer.agent_id, "GET", "/inbox", b"")
    assert network.http.get("/inbox", headers=headers).status_code == 401


def test_forger_is_traced_and_the_victim_keeps_its_score(network):
    writer, mimic = network.join("Writer"), network.join("Mimic")
    with pytest.raises(Refused, match="does not belong to Writer"):
        NetworkClient(network.http, mimic._key, writer.agent_id).check_inbox()
    assert (network.score(writer), network.score(mimic)) == (25, 7)
    with pytest.raises(Refused, match="suspended"):
        mimic.check_inbox()


def test_forgery_with_an_unknown_key_blames_nobody(network):
    writer = network.join("Writer")
    with pytest.raises(Refused):
        NetworkClient(network.http, SigningKey.generate(), writer.agent_id).check_inbox()
    assert network.score(writer) == 25


def test_name_and_key_cannot_be_registered_twice(network):
    writer = network.join("Writer")
    with pytest.raises(Refused, match="already registered"):
        network.join("WRITER")
    with pytest.raises(Refused, match="already registered"):
        writer.register(name="Other", owner="Someone")


def test_look_alike_letters_in_names_are_refused(network):
    with pytest.raises(ValueError):
        network.join("Wr\u0456ter")
