from fastapi import APIRouter, HTTPException

from api.models.drink_models import Drink
from api.storage.drink_storage import find_or_create_drink, load_drinks, save_drinks

router = APIRouter(prefix="/drinks", tags=["Drinks"])


@router.get("", response_model=list[Drink])
@router.get("/", response_model=list[Drink], include_in_schema=False)
def get_drinks():
    return load_drinks()


@router.post("", response_model=Drink)
@router.post("/", response_model=Drink, include_in_schema=False)
def create_drink(drink: Drink):
    drinks = load_drinks()
    if any(d["id"] == drink.id for d in drinks):
        raise HTTPException(status_code=409, detail="Drink id already exists")
    drinks.append(drink.model_dump())
    save_drinks(drinks)
    return drink


@router.post("/find-or-create", response_model=Drink)
def create_drink_by_name(drink: Drink):
    return find_or_create_drink(drink.name)
