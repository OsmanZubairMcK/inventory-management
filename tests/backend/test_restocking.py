"""
Tests for restocking API endpoints.
"""
from datetime import date, timedelta

import pytest

import main


@pytest.fixture(autouse=True)
def reset_restocking_orders():
    """Clear in-memory restocking orders so tests stay independent."""
    main.restocking_orders.clear()
    yield
    main.restocking_orders.clear()


def _forecasts_by_sku(client):
    return {f["item_sku"]: f for f in client.get("/api/demand").json()}


class TestRestockingEndpoints:
    """Test suite for restocking-related endpoints."""

    def test_demand_forecasts_include_pricing(self, client):
        """Test that demand forecasts expose unit cost and lead time."""
        response = client.get("/api/demand")
        assert response.status_code == 200

        for forecast in response.json():
            assert isinstance(forecast["unit_cost"], (int, float))
            assert isinstance(forecast["lead_time_days"], int)
            assert forecast["unit_cost"] > 0
            assert forecast["lead_time_days"] > 0

    def test_get_restocking_orders_empty(self, client):
        """Test that no restocking orders exist initially."""
        response = client.get("/api/restocking-orders")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_restocking_order(self, client):
        """Test submitting a valid restocking order."""
        forecasts = _forecasts_by_sku(client)
        lines = [{"sku": "WDG-001", "quantity": 10}, {"sku": "MTR-304", "quantity": 2}]

        response = client.post("/api/restocking-orders", json={"budget": 10000, "items": lines})
        assert response.status_code == 201

        order = response.json()
        assert order["order_number"] == "RST-0001"
        assert order["status"] == "Submitted"
        assert order["budget"] == 10000
        assert len(order["items"]) == 2

        for item in order["items"]:
            forecast = forecasts[item["sku"]]
            assert item["name"] == forecast["item_name"]
            assert item["unit_cost"] == forecast["unit_cost"]
            assert item["lead_time_days"] == forecast["lead_time_days"]
            assert abs(item["line_total"] - item["quantity"] * item["unit_cost"]) < 0.01

        expected_total = sum(item["line_total"] for item in order["items"])
        assert abs(order["total_cost"] - expected_total) < 0.01

    def test_restocking_order_lead_time_calculation(self, client):
        """Test that order lead time is the longest item lead time."""
        forecasts = _forecasts_by_sku(client)
        skus = ["WDG-001", "MTR-304", "FLT-405"]
        lines = [{"sku": sku, "quantity": 1} for sku in skus]

        order = client.post("/api/restocking-orders", json={"budget": 10000, "items": lines}).json()

        expected_lead = max(forecasts[sku]["lead_time_days"] for sku in skus)
        assert order["lead_time_days"] == expected_lead

        submitted = date.fromisoformat(order["submitted_date"])
        assert submitted == date.today()
        assert date.fromisoformat(order["expected_delivery"]) == submitted + timedelta(days=expected_lead)

    def test_restocking_order_ignores_client_prices(self, client):
        """Test that the server prices lines from its own data."""
        forecasts = _forecasts_by_sku(client)
        lines = [{"sku": "MTR-304", "quantity": 1, "unit_cost": 0.01}]

        order = client.post("/api/restocking-orders", json={"budget": 10000, "items": lines}).json()
        assert order["items"][0]["unit_cost"] == forecasts["MTR-304"]["unit_cost"]

    def test_restocking_order_over_budget(self, client):
        """Test that an order exceeding the budget is rejected."""
        response = client.post(
            "/api/restocking-orders",
            json={"budget": 100, "items": [{"sku": "MTR-304", "quantity": 10}]},
        )
        assert response.status_code == 400
        assert "exceeds budget" in response.json()["detail"].lower()
        assert client.get("/api/restocking-orders").json() == []

    def test_restocking_order_unknown_sku(self, client):
        """Test that an unknown SKU is rejected."""
        response = client.post(
            "/api/restocking-orders",
            json={"budget": 10000, "items": [{"sku": "NOPE-999", "quantity": 1}]},
        )
        assert response.status_code == 400
        assert "unknown sku" in response.json()["detail"].lower()

    def test_restocking_order_zero_quantity(self, client):
        """Test that non-positive quantities are rejected."""
        response = client.post(
            "/api/restocking-orders",
            json={"budget": 10000, "items": [{"sku": "WDG-001", "quantity": 0}]},
        )
        assert response.status_code == 400

    def test_restocking_order_empty_items(self, client):
        """Test that an order with no items is rejected."""
        response = client.post("/api/restocking-orders", json={"budget": 10000, "items": []})
        assert response.status_code == 400

    def test_get_restocking_orders_newest_first(self, client):
        """Test that submitted orders are listed newest first."""
        for qty in (1, 2):
            client.post(
                "/api/restocking-orders",
                json={"budget": 10000, "items": [{"sku": "WDG-001", "quantity": qty}]},
            )

        data = client.get("/api/restocking-orders").json()
        assert [o["order_number"] for o in data] == ["RST-0002", "RST-0001"]
