from sqlalchemy.engine import make_url

from backend.database.session import normalize_database_url


def test_default_postgresql_url_uses_psycopg():
    result = normalize_database_url(
        "postgresql://user:password@localhost:5432/wingmate"
    )

    url = make_url(result)

    assert url.drivername == "postgresql+psycopg"
    assert url.username == "user"
    assert url.password == "password"
    assert url.host == "localhost"
    assert url.port == 5432
    assert url.database == "wingmate"


def test_explicit_psycopg_driver_is_preserved():
    source = "postgresql+psycopg://user:password@localhost/wingmate"

    assert normalize_database_url(source) == source


def test_explicit_other_postgresql_driver_is_preserved():
    source = "postgresql+psycopg2://user:password@localhost/wingmate"

    assert normalize_database_url(source) == source


def test_non_postgresql_url_is_preserved():
    source = "sqlite:///wingmate.db"

    assert normalize_database_url(source) == source


def test_postgresql_url_query_parameters_are_preserved():
    source = (
        "postgresql://user:password@localhost/wingmate"
        "?sslmode=require"
    )

    result = make_url(normalize_database_url(source))

    assert result.drivername == "postgresql+psycopg"
    assert result.query["sslmode"] == "require"
