# -*- coding: utf-8 -*-
"""
build_site.py —— 把 data/latest.json + 所有 md 文档，打包成一个单文件看板（离线可用）

用法：
    python build_site.py
产出：
    进场度看板.html   —— 双击即开，不需要起服务

每次重跑 sweep_crowd.py 后再跑一次本脚本，看板即更新。
"""
import html as H
import json
import os
import re
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "进场度看板.html")

DOC_ORDER = [
    "操盘手法_完整体系.md",
    "判据_进场度与看票漏斗_2026-11-14.md",
    "判据_涨幅归因五问_2026-11-14.md",
    "操盘手法_崩盘机制层.md",
    "判据_弱势股与抗压_2026-10-29.md",
    "交易操作系统_v1.0_2026-10-29.md",
    "Agent交易体系_对标拆解_2026-11-11.md",
    "操盘手法_AI副驾体系.md",
    "操盘手法_实证补强版.md",
    "操盘手法_哲学补强_马克斯层.md",
    "操盘手法_估值边界_DDM层.md",
    "操盘手法_情绪流执行层_养家心法.md",
    "操盘手法_复盘SOP_北京炒家层.md",
    "操盘手法_K线确认层.md",
]


def inline(t):
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2" target="_blank">\1</a>', t)
    return t


def md2html(md):
    lines = md.split("\n")
    out, i = [], 0
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()

        if s.startswith("```"):
            buf = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                buf.append(H.escape(lines[i]))
                i += 1
            out.append("<pre><code>" + "\n".join(buf) + "</code></pre>")
            i += 1
            continue

        if re.match(r"^#{1,6}\s", s):
            lv = len(s) - len(s.lstrip("#"))
            txt = inline(H.escape(s[lv:].strip()))
            out.append(f"<h{lv}>{txt}</h{lv}>")
            i += 1
            continue

        if re.match(r"^(-{3,}|\*{3,})$", s):
            out.append("<hr>")
            i += 1
            continue

        if s.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|?$", lines[i + 1].strip()):
            head = [c.strip() for c in s.strip("|").split("|")]
            i += 2
            body = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                body.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            th = "".join(f"<th>{inline(H.escape(c))}</th>" for c in head)
            trs = "".join(
                "<tr>" + "".join(f"<td>{inline(H.escape(c))}</td>" for c in r) + "</tr>" for r in body)
            out.append(f"<table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table>")
            continue

        if s.startswith(">"):
            buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append("<blockquote>" + inline(H.escape(" ".join(buf))) + "</blockquote>")
            continue

        if re.match(r"^[-*]\s+", s):
            buf = []
            while i < len(lines) and re.match(r"^[-*]\s+", lines[i].strip()):
                buf.append("<li>" + inline(H.escape(lines[i].strip()[2:])) + "</li>")
                i += 1
            out.append("<ul>" + "".join(buf) + "</ul>")
            continue

        if re.match(r"^\d+\.\s+", s):
            buf = []
            while i < len(lines) and re.match(r"^\d+\.\s+", lines[i].strip()):
                buf.append("<li>" + inline(H.escape(re.sub(r"^\d+\.\s+", "", lines[i].strip()))) + "</li>")
                i += 1
            out.append("<ol>" + "".join(buf) + "</ol>")
            continue

        if not s:
            i += 1
            continue

        buf = []
        while i < len(lines) and lines[i].strip() and not re.match(
                r"^(#{1,6}\s|\||>|```|[-*]\s|\d+\.\s|-{3,})", lines[i].strip()):
            buf.append(lines[i].strip())
            i += 1
        out.append("<p>" + inline(H.escape(" ".join(buf))) + "</p>")
    return "\n".join(out)


def collect_docs():
    docs, daily = [], []
    for f in DOC_ORDER:
        p = os.path.join(ROOT, f)
        if os.path.exists(p):
            docs.append(("体系与判据", f, md2html(open(p, encoding="utf-8").read())))
    for f in sorted(os.listdir(ROOT)):
        if f.startswith("进场度日报_") and f.endswith(".md"):
            p = os.path.join(ROOT, f)
            daily.append(("日报", f, md2html(open(p, encoding="utf-8").read())))
    daily.sort(key=lambda x: x[1], reverse=True)
    return docs + daily


def main():
    data_p = os.path.join(ROOT, "data", "latest.json")
    if not os.path.exists(data_p):
        raise SystemExit("没找到 data/latest.json，先跑 sweep_crowd.py")
    data = json.load(open(data_p, encoding="utf-8"))
    docs = collect_docs()
    build = time.strftime("%Y-%m-%d %H:%M")

    page = TPL.replace("__BUILD__", build)
    page = page.replace("__DATA__", json.dumps(data, ensure_ascii=False))
    page = page.replace("__DOCS__", json.dumps(
        [{"k": k, "f": f, "h": h} for k, f, h in docs], ensure_ascii=False))
    with open(OUT, "w", encoding="utf-8") as fp:
        fp.write(page)
    print(f"已生成：{OUT}")
    print(f"  数据日 {data.get('trade_date')}｜A {data['counts']['A']} / B {data['counts']['B']}"
          f"｜文档 {len(docs)} 篇｜{os.path.getsize(OUT)/1024:.0f} KB")


TPL = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>进场度看板</title>
<style>
:root{
  --ink:#2F4F3E; --ink2:#4A6B58; --paper:#F5F1E8; --card:#FFFDF8;
  --gold:#C98227; --line:#E2DBC9; --mute:#8A8375;
  --up:#C0392B; --down:#27865A; --warn:#B4691F;
}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:#2C2C2A;
  font-family:-apple-system,"PingFang SC","Microsoft YaHei",system-ui,sans-serif;font-size:14px;line-height:1.7}
a{color:var(--ink2)}
header{background:var(--ink);color:#F5F1E8;padding:18px 26px 14px}
header .t{font-size:19px;font-weight:500;letter-spacing:.5px}
header .s{font-size:12px;opacity:.8;margin-top:3px}
nav{display:flex;gap:2px;padding:0 26px;background:var(--ink);}
nav button{background:transparent;border:0;color:#D9D2C0;padding:9px 15px;font-size:13px;
  cursor:pointer;border-bottom:2px solid transparent;font-family:inherit}
nav button.on{color:#fff;border-bottom-color:var(--gold)}
main{max-width:1180px;margin:0 auto;padding:22px 26px 60px}
.view{display:none}.view.on{display:block}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(132px,1fr));gap:12px;margin-bottom:18px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:13px 15px}
.kpi .n{font-size:24px;font-weight:500;color:var(--ink);line-height:1.2}
.kpi .l{font-size:12px;color:var(--mute);margin-top:2px}
.kpi.gold .n{color:var(--gold)}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin-bottom:16px}
.card h3{margin:0 0 4px;font-size:15px;font-weight:500;color:var(--ink)}
.card .hint{font-size:12px;color:var(--mute);margin-bottom:10px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:7px 8px;border-bottom:1px solid #EFE9DB;white-space:nowrap}
th{font-weight:500;color:var(--ink2);font-size:12px;background:#FAF6EC}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.up{color:var(--up)}.down{color:var(--down)}
.badge{display:inline-block;padding:2px 8px;border-radius:20px;font-size:11.5px;white-space:nowrap}
.b1{background:#FBE3E0;color:#A3372C}.b2{background:#F6E6D8;color:#9C5E17}
.b4{background:#DDEBE0;color:#2C6B45}.b7{background:#F3EAD2;color:#8A6A18}
.b6{background:#ECEAE2;color:#7C7768}.b9{background:#ECEAE2;color:#7C7768}
.hold{display:grid;grid-template-columns:repeat(auto-fit,minmax(215px,1fr));gap:12px}
.hc{background:#FAF6EC;border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.hc .nm{font-weight:500;color:var(--ink)}
.hc .cd{font-size:11.5px;color:var(--mute)}
.hc .row{font-size:12.5px;margin-top:6px;display:flex;justify-content:space-between}
.wrap2{display:grid;grid-template-columns:262px 1fr;gap:18px}
.side{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:8px;max-height:74vh;overflow:auto}
.side a{display:block;padding:7px 10px;border-radius:8px;font-size:12.5px;color:#3D3A33;text-decoration:none;word-break:break-all;line-height:1.5}
.side a:hover{background:#F3EDDF}
.side a.on{background:var(--ink);color:#F5F1E8}
.doc{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:22px 26px;max-height:74vh;overflow:auto}
.doc h1{font-size:20px;margin:.2em 0 .5em;color:var(--ink);font-weight:500}
.doc h2{font-size:16px;margin:1.3em 0 .45em;color:var(--ink);font-weight:500;border-left:3px solid var(--gold);padding-left:9px}
.doc h3{font-size:14px;margin:1.1em 0 .3em;color:var(--ink2);font-weight:500}
.doc p{margin:.45em 0}
.doc ul,.doc ol{margin:.4em 0 .6em;padding-left:1.4em}
.doc li{margin:.18em 0}
.doc blockquote{margin:.6em 0;padding:9px 13px;background:#FAF6EC;border-left:3px solid var(--line);color:#4A4740;border-radius:0 8px 8px 0}
.doc table{margin:.7em 0;font-size:12.5px}
.doc td,.doc th{white-space:normal;word-break:normal}
.doc td:nth-child(1),.doc th:nth-child(1){min-width:68px}
.doc td:nth-child(2),.doc th:nth-child(2){min-width:84px}
.doc code{background:#F1EDE2;padding:1px 5px;border-radius:4px;font-size:12.5px}
.doc pre{background:#F1EDE2;padding:12px;border-radius:8px;overflow:auto;font-size:12.5px}
.doc hr{border:0;border-top:1px solid var(--line);margin:1.2em 0}
.doc a{word-break:break-all}
.search{display:flex;gap:10px;margin-bottom:14px}
.search input{flex:1;padding:10px 13px;border:1px solid var(--line);border-radius:10px;
  font-size:14px;font-family:inherit;background:#fff;outline:none}
.search input:focus{border-color:var(--gold)}
.btn{padding:10px 18px;border:0;border-radius:10px;background:var(--ink);color:#F5F1E8;
  font-size:13px;cursor:pointer;font-family:inherit}
.res{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px}
.res .big{font-size:20px;color:var(--ink);font-weight:500}
.res .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:10px;margin-top:12px}
.res .cell{background:#FAF6EC;border-radius:10px;padding:9px 12px}
.res .cell .k{font-size:11.5px;color:var(--mute)}
.res .cell .v{font-size:16px;font-weight:500}
.note{font-size:12px;color:var(--mute);margin-top:10px}
.empty{color:var(--mute);font-size:13px;padding:16px 0}
footer{max-width:1180px;margin:0 auto;padding:0 26px 40px;font-size:11.5px;color:var(--mute)}
@media(max-width:820px){.wrap2{grid-template-columns:1fr}.side{max-height:none}}
</style>
</head>
<body>
<header>
  <div class="t">进场度看板</div>
  <div class="s">谁的人已经多了 · 谁刚有人进 · 有没有消息 ｜ 数据日 <span id="hdate">-</span> ｜ 生成 __BUILD__</div>
</header>
<nav>
  <button class="on" data-v="today">今日看板</button>
  <button data-v="daily">日报归档</button>
  <button data-v="docs">体系文档</button>
  <button data-v="search">查票</button>
</nav>
<main>
  <section class="view on" id="v-today">
    <div class="kpis" id="kpis"></div>
    <div class="card"><h3>一句话结论</h3><div class="hint" id="verdict"></div></div>
    <div class="card">
      <h3>A 榜 · 人刚开始进</h3>
      <div class="hint">④ 低位有量站回均线 / ⑦ 中位急换手。机器只给前 8 只，其余在「查票」里搜。</div>
      <div id="ta"></div>
    </div>
    <div class="card">
      <h3>B 榜 · 人已经多了</h3>
      <div class="hint">① 锁仓式上冲（不是人多，是人进不来）/ ② 高位大换手（人在换棒）。</div>
      <div id="tb"></div>
    </div>
    <div class="card">
      <h3>自选观察 · 每天档位</h3>
      <div class="hint">只给数据定性，不给操作建议。</div>
      <div class="hold" id="th"></div>
    </div>
  </section>

  <section class="view" id="v-daily">
    <div class="wrap2">
      <div class="side" id="dailyList"></div>
      <div class="doc" id="dailyDoc"><div class="empty">左边选一篇日报</div></div>
    </div>
  </section>

  <section class="view" id="v-docs">
    <div class="wrap2">
      <div class="side" id="docList"></div>
      <div class="doc" id="docBody"><div class="empty">左边选一篇文档</div></div>
    </div>
  </section>

  <section class="view" id="v-search">
    <div class="search">
      <input id="q" placeholder="输入代码或名称，如 300528 / 幸福蓝海（只查本次体检过的 149 只）" autocomplete="off">
      <button class="btn" id="go">查</button>
    </div>
    <div class="res" id="res"><div class="empty">还没查。</div></div>
    <div class="note" id="srnote"></div>
  </section>
</main>
<footer>
  数据来源：新浪全市场排行 + 新浪日 K（量价）、公开财经报道（消息核实）。<br>
  本看板为方法论与数据工具，<strong>不构成投资建议，不推荐任何个股</strong>，不承诺收益。市场有风险，投资需谨慎。
</footer>
<script>
const DATA = __DATA__;
const DOCS = __DOCS__;

const cls = s => s.startsWith('①')?'b1':s.startsWith('②')?'b2':s.startsWith('④')?'b4':
                 s.startsWith('⑦')?'b7':s.startsWith('⑨')?'b9':'b6';
const pctc = v => v>0?'up':v<0?'down':'';
const f1 = v => (v==null?'-':Number(v).toFixed(1));
const f2 = v => (v==null?'-':Number(v).toFixed(2));

document.getElementById('hdate').textContent = DATA.trade_date || '-';

const c = DATA.counts;
document.getElementById('kpis').innerHTML = [
  [c.total,'全市场',''],[c.pool,'预筛进体检',''],
  [c.checked,'体检完成',''],[c.A,'A 榜 有新生力量','gold'],[c.B,'B 榜 人已多','gold']
].map(([n,l,k])=>`<div class="kpi ${k}"><div class="n">${n}</div><div class="l">${l}</div></div>`).join('');

const ratio = c.B/(c.A+c.B||1);
const tone = ratio>=0.6 ? '活跃票以「人已经多了」为主，属于炒作后段，这时候追高赔率最差。'
          : ratio>=0.45 ? '人多的和人刚进的基本对半，属于分化阶段，只做最强合力那条线。'
          : '新生力量多于拥挤筹码，环境相对健康，可以正常按漏斗筛。';
document.getElementById('verdict').innerHTML =
  `A 榜（中位急换手 / 低位有量）<strong>${c.A}</strong> 只，B 榜（锁仓上冲 / 高位大换手）<strong>${c.B}</strong> 只，
   被排除（无人问津 / 抢反弹 / 慢推）<strong>${c.C}</strong> 只。${tone}`;

function row(x){
  return `<tr>
    <td>${x.code}</td><td><strong>${x.name}</strong></td>
    <td class="num ${pctc(x.pct)}">${f2(x.pct)}%</td>
    <td class="num">${Math.round(x.pos)}%</td>
    <td class="num">${f1(x.t5)}%</td>
    <td class="num">${f1(x.t20)}%</td>
    <td class="num ${pctc(x.vs20)}">${f1(x.vs20)}%</td>
    <td><span class="badge ${cls(x.state)}">${x.state}</span></td></tr>`;
}
const head = `<table><thead><tr><th>代码</th><th>名称</th><th class="num">涨幅</th><th class="num">60日位置</th>
  <th class="num">5日换手</th><th class="num">20日换手</th><th class="num">距MA20</th><th>状态</th></tr></thead><tbody>`;

document.getElementById('ta').innerHTML = DATA.A.length
  ? head + DATA.A.slice(0,8).map(row).join('') + `</tbody></table>
     <div class="note">共 ${DATA.A.length} 只，此处按 5 日换手降序取前 8。换手越大＝这一周换手越充分，要结合位置看：低位是有人在收，高位是有人在换棒。</div>`
  : '<div class="empty">今天没有符合条件的。空仓也是漏斗的正常结果。</div>';

document.getElementById('tb').innerHTML = DATA.B.length
  ? head + DATA.B.slice(0,10).map(row).join('') + `</tbody></table>
     <div class="note">共 ${DATA.B.length} 只。注意区分：换手 90% 以上＝人太多；涨幅巨大但换手不到 10%＝人根本进不来（开板即天量）。</div>`
  : '<div class="empty">今天没有。</div>';

document.getElementById('th').innerHTML = DATA.holdings.length
  ? DATA.holdings.map(x=>`<div class="hc">
      <div class="nm">${x.name}</div><div class="cd">${x.code}</div>
      <div class="row"><span>收盘</span><span class="${pctc(x.pct)}">${f2(x.close)}（${f2(x.pct)}%）</span></div>
      <div class="row"><span>5日换手</span><span>${f1(x.t5)}%</span></div>
      <div class="row"><span>量能比</span><span>${f2(x.vrr)}</span></div>
      <div class="row"><span>档位</span><span class="badge ${cls(x.state)}">${x.state}</span></div>
    </div>`).join('')
  : '<div class="empty">没取到观察数据。</div>';

const daily = DOCS.filter(d=>d.k==='日报');
const docs  = DOCS.filter(d=>d.k!=='日报');
const listHTML = arr => arr.map((d,i)=>`<a data-i="${i}" data-f="${d.f}">${d.f.replace(/\.md$/,'')}</a>`).join('');

document.getElementById('dailyList').innerHTML = daily.length? listHTML(daily) : '<div class="empty" style="padding:10px">还没有日报</div>';
document.getElementById('docList').innerHTML = listHTML(docs);

function bind(listId, bodyId, arr){
  document.querySelectorAll('#'+listId+' a').forEach(a=>{
    a.onclick = ()=>{
      document.querySelectorAll('#'+listId+' a').forEach(x=>x.classList.remove('on'));
      a.classList.add('on');
      document.getElementById(bodyId).innerHTML = arr[+a.dataset.i].h;
      document.getElementById(bodyId).scrollTop = 0;
    };
  });
}
bind('dailyList','dailyDoc',daily);
bind('docList','docBody',docs);
if(docs.length) document.querySelector('#docList a').click();
if(daily.length) document.querySelector('#dailyList a').click();

document.querySelectorAll('nav button').forEach(b=>{
  b.onclick = ()=>{
    document.querySelectorAll('nav button').forEach(x=>x.classList.remove('on'));
    document.querySelectorAll('.view').forEach(x=>x.classList.remove('on'));
    b.classList.add('on');
    document.getElementById('v-'+b.dataset.v).classList.add('on');
  };
});
const hv = location.hash.replace('#','');
const hb = document.querySelector(`nav button[data-v="${hv}"]`);
if(hb) hb.click();

const q = document.getElementById('q');
function run(){
  const k = q.value.trim().toLowerCase();
  const box = document.getElementById('res');
  if(!k){ box.innerHTML = '<div class="empty">输入代码或名称。</div>'; return; }
  const hit = DATA.items.find(x=>x.code.includes(k) || x.name.toLowerCase().includes(k));
  if(!hit){
    box.innerHTML = '<div class="empty">这只不在本次体检的 149 只里（没达到预筛条件，或今天没动）。<br>没被体检＝今天不用看，这本身就是结论。</div>';
    return;
  }
  box.innerHTML = `<div class="big">${hit.name} <span style="font-size:13px;color:#8A8375">${hit.code}</span></div>
    <div style="margin-top:4px"><span class="badge ${cls(hit.state)}">${hit.state}</span>
      <span style="font-size:12px;color:#8A8375;margin-left:8px">${hit.zone} · 60日位置 ${Math.round(hit.pos)}%</span></div>
    <div class="grid">
      <div class="cell"><div class="k">收盘</div><div class="v ${pctc(hit.pct)}">${f2(hit.close)}</div></div>
      <div class="cell"><div class="k">当日涨幅</div><div class="v ${pctc(hit.pct)}">${f2(hit.pct)}%</div></div>
      <div class="cell"><div class="k">5日累计换手</div><div class="v">${f1(hit.t5)}%</div></div>
      <div class="cell"><div class="k">20日累计换手</div><div class="v">${f1(hit.t20)}%</div></div>
      <div class="cell"><div class="k">5日涨幅</div><div class="v ${pctc(hit.p5)}">${f1(hit.p5)}%</div></div>
      <div class="cell"><div class="k">距 MA20</div><div class="v ${pctc(hit.vs20)}">${f1(hit.vs20)}%</div></div>
      <div class="cell"><div class="k">量能比 3/20</div><div class="v">${f2(hit.vrr)}</div></div>
      <div class="cell"><div class="k">流通市值</div><div class="v">${f1(hit.nmc)}亿</div></div>
    </div>`;
}
document.getElementById('go').onclick = run;
q.addEventListener('keydown', e=>{ if(e.key==='Enter') run(); });
</script>
</body>
</html>"""

if __name__ == "__main__":
    main()
