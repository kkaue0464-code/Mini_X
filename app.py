import os
import sqlite3
import threading
from flask import Flask, jsonify, render_template_string, request, session

try:
    import psycopg2
    import psycopg2.extras
except ImportError:
    psycopg2 = None

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "alterar-chave-secreta-em-producao")

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
SQLITE_PATH = os.environ.get("DATABASE_PATH", "mini_x_shared.db")
USAR_POSTGRES = bool(DATABASE_URL and psycopg2 is not None)


def _adaptar_sql(sql: str) -> str:
    if USAR_POSTGRES:
        return sql.replace("?", "%s").replace(
            "INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY"
        )
    return sql


def get_db():
    if not hasattr(app, "_db_local"):
        app._db_local = threading.local()
    if not getattr(app._db_local, "conn", None):
        if USAR_POSTGRES:
            conn = psycopg2.connect(DATABASE_URL, cursor_factory=psycopg2.extras.RealDictCursor)
            app._db_local.conn = conn
            app._db_local.tipo = "postgres"
        else:
            conn = sqlite3.connect(SQLITE_PATH, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            app._db_local.conn = conn
            app._db_local.tipo = "sqlite"
    return app._db_local.conn, app._db_local.tipo


def consultar(sql: str, params=()):
    conn, tipo = get_db()
    sql_ok = _adaptar_sql(sql)
    if tipo == "postgres":
        with conn.cursor() as cur:
            cur.execute(sql_ok, params)
            if cur.description:
                return [dict(r) for r in cur.fetchall()]
            conn.commit()
            return []
    else:
        cur = conn.execute(sql_ok, params)
        if sql_ok.strip().upper().startswith("SELECT"):
            return [dict(r) for r in cur.fetchall()]
        conn.commit()
        return []


def executar_id(sql: str, params=()):
    conn, tipo = get_db()
    sql_ok = _adaptar_sql(sql)
    if tipo == "postgres":
        with conn.cursor() as cur:
            cur.execute(sql_ok + " RETURNING id", params)
            row = cur.fetchone()
            conn.commit()
            return row["id"] if row else None
    else:
        cur = conn.execute(sql_ok, params)
        conn.commit()
        return cur.lastrowid


_iniciado = False


def init_db():
    global _iniciado
    if _iniciado:
        return
    consultar(
        """
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            arroba TEXT NOT NULL UNIQUE,
            bio TEXT DEFAULT '',
            foto TEXT DEFAULT '',
            banner TEXT DEFAULT ''
        )
        """
    )
    consultar(
        """
        CREATE TABLE IF NOT EXISTS seguidores (
            seguidor_id INTEGER NOT NULL,
            seguido_id INTEGER NOT NULL,
            PRIMARY KEY (seguidor_id, seguido_id),
            FOREIGN KEY (seguidor_id) REFERENCES usuarios (id) ON DELETE CASCADE,
            FOREIGN KEY (seguido_id) REFERENCES usuarios (id) ON DELETE CASCADE
        )
        """
    )
    consultar(
        """
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            autor_id INTEGER NOT NULL,
            texto TEXT NOT NULL,
            rts INTEGER DEFAULT 0,
            rt TEXT DEFAULT '',
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (autor_id) REFERENCES usuarios (id) ON DELETE CASCADE
        )
        """
    )
    _iniciado = True


def normalizar_arroba(arroba: str) -> str:
    limpo = "".join((arroba or "").strip().lower().split()).lstrip("@")[:19]
    return "@" + limpo if limpo else ""


def obter_estado_json():
    init_db()
    uid = session.get("usuario_id")
    users = consultar("SELECT id, nome, arroba, bio, foto, banner FROM usuarios ORDER BY id DESC")
    user_ids = {u["id"] for u in users}
    if uid not in user_ids:
        session.pop("usuario_id", None)
        uid = None

    follows_rows = consultar("SELECT seguidor_id, seguido_id FROM seguidores")
    follows = [[r["seguidor_id"], r["seguido_id"]] for r in follows_rows]

    posts = consultar(
        "SELECT id, autor_id AS autor, texto, rts, rt FROM posts ORDER BY id DESC"
    )

    return {
        "usando_postgres": USAR_POSTGRES,
        "uid": uid,
        "users": users,
        "follows": follows,
        "posts": posts,
    }


HTML_PAGE = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Mini X</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:wght@500;700;800&family=Inter:wght@400;500;600&display=swap">
<style>
:root{
  --bg:#EEF1F7;--surface:#FFFFFF;--ink:#17203A;--muted:#667089;--line:#DCE1EC;
  --accent:#2748F0;--accent-ink:#FFFFFF;--rt:#12875B;--rt-bg:#E2F5EC;--danger:#C2342B;
  --head:"Bricolage Grotesque","Trebuchet MS",system-ui,sans-serif;
  --body:"Inter",system-ui,-apple-system,"Segoe UI",sans-serif;
  box-sizing:border-box;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px);
  color-scheme:light;
}
@media (prefers-color-scheme:dark){
  :root:not([data-theme="light"]){--bg:#0C1122;--surface:#151C33;--ink:#E7EBF8;--muted:#8E98B8;--line:#27304D;--accent:#7F98FF;--accent-ink:#0C1122;--rt:#4FD3A0;--rt-bg:#12302A;--danger:#FF8A80;color-scheme:dark}
}
:root[data-theme="dark"]{--bg:#0C1122;--surface:#151C33;--ink:#E7EBF8;--muted:#8E98B8;--line:#27304D;--accent:#7F98FF;--accent-ink:#0C1122;--rt:#4FD3A0;--rt-bg:#12302A;--danger:#FF8A80;color-scheme:dark}
html{scroll-padding-top:env(safe-area-inset-top,0px)}
*,*::before,*::after{box-sizing:inherit}
body{margin:0;background:var(--bg);color:var(--ink);font-family:var(--body);font-size:16px;line-height:1.45;-webkit-tap-highlight-color:transparent}
body::before{content:"";position:fixed;inset:0 0 auto;height:env(safe-area-inset-top,0px);background:var(--surface);z-index:10}
button,input,textarea{font:inherit;color:inherit}
button{cursor:pointer}
:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
svg{display:block}
#app{max-width:520px;margin:0 auto;min-height:100vh;padding-bottom:84px}
header.top{position:sticky;top:env(safe-area-inset-top,0px);z-index:5;background:var(--surface);border-bottom:1px solid var(--line);padding:14px 18px}
header.top h1{margin:0;font-family:var(--head);font-size:22px;font-weight:800;letter-spacing:-.02em}
header.top p{margin:2px 0 0;font-size:13px;color:var(--muted)}
.post{background:var(--surface);border-bottom:1px solid var(--line);padding:14px 18px}
.rtline{display:flex;align-items:center;gap:6px;color:var(--rt);font-size:13px;font-weight:600;margin:0 0 6px 50px}
.row{display:flex;gap:12px}
.av{flex:none;width:40px;height:40px;border-radius:50%;display:grid;place-items:center;color:#fff;font-family:var(--head);font-weight:700;font-size:16px;overflow:hidden}
.av img{width:100%;height:100%;object-fit:cover;display:block}
.av.big{width:72px;height:72px;font-size:28px}
.av.ov{margin-top:-40px;border:4px solid var(--surface)}
.who{display:flex;flex-wrap:wrap;gap:0 6px;align-items:baseline}
.who b{font-weight:600}
.who span{color:var(--muted);font-size:14px}
.txt{margin:2px 0 0;white-space:pre-wrap;overflow-wrap:anywhere}
.acts{margin-top:10px}
.rtbtn{display:inline-flex;align-items:center;gap:7px;min-height:40px;padding:0 14px;border-radius:20px;border:1px solid var(--line);background:transparent;color:var(--muted);font-weight:600}
.rtbtn.on{color:var(--rt);background:var(--rt-bg);border-color:transparent}
.rtbtn:active{transform:scale(.96)}
.empty{padding:56px 28px;text-align:center;color:var(--muted)}
.empty b{display:block;color:var(--ink);font-family:var(--head);font-size:19px;margin-bottom:6px}
nav.tabs{position:fixed;left:0;right:0;bottom:0;z-index:6;background:var(--surface);border-top:1px solid var(--line);padding:6px 8px calc(6px + env(safe-area-inset-bottom,0px));display:flex;justify-content:center}
nav.tabs .in{display:flex;width:100%;max-width:520px}
nav.tabs button{flex:1;display:flex;flex-direction:column;align-items:center;gap:2px;min-height:52px;border:0;background:none;color:var(--muted);font-size:12px;font-weight:500;border-radius:12px}
nav.tabs button[aria-current="page"]{color:var(--accent);font-weight:600}
.fab{position:fixed;right:max(18px,calc(50% - 242px));bottom:calc(86px + env(safe-area-inset-bottom,0px));z-index:7;width:58px;height:58px;border-radius:50%;border:0;background:var(--accent);color:var(--accent-ink);display:grid;place-items:center;box-shadow:0 6px 18px rgba(39,72,240,.35)}
.fab:active{transform:scale(.94)}
.sheet-bg{position:fixed;inset:0;z-index:20;background:rgba(10,14,30,.5);display:flex;align-items:flex-end;justify-content:center}
.sheet{width:100%;max-width:520px;background:var(--surface);border-radius:22px 22px 0 0;padding:16px 18px calc(18px + env(safe-area-inset-bottom,0px))}
.sheet h2,.card h2{margin:0 0 12px;font-family:var(--head);font-size:20px}
.card{background:var(--surface);padding:22px 18px;border-bottom:1px solid var(--line)}
.hint{margin:-6px 0 14px;color:var(--muted);font-size:14px}
textarea,input[type=text]{width:100%;border:1px solid var(--line);background:var(--bg);border-radius:14px;padding:12px 14px;resize:none}
textarea{min-height:130px}
label{display:block;font-size:13px;font-weight:600;color:var(--muted);margin:14px 0 6px}
.bar{display:flex;align-items:center;justify-content:space-between;margin-top:12px;gap:12px}
.count{font-size:14px;color:var(--muted)}
.count.warn{color:var(--danger);font-weight:600}
.btn{min-height:46px;padding:0 22px;border-radius:23px;border:0;background:var(--accent);color:var(--accent-ink);font-weight:600}
.btn:disabled{opacity:.4}
.btn.ghost{background:transparent;color:var(--ink);border:1px solid var(--line)}
.btn.block{width:100%}
.btn.danger{background:transparent;color:var(--danger);border:1px solid var(--line)}
.btn.sm{min-height:36px;padding:0 14px;font-size:14px}
.btn.on{background:transparent;color:var(--ink);border:1px solid var(--line)}
.err{color:var(--danger);font-size:14px;margin:10px 0 0;min-height:20px}
.profile{background:var(--surface);padding:0 0 22px;border-bottom:1px solid var(--line)}
.banner{height:130px;background:linear-gradient(120deg,var(--accent),var(--rt));overflow:hidden}
.banner img{width:100%;height:100%;object-fit:cover;display:block}
.pin{padding:0 18px}
.profile h2{margin:12px 0 0;font-family:var(--head);font-size:24px}
.profile .at{color:var(--muted)}
.profile .bio{margin:10px 0 0}
.stats{display:flex;gap:20px;margin-top:14px;font-size:14px;color:var(--muted)}
.stats b{color:var(--ink)}
.pbtns{display:grid;gap:10px;padding:18px}
.edban{height:110px;border-radius:14px;background:linear-gradient(120deg,var(--accent),var(--rt));overflow:hidden}
.edban img{width:100%;height:100%;object-fit:cover;display:block}
.edrow{display:flex;gap:14px;align-items:flex-end;margin-top:-36px;padding-left:12px}
.edrow .av.big{border:4px solid var(--surface)}
.edbtns{display:flex;flex-wrap:wrap;gap:8px;padding-bottom:2px}
.pick{position:relative;overflow:hidden;display:inline-flex;align-items:center;cursor:pointer}
.pick input{position:absolute;inset:0;width:100%;height:100%;opacity:0;cursor:pointer;font-size:0}
.sec{margin:0;padding:18px 18px 8px;font-family:var(--head);font-size:17px}
.urow{display:flex;align-items:center;gap:12px;padding:12px 18px;background:var(--surface);border-bottom:1px solid var(--line)}
.urow .info{flex:1;min-width:0}
.urow .info b{font-weight:600}
.urow .info span{color:var(--muted);font-size:14px;margin-left:6px}
.urow .info p{margin:0;color:var(--muted);font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sbar{display:flex;gap:8px;padding:12px 18px;background:var(--surface);border-bottom:1px solid var(--line)}
.sbar input{flex:1;min-width:0}
.toast{position:fixed;left:50%;bottom:calc(150px + env(safe-area-inset-bottom,0px));transform:translateX(-50%);z-index:30;background:var(--ink);color:var(--bg);padding:10px 18px;border-radius:20px;font-size:14px;font-weight:600;max-width:90%;text-align:center}
.badge{display:inline-block;font-size:12px;font-weight:600;padding:2px 8px;border-radius:999px;background:var(--rt-bg);color:var(--rt);margin-left:6px;vertical-align:middle}
.urow .info .badge{font-size:12px;color:var(--rt);margin-left:8px}
</style>
</head>
<body>
<div id="app"></div>
<script>
var D={usando_postgres:false,users:[],follows:[],posts:[],uid:null};
var aba="feed",editando=false,compondo=false,erro="",toastMsg="",toastT=null,tmpFoto,tmpBanner,q="",ocupado=false;

function esc(s){return String(s||"").replace(/[&<>"']/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]})}
function norm(a){a=a.trim().toLowerCase().replace(/\s+/g,"").replace(/^@+/,"");return a?"@"+a:""}
function cor(s){var h=0;for(var i=0;i<s.length;i++)h=(h*31+s.charCodeAt(i))%360;return"hsl("+h+" 52% 42%)"}
function ini(n){return esc((n.trim().charAt(0)||"?").toUpperCase())}
function byId(id){for(var i=0;i<D.users.length;i++)if(D.users[i].id===id)return D.users[i];return null}
function me(){return D.uid===null?null:byId(D.uid)}
function segue(a,b){return D.follows.some(function(f){return f[0]===a&&f[1]===b})}
function val(id){var e=document.getElementById(id);return e?e.value:""}
function toast(m){toastMsg=m;clearTimeout(toastT);toastT=setTimeout(function(){toastMsg="";render()},2200);render()}
function resetTmp(){tmpFoto=undefined;tmpBanner=undefined}
function badgeBanco(){return'<span class="badge">Banco: '+(D.usando_postgres?'PostgreSQL online':'SQLite servidor')+'</span>'}

async function carregarEstado(){
  var res=await fetch("/api/estado",{cache:"no-store"});
  if(res.ok){D=await res.json()}
  render();
}

async function apiPost(url,payload){
  ocupado=true;
  try{
    var res=await fetch(url,{
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify(payload||{})
    });
    var data=await res.json();
    if(data.estado)D=data.estado;
    return {ok:res.ok,data:data};
  }finally{
    ocupado=false;
  }
}

var I={
 home:'<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 11l9-8 9 8"/><path d="M5 10v10h5v-6h4v6h5V10"/></svg>',
 search:'<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>',
 me:'<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 3.5-7 8-7s8 3 8 7"/></svg>',
 plus:'<svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
 sm:'<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 2l4 4-4 4"/><path d="M3 11V9a3 3 0 013-3h15"/><path d="M7 22l-4-4 4-4"/><path d="M21 13v2a3 3 0 01-3 3H3"/></svg>'
};
function avHTML(u,cls){return'<div class="av'+(cls?' '+cls:'')+'" style="background:'+cor(u.arroba||u.nome||"?")+'">'+(u.foto?'<img src="'+esc(u.foto)+'" alt="">':ini(u.nome||"?"))+'</div>'}
function lerImg(file,w,h,cb){
 var r=new FileReader();
 r.onload=function(){var im=new Image();im.onload=function(){
  var c=document.createElement("canvas");c.width=w;c.height=h;var x=c.getContext("2d");
  var s=Math.max(w/im.width,h/im.height),dw=im.width*s,dh=im.height*s;
  x.drawImage(im,(w-dw)/2,(h-dh)/2,dw,dh);
  cb(c.toDataURL("image/jpeg",0.82))
 };im.onerror=function(){cb(null)};im.src=r.result};
 r.onerror=function(){cb(null)};r.readAsDataURL(file)
}
function midiaHTML(p){
 var f=tmpFoto!==undefined?tmpFoto:p.foto,b=tmpBanner!==undefined?tmpBanner:p.banner,nm=p.nome||"?";
 return '<div class="edban">'+(b?'<img src="'+esc(b)+'" alt="">':'')+'</div>'
 +'<div class="edrow"><div class="av big" style="background:'+cor(p.arroba||nm)+'">'+(f?'<img src="'+esc(f)+'" alt="">':ini(nm))+'</div><div class="edbtns">'
 +'<span class="btn ghost sm pick">'+(f?'Trocar foto':'Foto de perfil')+'<input type="file" accept="image/*" id="f-foto" aria-label="Escolher foto de perfil"></span>'
 +(f?'<button type="button" class="btn danger sm" data-act="rmfoto">Remover foto</button>':'')
 +'<span class="btn ghost sm pick">'+(b?'Trocar banner':'Banner')+'<input type="file" accept="image/*" id="f-banner" aria-label="Escolher banner"></span>'
 +(b?'<button type="button" class="btn danger sm" data-act="rmbanner">Remover banner</button>':'')
 +'</div></div>'
}
function formHTML(u){
 var p=u||{nome:"",arroba:"",bio:""};
 return '<div class="card">'+(u?'<h2>Editar perfil</h2>':'<h2>Criar ou acessar perfil</h2><p class="hint">O perfil fica salvo no banco compartilhado deste link.</p>')
 +midiaHTML(p)
 +'<label for="f-nome">Nome de exibição</label><input type="text" id="f-nome" maxlength="40" autocomplete="off" value="'+esc(p.nome)+'">'
 +'<label for="f-arroba">Seu @ (ex.: kaue)</label><input type="text" id="f-arroba" maxlength="20" autocapitalize="none" autocomplete="off" value="'+esc(p.arroba)+'">'
 +'<label for="f-bio">Bio</label><input type="text" id="f-bio" maxlength="100" value="'+esc(p.bio||"")+'">'
 +'<p class="err" role="alert">'+esc(erro)+'</p>'
 +'<div class="bar" style="margin-top:6px">'+(u?'<button class="btn ghost" data-act="cancelar">Cancelar</button>':'<span></span>')+'<button class="btn" data-act="salvar" '+(ocupado?'disabled':'')+'>Salvar perfil</button></div></div>'
}
function listaEntrar(){
 var h0='<h2 class="sec">Perfis salvos no banco ('+D.users.length+')</h2>';
 if(!D.users.length)return h0+'<p class="hint" style="padding:0 18px;margin:0">Nenhum perfil salvo ainda.</p>';
 return h0+D.users.map(function(u){
  return '<div class="urow">'+avHTML(u)+'<div class="info"><b>'+esc(u.nome)+'</b><span>'+esc(u.arroba)+'</span></div><button class="btn sm" data-act="entrar" data-id="'+u.id+'">Entrar neste perfil</button></div>'
 }).join("")
}
function postHTML(p){
 var u=byId(p.autor)||{nome:"?",arroba:"@?"};
 var topo=p.rt?'<p class="rtline">'+I.sm+esc(u.nome)+' retweetou '+esc(p.rt)+'</p>':'';
 return '<article class="post">'+topo+'<div class="row">'+avHTML(u)+'<div style="min-width:0;flex:1"><div class="who"><b>'+esc(u.nome)+'</b><span>'+esc(u.arroba)+'</span></div><p class="txt">'+esc(p.texto)+'</p><div class="acts"><button class="rtbtn'+(p.rts>0?' on':'')+'" data-act="rt" data-id="'+p.id+'" aria-label="Retweetar. '+p.rts+' retweets">'+I.sm+p.rts+'</button></div></div></div></article>'
}
function feedPosts(id){
 return D.posts.filter(function(p){return p.autor===id||(segue(id,p.autor)&&segue(p.autor,id))})
}
function buscarHTML(u){
 var t=q.replace(/^@+/,"").toLowerCase();
 var lista=D.users.filter(function(x){return x.id!==u.id&&(!t||x.nome.toLowerCase().indexOf(t)>-1||x.arroba.toLowerCase().indexOf(t)>-1)});
 var h='<div class="sbar"><input type="text" id="f-q" placeholder="Buscar por @ ou nome..." value="'+esc(q)+'" autocapitalize="none"><button class="btn sm" data-act="buscar">Buscar</button></div>';
 h+='<h2 class="sec">Buscar perfis e seguir ('+lista.length+' encontrados)</h2>';
 if(!lista.length)return h+'<div class="empty"><b>Nenhum outro perfil encontrado</b>Peça para seus amigos criarem o perfil neste mesmo link ou teste outro perfil.</div>';
 return h+lista.map(function(x){
  var s=segue(u.id,x.id),sv=segue(x.id,u.id),bd=s&&sv?'<span class="badge">Seguimento mútuo</span>':(sv?'<span class="badge">Segue você</span>':'');
  return '<div class="urow">'+avHTML(x)+'<div class="info"><div><b>'+esc(x.nome)+'</b><span>'+esc(x.arroba)+'</span>'+bd+'</div>'+(x.bio?'<p>'+esc(x.bio)+'</p>':'')+'</div><button class="btn sm'+(s?' on':'')+'" data-act="seguir" data-id="'+x.id+'">'+(s?'Deixar de seguir':'Seguir')+'</button></div>'
 }).join("")
}
function perfilHTML(u){
 if(editando)return formHTML(u);
 var a=D.follows.filter(function(f){return f[0]===u.id}).length,b=D.follows.filter(function(f){return f[1]===u.id}).length,c=D.posts.filter(function(p){return p.autor===u.id}).length;
 return '<section class="profile"><div class="banner">'+(u.banner?'<img src="'+esc(u.banner)+'" alt="">':'')+'</div><div class="pin">'+avHTML(u,"big ov")+'<h2>'+esc(u.nome)+'</h2><div class="at">'+esc(u.arroba)+'</div>'
 +'<p class="bio">'+(u.bio?esc(u.bio):'<span class="at">Sem bio.</span>')+'</p>'
 +'<div class="stats"><span><b>'+c+'</b> posts</span><span><b>'+a+'</b> seguindo</span><span><b>'+b+'</b> seguidores</span></div></div></section>'
 +'<div class="pbtns"><button class="btn block" data-act="editar">Editar perfil</button><button class="btn ghost block" data-act="trocar">Trocar / Novo perfil</button></div>'
}
function draw(){
 var app=document.getElementById("app"),h="",u=me();
 var tt=toastMsg?'<div class="toast" role="status">'+esc(toastMsg)+'</div>':'';
 if(!u){
  app.innerHTML='<header class="top"><h1>Mini X</h1><p>Entre com um perfil ou crie um novo '+badgeBanco()+'</p></header>'+formHTML(null)+listaEntrar()+tt;return
 }
 var T={feed:"Feed",buscar:"Buscar",perfil:"Perfil"};
 h+='<header class="top"><h1>'+T[aba]+'</h1><p>Logado como '+esc(u.nome)+' ('+esc(u.arroba)+') '+badgeBanco()+'</p></header>';
 if(aba==="feed"){
  var ps=feedPosts(u.id);
  h+=ps.length?ps.map(postHTML).join(""):'<div class="empty"><b>Nenhum post no feed ainda</b>Para aparecerem aqui, você e outra pessoa precisam se seguir mutuamente e publicar posts.</div>';
  h+='<button class="fab" data-act="novo" aria-label="Novo post">'+I.plus+'</button>'
 }else if(aba==="buscar")h+=buscarHTML(u);
 else h+=perfilHTML(u);
 var tabs=[["feed","Feed",I.home],["buscar","Buscar",I.search],["perfil","Perfil",I.me]];
 h+='<nav class="tabs"><div class="in">'+tabs.map(function(x){return'<button data-act="aba" data-aba="'+x[0]+'"'+(aba===x[0]?' aria-current="page"':'')+'>'+x[2]+x[1]+'</button>'}).join("")+'</div></nav>';
 if(compondo)h+='<div class="sheet-bg" data-act="fechar"><div class="sheet" role="dialog" aria-label="Novo post"><h2>Novo post</h2><textarea id="f-texto" maxlength="280" placeholder="O que está acontecendo? (máx. 280 caracteres)"></textarea><div class="bar"><span class="count" id="cnt">0/280</span><button class="btn" id="pub" data-act="publicar" disabled>Publicar</button></div></div></div>';
 app.innerHTML=h+tt;
 if(compondo)document.getElementById("f-texto").focus()
}
function updCount(t){
 var n=t.value.length,c=document.getElementById("cnt"),b=document.getElementById("pub");
 if(c){c.textContent=n+"/280";c.className="count"+(n>=260?" warn":"")}
 if(b)b.disabled=!t.value.trim()
}
function render(){
 var ids=["f-texto","f-nome","f-arroba","f-bio","f-q"],keep={};
 ids.forEach(function(i){var e=document.getElementById(i);if(e)keep[i]=e.value});
 draw();
 ids.forEach(function(i){var e=document.getElementById(i);if(e&&keep[i]!==undefined)e.value=keep[i]});
 var tx=document.getElementById("f-texto");if(tx)updCount(tx)
}
async function salvar(){
 if(ocupado)return;
 var n=val("f-nome").trim(),ar=norm(val("f-arroba")),bio=val("f-bio").trim(),u=me();
 if(!n||ar.length<2){erro="Nome e @ são obrigatórios.";render();return}
 var base=u||null;
 D.users.forEach(function(x){if(x.arroba===ar)base=x});
 var foto=tmpFoto!==undefined?tmpFoto:(base?base.foto:"");
 var ban=tmpBanner!==undefined?tmpBanner:(base?base.banner:"");
 var r=await apiPost("/api/perfil",{nome:n,arroba:ar,bio:bio,foto:foto||"",banner:ban||""});
 if(!r.ok){erro=r.data.erro||"Não foi possível salvar.";render();return}
 erro="";editando=false;resetTmp();aba="feed";window.scrollTo(0,0);toast(r.data.mensagem||"Perfil salvo!")
}
document.addEventListener("input",function(e){if(e.target.id==="f-texto")updCount(e.target)});
document.addEventListener("keydown",function(e){if(e.key==="Enter"&&e.target.id==="f-q"){q=e.target.value.trim();render()}});
document.addEventListener("change",function(e){
 var id=e.target.id;if(id!=="f-foto"&&id!=="f-banner")return;
 var f=e.target.files&&e.target.files[0];if(!f)return;
 var ehFoto=id==="f-foto";
 lerImg(f,ehFoto?256:900,ehFoto?256:300,function(d){
  if(!d){erro="Não foi possível ler essa imagem.";render();return}
  if(ehFoto)tmpFoto=d;else tmpBanner=d;
  erro="";render()
 })
});
document.addEventListener("click",async function(e){
 var el=e.target.closest("[data-act]");if(!el||ocupado)return;
 var a=el.getAttribute("data-act"),u=me(),id=+el.getAttribute("data-id");
 if(a==="fechar"){if(e.target!==el)return;compondo=false;render();return}
 if(a==="aba"){aba=el.getAttribute("data-aba");editando=false;erro="";resetTmp();window.scrollTo(0,0);await carregarEstado()}
 else if(a==="novo"){compondo=true;render()}
 else if(a==="publicar"&&u){
  var t=val("f-texto").trim().slice(0,280);if(!t)return;
  var r=await apiPost("/api/post",{texto:t});
  if(r.ok){compondo=false;aba="feed";window.scrollTo(0,0);toast("Post publicado!")}
 }
 else if(a==="rt"&&u){
  var r=await apiPost("/api/retweet",{post_id:id});
  if(r.ok){window.scrollTo(0,0);toast("Retweet realizado!")}
 }
 else if(a==="seguir"&&u&&id!==u.id){
  var r=await apiPost("/api/seguir",{alvo_id:id});
  if(r.ok)toast(r.data.mensagem||"Atualizado!")
 }
 else if(a==="buscar"){q=val("f-q").trim();await carregarEstado()}
 else if(a==="entrar"){
  var r=await apiPost("/api/entrar",{user_id:id});
  if(r.ok){aba="feed";erro="";resetTmp();window.scrollTo(0,0);toast("Sessão alterada para o perfil selecionado.")}
 }
 else if(a==="trocar"){
  var r=await apiPost("/api/sair",{});
  if(r.ok){editando=false;erro="";resetTmp();window.scrollTo(0,0);render()}
 }
 else if(a==="editar"){editando=true;erro="";resetTmp();render()}
 else if(a==="cancelar"){editando=false;erro="";resetTmp();render()}
 else if(a==="salvar"){await salvar()}
 else if(a==="rmfoto"){tmpFoto="";render()}
 else if(a==="rmbanner"){tmpBanner="";render()}
});
carregarEstado();
</script>
</body>
</html>"""


@app.route("/", methods=["GET"])
def index():
    init_db()
    return render_template_string(HTML_PAGE)


@app.route("/api/estado", methods=["GET"])
def api_estado():
    return jsonify(obter_estado_json())


@app.route("/api/perfil", methods=["POST"])
def api_perfil():
    init_db()
    dados = request.get_json(silent=True) or {}
    nome = (dados.get("nome") or "").strip()[:40]
    arroba = normalizar_arroba(dados.get("arroba") or "")
    bio = (dados.get("bio") or "").strip()[:100]
    foto = (dados.get("foto") or "").strip()
    banner = (dados.get("banner") or "").strip()

    if not nome or len(arroba) < 2:
        return jsonify({"erro": "Nome e @ são obrigatórios."}), 400

    uid = session.get("usuario_id")
    existente = consultar("SELECT id FROM usuarios WHERE LOWER(arroba) = LOWER(?)", (arroba,))
    ex_id = existente[0]["id"] if existente else None

    if uid is not None:
        atual = consultar("SELECT id FROM usuarios WHERE id = ?", (uid,))
        if atual:
            if ex_id is not None and ex_id != uid:
                return jsonify({"erro": "Esse @ já está em uso."}), 400
            consultar(
                "UPDATE usuarios SET nome = ?, arroba = ?, bio = ?, foto = ?, banner = ? WHERE id = ?",
                (nome, arroba, bio, foto, banner, uid),
            )
            return jsonify({"mensagem": "Perfil atualizado!", "estado": obter_estado_json()})

    if ex_id is not None:
        consultar(
            "UPDATE usuarios SET nome = ?, bio = ?, foto = ?, banner = ? WHERE id = ?",
            (nome, bio, foto, banner, ex_id),
        )
        session["usuario_id"] = ex_id
        return jsonify({"mensagem": "Perfil existente carregado e atualizado!", "estado": obter_estado_json()})

    novo_id = executar_id(
        "INSERT INTO usuarios (nome, arroba, bio, foto, banner) VALUES (?, ?, ?, ?, ?)",
        (nome, arroba, bio, foto, banner),
    )
    session["usuario_id"] = novo_id
    return jsonify({"mensagem": "Perfil criado e salvo!", "estado": obter_estado_json()})


@app.route("/api/entrar", methods=["POST"])
def api_entrar():
    init_db()
    dados = request.get_json(silent=True) or {}
    user_id = dados.get("user_id")
    alvo = consultar("SELECT id FROM usuarios WHERE id = ?", (user_id,))
    if not alvo:
        return jsonify({"erro": "Perfil não encontrado."}), 404
    session["usuario_id"] = alvo[0]["id"]
    return jsonify({"mensagem": "Sessão alterada.", "estado": obter_estado_json()})


@app.route("/api/sair", methods=["POST"])
def api_sair():
    session.pop("usuario_id", None)
    return jsonify({"estado": obter_estado_json()})


@app.route("/api/seguir", methods=["POST"])
def api_seguir():
    init_db()
    uid = session.get("usuario_id")
    if not uid:
        return jsonify({"erro": "Faça login primeiro."}), 401
    dados = request.get_json(silent=True) or {}
    alvo_id = dados.get("alvo_id")
    if not alvo_id or alvo_id == uid:
        return jsonify({"erro": "Alvo inválido."}), 400

    ja = consultar(
        "SELECT 1 FROM seguidores WHERE seguidor_id = ? AND seguido_id = ?",
        (uid, alvo_id),
    )
    if ja:
        consultar(
            "DELETE FROM seguidores WHERE seguidor_id = ? AND seguido_id = ?",
            (uid, alvo_id),
        )
        msg = "Você deixou de seguir o usuário."
    else:
        consultar(
            "INSERT INTO seguidores (seguidor_id, seguido_id) VALUES (?, ?)",
            (uid, alvo_id),
        )
        msg = "Agora você está seguindo o usuário!"

    return jsonify({"mensagem": msg, "estado": obter_estado_json()})


@app.route("/api/post", methods=["POST"])
def api_post():
    init_db()
    uid = session.get("usuario_id")
    if not uid:
        return jsonify({"erro": "Faça login primeiro."}), 401
    dados = request.get_json(silent=True) or {}
    texto = (dados.get("texto") or "").strip()[:280]
    if not texto:
        return jsonify({"erro": "Texto vazio."}), 400

    executar_id(
        "INSERT INTO posts (autor_id, texto, rts, rt) VALUES (?, ?, 0, '')",
        (uid, texto),
    )
    return jsonify({"mensagem": "Post publicado!", "estado": obter_estado_json()})


@app.route("/api/retweet", methods=["POST"])
def api_retweet():
    init_db()
    uid = session.get("usuario_id")
    if not uid:
        return jsonify({"erro": "Faça login primeiro."}), 401
    dados = request.get_json(silent=True) or {}
    post_id = dados.get("post_id")

    orig_rows = consultar(
        """
        SELECT p.*, u.arroba AS autor_arroba
        FROM posts p
        JOIN usuarios u ON u.id = p.autor_id
        WHERE p.id = ?
        """,
        (post_id,),
    )
    if not orig_rows:
        return jsonify({"erro": "Post não encontrado."}), 404

    orig = orig_rows[0]
    consultar("UPDATE posts SET rts = rts + 1 WHERE id = ?", (post_id,))
    executar_id(
        "INSERT INTO posts (autor_id, texto, rts, rt) VALUES (?, ?, 0, ?)",
        (uid, orig["texto"], orig["autor_arroba"]),
    )
    return jsonify({"mensagem": "Retweet realizado!", "estado": obter_estado_json()})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
