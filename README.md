# Sistema de Alerta - Manutenção de Empilhadeiras

Sistema web para controle de manutenção de frota de empilhadeiras.

Suporta:
- Manutenção por **horas** de uso
- Manutenção por **data** (dias)
- Várias empilhadeiras
- Alertas de vencido e próximo do vencimento

## Como rodar localmente

```bash
pip install -r requirements.txt
python app.py
```

Acesse: http://localhost:5000

## Deploy no Render (gratuito)

1. Acesse [https://render.com](https://render.com) e faça login com GitHub
2. Clique em **New +** → **Web Service**
3. Conecte este repositório
4. Configure:
   - **Name**: qualquer nome
   - **Runtime**: Python
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `python app.py`
5. Clique em **Create Web Service**

Pronto! Você receberá um link público.

## Funcionalidades

- Ver alertas (vencidos e próximos)
- Cadastrar empilhadeiras
- Atualizar horas do horímetro
- Registrar manutenção realizada
- Ver detalhes por máquina
