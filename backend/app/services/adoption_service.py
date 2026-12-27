"""
Adoption metrics: suppliers onboarded/active, buyers, transaction volume,
repeat orders, geographic coverage. Counts only, no personal details.

Grouping is done in Python (one light query per table) so it behaves the
same on PostgreSQL and SQLite. Fine at current scale; move to SQL
GROUP BY if tables reach hundreds of thousands of rows.
"""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.inventory_lot import InventoryLot
from app.models.order import Order

SUPPLIER_ROLES = ("fisher", "supplier")
SOLD_STATUSES = ("paid", "confirmed", "preparing", "dispatched", "delivered", "completed")


def _v(x):
    return None if x is None else str(getattr(x, "value", x)).lower()


def _aware(d):
    if d is None:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _month(d):
    return d.strftime("%Y-%m") if d else None


def _clean(s):
    s = (s or "").strip()
    return s.title() if s else "Unspecified"


def build_adoption_metrics(db: Session, days: int = 30) -> dict:
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)

    users = db.query(User).all()
    real = [u for u in users
            if not getattr(u, "is_lead", False) and not getattr(u, "is_demo", False)]
    suppliers = [u for u in real if _v(u.role) in SUPPLIER_ROLES]
    buyers = [u for u in real if _v(u.role) == "buyer"]

    lots = db.query(InventoryLot).all()
    orders = db.query(Order).all()
    sold = [o for o in orders if _v(o.status) in SOLD_STATUSES]

    # ── Suppliers ──
    by_role = defaultdict(int)
    for u in suppliers:
        by_role[_v(u.role)] += 1
    onboard_by_month = defaultdict(int)
    for u in suppliers:
        onboard_by_month[_month(_aware(u.created_at))] += 1
    cum, running = [], 0
    for m in sorted(k for k in onboard_by_month if k):
        running += onboard_by_month[m]
        cum.append({"month": m, "new": onboard_by_month[m], "cumulative": running})

    supplier_ids = {u.id for u in suppliers}
    active_ids = set()
    for l in lots:
        c = _aware(l.created_at)
        if l.source_user_id in supplier_ids and c and c >= since:
            active_ids.add(l.source_user_id)
    try:
        from app.models.catch_draft import CatchDraft
        for d in db.query(CatchDraft).all():
            c = _aware(d.created_at)
            if d.fisher_id in supplier_ids and c and c >= since:
                active_ids.add(d.fisher_id)
    except Exception:
        pass
    supplier_active_status = sum(1 for u in suppliers if _v(getattr(u, "account_status", None)) == "active")

    # ── Buyers ──
    buyer_ids = {u.id for u in buyers}
    orders_by_buyer = defaultdict(list)
    for o in sold:
        orders_by_buyer[o.buyer_id].append(o)
    active_buyers = {o.buyer_id for o in sold
                     if _aware(o.created_at) and _aware(o.created_at) >= since}
    buyer_loc = defaultdict(int)
    for u in buyers:
        buyer_loc[_clean(u.location)] += 1

    # ── Transactions ──
    gmv_by_month = defaultdict(lambda: {"orders": 0, "kg": 0.0, "kes": 0.0})
    for o in sold:
        m = _month(_aware(o.created_at))
        gmv_by_month[m]["orders"] += 1
        gmv_by_month[m]["kg"] += float(o.quantity_kg or 0)
        gmv_by_month[m]["kes"] += float(o.total_kes or 0)
    window = [o for o in sold if _aware(o.created_at) and _aware(o.created_at) >= since]

    # ── Repeat orders ──
    repeaters = {b: os_ for b, os_ in orders_by_buyer.items() if len(os_) >= 2}
    ordering_buyers = len(orders_by_buyer)

    # ── Geography ──
    sites = defaultdict(lambda: {"lots": 0, "kg": 0.0, "suppliers": set()})
    for l in lots:
        k = _clean(l.landing_site)
        sites[k]["lots"] += 1
        sites[k]["kg"] += float(l.weight_kg or 0)
        if l.source_user_id:
            sites[k]["suppliers"].add(l.source_user_id)
    supplier_loc = defaultdict(int)
    for u in suppliers:
        supplier_loc[_clean(u.location)] += 1

    return {
        "window_days": days,
        "generated_at": now.isoformat(),
        "suppliers": {
            "onboarded_total": len(suppliers),
            "by_role": dict(by_role),
            "active_in_window": len(active_ids),
            "active_rate_pct": round(100 * len(active_ids) / len(suppliers)) if suppliers else 0,
            "account_status_active": supplier_active_status,
            "onboarding_trend": cum,
            "note": "Active = created a lot or submitted a catch draft in the window. Leads and demo accounts excluded.",
        },
        "buyers": {
            "registered_total": len(buyers),
            "ever_ordered": ordering_buyers,
            "active_in_window": len(active_buyers & buyer_ids) if buyer_ids else len(active_buyers),
            "by_location": dict(sorted(buyer_loc.items(), key=lambda x: -x[1])),
        },
        "transactions": {
            "orders_total": len(sold),
            "kg_total": round(sum(float(o.quantity_kg or 0) for o in sold), 1),
            "gmv_kes_total": round(sum(float(o.total_kes or 0) for o in sold)),
            "orders_in_window": len(window),
            "kg_in_window": round(sum(float(o.quantity_kg or 0) for o in window), 1),
            "gmv_kes_in_window": round(sum(float(o.total_kes or 0) for o in window)),
            "by_month": [{"month": m, "orders": v["orders"], "kg": round(v["kg"], 1),
                          "gmv_kes": round(v["kes"])}
                         for m, v in sorted((k, v) for k, v in gmv_by_month.items() if k)],
            "note": "Counts orders paid or beyond (paid, confirmed, preparing, dispatched, delivered, completed).",
        },
        "repeat_orders": {
            "repeat_buyers": len(repeaters),
            "repeat_rate_pct": round(100 * len(repeaters) / ordering_buyers) if ordering_buyers else 0,
            "orders_from_repeat_buyers": sum(len(v) for v in repeaters.values()),
        },
        "geography": {
            "landing_sites_active": len([s for s in sites if s != "Unspecified"]),
            "landing_sites": sorted(
                [{"site": s, "lots": v["lots"], "kg": round(v["kg"], 1),
                  "suppliers": len(v["suppliers"])} for s, v in sites.items()],
                key=lambda x: -x["kg"]),
            "supplier_locations": dict(sorted(supplier_loc.items(), key=lambda x: -x[1])),
            "buyer_locations": dict(sorted(buyer_loc.items(), key=lambda x: -x[1])),
        },
    }