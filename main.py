
import os
import re
import time
import requests

from fastapi import FastAPI, Body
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


# 1. IDENTIFICAR A CIDADE DIGITADA

def cidade_da_pergunta(pergunta):

    cidade = pergunta.strip()

    cidade = re.sub(
        r"^na cidade de\s+",
        "",
        cidade,
        flags=re.IGNORECASE
    )

    cidade = re.sub(
        r"^em\s+",
        "",
        cidade,
        flags=re.IGNORECASE
    )

    return cidade.strip(" ,.")


# 2. LOCALIZAR A CIDADE

def localizar_cidade(cidade):

    cabecalho = {
        "User-Agent": "STEPOWER-StudentProject/1.0",
        "Accept-Language": "pt-BR"
    }

    # Primeiro tenta localizar no Brasil.
    # Depois tenta localizar em qualquer país.

    pesquisas = [
        {
            "q": cidade,
            "format": "jsonv2",
            "limit": 5,
            "countrycodes": "br"
        },
        {
            "q": cidade,
            "format": "jsonv2",
            "limit": 5
        }
    ]

    # Se o usuário informar estado ou país,
    # prioriza a pesquisa pelo nome completo.
    if "," in cidade:
        pesquisas.reverse()

    for parametros in pesquisas:

        resposta = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params=parametros,
            headers=cabecalho,
            timeout=30
        )

        resposta.raise_for_status()

        resultados = resposta.json()

        if resultados:
            return resultados[0]

    return None


# 3. BUSCAR ESTABELECIMENTOS NO OPENSTREETMAP

def buscar_pontos(cidade):

    local = localizar_cidade(cidade)

    if not local:
        print("Cidade não encontrada:", cidade)
        return []

    lat = local["lat"]
    lon = local["lon"]

    nome_localizado = local.get("display_name", cidade)

    print("Cidade localizada:", nome_localizado)
    print("Coordenadas:", lat, lon)

    query = f"""
    [out:json][timeout:60];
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

    servidores = [
        "https://overpass.private.coffee/api/interpreter",
        "https://maps.vk.com/osm/tools/overpass/api/",
        "https://overpass-api.de/api/interpreter"
    ]

    dados = None

    for servidor in servidores:

        try:

            print("Tentando servidor:", servidor)

            resposta = requests.post(
                servidor,
                data=query,
                headers={
                    "User-Agent": "STEPOWER-StudentProject/1.0"
                },
                timeout=90
            )

            resposta.raise_for_status()

            dados = resposta.json()

            print("Busca realizada com sucesso!")
            break

        except (
            requests.RequestException,
            ValueError
        ) as erro:

            print("Falha no servidor:", servidor)
            print("Motivo:", str(erro))

    if dados is None:

        raise requests.RequestException(
            "Nenhum servidor do OpenStreetMap respondeu."
        )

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

    print(
        "Quantidade de locais encontrados:",
        len(locais)
    )

    return locais


# 4. ROTA INICIAL PARA TESTAR O SERVIDOR

@app.get("/")
def inicio():

    return {
        "mensagem": "Servidor STEPOWER funcionando!"
    }


# 5. CHAT DA STEPOWER

@app.post("/chat", response_class=PlainTextResponse)
def chat(
    mensagem: str = Body(
        ...,
        media_type="text/plain"
    )
):

    if not mensagem.strip():

        return "Digite o nome de uma cidade."

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:

        return "Erro: configure GEMINI_API_KEY no Render."

    cidade = cidade_da_pergunta(mensagem)

    if not cidade:

        return "Não consegui identificar a cidade digitada."

    lista = ""
    nome_localizado = cidade

    try:

        local = localizar_cidade(cidade)

        if not local:

            return (
                "Não consegui localizar essa cidade. "
                "Tente informar cidade, estado e país."
            )

        nome_localizado = local.get(
            "display_name",
            cidade
        )

        # Busca os estabelecimentos usando a cidade localizada.
        pontos = buscar_pontos(cidade)

        if pontos:

            lista = "\n".join(pontos)

        else:

            lista = (
                "Nenhum estabelecimento com nome foi "
                "localizado no OpenStreetMap."
            )

    except requests.RequestException as erro:

        print(
            "Erro na busca do OpenStreetMap:",
            str(erro)
        )

        lista = (
            "A consulta ao OpenStreetMap falhou. "
            "Não invente locais nem endereços."
        )

    instrucao = (
        "Você é o assistente da STEPOWER. "
        "Responda em português do Brasil, com clareza e organização. "

        "A STEPOWER procura locais que podem ter circulação "
        "de pedestres para estudar a instalação de pisos "
        "geradores de energia. "

        "Analise os estabelecimentos fornecidos e dê preferência "
        "a escolas, hospitais, comércios, praças, terminais, "
        "pontos de ônibus, estações e áreas de lazer, "
        "quando esses locais estiverem presentes na lista. "

        "Use somente os nomes e endereços fornecidos. "
        "Nunca invente estabelecimentos, endereços ou "
        "quantidades de pedestres. "

        "Esses locais são candidatos potenciais, não representam "
        "um ranking ou uma medição real de circulação de pessoas. "

        "Se a busca falhar ou não retornar estabelecimentos, "
        "explique isso ao usuário com transparência. "

        "Os dados do OpenStreetMap podem estar incompletos "
        "ou desatualizados."
    )

    contexto = (
        f"\nCidade pesquisada: {cidade}"
        f"\nLocalização identificada: {nome_localizado}"
        f"\nPontos encontrados:\n{lista}"
    )

    payload = {

        "systemInstruction": {
            "parts": [
                {
                    "text": instrucao
                }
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

    # 6. CONSULTAR O GEMINI COM NOVAS TENTATIVAS

    for tentativa in range(3):

        try:

            print(
                "Consultando Gemini. Tentativa:",
                tentativa + 1
            )

            resposta = requests.post(
                GEMINI_URL,

                headers={
                    "x-goog-api-key": api_key,
                    "Content-Type": "application/json"
                },

                json=payload,

                timeout=90
            )

            # Erros temporários: tenta novamente.

            if resposta.status_code in [429, 503, 500, 502, 504]:

                print(
                    "Gemini temporariamente indisponível:",
                    resposta.status_code
                )

                if tentativa < 2:

                    time.sleep(3 * (2 ** tentativa))
                    continue

                return (
                    "O Gemini está temporariamente ocupado. "
                    "A localização foi processada, mas não "
                    "conseguimos gerar a resposta agora. "
                    "Tente novamente em alguns instantes."
                )

            if resposta.status_code == 403:

                return (
                    "O Google não liberou o acesso à API. "
                    "Confira a configuração no AI Studio."
                )

            if resposta.status_code != 200:

                print(
                    "Erro Gemini:",
                    resposta.status_code,
                    resposta.text
                )

                return (
                    "Ocorreu um erro ao consultar o Gemini. "
                    "Tente novamente."
                )

            dados = resposta.json()

            candidatos = dados.get("candidates", [])

            if not candidatos:

                return (
                    "O Gemini não retornou uma resposta. "
                    "Tente novamente."
                )

            partes = candidatos[0].get(
                "content", {}
            ).get("parts", [])

            texto = " ".join(
                parte.get("text", "")
                for parte in partes
                if parte.get("text")
            )

            if not texto:

                return (
                    "O Gemini não conseguiu gerar uma resposta."
                )

            return texto

        except requests.Timeout:

            print("Tempo de espera do Gemini excedido.")

            if tentativa < 2:

                time.sleep(3 * (2 ** tentativa))
                continue

            return (
                "A consulta ao Gemini demorou demais. "
                "Tente novamente."
            )

        except requests.RequestException as erro:

            print("Erro de conexão com Gemini:", str(erro))

            if tentativa < 2:

                time.sleep(3 * (2 ** tentativa))
                continue

            return (
                "Não foi possível conectar ao Gemini. "
                "Tente novamente mais tarde."
            )

        except Exception as erro:

            print("Erro inesperado:", str(erro))

            return (
                "Ocorreu um erro interno na STEPOWER."
            )

    return "Não foi possível gerar a resposta."


