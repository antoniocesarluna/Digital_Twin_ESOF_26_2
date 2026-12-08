import pytest

from tests.comum import carregar


@pytest.fixture
def modelo():
    return carregar("examples/valid/modelo-campus-higienopolis.json")
