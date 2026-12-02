#!/usr/bin/env python3
"""
Sistema Web de Alerta de Manutenção de Empilhadeiras
Controle de frota - várias empilhadeiras
Suporte a manutenção por HORAS e por DATA
Protegido por senha
"""

from flask import Flask, render_template_string, request, redirect, url_for, flash, session
import json
from datetime import datetime, timedelta, date
from pathlib import Path
import os
from functools import wraps

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "empilhadeira-secreta-2024-mude-isso")

# Senha de acesso (pode ser alterada pela variável de ambiente SENHA)
SENHA_ACESSO = os.environ.get("SENHA", "empilhadeira2024")

ARQUIVO_DADOS = Path(__file__).parent / "dados_empilhadeiras.json"
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()

PLANOS_PADRAO = {
    "oleo_motor": {"nome": "Troca de Óleo do Motor", "tipo": "horas", "intervalo": 250, "critico": True},
    "filtro_oleo": {"nome": "Filtro de Óleo", "tipo": "horas", "intervalo": 250, "critico": True},
    "filtro_ar": {"nome": "Filtro de Ar", "tipo": "horas", "intervalo": 500, "critico": False},
    "filtro_combustivel": {"nome": "Filtro de Combustível", "tipo": "horas", "intervalo": 500, "critico": True},
    "hidraulico": {"nome": "Óleo Hidráulico", "tipo": "horas", "intervalo": 1000, "critico": True},
    "filtro_hidraulico": {"nome": "Filtro Hidráulico", "tipo": "horas", "intervalo": 1000, "critico": True},
    "freios": {"nome": "Sistema de Freios", "tipo": "horas", "intervalo": 500, "critico": True},
    "garfos": {"nome": "Inspeção de Garfos", "tipo": "horas", "intervalo": 250, "critico": True},
    "correntes": {"nome": "Correntes / Mast", "tipo": "horas", "intervalo": 500, "critico": True},
    "pneus": {"nome": "Pneus / Rodas", "tipo": "horas", "intervalo": 1000, "critico": False},
    "bateria": {"nome": "Bateria (elétrica)", "tipo": "horas", "intervalo": 500, "critico": False},
    "geral_horas": {"nome": "Revisão Geral (horas)", "tipo": "horas", "intervalo": 2000, "critico": True},
    "inspecao_diaria": {"nome": "Inspeção Diária / Checklist", "tipo": "dias", "intervalo": 1, "critico": True},
    "lubrificacao": {"nome": "Lubrificação Geral", "tipo": "dias", "intervalo": 30, "critico": False},
    "limpeza_geral": {"nome": "Limpeza Geral / Lavagem", "tipo": "dias", "intervalo": 30, "critico": False},
    "verificacao_seguranca": {"nome": "Verificação de Segurança", "tipo": "dias", "intervalo": 90, "critico": True},
    "extintor": {"nome": "Extintor de Incêndio", "tipo": "dias", "intervalo": 365, "critico": True},
    "certificacao": {"nome": "Certificação / Inspeção Anual", "tipo": "dias", "intervalo": 365, "critico": True},
    "seguro": {"nome": "Seguro / Documentação", "tipo": "dias", "intervalo": 365, "critico": True},
}


def _arquivo():
    if ARQUIVO_DADOS.exists():
        with open(ARQUIVO_DADOS, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"empilhadeiras": {}}


def _salvar_arquivo(dados):
    with open(ARQUIVO_DADOS, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)


def _pg():
    import psycopg
    return psycopg.connect(DATABASE_URL, autocommit=True)


def _garantir_tabela(conn):
    conn.execute(
        """
        create table if not exists frota (
            id integer primary key,
            dados jsonb not null
        )
        """
    )


def carregar_dados():
    if not DATABASE_URL:
        return _arquivo()
    with _pg() as conn:
        _garantir_tabela(conn)
        row = conn.execute("select dados from frota where id = 1").fetchone()
        if row:
            dados = row[0]
            return dados if isinstance(dados, dict) else json.loads(dados)
        dados = _arquivo()
        conn.execute(
            "insert into frota (id, dados) values (1, %s::jsonb)",
            (json.dumps(dados, ensure_ascii=False),),
        )
        return dados


def salvar_dados(dados):
    if not DATABASE_URL:
        _salvar_arquivo(dados)
        return
    payload = json.dumps(dados, ensure_ascii=False)
    with _pg() as conn:
        _garantir_tabela(conn)
        conn.execute(
            """
            insert into frota (id, dados) values (1, %s::jsonb)
            on conflict (id) do update set dados = excluded.dados
            """,
            (payload,),
        )


def hoje():
    return date.today()


def formatar_data(d):
    if isinstance(d, str):
        try:
            d = datetime.fromisoformat(d).date()
        except Exception:
            return d
    return d.strftime("%d/%m/%Y")


def verificar_status(emp, plano_key):
    plano = PLANOS_PADRAO[plano_key]
    registro = emp.get("manutencoes", {}).get(plano_key, {})

    if plano["tipo"] == "horas":
        ultima = registro.get("horas", 0)
        atuais = emp["horas_atuais"]
        intervalo = plano["intervalo"]
        restantes = intervalo - (atuais - ultima)

        if restantes <= 0:
            return "VENCIDO", restantes, f"VENCIDO há {abs(restantes):.0f}h"
        elif restantes <= max(intervalo * 0.15, 20):
            return "PROXIMO", restantes, f"Próximo ({restantes:.0f}h restantes)"
        else:
            return "OK", restantes, f"Em dia ({restantes:.0f}h restantes)"
    else:
        ultima_str = registro.get("data")
        if not ultima_str:
            return "VENCIDO", -999, "Nunca realizado"
        try:
            ultima = datetime.fromisoformat(ultima_str).date()
        except Exception:
            return "VENCIDO", -999, "Data inválida"

        intervalo = plano["intervalo"]
        proxima = ultima + timedelta(days=intervalo)
        restantes = (proxima - hoje()).days

        if restantes < 0:
            return "VENCIDO", restantes, f"VENCIDO há {abs(restantes)} dia(s)"
        elif restantes <= max(intervalo * 0.15, 3):
            return "PROXIMO", restantes, f"Próximo (vence em {restantes} dia(s))"
        else:
            return "OK", restantes, f"Em dia (vence em {restantes} dia(s))"


def gerar_alertas(dados):
    resultado = []
    total_vencidos = 0
    total_proximos = 0

    for codigo, emp in dados["empilhadeiras"].items():
        alertas = []
        for plano_key, plano in PLANOS_PADRAO.items():
            status, _, msg = verificar_status(emp, plano_key)
            if status in ("VENCIDO", "PROXIMO"):
                if status == "VENCIDO":
                    total_vencidos += 1
                else:
                    total_proximos += 1
                alertas.append({
                    "nome": plano["nome"],
                    "status": status,
                    "msg": msg,
                    "tipo": plano["tipo"]
                })
        resultado.append({
            "codigo": codigo,
            "modelo": emp["modelo"],
            "horas": emp["horas_atuais"],
            "alertas": alertas
        })
    return resultado, total_vencidos, total_proximos


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("logado"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


BASE_HTML = """
<!DOCTYPE html>
<html lang="pt-BR">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Manutenção de Empilhadeiras</title>
    <style>
        :root {
            --bg: #0f172a;
            --card: #1e293b;
            --text: #e2e8f0;
            --muted: #94a3b8;
            --primary: #3b82f6;
            --danger: #ef4444;
            --warning: #f59e0b;
            --success: #22c55e;
            --border: #334155;
        }
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body {
            font-family: system-ui, -apple-system, sans-serif;
            background: var(--bg);
            color: var(--text);
            line-height: 1.5;
            min-height: 100vh;
        }
        header {
            background: var(--card);
            border-bottom: 1px solid var(--border);
            padding: 1rem 1.5rem;
            position: sticky;
            top: 0;
            z-index: 10;
        }
        header h1 { font-size: 1.25rem; font-weight: 700; }
        header p { color: var(--muted); font-size: 0.875rem; }
        nav {
            display: flex;
            gap: 0.5rem;
            margin-top: 0.75rem;
            flex-wrap: wrap;
            align-items: center;
        }
        nav a {
            color: var(--text);
            text-decoration: none;
            padding: 0.4rem 0.8rem;
            border-radius: 6px;
            font-size: 0.875rem;
            background: #334155;
        }
        nav a:hover, nav a.active { background: var(--primary); }
        nav .sair {
            margin-left: auto;
            background: #7f1d1d;
        }
        main { max-width: 900px; margin: 0 auto; padding: 1.5rem; }
        .card {
            background: var(--card);
            border: 1px solid var(--border);
            border-radius: 10px;
            padding: 1.25rem;
            margin-bottom: 1rem;
        }
        .card h2 { font-size: 1.1rem; margin-bottom: 0.75rem; }
        .badge {
            display: inline-block;
            padding: 0.2rem 0.5rem;
            border-radius: 4px;
            font-size: 0.75rem;
            font-weight: 600;
        }
        .badge-danger { background: #7f1d1d; color: #fecaca; }
        .badge-warning { background: #78350f; color: #fde68a; }
        .badge-success { background: #14532d; color: #bbf7d0; }
        .alert-item {
            padding: 0.5rem 0;
            border-bottom: 1px solid var(--border);
            display: flex;
            justify-content: space-between;
            gap: 1rem;
            flex-wrap: wrap;
        }
        .alert-item:last-child { border-bottom: none; }
        .resumo {
            display: flex;
            gap: 1rem;
            margin-bottom: 1.5rem;
            flex-wrap: wrap;
        }
        .resumo .box {
            background: var(--card);
            border: 1px solid var(--border);
            border-radius: 8px;
            padding: 1rem 1.5rem;
            flex: 1;
            min-width: 120px;
            text-align: center;
        }
        .resumo .box .num { font-size: 1.75rem; font-weight: 700; }
        .resumo .box.vencido .num { color: var(--danger); }
        .resumo .box.proximo .num { color: var(--warning); }
        form label { display: block; margin-bottom: 0.25rem; color: var(--muted); font-size: 0.875rem; }
        form input, form select {
            width: 100%;
            padding: 0.6rem 0.75rem;
            margin-bottom: 1rem;
            border: 1px solid var(--border);
            border-radius: 6px;
            background: #0f172a;
            color: var(--text);
            font-size: 1rem;
        }
        form button, .btn {
            background: var(--primary);
            color: white;
            border: none;
            padding: 0.65rem 1.25rem;
            border-radius: 6px;
            font-size: 0.95rem;
            cursor: pointer;
            text-decoration: none;
            display: inline-block;
        }
        form button:hover, .btn:hover { opacity: 0.9; }
        .btn-secondary { background: #475569; }
        .flash {
            padding: 0.75rem 1rem;
            border-radius: 6px;
            margin-bottom: 1rem;
            background: #14532d;
            color: #bbf7d0;
        }
        .flash.error { background: #7f1d1d; color: #fecaca; }
        table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
        th, td { text-align: left; padding: 0.6rem 0.5rem; border-bottom: 1px solid var(--border); }
        th { color: var(--muted); font-weight: 500; }
        .empty { color: var(--muted); text-align: center; padding: 2rem; }
        footer {
            text-align: center;
            color: var(--muted);
            font-size: 0.8rem;
            padding: 2rem 1rem;
        }
        .login-box {
            max-width: 380px;
            margin: 4rem auto;
        }
        .login-box h2 {
            text-align: center;
            margin-bottom: 1.5rem;
        }
    </style>
</head>
<body>
    <header>
        <h1>🔧 Manutenção de Empilhadeiras</h1>
        <p>Controle de frota por horas e por data</p>
        {% if session.get('logado') %}
        <nav>
            <a href="{{ url_for('index') }}" class="{{ 'active' if request.path == '/' else '' }}">Alertas</a>
            <a href="{{ url_for('lista') }}" class="{{ 'active' if request.path == '/lista' else '' }}">Frota</a>
            <a href="{{ url_for('cadastrar') }}" class="{{ 'active' if request.path == '/cadastrar' else '' }}">Cadastrar</a>
            <a href="{{ url_for('atualizar_horas') }}" class="{{ 'active' if '/horas' in request.path else '' }}">Atualizar Horas</a>
            <a href="{{ url_for('registrar') }}" class="{{ 'active' if '/registrar' in request.path else '' }}">Registrar Serviço</a>
            <a href="{{ url_for('logout') }}" class="sair">Sair</a>
        </nav>
        {% endif %}
    </header>
    <main>
        {% with messages = get_flashed_messages(with_categories=true) %}
            {% for category, message in messages %}
                <div class="flash {{ category }}">{{ message }}</div>
            {% endfor %}
        {% endwith %}
        {{ content|safe }}
    </main>
    <footer>
        Sistema de Alerta de Manutenção • Protegido por senha
    </footer>
</body>
</html>
"""


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("logado"):
        return redirect(url_for("index"))

    if request.method == "POST":
        senha = request.form.get("senha", "")
        if senha == SENHA_ACESSO:
            session["logado"] = True
            flash("Login realizado com sucesso!")
            return redirect(url_for("index"))
        else:
            flash("Senha incorreta.", "error")

    content = """
    <div class="card login-box">
        <h2>🔒 Acesso Restrito</h2>
        <form method="post">
            <label>Senha de acesso</label>
            <input name="senha" type="password" placeholder="Digite a senha" required autofocus>
            <button type="submit" style="width:100%">Entrar</button>
        </form>
    </div>
    """
    return render_template_string(BASE_HTML, content=content, request=request, session=session)


@app.route("/logout")
def logout():
    session.clear()
    flash("Você saiu do sistema.")
    return redirect(url_for("login"))


@app.route("/")
@login_required
def index():
    dados = carregar_dados()
    alertas, vencidos, proximos = gerar_alertas(dados)

    content = f"""
    <div class="resumo">
        <div class="box vencido">
            <div class="num">{vencidos}</div>
            <div>Vencido(s)</div>
        </div>
        <div class="box proximo">
            <div class="num">{proximos}</div>
            <div>Próximo(s)</div>
        </div>
        <div class="box">
            <div class="num">{len(dados['empilhadeiras'])}</div>
            <div>Empilhadeira(s)</div>
        </div>
    </div>
    """

    if not dados["empilhadeiras"]:
        content += '<div class="card empty">Nenhuma empilhadeira cadastrada.<br><br><a class="btn" href="/cadastrar">Cadastrar primeira</a></div>'
    else:
        for item in alertas:
            content += f'<div class="card"><h2>{item["codigo"]} — {item["modelo"]} <span style="color:var(--muted);font-weight:400">({item["horas"]:.0f}h)</span></h2>'
            if not item["alertas"]:
                content += '<p style="color:var(--success)">✅ Tudo em dia!</p>'
            else:
                for a in item["alertas"]:
                    badge = "badge-danger" if a["status"] == "VENCIDO" else "badge-warning"
                    content += f'''
                    <div class="alert-item">
                        <span>{a["nome"]}</span>
                        <span class="badge {badge}">{a["msg"]}</span>
                    </div>'''
            content += f'<div style="margin-top:0.75rem"><a class="btn btn-secondary" href="/detalhes/{item["codigo"]}">Ver detalhes</a></div></div>'

    return render_template_string(BASE_HTML, content=content, request=request, session=session)


@app.route("/lista")
@login_required
def lista():
    dados = carregar_dados()
    content = '<div class="card"><h2>Frota Cadastrada</h2>'
    if not dados["empilhadeiras"]:
        content += '<p class="empty">Nenhuma empilhadeira cadastrada.</p>'
    else:
        content += '<table><tr><th>Código</th><th>Modelo</th><th>Tipo</th><th>Horas</th><th></th></tr>'
        for codigo, emp in dados["empilhadeiras"].items():
            content += f'''
            <tr>
                <td><strong>{codigo}</strong></td>
                <td>{emp["modelo"]}</td>
                <td>{emp["tipo"]}</td>
                <td>{emp["horas_atuais"]:.1f}h</td>
                <td><a href="/detalhes/{codigo}">Detalhes</a></td>
            </tr>'''
        content += '</table>'
    content += '</div>'
    return render_template_string(BASE_HTML, content=content, request=request, session=session)


@app.route("/cadastrar", methods=["GET", "POST"])
@login_required
def cadastrar():
    if request.method == "POST":
        codigo = request.form.get("codigo", "").strip().upper()
        modelo = request.form.get("modelo", "").strip()
        tipo = request.form.get("tipo", "combustão")
        try:
            horas = float(request.form.get("horas", "0").replace(",", "."))
        except ValueError:
            flash("Horas inválidas.", "error")
            return redirect(url_for("cadastrar"))

        if not codigo or not modelo:
            flash("Preencha código e modelo.", "error")
            return redirect(url_for("cadastrar"))

        dados = carregar_dados()
        if codigo in dados["empilhadeiras"]:
            flash("Já existe empilhadeira com esse código.", "error")
            return redirect(url_for("cadastrar"))

        data_hoje = hoje().isoformat()
        manutencoes = {}
        for plano_key, plano in PLANOS_PADRAO.items():
            if plano["tipo"] == "horas":
                manutencoes[plano_key] = {"horas": horas}
            else:
                manutencoes[plano_key] = {"data": data_hoje}

        dados["empilhadeiras"][codigo] = {
            "modelo": modelo,
            "tipo": tipo,
            "horas_atuais": horas,
            "ultima_atualizacao": datetime.now().isoformat(),
            "manutencoes": manutencoes
        }
        salvar_dados(dados)
        flash(f"Empilhadeira {codigo} cadastrada com sucesso!")
        return redirect(url_for("index"))

    content = """
    <div class="card">
        <h2>Cadastrar Empilhadeira</h2>
        <form method="post">
            <label>Código / Patrimônio</label>
            <input name="codigo" placeholder="Ex: EMP-001" required>
            <label>Modelo</label>
            <input name="modelo" placeholder="Ex: Toyota 8FG25" required>
            <label>Tipo</label>
            <select name="tipo">
                <option value="combustão">Combustão</option>
                <option value="elétrica">Elétrica</option>
            </select>
            <label>Horas atuais do horímetro</label>
            <input name="horas" type="number" step="0.1" placeholder="Ex: 1250" required>
            <button type="submit">Cadastrar</button>
        </form>
    </div>
    """
    return render_template_string(BASE_HTML, content=content, request=request, session=session)


@app.route("/horas", methods=["GET", "POST"])
@login_required
def atualizar_horas():
    dados = carregar_dados()
    if request.method == "POST":
        codigo = request.form.get("codigo", "").strip().upper()
        try:
            horas = float(request.form.get("horas", "0").replace(",", "."))
        except ValueError:
            flash("Horas inválidas.", "error")
            return redirect(url_for("atualizar_horas"))

        if codigo not in dados["empilhadeiras"]:
            flash("Empilhadeira não encontrada.", "error")
            return redirect(url_for("atualizar_horas"))

        dados["empilhadeiras"][codigo]["horas_atuais"] = horas
        dados["empilhadeiras"][codigo]["ultima_atualizacao"] = datetime.now().isoformat()
        salvar_dados(dados)
        flash(f"Horas da {codigo} atualizadas para {horas:.1f}h")
        return redirect(url_for("index"))

    opcoes = "".join(
        f'<option value="{c}">{c} — {e["modelo"]} ({e["horas_atuais"]:.0f}h)</option>'
        for c, e in dados["empilhadeiras"].items()
    )
    content = f"""
    <div class="card">
        <h2>Atualizar Horas (Horímetro)</h2>
        <form method="post">
            <label>Empilhadeira</label>
            <select name="codigo" required>{opcoes or '<option value="">Nenhuma cadastrada</option>'}</select>
            <label>Novas horas</label>
            <input name="horas" type="number" step="0.1" required>
            <button type="submit">Atualizar</button>
        </form>
    </div>
    """
    return render_template_string(BASE_HTML, content=content, request=request, session=session)


@app.route("/registrar", methods=["GET", "POST"])
@login_required
def registrar():
    dados = carregar_dados()
    if request.method == "POST":
        codigo = request.form.get("codigo", "").strip().upper()
        plano_key = request.form.get("plano", "")
        data_str = request.form.get("data", "")

        if codigo not in dados["empilhadeiras"] or plano_key not in PLANOS_PADRAO:
            flash("Dados inválidos.", "error")
            return redirect(url_for("registrar"))

        plano = PLANOS_PADRAO[plano_key]
        emp = dados["empilhadeiras"][codigo]

        if plano["tipo"] == "horas":
            emp["manutencoes"][plano_key] = {"horas": emp["horas_atuais"]}
            flash(f"{plano['nome']} registrado em {emp['horas_atuais']:.1f}h na {codigo}")
        else:
            if data_str:
                try:
                    data = datetime.strptime(data_str, "%Y-%m-%d").date()
                except ValueError:
                    flash("Data inválida.", "error")
                    return redirect(url_for("registrar"))
            else:
                data = hoje()
            emp["manutencoes"][plano_key] = {"data": data.isoformat()}
            flash(f"{plano['nome']} registrado em {formatar_data(data)} na {codigo}")

        emp["ultima_atualizacao"] = datetime.now().isoformat()
        salvar_dados(dados)
        return redirect(url_for("index"))

    opcoes_emp = "".join(
        f'<option value="{c}">{c} — {e["modelo"]}</option>'
        for c, e in dados["empilhadeiras"].items()
    )
    opcoes_plano = "".join(
        f'<option value="{k}">{v["nome"]} (a cada {v["intervalo"]}{"h" if v["tipo"]=="horas" else " dias"})</option>'
        for k, v in PLANOS_PADRAO.items()
    )
    content = f"""
    <div class="card">
        <h2>Registrar Manutenção Realizada</h2>
        <form method="post">
            <label>Empilhadeira</label>
            <select name="codigo" required>{opcoes_emp or '<option value="">Nenhuma</option>'}</select>
            <label>Serviço realizado</label>
            <select name="plano" required>{opcoes_plano}</select>
            <label>Data (só para manutenções por data — deixe em branco = hoje)</label>
            <input name="data" type="date">
            <button type="submit">Registrar</button>
        </form>
    </div>
    """
    return render_template_string(BASE_HTML, content=content, request=request, session=session)


@app.route("/detalhes/<codigo>")
@login_required
def detalhes(codigo):
    dados = carregar_dados()
    if codigo not in dados["empilhadeiras"]:
        flash("Empilhadeira não encontrada.", "error")
        return redirect(url_for("index"))

    emp = dados["empilhadeiras"][codigo]
    content = f"""
    <div class="card">
        <h2>{codigo} — {emp['modelo']}</h2>
        <p style="color:var(--muted);margin-bottom:1rem">
            Tipo: {emp['tipo']} &nbsp;|&nbsp; Horas: {emp['horas_atuais']:.1f}h
        </p>
    """

    content += "<h3 style='margin:1rem 0 0.5rem;font-size:0.95rem;color:var(--muted)'>Por HORAS</h3>"
    for plano_key, plano in PLANOS_PADRAO.items():
        if plano["tipo"] != "horas":
            continue
        status, _, msg = verificar_status(emp, plano_key)
        badge = {"VENCIDO": "badge-danger", "PROXIMO": "badge-warning", "OK": "badge-success"}[status]
        reg = emp.get("manutencoes", {}).get(plano_key, {})
        ultima = reg.get("horas", "-")
        content += f'''
        <div class="alert-item">
            <span>{plano["nome"]} <small style="color:var(--muted)">(última: {ultima}h)</small></span>
            <span class="badge {badge}">{msg}</span>
        </div>'''

    content += "<h3 style='margin:1.25rem 0 0.5rem;font-size:0.95rem;color:var(--muted)'>Por DATA</h3>"
    for plano_key, plano in PLANOS_PADRAO.items():
        if plano["tipo"] != "dias":
            continue
        status, _, msg = verificar_status(emp, plano_key)
        badge = {"VENCIDO": "badge-danger", "PROXIMO": "badge-warning", "OK": "badge-success"}[status]
        reg = emp.get("manutencoes", {}).get(plano_key, {})
        ultima = reg.get("data", "-")
        if ultima != "-":
            ultima = formatar_data(ultima)
        content += f'''
        <div class="alert-item">
            <span>{plano["nome"]} <small style="color:var(--muted)">(última: {ultima})</small></span>
            <span class="badge {badge}">{msg}</span>
        </div>'''

    content += '</div><p style="margin-top:1rem"><a class="btn btn-secondary" href="/">← Voltar aos alertas</a></p>'
    return render_template_string(BASE_HTML, content=content, request=request, session=session)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
