"""Small multi-tenant test fixtures for Backend tests until Agent A's seed exists."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from backend.auth.jwt import create_access_token
from backend.auth.passwords import hash_password
from backend.db import SessionLocal
from backend.models import DailyEntry, Item, Restaurant, RestaurantMember, User


def seed_test_world() -> dict:
    """Create Owner A (2 restaurants), Owner B (1 restaurant), managers, staff, items, entries."""
    db = SessionLocal()
    pw = hash_password("TestPass123!")

    owner_a = User(name="Owner A", email="owner_a@test.app", password_hash=pw, role="owner", is_active=True)
    owner_b = User(name="Owner B", email="owner_b@test.app", password_hash=pw, role="owner", is_active=True)
    db.add_all([owner_a, owner_b])
    db.flush()

    r1 = Restaurant(
        owner_id=owner_a.id,
        name="Owner A Kitchen 1",
        city="Hyderabad",
        country_code="IN",
        lat=17.38405,
        lon=78.45636,
        timezone="Asia/Kolkata",
    )
    r2 = Restaurant(
        owner_id=owner_a.id,
        name="Owner A Kitchen 2",
        city="Mumbai",
        country_code="IN",
        lat=19.07283,
        lon=72.88261,
        timezone="Asia/Kolkata",
    )
    r3 = Restaurant(
        owner_id=owner_b.id,
        name="Owner B Kitchen",
        city="Delhi",
        country_code="IN",
        lat=28.65195,
        lon=77.23149,
        timezone="Asia/Kolkata",
    )
    db.add_all([r1, r2, r3])
    db.flush()

    mgr1 = User(name="Manager 1", email="mgr1@test.app", password_hash=pw, role="manager", created_by=owner_a.id, is_active=True)
    staff1 = User(name="Staff 1", email="staff1@test.app", password_hash=pw, role="staff", created_by=owner_a.id, is_active=True)
    mgr2 = User(name="Manager 2", email="mgr2@test.app", password_hash=pw, role="manager", created_by=owner_a.id, is_active=True)
    staff2 = User(name="Staff 2", email="staff2@test.app", password_hash=pw, role="staff", created_by=owner_a.id, is_active=True)
    mgr_b = User(name="Manager B", email="mgr_b@test.app", password_hash=pw, role="manager", created_by=owner_b.id, is_active=True)
    staff_b = User(name="Staff B", email="staff_b@test.app", password_hash=pw, role="staff", created_by=owner_b.id, is_active=True)
    db.add_all([mgr1, staff1, mgr2, staff2, mgr_b, staff_b])
    db.flush()

    db.add_all([
        RestaurantMember(user_id=mgr1.id, restaurant_id=r1.id, role="manager", created_by=owner_a.id),
        RestaurantMember(user_id=staff1.id, restaurant_id=r1.id, role="staff", created_by=owner_a.id),
        RestaurantMember(user_id=mgr2.id, restaurant_id=r2.id, role="manager", created_by=owner_a.id),
        RestaurantMember(user_id=staff2.id, restaurant_id=r2.id, role="staff", created_by=owner_a.id),
        RestaurantMember(user_id=mgr_b.id, restaurant_id=r3.id, role="manager", created_by=owner_b.id),
        RestaurantMember(user_id=staff_b.id, restaurant_id=r3.id, role="staff", created_by=owner_b.id),
    ])

    item_r1 = Item(
        restaurant_id=r1.id,
        name="Chicken",
        unit="kg",
        shelf_life_days=1,
        delivery_gap_days=1,
        cost_per_unit=240.0,
        is_active=True,
    )
    item_r1_rice = Item(
        restaurant_id=r1.id,
        name="Rice",
        unit="kg",
        shelf_life_days=180,
        delivery_gap_days=7,
        cost_per_unit=70.0,
        is_active=True,
    )
    item_r2 = Item(
        restaurant_id=r2.id,
        name="Mutton",
        unit="kg",
        shelf_life_days=1,
        delivery_gap_days=1,
        cost_per_unit=680.0,
        is_active=True,
    )
    item_r3 = Item(
        restaurant_id=r3.id,
        name="Fish",
        unit="kg",
        shelf_life_days=1,
        delivery_gap_days=1,
        cost_per_unit=320.0,
        is_active=True,
    )
    db.add_all([item_r1, item_r1_rice, item_r2, item_r3])
    db.flush()

    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    yesterday = today - timedelta(days=1)

    e_r1_sub_today = DailyEntry(
        restaurant_id=r1.id,
        item_id=item_r1.id,
        entry_date=today,
        opening=5.0,
        delivered=40.0,
        closing=4.0,
        wasted=1.0,
        consumption=40.0,
        status="submitted",
        entered_by=staff1.id,
        entered_by_role="staff",
    )
    e_r1_app_today = DailyEntry(
        restaurant_id=r1.id,
        item_id=item_r1_rice.id,
        entry_date=today,
        opening=20.0,
        delivered=50.0,
        closing=45.0,
        wasted=0.0,
        consumption=25.0,
        status="approved",
        entered_by=staff1.id,
        entered_by_role="staff",
        approved_by=mgr1.id,
    )
    e_r1_sub_yesterday = DailyEntry(
        restaurant_id=r1.id,
        item_id=item_r1.id,
        entry_date=yesterday,
        opening=4.0,
        delivered=35.0,
        closing=5.0,
        wasted=1.0,
        consumption=33.0,
        status="submitted",
        entered_by=staff1.id,
        entered_by_role="staff",
    )
    e_r2_sub_today = DailyEntry(
        restaurant_id=r2.id,
        item_id=item_r2.id,
        entry_date=today,
        opening=2.0,
        delivered=15.0,
        closing=1.0,
        wasted=0.5,
        consumption=15.5,
        status="submitted",
        entered_by=staff2.id,
        entered_by_role="staff",
    )
    e_r3_sub_today = DailyEntry(
        restaurant_id=r3.id,
        item_id=item_r3.id,
        entry_date=today,
        opening=2.0,
        delivered=12.0,
        closing=1.5,
        wasted=0.5,
        consumption=12.0,
        status="submitted",
        entered_by=staff_b.id,
        entered_by_role="staff",
    )
    db.add_all([e_r1_sub_today, e_r1_app_today, e_r1_sub_yesterday, e_r2_sub_today, e_r3_sub_today])
    db.commit()

    users = {
        "owner_a": owner_a,
        "owner_b": owner_b,
        "mgr1": mgr1,
        "staff1": staff1,
        "mgr2": mgr2,
        "staff2": staff2,
        "mgr_b": mgr_b,
        "staff_b": staff_b,
    }
    tokens = {k: create_access_token(u.id, u.role) for k, u in users.items()}

    data = {
        "users": {k: u.id for k, u in users.items()},
        "tokens": tokens,
        "restaurants": {"r1": r1.id, "r2": r2.id, "r3": r3.id},
        "items": {"r1_chicken": item_r1.id, "r1_rice": item_r1_rice.id, "r2_mutton": item_r2.id, "r3_fish": item_r3.id},
        "entries": {
            "r1_sub_today": e_r1_sub_today.id,
            "r1_app_today": e_r1_app_today.id,
            "r1_sub_yesterday": e_r1_sub_yesterday.id,
            "r2_sub_today": e_r2_sub_today.id,
            "r3_sub_today": e_r3_sub_today.id,
        },
        "today": today.isoformat(),
        "yesterday": yesterday.isoformat(),
    }
    db.close()
    return data
