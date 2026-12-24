"""Макеты вида Телёнка для Mac: python3 -I make.py -> *.html. Размеры сняты с Telegram 13 для Mac."""
from pathlib import Path
D = Path(__file__).parent
CH = [("Лена","Л","g","19:49","Давай в восемь, я наберу",0),("Аня","А","g","19:29","Встречаемся у метро в семь?",3),
      ("Папа","П","c","19:04","Дозвонился с первого раза, слышно отлично",0),("Костя","К","bl","18:39","Скинул фотографии с катка",0),
      ("Марина","М","p","18:14","Спасибо, получилось очень вкусно",0),("Игорь","И","r","17:49","Завтра в силе, билеты у меня",3),
      ("Соня","С","o","17:24","Включи серию, она короткая",0),("Работа","Р","c","16:59","Отчёт приняли, спасибо",6),
      ("Бабушка","Б","g","16:34","Позвони, когда доедешь",0),("Тимур","Т","v","16:09","Поставил на ноутбук, всё на месте",0)]
MS = [(0,"Ты уже поставил Телёнок на Mac?","19:46"),(1,"Да, только что. Все чаты на месте","19:47"),(0,"А звонить отсюда можно?","19:47"),
      (1,"Да, звонки рядом с чатами","19:48"),(0,"Удобно?","19:48"),(1,"Да, всё под рукой, ничего не настраивал","19:49"),
      (0,"Тогда вечером созвонимся отсюда","19:49"),(1,"Давай в восемь, я наберу","19:49")]
AV = dict(g="#9ad164,#46ba43",c="#5bcbe3,#359ad4",bl="#5caffa,#408acf",p="#ff8aac,#d95574",r="#ff845e,#d45246",o="#febb5b,#f68136",v="#b694f9,#6c61df")
T = {"now": dict(chat="#000000",list="#000000",line="#2a2a2c",text="#ffffff",sec="#8d8e93",sel="#3f3d55",selt="#ffffff",sels="#d7d6e2",
                 bin="#1f1f1f",bout="#3f3d55",bt="#ffffff",tin="#8d8e93",tout="#a2a1b0",plate="#2c2c31",pline="#ffffff12",pt="#ffffff",
                 ub="#67648c",uf="#ffffff",mb="#666666",ico="#8d8e93",acc="#67648c",tsel="#ffffff1f",svc="#1f1f1f",svct="#ffffff",red="#eb5545",fade=".6"),
     "dark": dict(chat="#18181b",list="#1c1c20",line="#2b2b31",text="#e4e4e9",sec="#9d9da7",sel="#34333f",selt="#ececf1",sels="#a9a9b3",
                  bin="#2a2a30",bout="#353347",bt="#ecebf3",tin="#a3a3ad",tout="#b1afc4",plate="#26262c",pline="#313138",pt="#e4e4e9",
                  ub="#5f5b8c",uf="#f1f0f7",mb="#3b3b44",ico="#a9a9b3",acc="#b4b0dc",tsel="#35343f",svc="#212126",svct="#a9a9b3",red="#5f5b8c",fade=".6",
                  sh1="rgba(9,8,16,.62)",sh2="rgba(9,8,16,.45)"),
     "light": dict(chat="#ffffff",list="#f7f7f9",line="#e3e3e9",text="#1f1f24",sec="#666670",sel="#e2e0ee",selt="#1f1f24",sels="#5f5f69",
                   bin="#f0f0f4",bout="#e4e2f2",bt="#1f1f24",tin="#666670",tout="#5b5875",plate="#ffffff",pline="#e0e0e6",pt="#1f1f24",
                   ub="#6a66a0",uf="#ffffff",mb="#70707a",ico="#5f5f69",acc="#5b5788",tsel="#eceaf5",svc="#f4f4f7",svct="#666670",red="#6a66a0",fade=".6",
                   sh1="rgba(74,68,122,.20)",sh2="rgba(74,68,122,.12)")}
CSS = """
*{box-sizing:border-box;margin:0}body{font:400 13px/17px -apple-system,BlinkMacSystemFont,Inter,sans-serif;overflow:hidden;-webkit-font-smoothing:antialiased}
.desk{position:relative;width:1600px;height:900px;overflow:hidden;background:url(bg.png) 0 0/1600px 900px}
.win{position:absolute;left:300px;top:70px;width:1000px;height:690px;border-radius:26px;overflow:hidden;background:var(--chat);color:var(--text)}
.sh{position:absolute;left:300px;top:70px;width:1000px;height:690px;border-radius:26px;box-shadow:0 0 0 .5px #0009,0 24px 60px #000a,0 6px 18px #0006}
.win:after{content:"";position:absolute;inset:0;border-radius:26px;box-shadow:inset 0 0 0 1px #ffffff1c;pointer-events:none;z-index:9}.light .win:after{box-shadow:none}
.tl{position:absolute;width:14px;height:14px;border-radius:50%;top:19px;z-index:8}
.pane{position:absolute;left:var(--px);top:8px;bottom:8px;width:292px;border-radius:18px;background:var(--list);box-shadow:0 0 0 1px var(--line);overflow:hidden}
.t{position:absolute;top:14px;left:0;right:0;text-align:center;font:600 14px/20px -apple-system,BlinkMacSystemFont,Inter,sans-serif}
.i{display:block;flex:none;background:var(--c,var(--ico));-webkit-mask:var(--u) center/contain no-repeat;mask:var(--u) center/contain no-repeat}
.new{position:absolute;right:9px;top:9px}
.s{position:absolute;top:50px;left:10px;right:10px;height:30px;border-radius:15px;box-shadow:inset 0 0 0 1px var(--line);color:var(--sec);display:flex;align-items:center;justify-content:center;gap:7px}
.rows{position:absolute;top:90px;left:0;right:0}.wf .rows{top:124px}
.fo{position:absolute;top:88px;left:10px;right:0;height:30px;display:flex;gap:2px;overflow:hidden;color:var(--sec);font-weight:500;white-space:nowrap}.fo span{flex:none;display:flex;align-items:center;gap:5px;height:28px;border-radius:14px;padding:0 9px}.fo .on{background:var(--tsel);color:var(--acc)}
.fo em{font:500 11px/16px -apple-system,BlinkMacSystemFont,Inter,sans-serif;background:var(--ub);color:var(--uf);border-radius:8px;padding:0 5px}.fo em.mu{background:var(--mb);color:#fff}
.row{position:relative;height:70px}.row:after{content:"";position:absolute;left:70px;right:0;bottom:0;height:1px;background:var(--line)}
.av{border-radius:50%;color:#fff;font-weight:600;display:grid;place-items:center;flex:none}.calm .av{filter:saturate(.8) brightness(.93)}.light .av{filter:none}
.row .av{position:absolute;left:10px;top:10px;width:50px;height:50px;font-size:20px}
.n,.x,.d{position:absolute;white-space:nowrap}.n{left:70px;top:10px;font:500 14px/18px -apple-system,BlinkMacSystemFont,Inter,sans-serif}
.x{left:70px;right:12px;top:30px;color:var(--sec);white-space:normal;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}.hb .x{right:44px}.d{right:10px;top:10px;font-size:12px;color:var(--sec)}
.b{position:absolute;right:10px;bottom:12px;min-width:20px;height:20px;border-radius:10px;padding:0 6px;background:var(--ub);color:var(--uf);font:500 11.5px/20px -apple-system,BlinkMacSystemFont,Inter,sans-serif;text-align:center}.b.mu{background:var(--mb);color:#fff}
.sel:before{content:"";position:absolute;inset:3px 4px 4px;border-radius:14px;background:var(--sel)}.sel:after,.pre:after{display:none}.sel .n{color:var(--selt)}.sel .x,.sel .d{color:var(--sels)}
.fade{position:absolute;left:0;right:0;bottom:0;height:96px;background:linear-gradient(transparent,color-mix(in srgb,var(--list) 60%,transparent) 55%,color-mix(in srgb,var(--list) 72%,transparent))}
.tabs{position:absolute;left:20px;right:20px;bottom:16px;height:48px;border-radius:24px;background:var(--plate);box-shadow:0 0 0 1px var(--pline);display:grid;grid-template-columns:repeat(4,1fr);padding:4px}
.tabs>span{position:relative;display:grid;place-items:center;border-radius:20px}.tabs .on{background:var(--tsel)}
.tb{position:absolute;left:54%;top:4px;min-width:18px;height:18px;border-radius:9px;padding:0 5px;background:var(--red);color:#fff;font:500 11px/18px -apple-system,BlinkMacSystemFont,Inter,sans-serif;text-align:center}
.low .fade{height:124px;background:linear-gradient(transparent,color-mix(in srgb,var(--list) 45%,transparent) 18%,color-mix(in srgb,var(--list) 90%,transparent) 36%,var(--list) 46%)}
.pill{position:absolute;left:50%;transform:translateX(-50%);bottom:12px;height:40px;border-radius:20px;background:var(--plate);box-shadow:0 0 0 1px var(--pline),0 6px 20px var(--sh1),0 1px 4px var(--sh2);display:flex;align-items:center;padding:4px;gap:4px}
.pill .p{width:44px;height:32px;display:grid;place-items:center}.pill .c{height:32px;border-radius:16px;background:var(--tsel);color:var(--acc);font-weight:600;display:flex;align-items:center;gap:6px;padding:0 13px 0 9px}
.pill em{font:500 11.5px/18px -apple-system,BlinkMacSystemFont,Inter,sans-serif;background:var(--ub);color:var(--uf);border-radius:9px;padding:0 6px}.pill .av{width:26px;height:26px;font-size:12px;margin:0 9px}
.rail{position:absolute;left:0;top:0;bottom:0;width:92px;display:flex;flex-direction:column;align-items:center;gap:4px;padding:52px 0 14px}
.rail>span{position:relative;width:64px;height:52px;border-radius:14px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;font-size:11px;line-height:13px;color:var(--ico)}
.rail .on{background:var(--tsel);color:var(--acc);font-weight:500}.rail .end{margin-top:auto}.rail .av{width:28px;height:28px;font-size:12px}.rail .tb{left:36px;top:3px;box-shadow:0 0 0 2px var(--tsel)}
.r{position:absolute;left:calc(var(--px) + 292px);right:0;top:0;bottom:0}
.pl{position:absolute;background:var(--plate);box-shadow:0 0 0 1px var(--pline);border-radius:20px;height:40px;display:flex;align-items:center;color:var(--pt)}
.hd{left:12px;right:142px;top:12px;padding:0 4px;gap:9px}.hd .av{width:32px;height:32px;font-size:14px}.hd b{display:block;font-weight:600;line-height:16px}.hd i{display:block;font:400 12px/15px -apple-system,BlinkMacSystemFont,Inter,sans-serif;color:var(--sec)}
.ac{right:12px;width:120px;top:12px;justify-content:space-around;padding:0 5px}
.ms{position:absolute;left:12px;right:12px;bottom:62px;display:flex;flex-direction:column;gap:5px}
.sv{align-self:center;background:var(--svc);color:var(--svct);border-radius:11px;padding:2px 10px;font-size:12px;line-height:18px;margin-bottom:4px}
.m{align-self:flex-start;background:var(--bin);color:var(--bt);border-radius:16px;padding:7px 11px;display:flex;gap:9px;max-width:80%}.m.o{align-self:flex-end;background:var(--bout)}
.m i{font:400 11px/17px -apple-system,BlinkMacSystemFont,Inter,sans-serif;color:var(--tin);transform:translateY(2px)}.m.o i{color:var(--tout)}
.m svg{width:15px;height:9px;fill:none;stroke:currentColor;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round;margin-left:4px}
.cp{bottom:12px}.cp.at{left:12px;width:40px;justify-content:center}.cp.in{left:60px;right:60px;padding:0 8px 0 15px;justify-content:space-between;color:var(--sec)}.cp.mi{right:12px;width:40px;justify-content:center}
.sheet{width:1600px;background:#101013}.sheet .cap{height:76px;color:#fff;font:600 30px/76px -apple-system,BlinkMacSystemFont,Inter,sans-serif;padding:0 32px}.sheet .cap span{font-weight:400;color:#b5b5bf}.sheet.li{background:#fff}.sheet.li .cap{color:#111}.sheet.li .cap span{color:#666}
"""
CK = '<svg viewBox="0 0 18 11"><path d="M1 6 4.6 9.6 11.6 1.6M8.2 8.4 9.4 9.6 16.6 1.6"/></svg>'
def ic(n, w, c="", h=None): return f'<span class="i" style="--u:url(ico/{n}.png);width:{w}px;height:{h or w}px{";--c:"+c if c else ""}"></span>'
def av(l, c): return f'<span class="av" style="background:linear-gradient({AV[c]})">{l}</span>'
def tab(n, c=""): return ic(n, 42, c, 28)
def rows():
    o = ""
    for i, (n, l, c, t, x, b) in enumerate(CH):
        k = " sel" if i == 0 else ""
        o += f'<div class="row{k}{" hb" if b else ""}">{av(l,c)}<span class="n">{n}</span><span class="x">{x}</span><span class="d">{t}</span>' + (f'<span class="b{" mu" if n=="Работа" else ""}">{b}</span>' if b else "") + "</div>"
    return f'<div class="rows">{o}</div>'
FO = '<div class="fo"><span class="on">Все<em>12</em></span><span>Семья<em>3</em></span><span>Работа<em class="mu">6</em></span><span>Каналы</span><span>Учёба</span></div>'
def desk(v, th, fo=False):
    t = T["now" if v == "now" else th]; px = 92 if v == "3" else 8; cls = f'{"" if v=="now" else "calm"} {th}'
    st = ";".join(f"--{k}:{x}" for k, x in t.items()) + f";--px:{px}px"
    tabs = {"now": 'four', "1": 'four', "2": "low", "3": "side"}[v]
    bar = ""
    if tabs == "four":
        bar = f'<div class="fade"></div><div class="tabs"><span>{tab("contacts")}</span><span>{tab("calls")}</span><span class="on">{tab("chats","var(--acc)")}<span class="tb">12</span></span><span>{tab("settings")}</span></div>'
    if tabs == "low":
        bar = f'<div class="fade"></div><div class="pill"><span class="p">{tab("calls")}</span><span class="c">{ic("chats",36,"var(--acc)",24)}Чаты<em>12</em></span>{av("В","v")}</div>'
    rail = f'<div class="rail"><span class="on">{ic("chats",42,"var(--acc)",28)}<span>Чаты</span><span class="tb">12</span></span><span>{ic("calls",42,"",28)}<span>Звонки</span></span><span>{ic("contacts",42,"",28)}<span>Контакты</span></span><span class="end">{av("В","v")}<span>Профиль</span></span></div>' if v == "3" else ""
    lights = "".join(f'<span class="tl" style="left:{x}px;background:{c}"></span>' for x, c in ((18 if v != "3" else 17, "#ff5f57"), (41 if v != "3" else 39, "#febc2e"), (64 if v != "3" else 61, "#28c840")))
    ms = "".join(f'<div class="m{" o" if o else ""}">{x}<i>{t2}{CK if o else ""}</i></div>' for o, x, t2 in MS)
    return f'''<div class="desk {cls}" style="{st}"><div class="sh"></div><div class="win">{rail}{lights}<div class="pane {tabs}{" wf" if fo else ""}"><div class="t">Чаты</div><div class="new">{ic("new",30,"var(--acc)")}</div>
<div class="s">{ic("search",12,"var(--sec)")}Поиск (⌘K)</div>{FO if fo else ""}{rows()}{bar}</div>
<div class="r"><div class="pl hd">{av("Л","g")}<div><b>Лена</b><i>в сети</i></div></div><div class="pl ac">{ic("call",30,"var(--pt)")}{ic("find",30,"var(--pt)")}{ic("more",30,"var(--pt)")}</div>
<div class="ms"><span class="sv">Сегодня</span>{ms}</div><div class="pl cp at">{ic("attach",28)}</div><div class="pl cp in">Написать сообщение…{ic("emoji",28)}</div><div class="pl cp mi">{ic("voice",28)}</div></div></div></div>'''
CAP = {"now": ("Сейчас", "первая сборка"), "1": ("1. Родной вид Telegram", "только наши цвета и имя"), "2": ("2. Низкая плашка", "звонки, чаты и профиль, мягкая тень"), "3": ("3. Разделы слева", "список чатов на всю высоту")}
def page(b): return f'<!doctype html><meta charset="utf-8"><style>{CSS}</style>{b}'
JOBS = []
for th in ("dark", "light"):
    vs = ("now", "1", "2", "3") if th == "dark" else ("1", "2", "3")
    for v in vs:
        (D / f"desk-{v}-{th}.html").write_text(page(desk(v, th))); JOBS.append((f"desk-{v}-{th}", 1600, 900, 2))
    (D / f"list-{th}.html").write_text(page(f'<div class="sheet{" li" if th=="light" else ""}">' + "".join(f'<div class="cap">{CAP[v][0]} <span>· {CAP[v][1]} · макет</span></div>{desk(v,th)}' for v in vs) + "</div>"))
    JOBS.append((f"list-{th}", 1600, 976 * len(vs), 1))
for th in ("dark", "light"):
    (D / f"desk-3-folders-{th}.html").write_text(page(desk("3", th, True))); JOBS.append((f"desk-3-folders-{th}", 1600, 900, 2))
(D / "jobs.txt").write_text("\n".join(" ".join(map(str, j)) for j in JOBS))
