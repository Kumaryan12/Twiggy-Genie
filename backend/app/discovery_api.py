from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from .catalogue import (
    Criteria,
    Discovery,
    Filters,
    Match,
    Menu,
    Options,
    RestaurantView,
    Results,
    describe,
    options,
    restaurant,
)
from .delivery import now
from .security import DB, Current

router = APIRouter(prefix="/api", tags=["Discovery"])
Clock = Annotated[datetime, Depends(now)]
Params = Annotated[Filters, Query()]


def service(db: DB, user: Current, instant: Clock):
    return Discovery(db, user, instant)


Service = Annotated[Discovery, Depends(service)]


@router.get("/restaurants/search")
def search(request: Request, filters: Params, discovery: Service) -> Results:
    """Best single matching dish per restaurant. Prices are returned in paise."""
    return discovery.discover(filters, explicit_sort="sort" in request.query_params)


@router.get("/restaurants/{restaurant_id}")
def detail(restaurant_id: str, db: DB, user: Current, instant: Clock) -> RestaurantView:
    """Catalogue view including current availability. Does not establish eligibility."""
    return describe(restaurant(db, restaurant_id), instant)


@router.get("/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: str, filters: Params, discovery: Service) -> Menu:
    """Compatible menu for this restaurant. Closed items require availability=all."""
    return discovery.discover(filters, rid=restaurant_id)


@router.get("/dishes/{dish_id}")
def dish(
    dish_id: str, discovery: Service, filters: Annotated[Criteria, Query()]
) -> Match:
    """Inspect a dish under saved profile restrictions. Check eligible and reasons."""
    return discovery.discover(
        Filters(**filters.model_dump(exclude_unset=True)), did=dish_id
    )


@router.get("/catalogue/filters")
def filters(db: DB, user: Current) -> Options:
    return options(db)
