from pydantic import BaseModel


class Drink(BaseModel):
    id: str
    name: str
