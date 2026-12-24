from pathlib import Path
D=Path(__file__).parent
CH=[("Лена","Л","g","19:49","Давай в восемь, я наберу",0,"sent"),("Аня","А","g","19:29","Встречаемся у метро в семь?",3,""),("Папа","П","c","19:04","Дозвонился с первого раза, слышно отлично",0,""),("Костя","К","bl","18:39","Скинул фотографии с катка",0,""),("Марина","М","p","18:14","Спасибо, получилось очень вкусно",0,""),("Игорь","И","r","17:49","Завтра в силе, билеты у меня",3,""),("Соня","С","o","17:24","Включи серию, она короткая",0,""),("Тимур","Т","v","16:59","Поставил на ноутбук, всё на месте",0,""),("Бабушка","Б","g","16:34","Позвони, когда доедешь",0,""),("Работа","Р","c","16:09","Отчёт приняли, спасибо",6,""),("Дима","Д","bl","15:44","Ключи у соседей",0,""),("Оля","О","p","15:19","Увидимся в субботу",0,"")]
MS=[(0,"Ты уже поставил Телёнок на компьютер?","19:46"),(1,"Да, только что. Все чаты на месте","19:47"),(0,"И панель внизу такая же, как на телефоне?","19:47"),(1,"Такая же: звонки, чаты и мой профиль","19:48"),(0,"Здорово. А цвета?","19:48"),(1,"Тоже как на телефоне, ничего не настраивал","19:49"),(0,"Тогда вечером созвонимся отсюда","19:49"),(1,"Давай в восемь, я наберу","19:49")]
AV=dict(g="#9ad164,#46ba43",c="#5bcbe3,#359ad4",bl="#5caffa,#408acf",p="#ff8aac,#d95574",r="#ff845e,#d45246",o="#febb5b,#f68136",v="#b694f9,#6c61df")
# Each colour is a role; "now" has today's values of the app.
T={('now','dark'):dict(title='#000000',list='#000000',lhead='#000000',chat='#000000',head='#1a1a1a',comp='#1a1a1a',field='#1c1c1d',text='#ffffff',name='#ffffff',sec='#8d8e93',sel='#3f3d55',selt='#ffffff',sels='#ffffff',acc='#67648c',bin='#1d1d1d',bout='#3f3d55',bt='#ffffff',bot='#ffffff',tin='#8e8e8e',tout='#9f9eaa',badge='#666666',badgef='#ffffff',line='transparent',ico='#8d8e93',svc='#1f1f1f',svct='#ffffff',bar='#1c1c1d',barline='#2c2c2d',barsel='#262630',barfg='#ffffff',on='#ffffff',ub='#67648c',uf='#ffffff'),
('now','light'):dict(title='#f1f1f1',list='#ffffff',lhead='#ffffff',chat='#74b2df',head='#ffffff',comp='#ffffff',field='#f1f1f1',text='#000000',name='#222222',sec='#999999',sel='#419fd9',selt='#ffffff',sels='#ffffff',acc='#168acd',bin='#ffffff',bout='#def1fd',bt='#000000',bot='#000000',tin='#a0acb6',tout='#6cb1d9',badge='#bbbbbb',badgef='#ffffff',line='#e5e5e5',ico='#999999',svc='#5290bd',svct='#ffffff',bar='#f1f1f1',barline='#e3e3e3',barsel='#dbe7ee',barfg='#222222',on='#ffffff',ub='#40a7e3',uf='#ffffff'),
('new','dark'):dict(title='#1c1c20',list='#1c1c20',lhead='#1c1c20',chat='#18181b',head='#1c1c20',comp='#1c1c20',field='#26262b',text='#e4e4e9',name='#e4e4e9',sec='#9d9da7',sel='#2b2b32',selt='#ececf1',sels='#a9a9b3',acc='#b4b0dc',bin='#2a2a30',bout='#353347',bt='#e4e4e9',bot='#ecebf3',tin='#a3a3ad',tout='#b1afc4',badge='#3b3b44',badgef='#d3d3da',line='#27272d',ico='#9d9da7',svc='#212126',svct='#a9a9b3',bar='#26262c',barline='#313138',barsel='#35343f',barfg='#a9a9b3',on='#6fbf73',ub='#5f5b8c',uf='#f1f0f7'),
('new','light'):dict(title='#f7f7f9',list='#f7f7f9',lhead='#f7f7f9',chat='#ffffff',head='#ffffff',comp='#ffffff',field='#ececf0',text='#1f1f24',name='#1f1f24',sec='#666670',sel='#e7e7ed',selt='#1f1f24',sels='#5f5f69',acc='#5b5788',bin='#f0f0f4',bout='#e4e2f2',bt='#1f1f24',bot='#1f1f24',tin='#666670',tout='#5b5875',badge='#dcdce3',badgef='#4d4d57',line='#e6e6eb',ico='#666670',svc='#f4f4f7',svct='#666670',bar='#ffffff',barline='#e0e0e6',barsel='#eceaf5',barfg='#5f5f69',on='#3f9a48',ub='#6a66a0',uf='#ffffff')}
CSS='''
@font-face{font-family:OS;src:url(r.ttf);font-weight:400}@font-face{font-family:OS;src:url(b.ttf);font-weight:600}
*{box-sizing:border-box;margin:0}body{font:400 13px/18px OS;overflow:hidden}
.desk{position:relative;width:1920px;height:1080px;background:#2b3a4a url(desktop.png) 0 0/1920px 1080px}
.win{position:relative;width:1040px;height:720px;overflow:hidden;color:var(--text);background:var(--title);display:grid;grid-template:24px 1fr/var(--col) 1fr}
.desk .win{position:absolute;left:200px;top:150px;box-shadow:0 0 0 1px #0003,0 14px 40px #0006}
.title{grid-column:1/3;background:var(--title);display:flex;justify-content:flex-end;gap:0}
.title svg{width:36px;height:24px;stroke:var(--ico);fill:none}
.left{position:relative;background:var(--list);overflow:hidden;border-right:1px solid var(--line)}
.lh{height:var(--hh);display:flex;align-items:center;background:var(--lhead);padding:0 8px 0 7px;gap:6px}
.i{background:var(--ico);-webkit-mask:var(--u) center/contain no-repeat;mask:var(--u) center/contain no-repeat;mask-mode:luminance;flex:none;display:block}
.f{flex:1;height:var(--fh);border-radius:var(--fr);background:var(--field);color:var(--sec);padding:0 17px;line-height:var(--fh)}
.lh svg{width:22px;height:22px;stroke:var(--ico);fill:none;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round;margin:0 7px}
.row{position:relative;height:var(--rh)}
.row .bg{position:absolute;inset:0}
.av{position:absolute;border-radius:50%;color:#fff;font-weight:600;display:grid;place-items:center}
.row .av{left:var(--al);top:calc((var(--rh) - var(--as))/2);width:var(--as);height:var(--as);font-size:var(--af)}
.nm,.tx{position:absolute;left:calc(var(--al) + var(--as) + 12px);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.nm{top:var(--nt);font-weight:600;color:var(--name)}.tx{top:var(--tt);right:14px;color:var(--sec)}
.tm{position:absolute;right:12px;top:var(--nt);color:var(--sec);font-size:var(--ts)}
.bd{position:absolute;right:12px;top:calc(var(--tt) + 0px);min-width:var(--bh);height:var(--bh);border-radius:99px;background:var(--badge);color:var(--badgef);font:600 var(--bf)/var(--bh) OS;text-align:center;padding:0 5px}
.has .tx{right:48px}.bd.u,.a .chats em,.b .chats em{background:var(--ub);color:var(--uf)}
.on{position:absolute;width:10px;height:10px;border-radius:50%;background:var(--on);border:2px solid var(--sel);box-sizing:content-box;width:8px;height:8px}
.sel .nm{color:var(--selt)}.sel .tx,.sel .tm{color:var(--sels)}.sel .bg{background:var(--sel)}
.right{position:relative;background:var(--chat);display:flex;flex-direction:column}
.h{height:var(--hh);background:var(--head);display:flex;align-items:center;gap:4px;padding:0 8px 0 16px;border-bottom:1px solid var(--line)}
.h b{font-weight:600;display:block;line-height:17px}.h span{color:var(--st);line-height:17px;display:block}.h div{flex:1}
.ms{flex:1;display:flex;flex-direction:column;justify-content:flex-end;padding:0 16px 8px}
.svc{align-self:center;background:var(--svc);color:var(--svct);font-weight:600;border-radius:12px;padding:3px 11px;margin-bottom:8px}
.m{align-self:flex-start;background:var(--bin);color:var(--bt);border-radius:var(--br);padding:8px 11px;margin-top:var(--mg);display:flex;gap:12px}
.m i{font-style:normal;font-size:var(--ts);color:var(--tin);transform:translateY(4px);display:flex;gap:6px}
.m.o{align-self:flex-end;background:var(--bout);color:var(--bot)}.m.o i{color:var(--tout)}
.m svg,.row svg.k{width:14px;height:12px;fill:none;stroke:currentColor;stroke-width:1.7;margin-top:4px}.dim .m svg,.dim .row svg.k{width:12px;height:10px;stroke-width:1.6;margin-top:4px}.dim .row svg.k{right:50px;margin-top:4px}
.row svg.k{position:absolute;right:50px;top:calc(var(--nt) + 0px);color:var(--sels)}
.c{height:46px;background:var(--comp);display:flex;align-items:center;gap:2px;padding:0 6px;color:var(--sec);border-top:1px solid var(--line)}.c>span:not(.i){flex:1;padding-left:4px}
.zone{position:absolute;left:0;right:0;bottom:0;background:var(--list)}
.bar{position:absolute;display:flex;align-items:center;background:var(--bar);border-radius:99px;left:50%;transform:translateX(-50%);box-shadow:0 0 0 1px var(--barline)}
.k1{display:grid;place-items:center;border-radius:99px}
.chats{display:flex;align-items:center;border-radius:99px;background:var(--barsel);color:var(--acc);font-weight:600;white-space:nowrap}
.chats em{font:600 12px/18px OS;border-radius:99px;text-align:center}
.dim .av{filter:saturate(.78) brightness(.9)}
.dim .svc{font-weight:400;font-size:12px}.dim .lh{padding-right:1px}.dim .tm,.dim .bd{right:14px}.dim .h .i,.dim .lh .i{transform:scale(.94)}
.now .bar{height:64px;padding:4px;gap:4px;bottom:8px}.now .k1{width:56px;height:56px}.now .chats{height:56px;padding:0 18px;gap:8px;font-size:16px}
.now .chats em{font-size:13px;line-height:22px;height:22px;padding:0 7px;background:var(--acc);color:#fff;margin-left:-2px}
.now .bar .av{position:static;width:56px;height:56px;font-size:22px}
.a .zone{height:60px}.a .bar{height:44px;padding:4px;gap:4px;bottom:8px}.a .k1{width:44px;height:36px}.a .chats{height:36px;padding:0 14px 0 12px;gap:7px;font-size:13px}
.a .chats em,.b .chats em{padding:0 6px;height:18px}
.a .bar .av{position:static;width:28px;height:28px;font-size:12px;margin:0 8px}
.b .zone{height:46px;border-top:1px solid var(--line);display:grid;grid-template-columns:1fr 1fr 1fr;align-items:center;justify-items:center}
.b .chats{height:32px;padding:0 12px;border-radius:9px;gap:7px;font-size:13px;color:var(--name)}.b .chats em{background:none;color:var(--sec);padding:0;font-weight:400;font-size:13px}.b .zone .av{position:static;width:24px;height:24px;font-size:11px}
.lab{position:absolute;left:720px;top:0;transform:translateX(-50%);background:#fff;color:#111;font:600 26px/36px OS;padding:10px 22px 12px;border-radius:0 0 12px 12px;z-index:9}
'''
def ic(n,s,col=''): return f'<span class="i" style="--u:url(icons/{n}@3x.png);width:{s}px;height:{s}px;{"background:"+col if col else ""}"></span>'
def av(l,c): return f'<span class="av" style="background:linear-gradient({AV[c]})">{l}</span>'
CK='<svg class="k" viewBox="0 0 14 12"><path d="M1 6.5 4.8 10 13 1.8"/></svg>'
def bd(n,b): return f'<span class="bd{"" if n=="Работа" else " u"}">{b}</span>' if b else ''
def window(v,th):
    now=v=='now'; t=T['now' if now else 'new',th]
    m=dict(col='315px',hh='54px',fh='35px',fr='18px',rh='62px',al='10px',**{'as':'46px'},af='17px',nt='10px',tt='34px',ts='13px',bh='19px',bf='12px',br='16px',mg='8px') if now else dict(col='300px',hh='46px',fh='30px',fr='8px',rh='56px',al='14px',**{'as':'40px'},af='15px',nt='9px',tt='29px',ts='12px',bh='18px',bf='11px',br='13px',mg='6px')
    st=t['acc']
    var=';'.join(f'--{k}:{x}' for k,x in {**t,**m,'st':st}.items())
    rows=''
    for i,(n,l,c,tm,tx,b,s) in enumerate(CH):
        bg='<span class="bg"%s></span>'%('' if now else ' style="inset:2px 6px;border-radius:9px"')
        on=f'<span class="on" style="left:{46 if now else 43}px;top:{43 if now else 38}px"></span>' if i==0 else ''
        rows+=f'<div class="row{" sel" if i==0 else ""}{" has" if b else ""}">{bg}{av(l,c)}{on}<span class="nm">{n}</span>{CK if s else ""}<span class="tm">{tm}</span><span class="tx">{tx}</span>{bd(n,b)}</div>'
    if now: bar=f'<div class="bar"><span class="k1">{ic("telenok_tab_calls",28,"var(--barfg)")}</span><span class="chats">{ic("telenok_tab_chats",28,"var(--acc)")}Чаты<em>12</em></span>{av("В","v")}</div>'
    else:
        inner=f'<span class="k1">{ic("telenok_tab_calls",23,"var(--barfg)")}</span><span class="chats">{ic("telenok_tab_chats",20,"var(--acc)")}Чаты<em>12</em></span>{av("В","v")}'
        bar=f'<div class="zone"><div class="bar">{inner}</div></div>' if v=='a' else f'<div class="zone">{inner}</div>'
    msgs=''.join(f'<div class="m{" o" if o else ""}"><span>{x}</span><i>{tm}{CK if o else ""}</i></div>' for o,x,tm in MS)
    b='<svg viewBox="0 0 36 24"><path d="%s"/></svg>'
    return f'''<div class="win {v}{' dim' if not now else ''}" style="{var}"><div class="title" style="{"" if now else "background:linear-gradient(90deg,var(--list) 300px,var(--head) 300px)"}">{b%"M13 15.5h10"}{b%"M13.5 7.5h9v9h-9z"}{b%"M13.5 7.5l9 9m0-9l-9 9"}</div>
<div class="left"><div class="lh">{ic("dialogs_dialogs_menu",32)}<div class="f">Поиск</div><svg viewBox="0 0 22 22"><path d="M10 4H6.5A2.5 2.5 0 0 0 4 6.500v9A2.500 2.500 0 0 0 6.500 18h9a2.500 2.500 0 0 0 2.500-2.500V12M9 13l.6-2.700L16.500 3.500l2 2-6.900 6.900z"/></svg></div>{rows}{bar}</div>
<div class="right"><div class="h"><div><b>Лена</b><span>в сети</span></div>{ic("top_bar_search",32)}{ic("top_bar_call",32)}{ic("top_bar_profile",32)}<svg width="24" height="32" fill="{t['ico']}"><circle cx="12" cy="10" r="1.700"/><circle cx="12" cy="16" r="1.700"/><circle cx="12" cy="22" r="1.700"/></svg></div>
<div class="ms"><span class="svc">24 декабря</span>{msgs}</div><div class="c">{ic("chat_input_attach",40)}<span>Сообщение…</span><svg width="40" height="40" viewBox="0 0 40 40" fill="none" stroke="var(--ico)" stroke-width="1.5" stroke-linecap="round"><circle cx="20" cy="20" r="9.500"/><path d="M16 23q4 3.500 8 0"/><path d="M16.800 17.200v.6m6.400-.6v.6" stroke-width="2.200"/></svg>{ic("chat_input_record",40)}</div></div></div>'''
def page(body): return f'<!doctype html><meta charset=utf-8><style>{CSS}</style><body>{body}'
N=dict(now='Сейчас',a='А: низкая плашка',b='Б: ряд внизу колонки')
for th in ('dark','light'):
    for v in N:
        (D/f'win-{v}-{th}.html').write_text(page(window(v,th)))
        (D/f'desk-{v}-{th}.html').write_text(page(f'<div class=desk>{window(v,th)}<div class=lab>{N[v]} · макет · 100 %</div></div>'))
    (D/f'sheet-{th}.html').write_text(page(''.join(f'<div class=desk>{window(v,th)}<div class=lab>{N[v]} · макет · 100 %</div></div>' for v in N)))
