"""Shared pytest fixtures for VALDPY tests"""

import pytest


class FakeResponse:
    """Minimal stand-in for requests.Response used by the API clients."""

    def __init__(self, status_code, data=None, content=b""):
        self.status_code = status_code
        self._data = data
        self.content = content

    def json(self):
        return self._data


@pytest.fixture
def sample_credentials():
    """Sample credentials for testing"""
    return {
        "client_id": "test_client_id",
        "client_secret": "test_client_secret",
        "tenant_id": "test_tenant_id",
    }


@pytest.fixture
def fake_response():
    """Factory for FakeResponse objects."""
    return FakeResponse
