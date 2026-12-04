"""维护冻挂写：冻窗冻灯 / 冻令令牌 / 强挂红闸。

不变量：
- 开冻对外成功时，域号、令牌号、时必须齐，冻灯必须亮；
- 冻灯亮时任何挂缆（含强挂）不得无令牌写绿；
- 解冻拨杆一齐清冻灯和令牌，再挂走新会话水位；
- 令牌通道全栈只贯彻一种，双通道各放一笔当场红；
- 邻域令牌、冻动画帧号一律不得当令牌入库。
"""
from __future__ import annotations

import json
from contextlib import contextmanager

from app.db import 预置目录
from app.modules.桥纽栈 import 桥纽异常, 新号, 现在
from app.modules import 桥纽栈

错码_冻窗令牌空 = "冻窗令牌空"
错码_双通道 = "双通道发卡"
错码_假解冻 = "假解冻无效"
错码_半写 = "令牌半写拉起"

通道_开冻 = "开冻通道"
通道_冻位 = "网域袋冻位"
两通道 = (通道_开冻, 通道_冻位)
令牌前缀 = "冻令"

袋_挂持 = "freeze_attach_hold"
袋_强挂 = "freeze_attach_force"


@contextmanager
def _即刻事务(c):
    原级 = c.isolation_level
    c.isolation_level = None
    try:
        c.execute("BEGIN IMMEDIATE")
        yield
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.isolation_level = 原级


def 初始化(c) -> None:
    c.executescript(
        """
CREATE TABLE IF NOT EXISTS 冻窗台账 (
  冻号 TEXT PRIMARY KEY,
  域号 TEXT NOT NULL,
  态 TEXT NOT NULL DEFAULT '冻',
  冻灯 INTEGER NOT NULL DEFAULT 0,
  令牌号 TEXT NOT NULL DEFAULT '',
  发卡通道 TEXT NOT NULL DEFAULT '',
  会话水位 TEXT NOT NULL DEFAULT '0',
  开冻时 TEXT NOT NULL DEFAULT '',
  解冻时 TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS 单域单活冻
  ON 冻窗台账(域号) WHERE 态='冻';
CREATE TABLE IF NOT EXISTS 冻挂拒账 (
  账号 TEXT PRIMARY KEY,
  域号 TEXT NOT NULL DEFAULT '',
  缆号 TEXT NOT NULL DEFAULT '',
  票号 TEXT NOT NULL DEFAULT '',
  错码 TEXT NOT NULL,
  记时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 冻通道钉 (
  仅一行 INTEGER PRIMARY KEY CHECK (仅一行 = 1),
  通道 TEXT NOT NULL,
  记时 TEXT NOT NULL
);
"""
    )
    列 = {r[1] for r in c.execute("PRAGMA table_info(挂缆单)").fetchall()}
    if "令牌号" not in 列:
        c.execute("ALTER TABLE 挂缆单 ADD COLUMN 令牌号 TEXT NOT NULL DEFAULT ''")
    if "冻会话水位" not in 列:
        c.execute("ALTER TABLE 挂缆单 ADD COLUMN 冻会话水位 TEXT NOT NULL DEFAULT ''")
    if "冻号" not in 列:
        c.execute("ALTER TABLE 挂缆单 ADD COLUMN 冻号 TEXT NOT NULL DEFAULT ''")
    既有表 = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    if "空桩" in 既有表:
        c.execute(
            "UPDATE 空桩 SET 态='装', 说明=? WHERE 名='维护冻挂写'",
            ("冻窗冻灯/冻令令牌/强挂红闸已装",),
        )
    c.commit()


def 清冻窗(c) -> None:
    c.executescript(
        "DELETE FROM 冻挂拒账; DELETE FROM 冻窗台账; DELETE FROM 冻通道钉;"
    )
    c.commit()


def _取域(c, 域号: str):
    域 = c.execute("SELECT * FROM 网域袋 WHERE 域号=?", (域号,)).fetchone()
    if not 域:
        raise 桥纽异常("网域不存在")
    return 域


def _活冻(c, 域号: str):
    return c.execute(
        "SELECT * FROM 冻窗台账 WHERE 域号=? AND 态='冻'", (域号,)
    ).fetchone()


def _下一水位(c, 域号: str) -> str:
    r = c.execute(
        "SELECT MAX(CAST(会话水位 AS INTEGER)) AS m FROM 冻窗台账 WHERE 域号=?",
        (域号,),
    ).fetchone()
    return str((r["m"] or 0) + 1)


def _最新水位(c, 域号: str) -> str:
    r = c.execute(
        "SELECT 会话水位 FROM 冻窗台账 WHERE 域号=? ORDER BY CAST(会话水位 AS INTEGER) DESC LIMIT 1",
        (域号,),
    ).fetchone()
    return r["会话水位"] if r else ""


def _记拒(c, 域号: str, 错码: str, 缆号: str = "", 票号: str = "") -> str:
    账号 = 新号("冻拒")
    c.execute(
        "INSERT INTO 冻挂拒账(账号,域号,缆号,票号,错码,记时) VALUES(?,?,?,?,?,?)",
        (账号, 域号, 缆号, 票号, 错码, 现在()),
    )
    return 账号


def _解域(c, 桥号: str, 口名: str) -> str:
    if 口名:
        对 = c.execute(
            "SELECT * FROM 对端口 WHERE (甲端=? OR 乙端=?) AND 态='活'",
            (口名, 口名),
        ).fetchone()
        if not 对:
            raise 桥纽异常("口名不在活对端上")
        return 对["甲域"] if 对["甲端"] == 口名 else 对["乙域"]
    if 桥号:
        桥 = c.execute("SELECT * FROM 桥盘台 WHERE 桥号=?", (桥号,)).fetchone()
        if not 桥:
            raise 桥纽异常("无可用桥盘")
        return 桥["所属域"]
    桥 = c.execute(
        "SELECT * FROM 桥盘台 WHERE 态='开' ORDER BY 建时 DESC LIMIT 1"
    ).fetchone()
    if not 桥:
        raise 桥纽异常("无可用桥盘")
    return 桥["所属域"]


def 开冻(c, 域号: str, 通道: str = 通道_开冻) -> dict:
    if 通道 not in 两通道:
        raise 桥纽异常("令牌通道不明")
    _取域(c, 域号)
    ts = 现在()
    with _即刻事务(c):
        # 通道一致性优先于开窗检查：异通道当场红，且绝不落新窗
        钉 = c.execute("SELECT * FROM 冻通道钉").fetchone()
        if 钉 and 钉["通道"] != 通道:
            账号 = _记拒(c, 域号, 错码_双通道)
            return {
                "ok": False,
                "错码": 错码_双通道,
                "账号": 账号,
                "域号": 域号,
                "既钉通道": 钉["通道"],
                "求通道": 通道,
            }
        if _活冻(c, 域号):
            raise 桥纽异常("冻窗已开")
        if not 钉:
            c.execute(
                "INSERT INTO 冻通道钉(仅一行,通道,记时) VALUES(1,?,?)",
                (通道, ts),
            )
        冻号 = 新号("冻窗")
        令牌 = 新号(令牌前缀)
        水位 = _下一水位(c, 域号)
        c.execute(
            "INSERT INTO 冻窗台账(冻号,域号,态,冻灯,令牌号,发卡通道,会话水位,开冻时,解冻时)"
            " VALUES(?,?, '冻', 1, ?, ?, ?, ?, '')",
            (冻号, 域号, 令牌, 通道, 水位, ts),
        )
    return {
        "ok": True,
        "冻号": 冻号,
        "域号": 域号,
        "令牌号": 令牌,
        "冻灯": 1,
        "发卡通道": 通道,
        "会话水位": 水位,
        "时": ts,
    }


def 开冻半写拉起(c, 域号: str, 通道: str = 通道_开冻) -> dict:
    """模拟令牌写到一半被拉起：只插冻灯、不提交，随即回滚。"""
    if 通道 not in 两通道:
        raise 桥纽异常("令牌通道不明")
    _取域(c, 域号)
    原级 = c.isolation_level
    c.isolation_level = None
    try:
        c.execute("BEGIN IMMEDIATE")
        if c.execute(
            "SELECT 1 FROM 冻窗台账 WHERE 域号=? AND 态='冻'", (域号,)
        ).fetchone():
            c.rollback()
            raise 桥纽异常("冻窗已开")
        c.execute(
            "INSERT INTO 冻窗台账(冻号,域号,态,冻灯,令牌号,发卡通道,会话水位,开冻时,解冻时)"
            " VALUES(?,?, '冻', 1, '', ?, ?, ?, '')",
            (新号("冻窗"), 域号, 通道, _下一水位(c, 域号), 现在()),
        )
        c.rollback()  # 拉起：未提交，禁假写绿
    finally:
        c.isolation_level = 原级
    活 = _活冻(c, 域号)
    return {
        "ok": False,
        "错码": 错码_半写,
        "域号": 域号,
        "冻灯": 活["冻灯"] if 活 else 0,
        "令牌号": 活["令牌号"] if 活 else "",
    }


def 解冻(c, 域号: str) -> dict:
    _取域(c, 域号)
    ts = 现在()
    with _即刻事务(c):
        冻 = _活冻(c, 域号)
        if not 冻:
            raise 桥纽异常("无活冻窗")
        新水位 = str(int(冻["会话水位"]) + 1)
        c.execute(
            "UPDATE 冻窗台账 SET 态='解', 冻灯=0, 令牌号='', 会话水位=?, 解冻时=?"
            " WHERE 冻号=?",
            (新水位, ts, 冻["冻号"]),
        )
    return {
        "ok": True,
        "域号": 域号,
        "冻号": 冻["冻号"],
        "冻灯": 0,
        "令牌号": "",
        "会话水位": 新水位,
        "时": ts,
    }


def 假解冻票(c, 票号: str) -> dict:
    """假票关不掉真冻灯：票号对不上活冻窗即整拒，冻灯令牌原样。"""
    活 = None
    if 票号:
        活 = c.execute(
            "SELECT * FROM 冻窗台账 WHERE 态='冻' AND 冻号=?", (票号,)
        ).fetchone()
    if 活:
        # 票号竟能对上活冻窗，按真解冻走。
        return 解冻(c, 活["域号"])
    with _即刻事务(c):
        账号 = _记拒(c, "", 错码_假解冻, 票号=票号)
    在亮 = [
        {"域号": r["域号"], "冻灯": r["冻灯"], "令牌号": r["令牌号"]}
        for r in c.execute("SELECT * FROM 冻窗台账 WHERE 态='冻'").fetchall()
    ]
    return {"ok": False, "错码": 错码_假解冻, "账号": 账号, "票号": 票号, "活冻窗": 在亮}


def _令牌合账(c, 域号: str, 令牌号: str) -> bool:
    if not 令牌号 or not 令牌号.startswith(令牌前缀):
        return False
    return bool(
        c.execute(
            "SELECT 1 FROM 冻窗台账 WHERE 域号=? AND 令牌号=? AND 态='冻'",
            (域号, 令牌号),
        ).fetchone()
    )


def 冻窗挂缆(c, 桥号: str = "", 口名: str = "", 令牌号: str = "") -> dict:
    """持令牌挂缆（开冻通道正路）：冻灯亮而回包缺令牌，碰触即整拒。

    查冻窗与写缆同一 IMMEDIATE 事务，杜绝开冻线程对撞插窗。
    """
    域号 = _解域(c, 桥号, 口名)
    with _即刻事务(c):
        活 = _活冻(c, 域号)
        if 活 and 活["冻灯"] == 1 and not _令牌合账(c, 域号, 令牌号):
            账号 = _记拒(c, 域号, 错码_冻窗令牌空)
            return {
                "ok": False,
                "错码": 错码_冻窗令牌空,
                "账号": 账号,
                "域号": 域号,
                "冻灯": 1,
                "令牌号": "",
            }
        回 = 桥纽栈._挂缆内核(c, 桥号, 口名)
        if 活:
            c.execute(
                "UPDATE 挂缆单 SET 令牌号=?, 冻会话水位=?, 冻号=? WHERE 缆号=?",
                (令牌号, 活["会话水位"], 活["冻号"], 回["缆号"]),
            )
    回.update(
        {
            "ok": True,
            "域号": 域号,
            "冻灯": 活["冻灯"] if 活 else 0,
            "令牌号": 令牌号 if 活 else "",
            "冻会话水位": 活["会话水位"] if 活 else "",
        }
    )
    return 回


def 冻窗强挂(c, 域号: str = "", 桥号: str = "", 口名: str = "") -> dict:
    """强挂口：冻灯亮（令牌无论有无）一律红，与解冻后再挂口拆开。"""
    if not 域号:
        域号 = _解域(c, 桥号, 口名)
    else:
        _取域(c, 域号)
    with _即刻事务(c):
        活 = _活冻(c, 域号)
        if 活 and 活["冻灯"] == 1:
            账号 = _记拒(c, 域号, 错码_冻窗令牌空)
            return {
                "ok": False,
                "错码": 错码_冻窗令牌空,
                "账号": 账号,
                "域号": 域号,
                "冻灯": 1,
                "令牌号": 活["令牌号"],
            }
        回 = 桥纽栈._挂缆内核(c, 桥号, 口名)
        水位 = _最新水位(c, 域号)
    回.update(
        {"ok": True, "域号": 域号, "冻灯": 0, "令牌号": "", "冻会话水位": 水位}
    )
    return 回


def 解冻后再挂(c, 域号: str = "", 桥号: str = "", 口名: str = "") -> dict:
    """解冻后再挂口：冻灯令牌已清，挂缆走新会话水位，可点验。"""
    if not 域号:
        域号 = _解域(c, 桥号, 口名)
    else:
        _取域(c, 域号)
    with _即刻事务(c):
        活 = _活冻(c, 域号)
        if 活 and 活["冻灯"] == 1:
            账号 = _记拒(c, 域号, 错码_冻窗令牌空)
            return {
                "ok": False,
                "错码": 错码_冻窗令牌空,
                "账号": 账号,
                "域号": 域号,
                "冻灯": 1,
            }
        解 = c.execute(
            "SELECT * FROM 冻窗台账 WHERE 域号=? AND 态='解' "
            "ORDER BY CAST(会话水位 AS INTEGER) DESC LIMIT 1",
            (域号,),
        ).fetchone()
        if not 解:
            raise 桥纽异常("无解冻冻窗")
        回 = 桥纽栈._挂缆内核(c, 桥号, 口名)
        c.execute(
            "UPDATE 挂缆单 SET 令牌号='', 冻会话水位=?, 冻号=? WHERE 缆号=?",
            (解["会话水位"], 解["冻号"], 回["缆号"]),
        )
    回.update(
        {
            "ok": True,
            "域号": 域号,
            "冻灯": 0,
            "令牌号": "",
            "冻会话水位": 解["会话水位"],
        }
    )
    return 回


def 冻窗核(c) -> dict:
    问题: list[str] = []
    窗 = []
    for r in c.execute("SELECT * FROM 冻窗台账 ORDER BY 开冻时").fetchall():
        if r["态"] == "冻" and r["冻灯"] == 1 and not r["令牌号"]:
            问题.append(f"域{r['域号']}冻灯亮令牌空")
        if r["令牌号"] and not r["令牌号"].startswith(令牌前缀):
            问题.append(f"域{r['域号']}令牌前缀非法")
        窗.append(
            {
                "冻号": r["冻号"],
                "域号": r["域号"],
                "态": r["态"],
                "冻灯": r["冻灯"],
                "令牌号": r["令牌号"],
                "令牌有无": bool(r["令牌号"]),
                "发卡通道": r["发卡通道"],
                "会话水位": r["会话水位"],
                "开冻时": r["开冻时"],
                "解冻时": r["解冻时"],
            }
        )
    # 持令缆按冻号对回原窗：令牌须与该窗开冻时发出的令牌同票
    for 缆 in c.execute(
        "SELECT * FROM 挂缆单 WHERE 令牌号!=''"
    ).fetchall():
        w = c.execute(
            "SELECT * FROM 冻窗台账 WHERE 冻号=? AND 域号=?",
            (缆["冻号"], 缆["域号"]),
        ).fetchone()
        if not w:
            问题.append(f"缆{缆['缆号']}令牌无窗可对")
        elif w["令牌号"] and w["令牌号"] != 缆["令牌号"]:
            问题.append(f"缆{缆['缆号']}与窗{w['冻号']}令牌不同票")
        # 窗已解冻、令牌已清：无法再对令牌原值，冻号同票即视为合账，
        # 水位只做不回退的弱校验，不做相等约束。
        elif not w["令牌号"] and int(缆["冻会话水位"] or 0) > int(w["会话水位"]):
            问题.append(f"缆{缆['缆号']}水位晚于所属冻窗")
    # 网域袋、挂缆单一起带回，前端同屏刷新，令号与域号可对拍
    域袋 = [dict(r) for r in c.execute("SELECT * FROM 网域袋 ORDER BY 域号").fetchall()]
    缆单 = [
        dict(r)
        for r in c.execute(
            "SELECT 缆号,口名,桥号,域号,态,令牌号,冻会话水位,冻号,挂时 "
            "FROM 挂缆单 ORDER BY 挂时 DESC"
        ).fetchall()
    ]
    return {"冻窗": 窗, "网域袋": 域袋, "挂缆单": 缆单, "问题": 问题}


def 载样张(袋: str, 域号: str) -> list[dict]:
    """按域号过滤下载料袋样张（hold / force 两袋，各含正负卷宗）。"""
    if 袋 not in (袋_挂持, 袋_强挂):
        raise 桥纽异常("料袋不明")
    根 = 预置目录 / 袋
    out: list[dict] = []
    for 卷宗 in ("正例.json", "负例.json"):
        路径 = 根 / 卷宗
        if not 路径.exists():
            continue
        for 例 in json.loads(路径.read_text(encoding="utf-8")):
            if 例.get("域号") == 域号:
                out.append({"袋": 袋, "卷宗": 卷宗, **例})
    return out
