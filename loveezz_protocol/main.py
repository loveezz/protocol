from fastapi import Depends, FastAPI  # FastAPI создаёт приложение, а Depends подключает зависимости.
from sqlalchemy.orm import Session  # Указываем тип сессии, которую получит обработчик.

from .database import SessionLocal  # Фабрика открывает отдельную сессию для каждого запроса.
from .models import Order  # Через эту модель читаем строки таблицы заказов.
from .schemas import OrderSchema  # Схема задаёт поля заказа в ответе API.

app = FastAPI()  # Для установленного пакета Uvicorn использует имя loveezz_protocol.main:app.


def get_db():  # FastAPI вызывает эту функцию, когда обработчику нужна сессия.
    db = SessionLocal()  # Создаём сессию для текущего запроса.
    try:  # Гарантируем освобождение ресурсов при ошибке в обработчике.
        yield db  # Передаём сессию обработчику и ждём завершения его работы.
    finally:  # Выполняем очистку при любом исходе запроса.
        db.close()  # Закрываем сессию и возвращаем соединение в пул.


@app.get("/orders", response_model=list[OrderSchema])  # Проверяем каждый заказ по схеме ответа.
def get_orders(db: Session = Depends(get_db)):  # FastAPI подставляет сессию из get_db в параметр db.
    return db.query(Order).all()  # Возвращаем все заказы или пустой список, если заказов нет.
