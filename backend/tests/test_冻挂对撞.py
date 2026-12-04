"""开冻线程与强挂口同窗对撞：败方不得无令牌写绿。

直接以子进程驱动交付脚本 scripts/冻挂对撞.py，另做一轮库内核验。
"""
import subprocess
import sys
from pathlib import Path

from conftest import 备桥缆

脚本 = Path(__file__).resolve().parent.parent.parent / "scripts" / "冻挂对撞.py"


def test_冻挂对撞脚本(tmp_path):
    r = subprocess.run(
        [
            sys.executable,
            str(脚本),
            "--域号", "域乙",
            "--轮次", "10",
            "--线程", "4",
            "--库目录", str(tmp_path),
        ],
        cwd=脚本.parent.parent,
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "结论=绿" in r.stdout


def test_对撞库内不变量(client, tmp_path):
    sys.path.insert(0, str(脚本.parent.parent / "backend"))
    sys.path.insert(0, str(脚本.parent.parent))
    from scripts.冻挂对撞 import 对撞  # type: ignore

    报 = 对撞(tmp_path / "撞库", 域号="域乙", 轮次=12, 线程数=4)
    assert 报["ok"] is True, 报["违规"]
    assert 报["违规"] == []
    # 对撞里凡被红的强挂单，错码必须合规
    for r in 报["果"]:
        if r.get("侧") == "强挂" and r.get("ok") is False:
            assert r["错码"] in ("冻窗令牌空", "口已挂缆")
        if r.get("侧") == "强挂" and r.get("ok") is True:
            assert r["冻灯"] == 0 and r["令牌号"] == ""


def test_接口层对撞串行等价(client):
    """无并发原语时，交替打开冻/强挂也不得出现亮窗下空令牌绿单。"""
    client.post("/演示建桥", json={"域号": "域甲"})
    for _ in range(4):
        client.post("/演示成对")  # 每轮新对端，避免口占
        client.post("/开冻", json={"域号": "域甲"})
        红 = client.post("/冻窗强挂", json={"域号": "域甲"}).json()
        assert 红["ok"] is False and 红["错码"] == "冻窗令牌空"
        client.post("/解冻", json={"域号": "域甲"})
        绿 = client.post("/冻窗强挂", json={"域号": "域甲"}).json()
        assert 绿["ok"] is True and 绿["令牌号"] == "" and 绿["冻灯"] == 0
        client.post("/强拆挂缆", json={"缆号": 绿["缆号"]})
    for 缆 in client.get("/挂缆单").json():
        if 缆["域号"] == "域甲" and 缆["态"] != "卸":
            assert 缆["令牌号"] == ""  # 解冻后绿单不带令牌
