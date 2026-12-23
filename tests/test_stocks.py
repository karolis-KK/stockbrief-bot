import pytest

@pytest.mark.parametrize(
    "payload, expected_field",
    [
        ({"ticker": ""}, "ticker"),
        ({"ticker": " "}, "ticker"),
        ({"ticker": "ABCDEFGHIJKLMNOP"}, "ticker"),
        ({"ticker": "AMD", "asset_type": "CRYPTO"}, "asset_type"),
        ({}, "ticker"),
    ],
)
def test_invalid_stock_creation(client, payload, expected_field):
    create_response = client.post("/stocks", json=payload)

    data = create_response.json()

    assert create_response.status_code == 422
    assert data["detail"][0]["loc"] == ["body", expected_field]

@pytest.mark.parametrize(
    "payload, expected_field",
    [
        ({"limit": 0}, "limit"),
        ({"limit": 101}, "limit"),
        ({"offset": -1}, "offset"),
        ({"limit": "hello"}, "limit"),
        ({"asset_type": "CRYPTO"}, "asset_type"),
    ]
)
def test_invalid_query_parameters(client, payload, expected_field):
    get_response = client.get(
        "/stocks",
        params=payload,
    )

    data = get_response.json()

    assert get_response.status_code == 422
    assert data["detail"][0]["loc"] == ["query", expected_field]

def test_create_stock(client):
    create_response = client.post(
        "/stocks",
        json={"ticker": " nvda "},
    )

    data = create_response.json()

    assert create_response.status_code == 201
    assert data["ticker"] == "NVDA"
    assert data["asset_type"] == "STOCK"
    assert data["total"] == 1

def test_duplicate_stock(client):
    create_response = client.post(
        "/stocks",
        json={"ticker": "AMD"},
    )

    data = create_response.json()
            
    assert create_response.status_code == 201
    assert data["ticker"] == "AMD"
    assert data["asset_type"] == "STOCK"
    assert data["total"] == 1

    create_response = client.post(
        "/stocks",
        json={"ticker": "AMD"},
    )

    assert create_response.status_code == 409

def test_get_existing_stock(client):
    create_response = client.post(
        "/stocks",
        json={"ticker": "NVDA"},
    )

    assert create_response.status_code == 201
    
    get_response = client.get(
        "/stocks/nvda",
    )

    data = get_response.json()

    assert get_response.status_code == 200
    assert data["ticker"] == "NVDA"
    assert data["asset_type"] == "STOCK"
    assert data["in_watchlist"] == True

def test_get_missing_stock(client):
    response = client.get(
        "/stocks/ANT"
    )
    assert response.status_code == 404

def test_delete_etf(client):
    create_response = client.post(
        "/stocks",
        json={"ticker": "VOO", "asset_type": "ETF"}
    )

    assert create_response.status_code == 201

    delete_response = client.delete("/stocks/VOO")

    data = delete_response.json()

    assert delete_response.status_code == 200
    assert data["asset_type"] == "ETF"
    assert data["total"] == 0

    get_response = client.get(
        "/stocks/voo",
    )

    assert get_response.status_code == 404

def test_empty_watchlist(client):
    get_response = client.get(
        "/stocks"
    )

    data = get_response.json()

    assert get_response.status_code == 200
    assert len(data["stocks"]) == 0
    assert data["total"] == 0
    assert data["count"] == 0

@pytest.mark.parametrize(
    "payload, expected_stocks, count, total",
    [
        ({"limit": 2}, ["AMD", "NVDA"], 2, 5),
        ({"offset": 3}, ["VOO", "QQQ"], 2, 5),
        ({"offset": 100}, [], 0, 5),
        ({"asset_type": "stock"}, ["AMD", "NVDA", "MSFT"], 3, 3),
        ({"asset_type": "etf", "limit": 1}, ["VOO"], 1, 2),
        ({"asset_type": "ETF", "offset": 1}, ["QQQ"], 1, 2),
    ]
)
def test_filtering_pagination(populated_client, payload, expected_stocks, count, total):
    get_response = populated_client.get("/stocks", params=payload)

    data = get_response.json()

    assert get_response.status_code == 200
    assert data["stocks"] == expected_stocks
    assert data["count"] == count
    assert data["total"] == total