from fastapi import FastAPI


def create_app() -> FastAPI:
    app = FastAPI(title="Casewake", version="1.0.0")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
