import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database import Base, get_db
from main import app
from models import Task  # Registers Task with Base.metadata.


@pytest.fixture
def client(tmp_path):
    database_path = tmp_path / "test.db"

    test_engine = create_engine(
        f"sqlite:///{database_path}",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
    )

    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()

        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


def test_create_task(client):
    response = client.post(
        "/tasks",
        json={"title": "Write tests", "completed": False},
    )

    assert response.status_code == 201

    data = response.json()

    assert data["id"] == 1
    assert data["title"] == "Write tests"
    assert data["completed"] is False


def test_get_all_tasks(client):
    client.post(
        "/tasks",
        json={"title": "First task", "completed": False},
    )

    client.post(
        "/tasks",
        json={"title": "Second task", "completed": True},
    )

    response = client.get("/tasks")

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 2
    assert data[0]["title"] == "First task"
    assert data[1]["title"] == "Second task"


def test_get_one_task(client):
    create_response = client.post(
        "/tasks",
        json={"title": "Read task", "completed": False},
    )

    task_id = create_response.json()["id"]

    response = client.get(f"/tasks/{task_id}")

    assert response.status_code == 200
    assert response.json()["title"] == "Read task"


def test_update_task(client):
    create_response = client.post(
        "/tasks",
        json={"title": "Old title", "completed": False},
    )

    task_id = create_response.json()["id"]

    response = client.put(
        f"/tasks/{task_id}",
        json={"title": "Updated title", "completed": True},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == task_id
    assert data["title"] == "Updated title"
    assert data["completed"] is True


def test_delete_task(client):
    create_response = client.post(
        "/tasks",
        json={"title": "Delete me", "completed": False},
    )

    task_id = create_response.json()["id"]

    delete_response = client.delete(f"/tasks/{task_id}")

    assert delete_response.status_code == 200
    assert delete_response.json() == {
        "message": "Task deleted successfully"
    }

    get_response = client.get(f"/tasks/{task_id}")

    assert get_response.status_code == 404
    assert get_response.json() == {"detail": "Task not found"}


@pytest.mark.parametrize(
    ("method", "path", "json"),
    [
        ("GET", "/tasks/999", None),
        ("PUT", "/tasks/999", {"title": "Missing", "completed": False}),
        ("DELETE", "/tasks/999", None),
    ],
)
def test_missing_task_returns_404(client, method, path, json):
    response = client.request(method, path, json=json)

    assert response.status_code == 404
    assert response.json() == {"detail": "Task not found"}