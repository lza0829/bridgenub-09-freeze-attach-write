"""冻窗里强挂：冻灯一亮（令牌无论有无）必须红。

另覆盖：开冻成功包域号/令牌号/时齐且冻灯亮；空令牌、邻域令牌、
帧号令牌在冻灯亮时一律按「冻窗令牌空」整拒；双通道各放一笔当场红；
开冻成功后核证令牌有无必须为真。
"""
from conftest import 备桥缆, 活冻窗


def test_开冻成功三件齐且冻灯亮(client):
    备桥缆(client)
    r = client.post("/开冻", json={"域号": "域甲"})
    assert r.status_code == 200
    包 = r.json()
    assert 包["ok"] is True
    assert 包["域号"] == "域甲"
    assert 包["令牌号"].startswith("冻令")
    assert 包["时"]
    assert 包["冻灯"] == 1
    窗 = 活冻窗(client)
    assert 窗 is not None and 窗["冻灯"] == 1 and 窗["令牌号"].startswith("冻令")


def test_开冻后核证令牌有为真(client):
    备桥缆(client)
    client.post("/开冻", json={"域号": "域甲"})
    核 = client.get("/冻窗核").json()
    窗 = next(x for x in 核["冻窗"] if x["域号"] == "域甲")
    assert 窗["冻灯"] == 1
    assert 窗["令牌有无"] is True
    assert 核["问题"] == []


def test_冻灯亮有令牌强挂红(client):
    备桥缆(client)
    client.post("/开冻", json={"域号": "域甲"})
    r = client.post("/冻窗强挂", json={"域号": "域甲"})
    assert r.status_code == 200
    包 = r.json()
    assert 包["ok"] is False
    assert 包["错码"] == "冻窗令牌空"
    assert 包["冻灯"] == 1
    assert 包["令牌号"].startswith("冻令")  # 令牌有号仍红
    账 = client.get("/冻挂拒账").json()
    assert any(x["错码"] == "冻窗令牌空" and x["域号"] == "域甲" for x in 账)
    挂 = client.get("/挂缆单").json()
    assert 挂 == []  # 败方不得写绿


def test_无冻窗时强挂口可绿(client):
    备桥缆(client)
    r = client.post("/冻窗强挂", json={"域号": "域甲"})
    包 = r.json()
    assert 包["ok"] is True and 包["令牌号"] == ""
    assert client.get("/挂缆单").json()  # 强挂口与冻窗红闸拆开


def test_空令牌挂缆碰触即整拒(client):
    备桥缆(client)
    client.post("/开冻", json={"域号": "域甲"})
    r = client.post("/冻窗挂缆", json={})
    assert r.status_code == 200
    包 = r.json()
    assert 包["ok"] is False and 包["错码"] == "冻窗令牌空"
    assert client.get("/挂缆单").json() == []


def test_邻域令牌贴不进本域(client):
    备桥缆(client)
    client.post("/开冻", json={"域号": "域甲"})
    乙 = client.post("/开冻", json={"域号": "域乙"}).json()
    r = client.post("/冻窗挂缆", json={"令牌号": 乙["令牌号"]})
    包 = r.json()
    assert 包["ok"] is False and 包["错码"] == "冻窗令牌空"
    assert client.get("/挂缆单").json() == []


def test_冻动画帧号不当令牌(client):
    备桥缆(client)
    client.post("/开冻", json={"域号": "域甲"})
    r = client.post("/冻窗挂缆", json={"令牌号": "frame-000931"})
    包 = r.json()
    assert 包["ok"] is False and 包["错码"] == "冻窗令牌空"
    assert client.get("/挂缆单").json() == []


def test_双通道各放一笔当场红(client):
    备桥缆(client)
    首 = client.post("/开冻", json={"域号": "域甲", "通道": "开冻通道"})
    assert 首.json()["ok"] is True
    client.post("/解冻", json={"域号": "域甲"})
    撞 = client.post("/开冻", json={"域号": "域甲", "通道": "网域袋冻位"})
    包 = 撞.json()
    assert 包["ok"] is False and 包["错码"] == "双通道发卡"
    账 = client.get("/冻挂拒账").json()
    assert any(x["错码"] == "双通道发卡" for x in 账)
    # 冻窗台账不得留下异通道新窗
    窗 = client.get("/冻窗台账").json()
    assert all(x["发卡通道"] == "开冻通道" for x in 窗)


def test_持本域令牌挂缆写绿且带水位(client):
    备桥缆(client)
    冻 = client.post("/开冻", json={"域号": "域甲"}).json()
    r = client.post("/冻窗挂缆", json={"令牌号": 冻["令牌号"]})
    包 = r.json()
    assert 包["ok"] is True
    assert 包["令牌号"] == 冻["令牌号"]
    assert 包["冻会话水位"] == 冻["会话水位"]
    缆 = client.get("/挂缆单").json()[0]
    assert 缆["令牌号"] == 冻["令牌号"]
    核 = client.get("/桥纽核").json()
    assert 核["核对位"] == "通过"
    assert 核["冻窗核"]["问题"] == []
