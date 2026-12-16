import os
from urllib.parse import quote_plus

from dotenv import load_dotenv

load_dotenv()

DB_USER = os.getenv("DB_USER", "postgres")
<<<<<<< HEAD
DB_PASSWORD = os.getenv("DB_PASSWORD", "P_0rtgas")
=======
DB_PASSWORD = os.getenv("DB_PASSWORD", "salma")
>>>>>>> 9f4a391f58e5a0df98cf8da0eb8e561591f0b43b
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "kas_rt")


class Config:
    SQLALCHEMY_DATABASE_URI = (
        f"postgresql+psycopg2://{DB_USER}:{quote_plus(DB_PASSWORD)}"
        f"@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SECRET_KEY = os.getenv("SECRET_KEY", "development-only-key")