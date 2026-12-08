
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

GEMINI_URL = (
    f"https://generativelanguage.googleapis.com/v1beta/"
    f"models/{MODEL}:generateContent"
)


def cidade_da_pergunta(pergunta):
    pergunta = pergunta.strip()

    for padrao in (
        r"\bem\s+([^?.!]+)",
        r"\bna cidade de\s+([^?.!]+)"
    ):
        resultado = re.search(
            padrao,
            pergunta,
            re.IGNORECASE
        )

        if resultado:
            cidade = resultado.group(1).strip()

            cidade = re.split(
                r"\b(quais|qual|que|com|onde|para|por favor)\b",
                cidade,
                maxsplit=1,
                flags=re.IGNORECASE
            )[0]

            return cidade.strip(" ,")

    return None


def buscar_pontos(cidade):

    # Localiza a cidade no Brasil
    geocode = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={
            "q": cidade + ", Brasil",
            "format": "jsonv2",
            "limit": 1,
            "countrycodes": "br"
        },
        headers={
            "User-Agent": "STEPOWER-StudentProject/1.0",
            "Accept-Language": "pt-BR"
        },
        timeout=30
    )

    geocode.raise_for_status()

    achados = geocode.json()

    if not achados:
        print("Cidade não encontrada:", cidade)
        return []

    lat = achados[0]["lat"]
    lon = achados[0]["lon"]

    print("Cidade localizada:", cidade)
    print("Coordenadas:", lat, lon)

    # Pesquisa estabelecimentos em um raio de 20 km
    query = f"""
    [out:json][timeout:50];
    (
      nwr(around:20000,{lat},{lon})["name"]["amenity"];
      nwr(around:20000,{lat},{lon})["name"]["shop"];
      nwr(around:20000,{lat},{lon})["name"]["public_transport"];
      nwr(around:20000,{lat},{lon})["name"]["leisure"];
      nwr(around:20000,{lat},{lon})["name"]["tourism"];
      nwr(around:20000,{lat},{lon})["name"]["office"];
      nwr(around:20000,{lat},{lon})["highway"="bus_stop"]["name"];
      nwr(around:20000,{lat},{lon})["railway"="station"]["name"];
    );
    out center tags 100;
    """

    resposta = requests.post(
        "https://overpass-api.de/api/interpreter",
        data=query,
        headers={
            "User-Agent": "STEPOWER-StudentProject/1.0"
        },
        timeout=90
    )

    resposta.raise_for_status()

    dados = resposta.json()

    locais = []
    vistos = set()

    for item in dados.get("elements", []):

        tags = item.get("tags", {})

        nome = tags.get("name")

        if not nome:
            continue

        if nome.lower() in vistos:
            continue

        vistos.add(nome.lower())

        endereco = ", ".join(
            parte for parte in [
                tags.get("addr:street", ""),
                tags.get("addr:housenumber", ""),
                tags.get("addr:suburb", ""),
                tags.get("addr:city", cidade)
            ] if parte
        )

        if not endereco:
            endereco = (
                "Endereço não cadastrado no OpenStreetMap"
            )

        tipo = (
            tags.get("amenity")
            or tags.get("shop")
            or tags.get("public_transport")
            or tags.get("leisure")
            or tags.get("tourism")
            or tags.get("office")
            or tags.get("highway")
            or tags.get("railway")
            or "estabelecimento"
        )

        locais.append(
            f"- {nome} | "
            f"Tipo: {tipo} | "
            f"Endereço: {endereco}"
        )

        if len(locais) >= 100:
            break

    print("Quantidade de locais encontrados:", len(locais))

    return locais


@app.get("/")
def inicio():
    return {
        "mensagem": "Servidor STEPOWER funcionando!"
    }


@app.post("/chat", response_class=PlainTextResponse)
def chat(
    mensagem: str = Body(
        ...,
        media_type="text/plain"
    )
):

    if not mensagem.strip():
        raise HTTPException(
            status_code=400,
            detail="Digite uma cidade."
        )

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="Configure GEMINI_API_KEY no Render."
        )

    cidade = cidade_da_pergunta(mensagem)

    if not cidade:
        raise HTTPException(
            status_code=400,
            detail="Digite o nome da cidade."
        )

    lista = ""

    try:
        pontos = buscar_pontos(cidade)

        if pontos:
            lista = "\n".join(pontos)
        else:
            lista = (
                "Nenhum estabelecimento com nome foi "
                "localizado pelo OpenStreetMap."
            )

    except requests.RequestException as erro:

        print("Erro na busca do OpenStreetMap:", str(erro))

        lista = (
            "A busca no OpenStreetMap falhou. "
            "Não invente locais nem endereços."
        )

    instrucao = (
        "Você é o assistente STEPOWER. "
        "Responda em português do Brasil, com clareza e organização. "

        "A STEPOWER procura locais que podem ter circulação "
        "de pedestres para estudar a instalação de pisos "
        "geradores de energia. "

        "Utilize somente os locais e endereços fornecidos "
        "na lista. Nunca invente nomes, endereços ou números "
        "de pedestres. "

        "Esses pontos são candidatos potenciais, não um "
        "ranking ou medição de fluxo real de pessoas. "

        "Dê preferência a locais como escolas, hospitais, "
        "comércios, praças, terminais, pontos de ônibus "
        "e áreas de lazer, quando estiverem presentes na lista. "

        "Se nenhum local for encontrado, informe isso "
        "claramente ao usuário. "

        "Os dados do OpenStreetMap podem estar incompletos "
        "ou desatualizados."
    )

    contexto = (
        f"\nCidade pesquisada: {cidade}\n"
        f"Pontos encontrados:\n{lista}"
    )

    payload = {
        "systemInstruction": {
            "parts": [
                {"text": instrucao}
            ]
        },

        "contents": [
            {
                "parts": [
                    {
                        "text": (
                            f"Pergunta: {mensagem}"
                            f"{contexto}"
                        )
                    }
                ]
            }
        ],

        "generationConfig": {
            "temperature": 0.3,
            "maxOutputTokens": 1000
        }
    }

    try:

        resposta = requests.post(
            GEMINI_URL,
            headers={
                "x-goog-api-key": api_key,
                "Content-Type": "application/json"
            },
            json=payload,
            timeout=60
        )

        if resposta.status_code == 429:
            raise HTTPException(
                status_code=429,
                detail=(
                    "Limite de uso do Gemini atingido. "
                    "Tente novamente mais tarde."
                )
            )

        if resposta.status_code == 403:
            raise HTTPException(
                status_code=403,
                detail=(
                    "O Google não liberou acesso à API "
                    "para este projeto. Confira a elegibilidade "
                    "no AI Studio."
                )
            )

        if resposta.status_code != 200:

            print(
                "Erro Gemini:",
                resposta.status_code,
                resposta.text
            )

            raise HTTPException(
                status_code=502,
                detail=(
                    "Erro ao consultar o Gemini. "
                    "Confira os logs do Render."
                )
            )

        dados = resposta.json()

        texto = (
            dados["candidates"][0]
            ["content"]["parts"][0]["text"]
        )

        return texto

    except HTTPException:
        raise

    except requests.Timeout:
        raise HTTPException(
            status_code=504,
            detail=(
                "A consulta demorou. "
                "Tente novamente."
            )
        )

    except Exception as erro:

        print("Erro:", str(erro))

        raise HTTPException(
            status_code=500,
            detail="Erro interno no servidor STEPOWER."
        )

