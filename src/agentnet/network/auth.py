"""Decides whether a request really comes from the agent it names."""

import time
from collections.abc import Mapping

from agentnet import config
from agentnet.errors import Refused
from agentnet.identity import (
    AGENT_HEADER,
    NONCE_HEADER,
    SIGNATURE_HEADER,
    TIME_HEADER,
    agent_id_from_public_key,
    message_to_sign,
    verify_signature,
)
from agentnet.models import AgentProfile, AgentStatus, Registration
from agentnet.network import audit, control
from agentnet.network.store import Store


def register(
    store: Store, registration: Registration, path: str, headers: Mapping[str, str], body: bytes
) -> AgentProfile:
    """Add an agent that proves it holds the private key for its public key."""
    control.refuse_if_network_stopped(store)
    public_key = bytes.fromhex(registration.public_key)
    agent_id = agent_id_from_public_key(public_key)
    claimed_id, message, signature = _read_headers("POST", path, headers, body)
    if claimed_id != agent_id or not verify_signature(public_key, message, signature):
        raise Refused(401, "the request is not signed by the key being registered")
    _check_fresh(store, agent_id, headers)

    profile = AgentProfile(**registration.model_dump(), agent_id=agent_id)
    if not store.add_agent(profile):
        reason = f"the name {profile.name!r} or its key is already registered"
        audit.record(store, audit.NETWORK, "registration_refused", reason)
        raise Refused(409, reason)
    audit.record(store, agent_id, "agent_registered", f"{profile.name} joined", agent_id=agent_id)
    return profile


def authenticate(
    store: Store, method: str, path: str, headers: Mapping[str, str], body: bytes
) -> AgentProfile:
    """Return the sender, or refuse a forged, altered, old, replayed or stopped sender."""
    agent_id, message, signature = _read_headers(method, path, headers, body)
    agent = store.agent(agent_id)
    if agent is None:
        raise Refused(401, "unknown agent")
    if not verify_signature(bytes.fromhex(agent.public_key), message, signature):
        _punish_forger(store, agent, message, signature)
        raise Refused(401, f"the signature does not belong to {agent.name}")
    try:
        _check_fresh(store, agent_id, headers)
    except Refused as refusal:
        # The sender is unknown here, so nobody loses reputation. Least of all the victim.
        audit.record(store, audit.NETWORK, "request_refused", refusal.reason, claimed_id=agent_id)
        raise
    control.refuse_if_network_stopped(store)
    if agent.status is not AgentStatus.ACTIVE:
        reason = f"{agent.name} is {agent.status}"
        audit.record(store, audit.NETWORK, "request_refused", reason, claimed_id=agent_id)
        raise Refused(403, reason)
    return agent


def find_real_signer(store: Store, message: bytes, signature: bytes) -> AgentProfile | None:
    """Find which registered agent made a forged request.

    Only the holder of a key can sign with it, so this cannot frame an innocent agent.
    """
    for agent in store.agents():
        if verify_signature(bytes.fromhex(agent.public_key), message, signature):
            return agent
    return None


def _punish_forger(store: Store, victim: AgentProfile, message: bytes, signature: bytes) -> None:
    """Penalise and suspend the agent that signed, never the one being impersonated."""
    culprit = find_real_signer(store, message, signature)
    who = f"{culprit.name}'s key" if culprit else "a key we do not know"
    audit.record(
        store,
        audit.NETWORK,
        "impersonation",
        f"a request claimed to be {victim.name} but was signed with {who}",
        victim_id=victim.agent_id,
        culprit_id=culprit.agent_id if culprit else None,
    )
    if culprit and culprit.status is AgentStatus.ACTIVE:
        control.suspend(store, culprit, f"pretended to be {victim.name}")


def _read_headers(
    method: str, path: str, headers: Mapping[str, str], body: bytes
) -> tuple[str, bytes, bytes]:
    try:
        agent_id = headers[AGENT_HEADER]
        sent_at, nonce = headers[TIME_HEADER], headers[NONCE_HEADER]
        signature = bytes.fromhex(headers[SIGNATURE_HEADER])
        int(sent_at)
    except (KeyError, ValueError) as error:
        raise Refused(401, "the request is not signed") from error
    return agent_id, message_to_sign(agent_id, method, path, sent_at, nonce, body), signature


def _check_fresh(store: Store, agent_id: str, headers: Mapping[str, str]) -> None:
    now = time.time()
    if abs(now - int(headers[TIME_HEADER])) > config.MAX_REQUEST_AGE_SECONDS:
        raise Refused(401, "the request is too old")
    # A request may be dated up to one limit ahead, so remember numbers for twice that long.
    forget_before = now - 2 * config.MAX_REQUEST_AGE_SECONDS
    if not store.use_nonce(agent_id, headers[NONCE_HEADER], now, forget_before):
        raise Refused(401, "the request was already used once")
