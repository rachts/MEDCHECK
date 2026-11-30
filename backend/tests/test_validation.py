import pytest
import sys
import os
import uuid
import httpx

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from main import app
from services.auth import create_access_token

client = TestClient(app)
auth_headers = {"Authorization": f"Bearer {create_access_token({'sub': 'validator_user', 'uid': 'u-1', 'is_guest': False})}"}

def test_xss_and_injection_rejection():
    """Verify that script tags and SQL injection strings return 422 Unprocessable Entity."""
    xss_resp = client.post(
        "/api/check",
        json={"medicines": ["<script>alert('xss')</script>"]},
        headers=auth_headers
    )
    assert xss_resp.status_code == 422
    assert "errors" in xss_resp.json()

    sqli_resp = client.post(
        "/api/check",
        json={"medicines": ["aspirin'; DROP TABLE users;--"]},
        headers=auth_headers
    )
    assert sqli_resp.status_code == 422

def test_maximum_medicine_length():
    """Verify medicine names exceeding 100 characters are rejected."""
    long_name = "a" * 105
    resp = client.post(
        "/api/check",
        json={"medicines": [long_name]},
        headers=auth_headers
    )
    assert resp.status_code == 422

def test_empty_basket_rejection():
    """Verify empty basket is rejected."""
    resp = client.post(
        "/api/check",
        json={"medicines": []},
        headers=auth_headers
    )
    assert resp.status_code == 422

def test_maximum_basket_size_limit():
    """Verify that baskets exceeding 20 drugs are rejected to ensure predictable latency."""
    drugs = [f"Drug{i}" for i in range(25)]
    resp = client.post(
        "/api/check",
        json={"medicines": drugs},
        headers=auth_headers
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_chunked_payload_exceeding_1mb_rejected_with_413():
    """
    Verify that a chunked POST /api/check body larger than 1MB (no Content-Length header)
    is rejected with 413 as soon as streamed bytes cross 1,048,576, while a small
    chunked POST still parses downstream via cached request._body.
    """
    guest_id = f"guest_{uuid.uuid4().hex[:8]}"
    guest_token = create_access_token({"sub": guest_id, "uid": guest_id, "is_guest": True})
    headers = {
        "Authorization": f"Bearer {guest_token}",
        "Content-Type": "application/json",
    }

    chunk_size = 128 * 1024  # 128 KB per chunk (9 chunks = 1,179,648 > 1,048,576)
    total_chunks = 16
    chunks_yielded = 0

    async def oversized_stream():
        nonlocal chunks_yielded
        prefix = b'{"medicines": ["'
        chunks_yielded += 1
        yield prefix + b"a" * (chunk_size - len(prefix))
        for _ in range(total_chunks - 2):
            chunks_yielded += 1
            yield b"a" * chunk_size
        chunks_yielded += 1
        yield b'"]}'

    async def small_chunked_stream():
        yield b'{"medicines": '
        yield b'["paracetamol"]}'

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as async_client:
        oversized_resp = await async_client.post(
            "/api/check",
            content=oversized_stream(),
            headers=headers,
        )
        assert oversized_resp.status_code == 413
        assert "Request payload exceeds maximum allowed size (1MB)." in oversized_resp.json()["detail"]
        assert "content-length" not in {k.lower() for k in oversized_resp.request.headers.keys()}
        assert oversized_resp.request.headers.get("transfer-encoding") == "chunked"
        assert chunks_yielded < total_chunks

        small_resp = await async_client.post(
            "/api/check",
            content=small_chunked_stream(),
            headers=headers,
        )
        assert small_resp.status_code == 200
        assert small_resp.json()["safe"] is True
        assert "content-length" not in {k.lower() for k in small_resp.request.headers.keys()}
