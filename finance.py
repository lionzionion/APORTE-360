from decimal import Decimal, ROUND_HALF_UP, ROUND_CEILING, InvalidOperation

def D(value):
    if value is None or isinstance(value,bool) or str(value).strip()=='':
        raise ValueError('Valor obrigatório')
    try: n=Decimal(str(value))
    except InvalidOperation: raise ValueError('Número inválido')
    if not n.is_finite() or n<0 or n>Decimal('10000000000'): raise ValueError('Número fora dos limites')
    return n

def rnd(n): return int(Decimal(n).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
def cents(n): return rnd(D(n)*100)
def rate(n):
    n=D(n)
    if n>100: raise ValueError('Percentual deve estar entre 0 e 100')
    return n/100

def calculate(op):
    try:
        s,m,f,o=[cents(op.get(k)) for k in ('sale','materials','freight','other')]
        t,c,r,margin=[rate(op.get(k)) for k in ('tax','commission','investorRate','minMargin')]
        days=D(op.get('days')); maxdays=D(op.get('maxDays'))
        mode=op.get('commissionMode','sale'); fund=op.get('fundingMode','all'); im=op.get('investorMode','capital')
        if not s or days<1 or maxdays<1 or days!=int(days) or maxdays!=int(maxdays) or max(days,maxdays)>3650: raise ValueError('Venda e prazos válidos são obrigatórios')
        if mode not in ('sale','profit','legacy') or fund not in ('all','materials','manual') or im not in ('capital','profit'): raise ValueError('Modalidade inválida')
        manual=cents(op.get('manualFunding',0)); fixed=m+f+o
        if mode=='legacy' and (fund!='all' or im!='capital' or r*c>=1): raise ValueError('Modelo histórico exige aporte integral e retorno sobre capital')
        def at(sale):
            tax=rnd(sale*t); base=fixed+tax
            com=rnd(sale*c) if mode=='sale' else rnd(max(0,sale-base)*c) if mode=='profit' else rnd(base*r*c/(1-r*c))
            cost=base+com; aporte=cost if fund=='all' else m if fund=='materials' else manual
            profit=sale-cost; ret=rnd(aporte*r) if im=='capital' else rnd(max(0,profit)*r)
            return dict(sale=sale,tax=tax,commission=com,cost=cost,funding=aporte,own=max(0,cost-aporte),profit=profit,investorPay=ret,residual=profit-ret,repayment=aporte+ret,target=rnd(sale*margin),margin=float(Decimal(profit)/sale*100),roi=float(Decimal(profit)/aporte*100) if aporte else None)
        v=at(s); A=Decimal(fixed); B=t
        if mode=='sale': B+=c
        elif mode=='profit': A*=1-c; B+=c*(1-t)
        else: A/=1-r*c; B/=1-r*c
        if im=='profit':
            n=A*(1-r); d=(1-B)*(1-r)-margin
            if r==1 and margin==0: n=A; d=1-B
        elif fund=='all': n=A*(1+r); d=1-B*(1+r)-margin
        else: n=A+r*(m if fund=='materials' else manual); d=1-B-margin
        floor=None
        if d>0:
            candidate=max(1,int((n/d).to_integral_value(rounding=ROUND_CEILING)))
            for price in range(candidate,min(candidate+10000,1000000000001)):
                x=at(price)
                if x['residual']>=x['target'] and x['profit']>=0 and x['funding']<=x['cost']:
                    floor=price; break
        issues=[]
        if op.get('confirmed') is not True: issues.append('Confirme os dados e premissas.')
        if v['funding']>v['cost']: issues.append('Aporte supera o custo.')
        if v['profit']<0: issues.append('Prejuízo comercial.')
        if v['residual']<v['target']: issues.append('Resultado residual inferior à margem mínima.')
        if days>maxdays: issues.append('Prazo acima do limite configurado.')
        status='PENDENTE' if op.get('confirmed') is not True or v['funding']>v['cost'] else 'INVIÁVEL' if v['profit']<0 or v['residual']<v['target'] else 'COM RESSALVAS' if days>maxdays else 'VIÁVEL'
        return dict(status=status,issues=issues,result={**v,'priceFloor':floor})
    except (ValueError,TypeError,ArithmeticError) as e:
        return dict(status='PENDENTE',issues=[str(e)],result=None)
