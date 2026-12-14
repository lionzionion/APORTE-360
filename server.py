import os, json, sqlite3, secrets, uuid, io, csv
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime, timezone
from fastapi import FastAPI, Request, UploadFile, File, HTTPException, Depends
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from finance import calculate, cents, D
from importer import extract

ROOT=Path(__file__).parent
URL=os.getenv('DATABASE_URL')
if os.getenv('RENDER') and not URL: raise RuntimeError('Configure DATABASE_URL antes de publicar. Banco local não é permitido na hospedagem.')
PATH=Path(os.getenv('APORTE_DB',str(ROOT/'data'/'aporte.sqlite')))
USERS={k:v for k,v in {'admin':os.getenv('APORTE_ADMIN_PASSWORD'),'diretor':os.getenv('APORTE_DIRECTOR_PASSWORD')}.items() if v and len(v)>=16}
if 'admin' not in USERS: raise RuntimeError('Configure APORTE_ADMIN_PASSWORD com pelo menos 16 caracteres.')
app=FastAPI(title='APORTE 360',docs_url=None,redoc_url=None,openapi_url=None)
security=HTTPBasic()
def user(c:HTTPBasicCredentials=Depends(security)):
    password=USERS.get(c.username)
    if password is None or not secrets.compare_digest(c.password.encode(),password.encode()):
        raise HTTPException(401,'Acesso negado',headers={'WWW-Authenticate':'Basic realm="APORTE 360"'})
    return c.username
@contextmanager
def db():
    if URL:
        import psycopg
        c=psycopg.connect(URL,sslmode='require',connect_timeout=10)
        c.execute('CREATE SCHEMA IF NOT EXISTS aporte360')
        c.execute('SET search_path TO aporte360')
    else:
        PATH.parent.mkdir(parents=True,exist_ok=True)
        c=sqlite3.connect(PATH,timeout=15)
    try:
        with c: yield c
    finally: c.close()
def run(c,q,p=()):return c.execute(q.replace('?', '%s') if URL else q,p)
def init():
    with db() as c:
        run(c,'CREATE TABLE IF NOT EXISTS operations (id TEXT PRIMARY KEY, rev INTEGER NOT NULL, body TEXT NOT NULL, doc_hash TEXT UNIQUE, access_key TEXT UNIQUE, updated TEXT NOT NULL)')
init()
@app.middleware('http')
async def headers(req,call_next):
    if req.method not in ('GET','HEAD','OPTIONS'):
        if req.headers.get('X-Aporte-Client')!='v04':return JSONResponse({'detail':'Requisição não autorizada'},403)
        try:
            if int(req.headers.get('content-length','0'))>17*1024*1024:return JSONResponse({'detail':'Requisição excede 17 MB'},413)
        except ValueError:return JSONResponse({'detail':'Tamanho inválido'},400)
    res=await call_next(req)
    res.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','X-Frame-Options':'DENY','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
    return res
app.mount('/static',StaticFiles(directory=ROOT/'web'),name='static')
@app.get('/health')
def health():
    with db() as c: run(c,'SELECT 1').fetchone()
    return {'ok':True}
@app.get('/')
def home(who=Depends(user)):return FileResponse(ROOT/'web'/'index.html')
@app.get('/api/me')
def me(who=Depends(user)):return {'user':who,'storage':'PostgreSQL' if URL else 'SQLite'}
@app.post('/api/import')
async def load(file:UploadFile=File(...),who=Depends(user)):
    data=await file.read(15*1024*1024+1)
    if len(data)>15*1024*1024:raise HTTPException(413,'Limite de 15 MB')
    try:x=await run_in_threadpool(extract,data,file.filename or 'documento')
    except Exception as e:raise HTTPException(422,'Não foi possível extrair este documento. Confira formato e conteúdo.')
    with db() as c:
        x['duplicate']=bool(run(c,'SELECT id FROM operations WHERE doc_hash=? OR access_key=?',(x['hash'],x['key'])).fetchone())
    return x
def review_problem(op):
    if not isinstance(op,dict):return 'Registro inválido'
    items=op.get('items',[])
    if not isinstance(items,list) or len(items)>1000:return 'Itens inválidos'
    if op.get('confirmed') is True:
        if op.get('type')!='venda':return 'Confirme que o documento representa receita de venda'
        try:
            if items:
                for item in items:
                    if not str(item['description']).strip() or D(item['quantity'])<=0 or abs(cents(D(item['quantity'])*D(item['unit']))-cents(item['total']))>1:raise ValueError()
                if sum(cents(i['total']) for i in items)!=cents(op['sale']):raise ValueError()
        except (ValueError,KeyError,TypeError,ArithmeticError):return 'Os itens não conciliam com o faturamento; ajuste antes de confirmar.'
    return None
@app.post('/api/calculate')
async def calc(req:Request,who=Depends(user)):
    op=await req.json(); problem=review_problem(op)
    if problem:return {'status':'PENDENTE','issues':[problem],'result':None}
    return calculate(op)
@app.get('/api/operations')
def operations(who=Depends(user)):
    with db() as c: rows=run(c,'SELECT body FROM operations ORDER BY updated DESC').fetchall()
    return [json.loads(r[0]) for r in rows]
@app.put('/api/operations')
async def save(req:Request,who=Depends(user)):
    op=await req.json()
    if not isinstance(op,dict) or not str(op.get('title','')).strip():raise HTTPException(400,'Identificação obrigatória')
    if op.get('decision') not in ('Em análise','Aprovada','Em negociação','Rejeitada','Concluída'):raise HTTPException(400,'Decisão inválida')
    problem=review_problem(op)
    if problem:raise HTTPException(400,problem)
    for k in ('received','paid','returned'):
        try:cents(op.get(k,0))
        except (ValueError,ArithmeticError):raise HTTPException(400,'Movimentação inválida')
    op['analysis']=calculate(op)
    if op.get('decision')=='Aprovada' and op['analysis']['status'] not in ('VIÁVEL','COM RESSALVAS'):raise HTTPException(400,'Aprovação exige análise viável.')
    doc_hash=op.get('hash') or None; key=op.get('key') or None
    if doc_hash and (not isinstance(doc_hash,str) or len(doc_hash)!=64):raise HTTPException(400,'Hash inválido')
    ident=op.get('id'); rev=op.get('rev',0)
    if not isinstance(rev,int) or isinstance(rev,bool) or rev<0 or (ident is not None and not isinstance(ident,str)):raise HTTPException(400,'Versão inválida')
    now=datetime.now(timezone.utc).isoformat()
    op.update({'id':ident or str(uuid.uuid4()),'rev':rev+1,'updated':now,'updatedBy':who})
    body=json.dumps(op,ensure_ascii=False,allow_nan=False)
    if len(body)>2_000_000:raise HTTPException(413,'Registro muito grande')
    with db() as c:
        if doc_hash or key:
            duplicate=run(c,'SELECT id FROM operations WHERE (doc_hash=? OR access_key=?) AND id<>?',(doc_hash,key,op['id'])).fetchone()
            if duplicate:raise HTTPException(409,'Documento já registrado')
        try:
            if ident:
                cur=run(c,'UPDATE operations SET rev=?,body=?,doc_hash=?,access_key=?,updated=? WHERE id=? AND rev=?',(op['rev'],body,doc_hash,key,now,ident,rev))
                if cur.rowcount!=1:raise HTTPException(409,'Registro alterado por outro usuário; recarregue.')
            else:run(c,'INSERT INTO operations VALUES(?,?,?,?,?,?)',(op['id'],op['rev'],body,doc_hash,key,now))
        except HTTPException:raise
        except Exception:raise HTTPException(409,'Não foi possível gravar; confira duplicidades.')
    return op
@app.get('/api/export')
def export(who=Depends(user)):
    from openpyxl import Workbook
    w=Workbook(); sheet=w.active;sheet.title='Operações'
    sheet.append(['Operação','Cliente','Venda prevista','Capital estimado','Lucro comercial','Residual','Status','Decisão','Recebido','Pago','Devolvido'])
    for o in operations(who):
        a=o['analysis'];v=a['result'] or {}
        def safe(s):
            s=str(s or '')
            return "'"+s if s.startswith(('=','+','-','@','\t','\r')) else s
        sheet.append([safe(o['title']),safe(o.get('customer')),*(v[k]/100 if k in v else None for k in ('sale','funding','profit','residual')),a['status'],o['decision'],*(cents(o.get(k,0))/100 for k in ('received','paid','returned'))])
    sheet.freeze_panes='A2';sheet.auto_filter.ref=sheet.dimensions
    out=io.BytesIO();w.save(out)
    return Response(out.getvalue(),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename=APORTE360.xlsx'})
