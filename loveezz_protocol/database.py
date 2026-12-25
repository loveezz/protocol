import os  # Читаем настройки подключения из переменных окружения.

from dotenv import load_dotenv  # Загружаем локальные настройки из файла .env.
from sqlalchemy import create_engine  # Создаём объект для подключения к базе данных.
from sqlalchemy.engine import make_url  # Разбираем адрес без вывода пароля.
from sqlalchemy.orm import declarative_base, sessionmaker  # Задаём основу моделей и фабрику сессий.

load_dotenv(".env", encoding="utf-8-sig")  # Поддерживаем и обычный UTF-8, и файлы Windows с BOM.
DATABASE_URL = os.getenv("DATABASE_URL")  # Берём адрес сервера и имя существующей базы.
if not DATABASE_URL:  # Объясняем, где указать настройку при первом запуске.
    raise RuntimeError("Укажите DATABASE_URL в .env в каталоге запуска.")
url = make_url(DATABASE_URL)  # Поддерживаем короткую запись postgresql://.
if url.drivername not in {"postgresql", "postgresql+psycopg2", "postgres"}:
    raise RuntimeError("Для Protocol требуется PostgreSQL.")

engine = create_engine(url.set(drivername="postgresql+psycopg2"), pool_pre_ping=True, hide_parameters=True)  # Используем установленный драйвер.
SessionLocal = sessionmaker(bind=engine)  # Каждый вызов создаёт отдельную сессию для запроса.
Base = declarative_base()  # Модели одной базы используют общий набор описаний таблиц.
