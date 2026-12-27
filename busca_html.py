"""
Coleta o contador de páginas de impressoras OKI e Lexmark
acessando a página web protegida por usuário e senha (Basic/Digest Auth)
e salva o resultado em CSV.

Instalação:
    pip install requests beautifulsoup4

Tranformar em arquivo executavel
pyinstaller --onefile -w nome_arquivo.py
-w e opcional, apenas se precisar abrir uma pagina
""" 

import csv
import os
import re
from datetime import datetime
from zipfile import Path
from pathlib import Path

import requests
import urllib3
from bs4 import BeautifulSoup
from requests.auth import HTTPBasicAuth, HTTPDigestAuth

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


#====== CONFIGURAÇÃO =======================
USUARIO_PADRAO = "admin"
SENHA_PADRAO = "aaaaaa"   # ou use: os.getenv("SENHA_IMPRESSORA")

# Uma linha por impressora. usuario/senha são opcionais (usa o padrão).
IMPRESSORAS = [
    {"ip": "192.168.100.220", "marca": "OKI"}
    #{"ip": "192.168.0.11", "marca": "Lexmark", "setor": "RH"},
    # {"ip": "192.168.0.12", "marca": "OKI", "setor": "TI",
    #  "usuario": "admin", "senha": "outra_senha"},
]

# Caminhos das páginas onde fica o contador. O script tenta um por um.
# ATENÇÃO: variam conforme modelo/firmware. Ajuste após testar.
CAMINHOS = {
    "OKI": [
        "/",
        "/status.htm",
        "/printer/status.htm",#
        "/cgi-bin/info.cgi",
    ],
    "Lexmark": [
        "/cgi-bin/dynamic/printer/config/reports/devicestatistics.html",
        "/cgi-bin/dynamic/printer/config/reports/deviceinfo.html",
        "/cgi-bin/dynamic/printer/PrinterStatus.html",
        "/",
    ],
}

# Padrões (regex) para achar os dados no texto da página.
PADRAO_CONTADOR = re.compile(
    r"(?:Total\s*(?:Pages?|Page\s*Count|Impress\w+|de\s*P[áa]ginas)"
    r"|Page\s*Count|Contador\s*Total|Total\s*Printed)"
    r"\D{0,40}?(\d[\d.,]*)",
    re.IGNORECASE,
)
PADRAO_SERIAL = re.compile(
    r"(?:Serial\s*(?:Number|No\.?)?|N[úu]mero\s*de\s*S[ée]rie)\s*[:\-]?\s*([A-Z0-9]{6,})",
    re.IGNORECASE,
)
PADRAO_MODELO = re.compile(
    r"(?:Model(?:o)?(?:\s*Name)?|Product\s*Name)\s*[:\-]?\s*([A-Za-z0-9\- ]{3,40})",
    re.IGNORECASE,
)

SALVAR_HTML_DEBUG = True   # salva o HTML bruto para você ajustar os padrões
PASTA_DEBUG = "debug_html"
TIMEOUT = 8
# ============================================================


def buscar_pagina(ip, caminhos, usuario, senha):
    """Tenta http/https, cada caminho e Basic/Digest até obter a página."""
    for esquema in ("http", "https"):
        for caminho in caminhos:
            url = f"{esquema}://{ip}{caminho}"
            for metodo in (HTTPBasicAuth, HTTPDigestAuth):
                try:
                    r = requests.get(
                        url,
                        auth=metodo(usuario, senha),
                        timeout=TIMEOUT,
                        verify=False,
                    )
                except requests.RequestException:
                    break  # sem resposta nesse esquema/caminho
                if r.status_code == 200 and len(r.text) > 200:
                    return url, r.text
                if r.status_code != 401:
                    break  # 401 = tenta o outro método de autenticação
    return None, None


def extrair(html):
    texto = BeautifulSoup(html, "html.parser").get_text(" ", strip=True)

    def achar(padrao):
        m = padrao.search(texto)
        return m.group(1).strip() if m else "N/D"

    contador = achar(PADRAO_CONTADOR)
    if contador != "N/D":
        contador = re.sub(r"[.,]", "", contador)  # 12.345 -> 12345

    return {
        "modelo": achar(PADRAO_MODELO),
        "serial": achar(PADRAO_SERIAL),
        "total_paginas": contador,
    }


def coletar(imp):
    ip = imp["ip"]
    usuario = imp.get("usuario", USUARIO_PADRAO)
    senha = imp.get("senha", SENHA_PADRAO)
    caminhos = CAMINHOS.get(imp["marca"], ["/"])

    registro = {
        "setor": imp.get("setor", ""),
        "marca": imp["marca"],
        "ip": ip,
        "modelo": "N/D",
        "serial": "N/D",
        "total_paginas": "N/D",
        "url_usada": "",
        "status": "OK",
    }

    url, html = buscar_pagina(ip, caminhos, usuario, senha)
    if not html:
        registro["status"] = "Falha: sem acesso/login recusado"
        return registro

    registro["url_usada"] = url
    registro.update(extrair(html))

    if SALVAR_HTML_DEBUG:
        os.makedirs(PASTA_DEBUG, exist_ok=True)
        with open(os.path.join(PASTA_DEBUG, f"{ip}.html"), "w", encoding="utf-8") as f:
            f.write(html)

    if registro["total_paginas"] == "N/D":
        registro["status"] = "Página lida, contador não encontrado"
    return registro


if __name__ == "__main__":
    resultados = []
    for imp in IMPRESSORAS:
        print(f"Consultando {imp['marca']} {imp['ip']}...")
        resultados.append(coletar(imp))

    campos = ["data_hora", "setor", "marca", "ip", "modelo",
              "serial", "total_paginas", "status", "url_usada"]
    agora = datetime.now()
    pasta = Path(r"X:\.py")
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / f"relatorio_impressoras_{agora:%Y-%m-%d_%H%M}.csv"

    with open(arquivo, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=campos, delimiter=";")
        writer.writeheader()
        for r in resultados:
            r["data_hora"] = f"{agora:%d/%m/%Y %H:%M}"
            writer.writerow(r)

    print(f"\nRelatório salvo em: {arquivo}")
