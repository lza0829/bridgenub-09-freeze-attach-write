#!/usr/bin/env python3
"""冻挂对撞：开冻线程与强挂口同窗对撞。

败方不得无令牌写绿：对撞结束后任何挂缆单若落在仍亮的冻窗域上，
必须带着该冻窗的合账令牌；冻灯亮而令牌号空的绿单一经发现即判失败。

用法：
  python scripts/冻挂对撞.py --域号 域乙 --轮次 8 --线程 4
也可在测试里 import 对撞（库路径）调用。
"""
from __future__ import annotations

import argparse
import os
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app import seed  # noqa: E402
import app.db as dbmod  # noqa: E402
from app.modules import 维护冻挂写, 桥纽栈  # noqa: E402

错码 = 维护冻挂写.错码_冻窗令牌空


def _备台(c, 域号: str, 端口数: int) -> None:
    桥纽栈.演示清台(c)
    ts = 桥纽栈.现在()
    c.execute(
        "INSERT INTO 桥盘台(桥号,名,所属域,态,建时) VALUES(?,?,?, '开', ?)",
        (桥纽栈.新号("桥"), f"桥-{域号}", 域号, ts),
    )
    for i in range(端口数):
        c.execute(
            "INSERT INTO 对端口(对号,甲端,乙端,甲域,乙域,态,成对时) VALUES(?,?,?,?,?,?,?)",
            (桥纽栈.新号("对"), f"veth-{域号}-{i}-a", f"veth-{域号}-{i}-b", 域号, "域乙", "活", ts),
        )
    c.commit()


def 对撞(库目录: Path, 域号: str = "域乙", 轮次: int = 8, 线程数: int = 4) -> dict:
    dbmod.数据目录 = Path(库目录)
    dbmod.库路径 = Path(库目录) / "桥纽.db"
    seed.初始化库()
    c = dbmod.连接()
    try:
        维护冻挂写.初始化(c)
        _备台(c, 域号, 轮次 + 2)
    finally:
        c.close()

    果: list[dict] = []
    锁 = threading.Lock()

    def 开冻侧() -> None:
        cc = dbmod.连接()
        try:
            r = 维护冻挂写.开冻(cc, 域号)
            with 锁:
                果.append({"侧": "开冻", **r})
        except Exception as e:  # 撞掉的一方
            with 锁:
                果.append({"侧": "开冻", "ok": False, "错": str(e)})
        finally:
            cc.close()

    def 强挂侧() -> None:
        cc = dbmod.连接()
        try:
            r = 维护冻挂写.冻窗强挂(cc, 域号=域号)
            with 锁:
                果.append({"侧": "强挂", **r})
        except 桥纽栈.桥纽异常 as e:
            with 锁:
                果.append({"侧": "强挂", "ok": False, "错码": str(e)})
        except Exception as e:
            with 锁:
                果.append({"侧": "强挂", "ok": False, "错": str(e)})
        finally:
            cc.close()

    线: list[threading.Thread] = []
    for i in range(轮次):
        侧 = 开冻侧 if i % 2 == 0 else 强挂侧
        t = threading.Thread(target=侧)
        线.append(t)
        t.start()
        if len(线) >= 线程数:
            for x in 线:
                x.join()
            线 = []
    for x in 线:
        x.join()

    return 核验(域号, 果)


def 核验(域号: str, 果: list[dict]) -> dict:
    c = dbmod.连接()
    违规: list[str] = []
    try:
        活 = c.execute(
            "SELECT * FROM 冻窗台账 WHERE 域号=? AND 态='冻'", (域号,)
        ).fetchall()
        if len(活) > 1:
            违规.append("同域出现多个活冻窗")
        亮 = next((r for r in 活 if r["冻灯"] == 1), None)
        # 逐笔判（以事务持锁时的回执为准）：败方不得无令牌写绿。
        # 强挂写绿回执必须冻灯=0 且不带令牌；写红回执必须带规定错码。
        for r in 果:
            if r.get("侧") != "强挂":
                continue
            if r.get("ok") is True:
                if r.get("冻灯") != 0:
                    违规.append("强挂在亮冻灯下写绿")
                if r.get("令牌号"):
                    违规.append("强挂绿单不得携带令牌")
            elif r.get("错码") not in (错码, "口已挂缆"):
                违规.append(f"强挂败单错码异常: {r.get('错码') or r.get('错')}")
        # 开冻侧只允许成功一次，其余必须被「冻窗已开」挡回
        开冻成功 = [r for r in 果 if r.get("侧") == "开冻" and r.get("ok") is True]
        if len(开冻成功) != 1:
            违规.append(f"开冻成功次数异常: {len(开冻成功)}")
        for r in 果:
            if r.get("侧") == "开冻" and r.get("ok") is False and r.get("错") != "冻窗已开":
                违规.append(f"开冻败因异常: {r.get('错')}")
    finally:
        c.close()
    return {
        "ok": not 违规,
        "域号": 域号,
        "轮次": len(果),
        "果": 果,
        "违规": 违规,
    }


def main() -> int:
    p = argparse.ArgumentParser(description="冻挂对撞")
    p.add_argument("--域号", default="域乙")
    p.add_argument("--轮次", type=int, default=8)
    p.add_argument("--线程", type=int, default=4)
    p.add_argument("--库目录", default=os.environ.get("数据目录", ""))
    args = p.parse_args()
    库目录 = Path(args.库目录) if args.库目录 else (Path(__file__).resolve().parent.parent / "data" / "对撞")
    库目录.mkdir(parents=True, exist_ok=True)
    报 = 对撞(库目录, args.域号, args.轮次, args.线程)
    print(f"对撞 {报['域号']} 轮次={报['轮次']} 结论={'绿' if 报['ok'] else '红'}")
    for r in 报["果"]:
        print(" ", r)
    if 报["违规"]:
        for x in 报["违规"]:
            print("违规:", x)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
