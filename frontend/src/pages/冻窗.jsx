import React, { useEffect, useState } from "react";
import { 取, 发 } from "../api.js";
import Table from "../Table.jsx";

const 域选 = ["域甲", "域乙"];

export default function 冻窗() {
  const [窗, set窗] = useState([]);
  const [拒, set拒] = useState([]);
  const [核, set核] = useState(null);
  const [域袋, set域袋] = useState([]);
  const [缆单, set缆单] = useState([]);
  const [域号, set域号] = useState("域甲");
  const [票号, set票号] = useState("");
  const [令牌, set令牌] = useState("");
  const [错, set错] = useState("");
  const [信, set信] = useState("");

  const 刷新 = async () => {
    set错("");
    try {
      const [w, j, h] = await Promise.all([取("/冻窗台账"), 取("/冻挂拒账"), 取("/冻窗核")]);
      set窗(w);
      set拒(j);
      set核(h);
      set域袋(h.网域袋 || []);
      set缆单(h.挂缆单 || []);
    } catch (e) {
      set错(String(e.message || e));
    }
  };
  useEffect(() => { 刷新(); }, []);

  const 跑 = async (fn) => {
    set错(""); set信("");
    try {
      const r = await fn();
      set信(JSON.stringify(r));
      await 刷新();
    } catch (e) {
      set错(String(e.message || e));
    }
  };

  const 活 = 窗.find((r) => r.域号 === 域号 && r.态 === "冻");

  return (
    <div className="卡">
      <h2>维护冻挂写</h2>
      <p>冻窗冻灯与冻令令牌同票：冻灯亮且令牌空，挂缆强挂一律红（错码「冻窗令牌空」）；解冻齐清，再挂走新水位。</p>
      <div className="钮行">
        <select value={域号} onChange={(e) => set域号(e.target.value)}>
          {域选.map((d) => <option key={d} value={d}>{d}</option>)}
        </select>
        <button className="主" onClick={() => 跑(() => 发("/开冻", { 域号, 通道: "开冻通道" }))}>开冻</button>
        <button className="次主" onClick={() => 跑(() => 发("/开冻", { 域号, 通道: "网域袋冻位" }))}>冻位发卡</button>
        <button onClick={() => 跑(() => 发("/开冻半写拉起", { 域号 }))}>半写拉起</button>
        <button onClick={() => 跑(() => 发("/解冻", { 域号 }))}>解冻拨杆</button>
      </div>
      <div className="钮行">
        <input
          placeholder="冻令令牌（冻窗挂缆）"
          value={令牌}
          onChange={(e) => set令牌(e.target.value)}
          style={{ minWidth: 220 }}
        />
        <button className="主" onClick={() => 跑(() => 发("/冻窗挂缆", { 令牌号: 令牌 }))}>持令挂缆</button>
        <button className="次主" onClick={() => 跑(() => 发("/冻窗强挂", { 域号 }))}>强挂口</button>
        <button onClick={() => 跑(() => 发("/解冻后再挂", { 域号 }))}>解冻后再挂</button>
      </div>
      <div className="钮行">
        <input
          placeholder="解冻票号（假票应红）"
          value={票号}
          onChange={(e) => set票号(e.target.value)}
          style={{ minWidth: 220 }}
        />
        <button onClick={() => 跑(() => 发("/假解冻", { 票号 }))}>假解冻票</button>
        <button onClick={刷新}>刷新</button>
      </div>
      {错 && <p className="错">{错}</p>}
      {信 && <p className="过">回执：{信}</p>}
      {核 && (
        <p className={核.问题.length === 0 ? "过" : "漂"}>
          冻窗核：{核.问题.length === 0 ? "通过" : "漂移"} {核.问题.join("；")}
        </p>
      )}
      <h2 style={{ marginTop: 18 }}>本域冻窗{活 ? "（冻灯亮）" : "（无活冻窗）"}</h2>
      <Table rows={窗.filter((r) => r.域号 === 域号)} />
      <h2 style={{ marginTop: 18 }}>网域袋（令号与域号同屏对拍）</h2>
      <Table rows={域袋} />
      <h2 style={{ marginTop: 18 }}>挂缆单（含令牌/水位）</h2>
      <Table rows={缆单} />
      <h2 style={{ marginTop: 18 }}>冻挂拒账</h2>
      <Table rows={拒} />
    </div>
  );
}
