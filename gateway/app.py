#!/usr/bin/env python3
"""M3 云端服务：FastAPI 读 MySQL，提供 API + Web 面板（曲线 + 告警 + 状态）"""
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
import pymysql

import config

app = FastAPI(title="宿舍智能环境系统")
DB = config.DB

def query(sql, args=None):
    conn = pymysql.connect(**DB)
    cur = conn.cursor()
    cur.execute(sql, args)
    rows = cur.fetchall()
    conn.close()
    return rows

@app.get("/api/latest")
def latest():
    rows = query("SELECT temp, humi, ax, ay, az, ts FROM sensor_data ORDER BY id DESC LIMIT 1")
    if not rows: return {}
    r = rows[0]
    return {"temp": r[0], "humi": r[1], "ax": r[2], "ay": r[3], "az": r[4], "ts": str(r[5])}

@app.get("/api/history")
def history(n: int = 60):
    n = max(1, min(int(n), 200))
    # saver 已降采样为每秒 1 条，直接取最近 n 行即可
    rows = query("SELECT temp, humi, ts FROM sensor_data ORDER BY id DESC LIMIT %s", (n,))
    return [{"temp": r[0], "humi": r[1], "ts": str(r[2])} for r in reversed(rows)]

@app.get("/api/alarms")
def alarms(n: int = 15):
    n = max(1, min(int(n), 200))
    rows = query("SELECT type, detail, ts FROM alarm ORDER BY id DESC LIMIT %s", (n,))
    return [{"type": r[0], "detail": r[1], "ts": str(r[2])} for r in rows]

@app.get("/api/status")
def status():
    # MAX(id) 走主键索引，瞬时返回；避免 information_schema / COUNT(*) 的慢查询
    r = query("SELECT MAX(id) FROM sensor_data")
    total = r[0][0] or 0
    nalarm = query("SELECT COUNT(*) FROM alarm")[0][0]   # alarm 表很小，COUNT 可接受
    last = query("SELECT ts FROM sensor_data ORDER BY id DESC LIMIT 1")
    return {"data_rows": total or 0, "alarm_rows": nalarm, "last_ts": str(last[0][0]) if last else None}

@app.get("/", response_class=HTMLResponse)
def index():
    return """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>宿舍智能环境系统</title>
<style>
body{font-family:sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:24px}
h1{font-size:20px;margin:0 0 4px}
.sub{color:#64748b;font-size:13px;margin-bottom:16px}
.cards{display:flex;gap:16px;margin-bottom:20px;flex-wrap:wrap}
.card{background:#1e293b;border-radius:12px;padding:18px;flex:1;min-width:110px;text-align:center}
.card .v{font-size:30px;font-weight:bold;color:#38bdf8}
.card .l{font-size:12px;color:#94a3b8;margin-top:4px}
h2{font-size:15px;color:#94a3b8;margin:20px 0 8px}
.panel{background:#1e293b;border-radius:10px;padding:14px}
.legend{font-size:12px;color:#94a3b8;margin-bottom:6px}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin:0 4px 0 12px}
table{width:100%;border-collapse:collapse;background:#1e293b;border-radius:8px;overflow:hidden}
th,td{padding:9px;text-align:center;font-size:13px}
th{background:#334155;color:#cbd5e1}
tr:nth-child(even){background:#0f172a}
.alarm{color:#f87171}.ok{color:#4ade80}
</style></head><body>
<h1>🏠 宿舍智能环境系统</h1>
<div class="sub" id="status">加载中...</div>
<div class="cards">
<div class="card"><div class="v" id="temp">--</div><div class="l">温度 ℃</div></div>
<div class="card"><div class="v" id="humi">--</div><div class="l">湿度 %</div></div>
<div class="card"><div class="v" id="arows">--</div><div class="l">累计数据</div></div>
<div class="card"><div class="v alarm" id="alarms">--</div><div class="l">累计告警</div></div>
</div>
<h2>📈 温湿度趋势（最近 60 点）</h2>
<div class="panel">
<div class="legend"><span class="dot" style="background:#38bdf8"></span>温度<span class="dot" style="background:#4ade80"></span>湿度</div>
<canvas id="chart" width="900" height="220" style="width:100%"></canvas>
</div>
<h2>⚠ 最近告警</h2>
<table><thead><tr><th>时间</th><th>类型</th><th>详情</th></tr></thead><tbody id="arows2"></tbody></table>
<script>
function drawChart(data){
  const c=document.getElementById('chart'); if(!c||!data.length)return;
  const ctx=c.getContext('2d'), W=c.width, H=c.height, pad=34;
  ctx.clearRect(0,0,W,H);
  const ts=data.map(d=>d.temp), hs=data.map(d=>d.humi);
  const tmin=Math.min(...ts), tmax=Math.max(...ts), hmin=Math.min(...hs), hmax=Math.max(...hs);
  ctx.strokeStyle='#334155'; ctx.lineWidth=1;
  for(let g=0;g<=4;g++){const y=pad+g*(H-2*pad)/4;ctx.beginPath();ctx.moveTo(pad,y);ctx.lineTo(W-pad,y);ctx.stroke();}
  function px(i){return pad+i*(W-2*pad)/Math.max(1,data.length-1);}
  function py(v,mn,mx){return H-pad-(v-mn)/(mx-mn+1e-9)*(H-2*pad);}
  function line(arr,mn,mx,color){ctx.strokeStyle=color;ctx.lineWidth=2;ctx.beginPath();
    arr.forEach((v,i)=>{const x=px(i),y=py(v,mn,mx);i?ctx.lineTo(x,y):ctx.moveTo(x,y);});ctx.stroke();}
  line(ts,tmin,tmax,'#38bdf8');
  line(hs,hmin,hmax,'#4ade80');
  ctx.fillStyle='#64748b';ctx.font='11px sans-serif';
  ctx.fillText('T '+tmax,4,py(tmax,tmin,tmax)+4);ctx.fillText(String(tmin),4,py(tmin,tmin,tmax)+4);
}
async function refresh(){
  try{
    const s=await fetch('/api/status').then(r=>r.json());
    document.getElementById('arows').textContent=s.data_rows;
    document.getElementById('alarms').textContent=s.alarm_rows;
    document.getElementById('status').innerHTML=`<span class="ok">● 在线</span> 最后数据: ${s.last_ts||'--'}`;
    const d=await fetch('/api/latest').then(r=>r.json());
    if(d.temp!==undefined){document.getElementById('temp').textContent=d.temp;document.getElementById('humi').textContent=d.humi;}
    drawChart(await fetch('/api/history?n=60').then(r=>r.json()));
    const a=await fetch('/api/alarms?n=8').then(r=>r.json());
    document.getElementById('arows2').innerHTML=a.length?a.map(r=>
      `<tr><td>${r.ts.slice(5,19)}</td><td class="alarm">${r.type}</td><td>${r.detail}</td></tr>`).join('')
      :'<tr><td colspan="3" style="color:#64748b">暂无告警</td></tr>';
  }catch(e){document.getElementById('status').textContent='连接失败: '+e;}
}
refresh(); setInterval(refresh,3000);
</script></body></html>"""
