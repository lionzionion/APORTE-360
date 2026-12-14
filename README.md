# APORTE 360 — V0.4.1 (piloto web)

Aplicação responsiva para análise comercial de pedidos e operações. Código sem documentos, clientes ou credenciais reais.

## Executar localmente
Python 3.12 recomendado.
```bash
python -m venv .venv
# Ative o ambiente virtual conforme seu sistema
pip install -r requirements.txt
# Configure APORTE_ADMIN_PASSWORD com senha forte (16+ caracteres)
uvicorn server:app --host 127.0.0.1 --port 8765
```
Abra http://127.0.0.1:8765 e entre como admin. Para o diretor, configure APORTE_DIRECTOR_PASSWORD (senha diferente, 16+ caracteres). Não use HTTP fora de localhost com documentos reais.

## Publicar na Render
Crie um Web Service, selecione este repositório, runtime Python, build `pip install -r requirements.txt`, start `uvicorn server:app --host 0.0.0.0 --port $PORT`, health check /health. Configure as duas senhas como variáveis secretas. Para dados compartilhados e duráveis, configure DATABASE_URL com PostgreSQL externo e TLS; a inicialização na Render é bloqueada sem DATABASE_URL para evitar SQLite efêmero. O PostgreSQL usa um schema separado aporte360 e TLS. Configure uma conta de banco dedicada, não reutilize credenciais de outros sistemas. Não coloque segredos no Git. O render.yaml oferece configuração inicial, sem plano pago explicitamente solicitado; confira os custos na tela antes de confirmar. O acesso público ao site deve ser protegido pela autenticação e HTTPS.

## Uso
Importe PDF textual, XML NF-e ou XLSX (layout tabular reconhecido). Confira natureza de venda e totais; custos são inseridos separadamente. Calcule, salve e consulte o dashboard. Exportação XLSX e impressão via navegador. O exemplo é fictício. A análise considera premissas configuráveis; preço de referência não é garantia de mínimo matemático exato devido ao arredondamento. O prazo é informativo e critério de ressalva. Capital é estimado pelos custos, não pelo fluxo de caixa datado.

## Limites
Piloto, não produção: autenticação HTTP Basic com dois perfis de igual permissão, sem MFA/recuperação, trilha limitada à última edição, sem segregação por empresa, sem proteção completa de abuso, sem armazenamento dos PDFs originais, sem OCR/IA, sem cadastros relacionais ou conciliação bancária. XML e planilhas requerem revisão humana. A PWA tem manifesto e interface responsiva; instalação depende do navegador e HTTPS; não oferece uso offline. Antes de dados reais, revisar segurança, validar regras financeiras, testar os layouts reais, backups e permissões. Repositório público: recomenda-se torná-lo privado.
