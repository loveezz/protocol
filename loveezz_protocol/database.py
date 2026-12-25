import os  # Читаем настройки подключения из переменных окружения.

from dotenv import load_dotenv  # Загружаем локальные настройки из файла .env.
from sqlalchemy import create_engine  # Создаём объект для подключения к базе данных.
from sqlalchemy.orm import declarative_base, sessionmaker  # Задаём основу моделей и фабрику сессий.

load_dotenv(".env")  # Читаем .env из каталога запуска, сохраняя приоритет переменных окружения.
DATABASE_URL = os.environ["DATABASE_URL"]  # Для подключения нужны адрес базы и данные пользователя.

engine = create_engine(DATABASE_URL)  # Первое соединение откроется при обращении к базе.
SessionLocal = sessionmaker(bind=engine)  # Каждый вызов создаёт отдельную сессию для запроса.
Base = declarative_base()  # Модели одной базы используют общий набор описаний таблиц.
