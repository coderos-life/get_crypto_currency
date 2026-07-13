from crypto_parser.core.errors import DomainError, InvalidInstrumentError


def test_hierarchy():
    assert issubclass(InvalidInstrumentError, DomainError)
    assert issubclass(DomainError, Exception)
