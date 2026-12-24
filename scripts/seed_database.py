"""Run with PYTHONPATH=backend python -m scripts.seed_database."""

import json
from datetime import time

from app.db import engine
from app.models import Allergen, Dish, DishAllergen, Restaurant
from app.policy import ALLERGENS, normalize
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from scripts.inspect_dataset import ROOT, analyze, unpack

ARCHIVE = ROOT / "data/raw/twiggy.zip"


def catalogue(path):
    audit = analyze(path)
    baseline = json.loads((ROOT / "data/processed/dataset_summary.json").read_text())
    changed = [
        key
        for key in audit
        if (key != "expected_by_intent" or key in baseline)
        and audit[key] != baseline.get(key)
    ]
    if (
        changed
        or audit["archive"]["sha256"]
        != "c05d33d4d9099778d618b759b38c6c995690047e83b50cb12ba56ad35ce5c68f"
    ):
        raise ValueError(
            f"Unrecognized archive or inconsistent fields: {changed}, issues: {audit['issue_counts']}"
        )
    files = unpack(path)
    restaurants = json.loads(files["restaurants.json"])
    dishes = json.loads(files["dishes.json"])
    links = []
    for r in restaurants:
        r["opening_time"], r["closing_time"] = map(
            time.fromisoformat, r.pop("open_hours").split("-")
        )
    for d in dishes:
        price = d.pop("price")
        if type(price) is not int or price <= 0:
            raise ValueError(f"Invalid INR price on {d['id']}")
        d["price_paise"] = price * 100
        tags = d.pop("allergens", None)
        d["allergens_known"] = tags is not None
        d.setdefault("description", None)
        for tag in tags or []:
            links.append({"dish_id": d["id"], "allergen": normalize(tag)})
    if {row["allergen"] for row in links} != ALLERGENS:
        raise ValueError("Catalogue taxonomy changed")
    return restaurants, dishes, links


def upsert(db, model, rows):
    table = model.__table__
    stmt = insert(table)
    db.execute(
        stmt.on_conflict_do_update(
            index_elements=[table.c.id],
            set_={c.name: stmt.excluded[c.name] for c in table.c if not c.primary_key},
        ),
        rows,
    )


def seed(bind, path=ARCHIVE):
    restaurants, dishes, links = catalogue(path)
    with Session(bind) as db, db.begin():
        db.execute(
            insert(Allergen.__table__).on_conflict_do_nothing(),
            [{"name": x} for x in sorted(ALLERGENS)],
        )
        upsert(db, Restaurant, restaurants)
        upsert(db, Dish, dishes)
        ids = [d["id"] for d in dishes]
        db.execute(delete(DishAllergen).where(DishAllergen.dish_id.in_(ids)))
        db.execute(insert(DishAllergen.__table__), links)
        for model, rows in [(Restaurant, restaurants), (Dish, dishes)]:
            actual = db.execute(
                select(model.__table__).where(model.id.in_([r["id"] for r in rows]))
            ).mappings()
            if {r["id"]: dict(r) for r in actual} != {r["id"]: r for r in rows}:
                raise ValueError(f"{model.__tablename__} readback mismatch")
        actual_links = set(
            db.execute(
                select(DishAllergen.dish_id, DishAllergen.allergen).where(
                    DishAllergen.dish_id.in_(ids)
                )
            ).all()
        )
        if actual_links != {(x["dish_id"], x["allergen"]) for x in links}:
            raise ValueError("Allergen relationship mismatch")
    return {
        "event": "catalogue_verified",
        "restaurants": len(restaurants),
        "dishes": len(dishes),
        "allergens": len(ALLERGENS),
        "dish_allergens": len(actual_links),
    }


if __name__ == "__main__":
    print(json.dumps(seed(engine)))
