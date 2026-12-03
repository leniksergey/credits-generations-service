import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import Base, engine
from app.main import app


@pytest.fixture(scope="session", autouse=True)
def schema():
    assert engine.dialect.name == "postgresql", "тесты требуют PostgreSQL (DATABASE_URL)"
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


@pytest.fixture(autouse=True)
def clean():
    with engine.begin() as c:
        c.execute(text("TRUNCATE operations, generations, accounts RESTART IDENTITY CASCADE"))


@pytest.fixture
def client():
    return TestClient(app)
