from sqlalchemy import Column, ForeignKey, Integer, String  # Описываем столбцы, их типы и внешние ключи.
from sqlalchemy.orm import relationship  # Связываем объекты покупателя и заказа в Python.
from .database import Base  # Регистрируем обе модели в общих метаданных SQLAlchemy.


class Customer(Base):  # Один объект представляет одного покупателя.
    __tablename__ = "customers"  # Указываем имя таблицы покупателей в базе.

    id = Column(Integer, primary_key=True)  # По этому ключу заказы ссылаются на покупателя.
    name = Column(String(100), nullable=False)  # Имя обязательно и ограничено 100 символами.
    email = Column(String(100), nullable=False, unique=True)  # Адрес обязателен и уникален для каждого покупателя.

    orders = relationship("Order", back_populates="customer")  # Список заказов связан с полем Order.customer.


class Order(Base):  # Один объект представляет один заказ.
    __tablename__ = "orders"  # Из этой таблицы обработчик получает заказы.

    id = Column(Integer, primary_key=True)  # Уникальный номер заказа в таблице.
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)  # Заказ должен ссылаться на существующего покупателя.
    product = Column(String(100), nullable=False)  # Название товара обязательно и ограничено 100 символами.
    quantity = Column(Integer, nullable=False)  # Количество единиц товара хранится как целое число.

    customer = relationship("Customer", back_populates="orders")  # Даёт доступ к покупателю через order.customer.
