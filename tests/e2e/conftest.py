import pytest

from tests.e2e.helper import WebChat


@pytest.fixture
def chat(client):
    """A new person's chat through /web/message, with the mocks."""
    return WebChat(client)
