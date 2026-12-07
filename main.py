import os
import re
import requests
from fastapi import FastAPI, Body, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse

app = FastAPI(title="STEPOWER")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"

def cidade_da_pergunta(pergunta):
    for padrao in (r"\bem\s+([^?.!]+)", r"\bna cidade de\s+([^?.!]+)"):
        m = re.search(padrao, pergunta, re.IGNORECASE)
        if m:
            cidade = re.split(r"\b(quais|qual|que|com|onde|para|por favor)\b",
                              m.group(1), maxsplit=1, flags=re.IGNORECASE)[0]
            return cidade.strip(" ,")
    return None

def buscar_pontos(cidade):
    geocode = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": cidade, "format": "jsonv2", "limit": 1},
        headers={"User-Agent": "STEPOWER-StudentProject/1.0"},
        timeout=20
    )
    geocode.raise_for_status()
    achados = geocode.json()
    if not achados:
        return []

    lat, lon = achados[0]["lat"], achados[0]["lon"]
    query = f"""
    [out:json][timeout:25];
    (
      nwr(around:8000,{lat},{lon})["name"]["amenity"];
      nwr(around:8000,{lat},{lon})["name"]["shop"];
      nwr(around:8000,{lat},{lon})["name"]["public_transport"];
      nwr(around:8000,{lat},{lon})["name"]["leisure"];
      nwr(around:8000,{lat},{lon})["name"]["tourism"];
    );
    out center tags 40;
    """
    r = requests.post(
        "https://overpass-api.de/api/interpreter",
        data=query,
        headers={"User-Agent": "STEPOWER-StudentProject/1.0"},
        timeout=45
    )
    r.raise_for_status()

    locais, vistos = [], set()
    for item in r.json().get("elements", []):
        t = item.get("tags", {})
        nome = t.get("name")
        if not nome or nome.lower() in vistos:
            continue
        vistos.add(nome.lower())
        endereco = ", ".join(x for x in [
            t.get("addr:street", ""),
            t.get("addr:housenumber", ""),
            t.get("addr:suburb", ""),
            t.get("addr:city", cidade)
        ] if x) or "Endereço não cadastrado no OpenStreetMap"
        tipo = (t.get("amenity") or t.get("shop") or
                t.get("public_transport") or t.get("leisure") or
                t.get("tourism") or "estabelecimento")
        locais.append(f"- {nome} | Tipo: {tipo} | Endereço: {endereco}")
        if len(locais) >= 20:
            break
    return locais

@app.get("/")
def inicio():
    return {"mensagem": "Servidor STEPOWER funcionando!"}

@app.post("/chat", response_class=PlainTextResponse)
def chat(mensagem: str = Body(..., media_type="text/plain")):
    if not mensagem.strip():
        raise HTTPException(status_code=400, detail="Digite uma pergunta.")

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="Configure GEMINI_API_KEY no Render.")

    cidade = cidade_da_pergunta(mensagem)
    lista = ""
    if cidade:
        try:
            pontos = buscar_pontos(cidade)
            lista = "\n".join(pontos) if pontos else "Nenhum ponto com nome foi localizado."
        except requests.RequestException:
            lista = "A busca no OpenStreetMap falhou. Não invente locais nem endereços."

    instrucao = (
        "Você é o assistente STEPOWER. Responda em português do Brasil, com clareza. "
        "A STEPOWER procura locais que podem ter circulação de pedestres para estudar "
        "a instalação de pisos geradores de energia. Use somente os locais e endereços "
        "fornecidos na lista; nunca invente nomes, endereços ou números de pedestres. "
        "Esses pontos são candidatos potenciais, não um ranking ou medição de fluxo real. "
        "Os dados do OpenStreetMap podem estar incompletos ou desatualizados."
    )
    contexto = f"\nCidade: {cidade}\nPontos encontrados:\n{lista}" if cidade else ""
    payload = {
        "systemInstruction": {"parts": [{"text": instrucao}]},
        "contents": [{"parts": [{"text": f"Pergunta: {mensagem}{contexto}"}]}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 700}
    }

    try:
        r = requests.post(
            GEMINI_URL,
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json=payload,
            timeout=60
        )
        if r.status_code == 429:
            raise HTTPException(status_code=429,
                detail="Limite de uso do Gemini atingido. Tente mais tarde.")
        if r.status_code == 403:
            raise HTTPException(status_code=403,
                detail="O Google não liberou acesso à API para este projeto. Confira a elegibilidade no AI Studio.")
        if r.status_code != 200:
            print("Erro Gemini:", r.status_code, r.text)
            raise HTTPException(status_code=502,
                detail="Erro ao consultar o Gemini. Confira os logs do Render.")
        dados = r.json()
        texto = dados["candidates"][0]["content"]["parts"][0]["text"]
        return texto
    except HTTPException:
        raise
    except requests.Timeout:
        raise HTTPException(status_code=504, detail="A consulta demorou. Tente novamente.")
    except Exception as erro:
        print("Erro:", str(erro))
        raise HTTPException(status_code=500, detail="Erro interno no servidor STEPOWER.")
