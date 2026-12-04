import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("数据目录", str(Path(__file__).resolve().parent / "_testdata"))

from app import seed  # noqa: E402
import app.db as dbmod  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client(tmp_path):
    dbmod.数据目录 = Path(tmp_path)
    dbmod.库路径 = Path(tmp_path) / "桥纽.db"
    seed.初始化库()
    with TestClient(app) as t:
        assert t.post("/演示清台").status_code == 200
        yield t


def 备桥缆(client, 域号="域甲"):
    client.post("/演示成对")
    client.post("/演示建桥", json={"域号": 域号})


def 活冻窗(client, 域号="域甲"):
    rows = client.get("/冻窗台账").json()
    return next((r for r in rows if r["域号"] == 域号 and r["态"] == "冻"), None)
