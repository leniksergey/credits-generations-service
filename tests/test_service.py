from concurrent.futures import ThreadPoolExecutor

U = "u1"


def topup(c, amount=100, payment_id="p1", user=U):
    return c.post("/topup", json={"user_id": user, "payment_id": payment_id, "amount": amount})


def gen(c, user=U):
    return c.post("/generations", json={"user_id": user})


def bal(c, user=U):
    return c.get("/balance", params={"user_id": user}).json()


def test_insufficient_credits(client):
    topup(client, 5)
    assert gen(client).status_code == 402
    assert bal(client)["balance"] == 5


def test_duplicate_payment_id(client):
    assert topup(client).json()["applied"] is True
    assert topup(client).json()["applied"] is False
    assert bal(client)["balance"] == 100
    assert topup(client, amount=50).status_code == 409  # тот же payment_id, другая сумма


def test_topup_validation(client):
    assert topup(client, 0).status_code == 422
    assert topup(client, -5, "p2").status_code == 422


def test_refund_on_failure(client):
    topup(client)
    gid = gen(client).json()["id"]
    assert bal(client)["balance"] == 90
    r = client.post(f"/generations/{gid}/complete", json={"ok": False})
    assert r.json()["status"] == "failed"
    b = bal(client)
    assert b["balance"] == 100
    assert [o["kind"] for o in b["operations"]] == ["topup", "charge", "refund"]


def test_repeated_complete(client):
    topup(client)
    gid = gen(client).json()["id"]
    url = f"/generations/{gid}/complete"
    for _ in range(3):
        assert client.post(url, json={"ok": False}).status_code == 200
    assert bal(client)["balance"] == 100  # вернули один раз
    assert client.post(url, json={"ok": True}).status_code == 409


def test_complete_ok_and_errors(client):
    topup(client)
    gid = gen(client).json()["id"]
    assert client.post(f"/generations/{gid}/complete", json={"ok": True}).json()["status"] == "done"
    assert client.post(f"/generations/{gid}/complete", json={"ok": True}).status_code == 200
    assert client.post(f"/generations/{gid}/complete", json={"ok": False}).status_code == 409
    assert bal(client)["balance"] == 90
    assert client.post("/generations/999/complete", json={"ok": True}).status_code == 404


def test_concurrent_charges_never_overspend(client):
    topup(client, 100)
    with ThreadPoolExecutor(20) as ex:
        codes = list(ex.map(lambda _: gen(client).status_code, range(20)))
    assert codes.count(201) == 10 and codes.count(402) == 10
    b = bal(client)
    assert b["balance"] == 0
    assert sum(o["amount"] for o in b["operations"]) == 0


def test_concurrent_same_payment_credited_once(client):
    with ThreadPoolExecutor(10) as ex:
        list(ex.map(lambda _: topup(client, 100, "same"), range(10)))
    assert bal(client)["balance"] == 100


def test_concurrent_complete_refunds_once(client):
    topup(client)
    gid = gen(client).json()["id"]
    with ThreadPoolExecutor(10) as ex:
        list(ex.map(lambda _: client.post(f"/generations/{gid}/complete", json={"ok": False}), range(10)))
    assert bal(client)["balance"] == 100
