from fastapi import FastAPI

app = FastAPI(title="Company Copilot — agente")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
