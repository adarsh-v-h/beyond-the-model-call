TIMEOUT_SECONDS = 300


def default_url(settings) -> str:
    return f"http://{settings.backend_host}:{settings.backend_port}"
