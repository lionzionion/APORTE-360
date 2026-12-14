import io, re, hashlib, unicodedata
from decimal import Decimal
from pathlib import Path
from defusedxml import ElementTree as ET
from finance import cents, D

def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFD',str(s).lower()) if unicodedata.category(c)!='Mn')
def br(s): return str(s).replace('.','').replace(',','.')
def row(desc,qty,unit,total=None):
    q=D(qty); u=D(unit); v=cents(q*u)
    if q<=0 or not str(desc).strip(): raise ValueError('Item inválido')
    return {'description':str(desc)[:500],'quantity':str(q),'unit':str(u),'total':str(Decimal(cents(total) if total is not None else v)/100)}

def extract(data,name):
    ext=Path(name).suffix.lower(); rows=[]; total=None; warnings=[]; raw=''; kind='indefinido'; key=None
    if ext=='.pdf':
        import fitz
        with fitz.open(stream=data,filetype='pdf') as doc:
            if len(doc)>50: raise ValueError('Limite de 50 páginas')
            raw='\n'.join(p.get_text(sort=True) for p in doc)[:200000]
        pattern=r'(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}'
        line=re.compile(r'^\s*(?:\d+[.)-]?\s+)?(.+?)\s+(\d+(?:,\d+)?)\s+(?:(?:UN|PC|KG|M)\s+)?('+pattern+r')\s+('+pattern+r')\s*$',re.I)
        for l in raw.splitlines():
            x=line.match(l)
            if x and not re.search(r'total|imposto|frete',x[1],re.I):
                try:
                    item=row(x[1],br(x[2]),br(x[3]),br(x[4]))
                    if abs(cents(D(item['quantity'])*D(item['unit']))-cents(item['total']))<=1: rows.append(item)
                except ValueError: pass
        values=set(re.findall(r'(?:VALOR\s+TOTAL\s+(?:DO\s+PEDIDO|DA\s+NOTA|DOS\s+PRODUTOS)|TOTAL\s+(?:GERAL|DO\s+PEDIDO))\s*[:R$\s]*('+pattern+r')',raw,re.I))
        if len(values)==1: total=br(values.pop())
        elif len(values)>1: warnings.append('Há totais candidatos diferentes.')
        if len(raw.strip())<20: warnings.append('PDF digitalizado: requer OCR/IA ou transcrição manual.')
        if not rows: warnings.append('Nenhuma linha reconhecida automaticamente; revise o texto e adicione itens.')
    elif ext=='.xml':
        root=ET.fromstring(data)
        for e in root.iter(): e.tag=e.tag.split('}')[-1]
        info=root.find('.//infNFe') if root.tag!='infNFe' else root
        if info is None: raise ValueError('XML não identificado como NF-e')
        key=info.attrib.get('Id','').removeprefix('NFe') or None
        for p in info.findall('det/prod'):
            rows.append(row(p.findtext('xProd',''),p.findtext('qCom'),p.findtext('vUnCom'),p.findtext('vProd')))
        total=info.findtext('total/ICMSTot/vNF')
        warnings.append('NF-e pode representar compra ou venda; confirme a natureza antes de calcular.')
    elif ext=='.xlsx':
        from openpyxl import load_workbook
        from zipfile import ZipFile
        with ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist())>60*1024*1024: raise ValueError('Planilha expandida muito grande')
        wb=load_workbook(io.BytesIO(data),read_only=True,data_only=True)
        try:
            for ws in wb.worksheets[:10]:
                cols=None
                for cells in ws.iter_rows(max_row=min(ws.max_row or 5000,5000),max_col=min(ws.max_column or 30,30),values_only=True):
                    h=[norm(v).strip() for v in cells]
                    if cols is None:
                        d=next((i for i,v in enumerate(h) if v in ('descricao','produto','material','item descricao')),None)
                        q=next((i for i,v in enumerate(h) if v in ('quantidade','qtd','qtde','qtd.')),None)
                        u=next((i for i,v in enumerate(h) if v in ('preco unitario','valor unitario','unitario','v. unitario','venda unitario')),None)
                        if None not in (d,q,u): cols=(d,q,u)
                    elif cells[cols[0]] is not None:
                        try: rows.append(row(cells[cols[0]],cells[cols[1]],cells[cols[2]]))
                        except (ValueError,IndexError): pass
        finally: wb.close()
        warnings.append('Excel: confira se a coluna unitária representa venda, não custo.')
        if rows: total=str(sum(Decimal(i['total']) for i in rows))
    else: raise ValueError('Formato não suportado nesta versão: use PDF textual, XML NF-e ou XLSX.')
    if len(rows)>1000: raise ValueError('Limite de 1000 itens')
    return {'hash':hashlib.sha256(data).hexdigest(),'name':Path(name).name,'type':kind,'key':key,'items':rows,'sale':total,'raw':raw,'warnings':warnings}
