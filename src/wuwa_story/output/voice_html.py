"""Self-contained reader UI. All media URLs are generated relative paths."""
from html import escape
from urllib.parse import quote


STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f5f4ef;color:#1b3338;font:16px/1.7 system-ui,"Microsoft YaHei",sans-serif}
main,header{max-width:900px;margin:auto;padding:0 5%}header{padding-top:40px}
small,h2{color:#406d6a;letter-spacing:.09em;font-size:13px}h1{font:600 clamp(24px,5vw,36px) serif;margin:10px 0}
aside{position:sticky;top:0;background:#f5f4eff5;padding:12px 0;border-bottom:1px solid #acbcb7;z-index:1}
audio,input{display:block;width:100%}input{border:1px solid #bccbc9;padding:9px 14px;border-radius:6px;margin-bottom:8px;font:inherit}
article{display:grid;grid-template-columns:1fr auto;align-items:center;gap:18px;border-bottom:1px solid #daddd6;padding:18px 12px}
article[hidden]{display:none}article.active{background:#dcece5;border-left:3px solid #20736a}
b{color:#166054;font-size:14px}p{margin:4px 0;white-space:pre-wrap;overflow-wrap:anywhere}
button{border:1px solid #417670;border-radius:24px;color:#195c53;background:transparent;cursor:pointer;padding:9px 14px}
button:hover,.active button{background:#195c53;color:white}h2{margin:26px 0 0}em{color:#86522f;font:13px system-ui}
footer{padding:24px 0 60px;color:#57706f;font-size:13px}
"""
SCRIPT = """
const player=document.querySelector('audio'), lines=[...document.querySelectorAll('article')];
let current=null;
function label(){if(current)current.querySelector('button').textContent=
 (player.paused?'▶ ':'Ⅱ ')+current.dataset.time+' s'}
for(const row of lines){
 const btn=row.querySelector('button');
 if(!btn) continue;
 btn.onclick=()=>{
  if(current===row&&!player.paused){player.pause();return}
  if(current!==row){
   player.pause();label();
   if(current)current.classList.remove('active');
   current=row;row.classList.add('active');player.src=row.dataset.src;
  }
  player.play().catch(()=>{if(current===row)btn.textContent='无法播放，请检查文件'});
 };
}
player.onpause=player.onplay=player.onended=label;
document.querySelector('input').oninput=e=>{
 const term=e.target.value.trim().toLowerCase();
 for(const row of lines)row.hidden=!row.textContent.toLowerCase().includes(term);
};
"""


def render(project):
    title = escape(project["title"])
    gender = {"female": "女漂泊者视角", "male": "男漂泊者视角", "all": "全部视角"}[project["gender"]]
    character = project.get("character")
    heading = "角色语音" if character else "有声剧情"
    subtitle = "剧情对白" if character else str(project["quest_id"])
    stats = project["stats"]
    matched = stats["statuses"].get("已匹配", 0)
    out = [f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · {heading}</title><style>{STYLE}</style>
<header><small>鸣潮　/　{heading}　·　{escape(subtitle)}</small><h1>{title}</h1>
{gender}　·　配音匹配 {matched} / {stats['dialogues']} 句　·　{stats['files']} 个音频文件</header>
<main><aside><input type="search" placeholder="查找说话人或台词" aria-label="查找说话人或台词">
<audio controls preload="none"></audio></aside>"""]
    for section in project["sections"]:
        caption = section["label"] if character else f'第 {section["segment"]} 段　{section["branch"]}'
        out.append(f'<h2>{escape(caption)}</h2>')
        if section["gaps"]:
            out.append(f'<em>本段有 {len(section["gaps"])} 项剧情缺口，详见工程清单。</em>')
        for row in project["rows"][section["start"]:section["end"]]:
            label = escape(row["speaker"])
            if character:
                label += " · " + escape(row["version"])
                if row["flags"]:
                    label += "　<em>" + escape("、".join(row["flags"])) + "</em>"
            text = escape(row["text"])
            attrs = ""
            control = ""
            if "audio" in row:
                attrs = f'data-src="{quote(row["audio"])}" data-time="{row["duration"]:.2f}"'
                control = f'<button aria-label="播放第 {row["number"]} 行">▶ {row["duration"]:.2f} s</button>'
            elif row["status"] != "非对白":
                control = f'<em>{escape(row["status"])}</em>'
            out.append(f'<article {attrs}><div><small>{row["number"]:03}　</small><b>{label}</b>'
                       f'<p>{text}</p></div>{control}</article>')
    out.append(f'<footer>剧情阅读稿 · 依据 {escape(project["basis"])} · 匹配结果未经逐句听校</footer></main>'
               f'<script>{SCRIPT}</script></html>')
    return "".join(out)
