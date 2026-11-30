#!/usr/bin/env python3
"""
Sistema Web de Alerta de Manutenção de Empilhadeiras
Controle de frota - várias empilhadeiras
Suporte a manutenção por HORAS e por DATA
"""

from flask import Flask, render_template_string, request, redirect, url_for, flash
import json
from datetime import datetime, timedelta, date
from pathlib import Path
import os

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "empilhadeira-secreta-2024")

ARQUIVO_DADOS = Path(__file__).parent / "dados_empilhadeiras.json"

# =============================================================================
# PLANOS DE MANUTENÇÃO
# =============================================================================
PLANOS_PADRAO = {
    # Por HORAS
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
    # Por DATA
    "inspecao_diaria": {"nome": "Inspeção Diária / Checklist", "tipo": "dias", "intervalo": 1, "critico": True},
    "lubrificacao": {"nome": "Lubrificação Geral", "tipo": "dias", "intervalo": 30, "critico": False},
    "limpeza_geral": {"nome": "Limpeza Geral / Lavagem", "tipo": "dias", "intervalo": 30, "critico": False},
    "verificacao_seguranca": {"nome": "Verificação de Segurança", "tipo": "dias", "intervalo": 90, "critico": True},
    "extintor": {"nome": "Extintor de Incêndio", "tipo": "dias", "intervalo": 365, "critico": True},
    "certificacao": {"nome": "Certificação / Inspeção Anual", "tipo": "dias", "intervalo": 365, "critico": True},
    "seguro": {"nome": "Seguro / Documentação", "tipo": "dias", "intervalo": 365, "critico": True},
}


def carregar_dados():
    if ARQUIVO_DADOS.exists():
        with open(ARQUIVO_DADOS, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"empilhadeiras": {}}


def salvar_dados(dados):
    with open(ARQUIVO_DADOS, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)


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
