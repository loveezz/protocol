from pydantic import BaseModel, ConfigDict  # Описываем структуру ответа и правила чтения данных.


class OrderSchema(BaseModel):  # FastAPI проверяет по этой схеме каждый заказ перед отправкой.
    id: int  # Номер заказа.
    customer_id: int  # Идентификатор покупателя, оформившего заказ.
    product: str  # Название заказанного товара.
    quantity: int  # Количество единиц товара в заказе.

    model_config = ConfigDict(from_attributes=True)  # Pydantic читает поля прямо из атрибутов объекта Order.
