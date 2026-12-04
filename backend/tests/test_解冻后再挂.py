"""解冻拨杆一齐清冻灯和令牌；再挂走新会话水位，可点验。"""
from conftest import 备桥缆, 活冻窗


def test_解冻清灯清令牌(client):
    备桥缆(client)
    冻 = client.post("/开冻", json={"域号": "域甲"}).json()
    r = client.post("/解冻", json={"域号": "域甲"})
    assert r.status_code == 200
    包 = r.json()
    assert 包["ok"] is True
    assert 包["冻灯"] == 0
    assert 包["令牌号"] == ""
    assert 包["会话水位"] == str(int(冻["会话水位"]) + 1)
    assert 活冻窗(client) is None
    窗 = client.get("/冻窗台账").json()
    行 = next(x for x in 窗 if x["冻号"] == 冻["冻号"])
    assert 行["态"] == "解" and 行["冻灯"] == 0 and 行["令牌号"] == ""


def test_解冻后再挂走新水位(client):
    备桥缆(client)
    冻 = client.post("/开冻", json={"域号": "域甲"}).json()
    client.post("/解冻", json={"域号": "域甲"})
    r = client.post("/解冻后再挂", json={"域号": "域甲"})
    包 = r.json()
    assert r.status_code == 200 and 包["ok"] is True
    新水位 = str(int(冻["会话水位"]) + 1)
    assert 包["冻会话水位"] == 新水位  # 新水位可点验
    assert 包["令牌号"] == ""
    缆 = client.get("/挂缆单").json()[0]
    assert 缆["冻会话水位"] == 新水位
    assert 缆["令牌号"] == ""


def test_再冻后再挂水位再递增且持新令牌(client):
    备桥缆(client)
    冻一 = client.post("/开冻", json={"域号": "域甲"}).json()
    挂一 = client.post("/冻窗挂缆", json={"令牌号": 冻一["令牌号"]}).json()
    assert 挂一["冻会话水位"] == 冻一["会话水位"]
    client.post("/强拆挂缆", json={"缆号": 挂一["缆号"]})  # 卸缆腾空口
    解一 = client.post("/解冻", json={"域号": "域甲"}).json()
    assert 解一["会话水位"] == str(int(冻一["会话水位"]) + 1)
    冻二 = client.post("/开冻", json={"域号": "域甲"}).json()
    assert 冻二["会话水位"] == str(int(解一["会话水位"]) + 1)
    挂二 = client.post("/冻窗挂缆", json={"令牌号": 冻二["令牌号"]}).json()
    assert 挂二["冻会话水位"] == 冻二["会话水位"]
    assert 挂二["令牌号"] == 冻二["令牌号"] != 冻一["令牌号"]


def test_冻灯未灭时解冻后再挂口仍红(client):
    备桥缆(client)
    client.post("/开冻", json={"域号": "域甲"})
    # 没拨解冻就打再挂口
    r = client.post("/解冻后再挂", json={"域号": "域甲"})
    包 = r.json()
    assert 包["ok"] is False and 包["错码"] == "冻窗令牌空"
    assert client.get("/挂缆单").json() == []
