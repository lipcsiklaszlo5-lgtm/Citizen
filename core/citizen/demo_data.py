"""Deterministic, clearly synthetic CIVITAS data for a local city pilot.

The seed is idempotent per tenant/source, stays inside the regular validated
TwinStore ingestion path, and labels every generated fact as an assumption.
Disable with CITIZEN_DEMO_DATA=0 when using a non-demo deployment.
"""
from __future__ import annotations

import sqlite3
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from .twin import TwinStore

_DEMO = {"id": "pilot-seed", "role": "rendszergazda"}
_ZONE = ZoneInfo("Europe/Budapest")


def _at(day: date, hour: int = 12) -> str:
    return datetime.combine(day, time(hour), _ZONE).astimezone(timezone.utc).isoformat()


def _evidence(key: str, at: str) -> dict:
    return {"source_ref": f"demo://pilot/{key}", "observed_at": at,
            "valid_time": {"from": at, "to": None}, "confidence": 0.75,
            "verification": "assumption", "lineage": ["citizen-generated-pilot-fixture"]}


def _object(object_id: str, kind: str, name: str, props: dict, at: str,
            state: str | None = None) -> dict:
    obj = {"id": object_id, "type": kind, "props": {"name": name, **props},
           "provenance": _evidence(object_id, at)}
    if state is not None:
        obj["state"] = state
    return obj


def _source_exists(twin: TwinStore, tenant: str, source_id: str) -> bool:
    return twin.db.execute("SELECT 1 FROM twin_sources WHERE tenant_id=? AND source_id=?",
                           (tenant, source_id)).fetchone() is not None


def _previous_month(today: date) -> tuple[date, date, date]:
    first_this_month = today.replace(day=1)
    last_previous = first_this_month - timedelta(days=1)
    first_previous = last_previous.replace(day=1)
    saturdays = [first_previous + timedelta(days=i)
                 for i in range((last_previous - first_previous).days + 1)
                 if (first_previous + timedelta(days=i)).weekday() == 5]
    anomaly_date = saturdays[min(1, len(saturdays) - 1)]
    return first_previous, last_previous, anomaly_date


def seed_demo_city(twin: TwinStore, tenant: str,
                   today: date | None = None) -> dict:
    """Seed a small cross-domain pilot city and return a source/count summary."""
    today = today or datetime.now(_ZONE).date()
    first, last, anomaly_day = _previous_month(today)
    first_reading = first - timedelta(days=100)
    gis_id, ops_id, energy_id, water_id = (
        "pilot_gis", "pilot_ops", "pilot_iot_energy", "pilot_iot_water")
    seeded = []

    facilities = [
        ("city.pilot-school", "DEMO · Tiszavirág Általános Iskola", "building", 47.8332, 22.1284, "operational"),
        ("city.pilot-community", "DEMO · Közösségi Ház", "building", 47.8370, 22.1340, "degraded"),
        ("city.pilot-clinic", "DEMO · Városi Rendelő", "building", 47.8390, 22.1260, "operational"),
        ("city.pilot-cityhall", "DEMO · Városháza", "building", 47.8360, 22.1310, "operational"),
        ("city.pilot-park", "DEMO · Liget közpark", "park", 47.8410, 22.1370, "operational"),
        ("city.pilot-waterworks", "DEMO · Északi vízmű", "water", 47.8280, 22.1430, "operational"),
    ]
    if not _source_exists(twin, tenant, gis_id):
        observed = _at(today)
        gis_objects = [_object(fid, "Facility", name,
            {"facility_kind": facility_kind, "lat": lat, "lon": lon}, observed, state)
            for fid, name, facility_kind, lat, lon, state in facilities]
        road = _object("city.pilot-road-01", "RoadSegment", "DEMO · Kossuth utcai útszakasz",
            {"asset_tag": "DEMO-ROAD-01", "criticality": "medium", "length_m": 680,
             "road_class": "local"}, observed, "active")
        twin.put_graph(tenant, _DEMO, gis_id, "gis",
            {"objects": gis_objects + [road], "relationships": []})
        seeded.append(gis_id)

    if not _source_exists(twin, tenant, ops_id):
        observed = _at(today)
        objects = [
            _object("core.pilot-municipality", "Organization", "DEMO · Pilotvárosi Önkormányzat",
                    {"organization_kind": "municipality"}, observed),
            _object("city.pilot-water-main", "UtilityNetwork", "DEMO · Északi vízgerinc",
                    {"asset_tag": "DEMO-WATER-01", "criticality": "high", "utility_kind": "water"}, observed, "active"),
            _object("city.pilot-school-meter", "Sensor", "DEMO · Iskolai villanyóra",
                    {"asset_tag": "DEMO-METER-01", "criticality": "medium", "sensor_kind": "electricity_meter", "sampling_seconds": 3600}, observed, "active"),
            _object("city.pilot-water-sensor", "Sensor", "DEMO · Vízhálózati nyomásérzékelő",
                    {"asset_tag": "DEMO-SENSOR-02", "criticality": "high", "sensor_kind": "pressure", "sampling_seconds": 900}, observed, "active"),
            _object("city.pilot-service", "Service", "DEMO · Városi közintézmény-üzemeltetés",
                    {"service_level": "pilot", "sla_minutes": 240}, observed),
            _object("city.pilot-workorder-01", "WorkOrder", "DEMO · Közösségi Ház kazánellenőrzése",
                    {"occurred_at": _at(today - timedelta(days=2)), "severity": "medium",
                     "due_at": _at(today + timedelta(days=3)), "priority": 2},
                    _at(today), "open"),
            _object("city.pilot-event-traffic", "Event", "DEMO · Útfelbontás miatti forgalomkorlátozás",
                    {"occurred_at": _at(today - timedelta(days=1), 8), "severity": "medium"},
                    _at(today)),
            _object("city.pilot-event-water", "Event", "DEMO · Nyomásingadozás a vízgerincen",
                    {"occurred_at": _at(today - timedelta(days=3), 9), "severity": "high"},
                    _at(today)),
            _object("city.pilot-event-energy", "Event", "DEMO · Kazánriasztás az iskolában",
                    {"occurred_at": _at(anomaly_day, 13), "severity": "high"}, _at(today)),
            _object("city.pilot-warehouse", "Warehouse", "DEMO · Városüzemeltetési telephely",
                    {"lat": 47.8300, "lon": 22.1400, "capacity_m2": 850,
                     "temperature_controlled": False}, observed),
            _object("logistics.pilot-vehicle", "Vehicle", "DEMO · Városüzemeltetési jármű",
                    {"asset_tag": "DEMO-VEH-01", "criticality": "medium",
                     "vehicle_kind": "service_van", "capacity_kg": 1200}, observed, "active"),
            _object("logistics.pilot-route", "Route", "DEMO · Északi karbantartási útvonal",
                    {"asset_tag": "DEMO-ROUTE-01", "criticality": "low",
                     "mode": "road", "capacity_kg": 1200}, observed, "active"),
            _object("logistics.pilot-shipment", "Shipment", "DEMO · Közterületi javítóanyag-szállítmány",
                    {"occurred_at": _at(today - timedelta(days=1)), "severity": "low",
                     "weight_kg": 340, "eta": _at(today + timedelta(days=1)),
                     "load_reference": "DEMO-LOAD-001"}, observed, "in_transit"),
            _object("industrial.pilot-park", "IndustrialPark", "DEMO · Keleti Ipari Park",
                    {"lat": 47.8200, "lon": 22.1550, "zone_code": "DEMO-Z1", "area_ha": 18.5}, observed),
            _object("industrial.pilot-line", "ProductionLine", "DEMO · Mintagyártó sor",
                    {"asset_tag": "DEMO-LINE-01", "criticality": "medium",
                     "process_code": "DEMO-PROC", "rated_output": 120,
                     "output_unit": "unit/hour"}, observed, "active"),
        ]
        edges = [
            {"source": fid, "type": "operated_by", "target": "core.pilot-municipality"}
            for fid, name, facility_kind, *_ in facilities
            if facility_kind not in {"park", "water"}
        ]
        edges += [
            {"source": "city.pilot-school", "type": "serves", "target": "city.pilot-service"},
            {"source": "city.pilot-community", "type": "serves", "target": "city.pilot-service"},
            {"source": "city.pilot-school", "type": "measured_by", "target": "city.pilot-school-meter"},
            {"source": "city.pilot-school-meter", "type": "located_at", "target": "city.pilot-school"},
            {"source": "city.pilot-waterworks", "type": "measured_by", "target": "city.pilot-water-sensor"},
            {"source": "city.pilot-water-sensor", "type": "located_at", "target": "city.pilot-waterworks"},
            {"source": "city.pilot-water-main", "type": "located_at", "target": "city.pilot-waterworks"},
            {"source": "city.pilot-event-water", "type": "affects", "target": "city.pilot-waterworks"},
            {"source": "city.pilot-event-energy", "type": "affects", "target": "city.pilot-school"},
            {"source": "city.pilot-event-traffic", "type": "affects", "target": "city.pilot-road-01"},
            {"source": "city.pilot-workorder-01", "type": "affects", "target": "city.pilot-community"},
            {"source": "city.pilot-workorder-01", "type": "assigned_to", "target": "core.pilot-municipality"},
            {"source": "logistics.pilot-vehicle", "type": "located_at", "target": "city.pilot-warehouse"},
            {"source": "logistics.pilot-vehicle", "type": "uses_route", "target": "logistics.pilot-route"},
            {"source": "logistics.pilot-shipment", "type": "uses_route", "target": "logistics.pilot-route"},
            {"source": "logistics.pilot-shipment", "type": "stored_at", "target": "city.pilot-warehouse"},
            {"source": "industrial.pilot-line", "type": "located_at", "target": "industrial.pilot-park"},
            {"source": "industrial.pilot-line", "type": "part_of", "target": "industrial.pilot-park"},
        ]
        twin.put_graph(tenant, _DEMO, ops_id, "manual",
                       {"objects": objects, "relationships": edges})
        seeded.append(ops_id)

    if not _source_exists(twin, tenant, energy_id):
        energy = []
        cursor = first_reading
        while cursor <= last:
            if cursor.weekday() == 5:
                for facility_id, base, label in (
                    ("city.pilot-school", 120.0, "school"),
                    ("city.pilot-community", 85.0, "community"),
                    ("city.pilot-clinic", 175.0, "clinic"),
                    ("city.pilot-cityhall", 95.0, "cityhall"),
                ):
                    value = base
                    if facility_id == "city.pilot-school" and cursor == anomaly_day:
                        value = base * 2.2
                    energy.append({"id": f"pilot-energy-{label}-{cursor.isoformat()}",
                        "target_id": facility_id, "metric": "energy_consumption",
                        "value": value, "unit": "kWh", "observed_at": _at(cursor),
                        "confidence": 0.75, "verification": "assumption"})
            cursor += timedelta(days=1)
        twin.ingest_observations(tenant, _DEMO, energy_id, energy)
        seeded.append(energy_id)

    if not _source_exists(twin, tenant, water_id):
        readings = []
        for offset, value in enumerate((3.4, 3.3, 3.2, 2.1, 2.3)):
            day = today - timedelta(days=4 - offset)
            readings.append({"id": f"pilot-pressure-{day.isoformat()}",
                "target_id": "city.pilot-water-main", "metric": "pressure",
                "value": value, "unit": "bar", "observed_at": _at(day, 9),
                "confidence": 0.7, "verification": "assumption"})
        twin.ingest_observations(tenant, _DEMO, water_id, readings)
        seeded.append(water_id)

    graph = twin.graph(tenant, _DEMO, "elemzes")
    return {"enabled": True, "synthetic": True, "tenant_id": tenant,
            "seeded_sources": seeded, "source_ids": [gis_id, ops_id, energy_id, water_id],
            "object_count": len(graph["objects"]),
            "relationship_count": len(graph["relationships"]),
            "energy_period": {"from": first.isoformat(), "to": last.isoformat(),
                              "anomaly_date": anomaly_day.isoformat()},
            "audit_valid": graph["audit"]["valid"]}


def demo_month(today: date | None = None) -> tuple[str, str]:
    """ISO bounds for the previous complete local calendar month."""
    today = today or datetime.now(_ZONE).date()
    first_this_month = today.replace(day=1)
    last_previous = first_this_month - timedelta(days=1)
    return last_previous.replace(day=1).isoformat(), last_previous.isoformat()
