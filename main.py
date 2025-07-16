import os
import re
import uuid
import json
import time
import requests
from bs4 import BeautifulSoup
from tqdm import tqdm
from tkinter import Tk
from tkinter.filedialog import askopenfilename

HEADERS = {
    "User-Agent": "Mozilla/5.0"
}

BASE_URL = "https://dictionary.cambridge.org/dictionary/english/"
INPUT_ARQUIVO = "palavras.txt"
SAIDA_TSV = "anki_cards.tsv"
SAIDA_JSON = "dados_brutos.json"

def extrair_dados(palavra):
    url = BASE_URL + palavra
    res = requests.get(url, headers=HEADERS)
    soup = BeautifulSoup(res.text, 'html.parser')

    dados = {
        'palavra': palavra,
        'exemplos': [],
        'significados': []
    }

    exemplos_tags = soup.select(".examp.dexamp")
    pattern = re.compile(rf'(\b\w*{re.escape(palavra)}\w*\b)', flags=re.IGNORECASE)

    for tag in exemplos_tags[:3]:
        texto = tag.text.strip()
        texto_formatado = pattern.sub(
            r"<b><span style='color:#003366'>\1</span></b>",
            texto
        )
        dados['exemplos'].append(texto_formatado)


    senses = soup.select('.def-block.ddef_block')
    for i, block in enumerate(senses[:5], start=1):
        classe_tag = block.find_previous('span', class_='pos dpos')
        classe = classe_tag.text.strip() if classe_tag else "?"
        definicao = block.select_one('.def.ddef_d')
        if definicao:
            texto_def = definicao.text.strip()
            dados['significados'].append({
                "classe": classe,
                "ordem": i,
                "significado": texto_def
            })
    return dados

def main():
    # Abrir gerenciador de arquivos
    Tk().withdraw()
    caminho_txt = askopenfilename(
        title="Selecione o arquivo .txt com as palavras",
        filetypes=[("Arquivos de texto", "*.txt")]
    )

    if not caminho_txt:
        print("❌ Nenhum arquivo selecionado.")
        return

    if not os.path.exists(caminho_txt):
        print(f"❌ Arquivo não encontrado: {caminho_txt}")
        return

    with open(caminho_txt, 'r', encoding='utf-8') as f:
        palavras = [linha.strip() for linha in f if linha.strip()]

    dados_finais = []

    for palavra in tqdm(palavras, desc="Processando palavras"):
        try:
            dados = extrair_dados(palavra)
            dados_finais.append(dados)
            time.sleep(2.5)
        except Exception as e:
            print(f"Erro ao processar {palavra}: {e}")

    with open(SAIDA_JSON, 'w', encoding='utf-8') as jf:
        json.dump(dados_finais, jf, ensure_ascii=False, indent=2)

    with open(SAIDA_TSV, 'w', encoding='utf-8', newline='') as tsvfile:
        for item in dados_finais:
            frente = "<br>".join(item['exemplos'])

            verso = ""
            for sig in item['significados']:
                verso += f"({sig['classe']}) {sig['ordem']}/{sig['significado']}<br>"

            frente = frente.strip()
            verso = verso.strip()
            tsvfile.write(f"{frente}\t{verso}\n")

    print(f"\n✅ Exportado: {SAIDA_TSV}")
    print(f"✅ JSON de apoio: {SAIDA_JSON}")

if __name__ == "__main__":
    main()