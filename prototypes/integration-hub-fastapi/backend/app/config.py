import os

ENVIRONMENTS = ("development", "staging", "production")


class Settings:
    def __init__(self) -> None:
        self.app_env = os.environ.get("APP_ENV", "development")
        if self.app_env not in ENVIRONMENTS:
            raise RuntimeError(f"APP_ENV must be one of {ENVIRONMENTS}")
        self.database_url = os.environ.get("DATABASE_URL", "postgresql+psycopg://udcp:udcp@localhost:5432/udcp")
        # SQL Workspace runs as a role that can only SELECT datasets/dataset_rows (never secrets).
        self.reader_database_url = os.environ.get(
            "READER_DATABASE_URL", "postgresql+psycopg://udcp_reader:udcp_reader@localhost:5432/udcp"
        )
        self.admin_token = os.environ.get("UDCP_ADMIN_TOKEN", "")
        self.app_secret = os.environ.get("UDCP_APP_SECRET", "")
        self.public_url = os.environ.get("PUBLIC_URL", "http://localhost:8000").rstrip("/")
        self.frontend_url = os.environ.get("FRONTEND_URL", "http://localhost:5173").rstrip("/")


settings = Settings()
