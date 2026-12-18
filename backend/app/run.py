import uvicorn

from app.settings import Settings


def main() -> None:
    settings = Settings()
    uvicorn.run(
        "app.main:build",
        factory=True,
        host=settings.backend_host,
        port=settings.backend_port,
    )


if __name__ == "__main__":
    main()
