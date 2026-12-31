import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
import psycopg
from fastapi.testclient import TestClient

import app.database as db
import app.main as main

client = TestClient(main.app)
internal_client = TestClient(
    main.app, client=("127.0.0.1", 50000)
)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_instance_metadata(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "test")
    response = client.get("/api/instance")
    assert response.status_code == 200
    assert response.json()["environment"] == "test"


def test_home():
    response = client.get("/")
    assert response.status_code == 200
    assert "CloudPulse" in response.text


def test_public_database_access_denied(monkeypatch):
    probe = MagicMock()
    monkeypatch.setattr(main, "database_probe", probe)
    monkeypatch.setenv("DATABASE_SECRET_ARN", "test-secret")

    response = client.get(
        "/api/database",
        headers={"X-Forwarded-For": "127.0.0.1"},
    )
    assert response.status_code == 403
    probe.check.assert_not_called()


def test_database_not_configured(monkeypatch):
    monkeypatch.delenv("DATABASE_SECRET_ARN", raising=False)
    response = internal_client.get("/api/database")

    assert response.status_code == 200
    assert response.json() == {
        "configured": False, "reachable": False
    }


@pytest.fixture
def mocked_database(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(
        db, "time", SimpleNamespace(monotonic=lambda: clock[0])
    )
    monkeypatch.setattr(main, "database_probe", db.DatabaseProbe())
    monkeypatch.setenv("DATABASE_SECRET_ARN", "test-secret")

    aws = MagicMock()
    aws.get_secret_value.return_value = {
        "SecretString": json.dumps({
            "host": "test-db",
            "port": 5432,
            "dbname": "test",
            "username": "test",
            "password": "fake-password",
        })
    }

    monkeypatch.setattr(db.boto3, "client", MagicMock(return_value=aws))

    connect = MagicMock()
    connection = connect.return_value.__enter__.return_value
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (1,)
    monkeypatch.setattr(db.psycopg, "connect", connect)

    return clock, aws, connect


def test_database_caching(mocked_database):
    clock, aws, connect = mocked_database

    for _ in range(2):
        response = internal_client.get("/api/database")
        assert response.status_code == 200
        assert response.json()["reachable"] is True

    assert aws.get_secret_value.call_count == 1
    assert connect.call_count == 1

    clock[0] += 31
    assert internal_client.get("/api/database").status_code == 200
    assert connect.call_count == 2
    assert aws.get_secret_value.call_count == 1

    clock[0] += 301
    assert internal_client.get("/api/database").status_code == 200
    assert aws.get_secret_value.call_count == 2


def test_database_failure(mocked_database):
    clock, aws, connect = mocked_database
    connect.side_effect = psycopg.OperationalError("Test failure")

    response = internal_client.get("/api/database")
    assert response.status_code == 503
    assert response.json() == {
        "configured": True, "reachable": False
    }
    assert "Test failure" not in response.text

    assert internal_client.get("/api/database").status_code == 503
    assert connect.call_count == 1

    clock[0] += 6
    assert internal_client.get("/api/database").status_code == 503
    assert connect.call_count == 2
