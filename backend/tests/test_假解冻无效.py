"""假解冻票关不掉真冻灯：单独测红，且冻灯令牌原样不动。"""
from conftest import 备桥缆, 活冻窗


def test_假解冻票红且真冻灯不动(client):
    备桥缆(client)
    冻 = client.post("/开冻", json={"域号": "域甲"}).json()
    r = client.post("/假解冻", json={"票号": "假票-不存在"})
    assert r.status_code == 200
    包 = r.json()
    assert 包["ok"] is False
    assert 包["错码"] == "假解冻无效"
    assert 包["账号"]
    窗 = 活冻窗(client)
    assert 窗 is not None
    assert 窗["冻灯"] == 1                      # 真冻灯关不掉
    assert 窗["令牌号"] == 冻["令牌号"]          # 令牌原样
    账 = client.get("/冻挂拒账").json()
    assert any(x["错码"] == "假解冻无效" for x in 账)


def test_空票号也是假解冻(client):
    备桥缆(client)
    client.post("/开冻", json={"域号": "域甲"})
    r = client.post("/假解冻", json={"票号": ""})
    包 = r.json()
    assert 包["ok"] is False and 包["错码"] == "假解冻无效"
    assert 活冻窗(client)["冻灯"] == 1


def test_假解冻后强挂依旧红(client):
    备桥缆(client)
    client.post("/开冻", json={"域号": "域甲"})
    client.post("/假解冻", json={"票号": "假票-9"})
    r = client.post("/冻窗强挂", json={"域号": "域甲"})
    assert r.json()["ok"] is False
    assert r.json()["错码"] == "冻窗令牌空"


def test_半写拉起后冻灯令牌栏都空(client):
    备桥缆(client)
    r = client.post("/开冻半写拉起", json={"域号": "域甲"})
    包 = r.json()
    assert 包["ok"] is False and 包["错码"] == "令牌半写拉起"
    assert 包["冻灯"] == 0 and 包["令牌号"] == ""  # 禁假写绿
    assert 活冻窗(client) is None
    # 半写后还能正经开冻
    再 = client.post("/开冻", json={"域号": "域甲"}).json()
    assert 再["ok"] is True and 再["令牌号"].startswith("冻令")


def test_真冻号票仍可正常解冻(client):
    备桥缆(client)
    冻 = client.post("/开冻", json={"域号": "域甲"}).json()
    r = client.post("/假解冻", json={"票号": 冻["冻号"]})
    包 = r.json()
    assert 包["ok"] is True and 包["冻灯"] == 0 and 包["令牌号"] == ""
    assert 活冻窗(client) is None
