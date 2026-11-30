import pytest
from unittest.mock import patch

@pytest.fixture(autouse=True)
def stub_openfda_for_unknown_compounds(monkeypatch):
    """
    Ensures test suites run deterministically offline by immediately returning None
    for fictitious test compounds (e.g. CompoundX999) without waiting for network timeouts.
    """
    from services import openfda
    original_fetch = openfda.fetch_drug_label

    async def mock_fetch_drug_label(drug_name: str):
        clean = (drug_name or "").lower().strip()
        if "compound" in clean or "unknown" in clean:
            return None
        return await original_fetch(drug_name)

    monkeypatch.setattr(openfda, "fetch_drug_label", mock_fetch_drug_label)


@pytest.fixture(autouse=True)
def stub_hibp_range_requests(monkeypatch):
    """
    Keep test runs deterministic offline by stubbing HIBP Pwned Passwords range
    lookups with an empty 200 response unless a test overrides httpx.AsyncClient
    or passes an httpx.MockTransport.
    """
    import httpx

    original_async_client = httpx.AsyncClient

    class _HibpStubAsyncClient(original_async_client):
        async def get(self, url, *args, **kwargs):
            if (
                isinstance(url, str)
                and url.startswith("https://api.pwnedpasswords.com/range/")
                and not isinstance(getattr(self, "_transport", None), httpx.MockTransport)
            ):
                return httpx.Response(
                    200,
                    text="",
                    request=httpx.Request("GET", url),
                )
            return await super().get(url, *args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", _HibpStubAsyncClient)
