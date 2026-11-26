import io
import time
import zipfile

from PIL import Image


def _wait(client, job_id, timeout=30):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = client.get(f"/api/jobs/{job_id}").json()["data"]
        if j["status"] in ("done", "failed", "cancelled"):
            return j
        time.sleep(0.2)
    raise AssertionError("job timeout")


def _png(color=(200, 50, 50), size=(64, 48)):
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, "PNG")
    return b.getvalue()


def test_auth_required():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    assert c.get("/api/datasets").status_code == 401
    assert c.post("/api/auth/login", json={"username": "x", "password": "y"}).json()["error"]["code"] == 401


def test_catalog(client):
    img = client.get("/api/augmentations?type=image").json()["data"]
    txt = client.get("/api/augmentations?type=text").json()["data"]
    assert {a["name"] for a in img} >= {"flip_h", "rotate", "hsv_shift"}
    assert {a["name"] for a in txt} >= {"synonym_replace", "remove_diacritics"}


def test_text_flow_vietnamese_csv(client):
    ds = client.post("/api/datasets", json={"name": "vi", "type": "text"}).json()["data"]
    csv_bytes = "id,text\n1,Bộ phim này rất hay và đồ ăn ngon\n2,Nhân viên thông minh nhưng dịch vụ tệ\n".encode("utf-8")
    r = client.post(f"/api/datasets/{ds['id']}/items", files=[("files", ("d.csv", csv_bytes, "text/csv"))])
    assert r.status_code == 201 and r.json()["data"]["added"] == 2
    items = client.get(f"/api/datasets/{ds['id']}/items?q=phim").json()["data"]
    assert items["total"] == 1

    pipe = {"steps": [{"name": "synonym_replace", "params": {"ratio": 0.5}}, {"name": "typo", "p": 0.5}],
            "copies": 3, "include_original": True, "seed": 7}
    pv = client.post(f"/api/datasets/{ds['id']}/augment/preview", json={"pipeline": pipe}).json()["data"]
    assert pv["type"] == "text" and len(pv["results"]) == 3

    job = client.post(f"/api/datasets/{ds['id']}/jobs", json=pipe).json()["data"]
    j = _wait(client, job["id"])
    assert j["status"] == "done" and j["result_count"] == 6
    csv_out = client.get(f"/api/jobs/{job['id']}/download?format=csv")
    assert csv_out.status_code == 200 and "original" in csv_out.text and "augmented" in csv_out.text
    js = client.get(f"/api/jobs/{job['id']}/download?format=json").json()
    assert len(js) == 8  # 2 gốc + 6 tăng cường
    assert client.delete(f"/api/jobs/{job['id']}").status_code == 200
    assert client.delete(f"/api/datasets/{ds['id']}").status_code == 200


def test_text_txt_and_json(client):
    ds = client.post("/api/datasets", json={"name": "en", "type": "text"}).json()["data"]
    files = [("files", ("a.txt", b"first line\n\nsecond line here\n", "text/plain")),
             ("files", ("b.json", b'[{"text": "json item"}, "plain string"]', "application/json"))]
    r = client.post(f"/api/datasets/{ds['id']}/items", files=files)
    assert r.json()["data"]["added"] == 4


def test_image_flow(client):
    ds = client.post("/api/datasets", json={"name": "img", "type": "image"}).json()["data"]
    zb = io.BytesIO()
    with zipfile.ZipFile(zb, "w") as z:
        z.writestr("a.png", _png())
        z.writestr("sub/b.png", _png((10, 200, 30)))
        z.writestr("readme.txt", "bo qua")
    r = client.post(f"/api/datasets/{ds['id']}/items", files=[("files", ("imgs.zip", zb.getvalue(), "application/zip"))])
    assert r.json()["data"]["added"] == 2
    bad = client.post(f"/api/datasets/{ds['id']}/items", files=[("files", ("x.png", b"not an image", "image/png"))])
    assert bad.status_code == 400

    items = client.get(f"/api/datasets/{ds['id']}/items").json()["data"]["items"]
    iid = items[0]["id"]
    assert client.get(f"/api/datasets/{ds['id']}/items/{iid}/thumb").headers["content-type"] == "image/jpeg"
    assert client.get(f"/api/datasets/{ds['id']}/items/{iid}/file").status_code == 200

    steps = [{"name": n} for n in ["flip_h", "rotate", "random_crop", "brightness", "contrast", "blur",
                                   "gaussian_noise", "hsv_shift", "grayscale", "resize", "flip_v"]]
    pv = client.post(f"/api/datasets/{ds['id']}/augment/preview", json={"pipeline": {"steps": steps, "copies": 2}}).json()["data"]
    assert pv["results"][0]["image"].startswith("data:image/")

    job = client.post(f"/api/datasets/{ds['id']}/jobs",
                      json={"steps": steps[:3], "copies": 2, "mode": "separate", "include_original": True}).json()["data"]
    j = _wait(client, job["id"])
    assert j["status"] == "done" and j["result_count"] == 2 * 3 * 2
    res = client.get(f"/api/jobs/{job['id']}/results").json()["data"]["items"]
    assert client.get(f"/api/jobs/{job['id']}/results/{res[0]['id']}/file").status_code == 200
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/jobs/{job['id']}/download").content))
    names = z.namelist()
    assert "manifest.csv" in names and sum(n.startswith("augmented/") for n in names) == 12
    assert sum(n.startswith("original/") for n in names) == 2


def test_validation(client):
    ds = client.post("/api/datasets", json={"name": "t", "type": "text"}).json()["data"]
    r = client.post(f"/api/datasets/{ds['id']}/jobs", json={"steps": [{"name": "flip_h"}]})
    assert r.status_code == 400  # flip_h không dành cho text (và dataset rỗng)
    assert client.post("/api/datasets", json={"name": "", "type": "text"}).status_code == 422
    assert client.get("/api/datasets/nope").status_code == 404
