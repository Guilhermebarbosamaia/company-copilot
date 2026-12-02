from fastapi.testclient import TestClient

from agente.main import app


def test_health_retorna_ok():
    resposta = TestClient(app).get("/health")
    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok"}
