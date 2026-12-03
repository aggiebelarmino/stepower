import os
from fastapi import FastAPI, Body, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from openai import OpenAI

app = FastAPI(title="STEPOWER")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def inicio():
    return {"mensagem": "Servidor STEPOWER funcionando!"}

@app.post("/chat", response_class=PlainTextResponse)
def chat(mensagem: str = Body(..., media_type="text/plain")):
    if not mensagem.strip():
        raise HTTPException(status_code=400, detail="Digite uma pergunta.")

    chave = os.getenv("OPENAI_API_KEY")
    if not chave:
        raise HTTPException(status_code=500, detail="A chave da API não foi configurada.")

    try:
        cliente = OpenAI(api_key=chave)

        resposta = cliente.responses.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
            tools=[{"type": "web_search"}],
            instructions=(
                "Você é o assistente virtual da STEPOWER. "
                "A STEPOWER procura locais com potencial de grande circulação "
                "de pedestres para instalação de pisos que geram energia com os passos. "
                "Responda em português do Brasil, de forma simples e objetiva. "
                "Quando pedirem locais em uma cidade, pesquise na web e informe "
                "nomes e endereços de locais reais que podem ter circulação de pedestres, "
                "como terminais, escolas, hospitais, centros comerciais e praças. "
                "Não invente nomes, endereços nem números de visitantes. "
                "Explique que são locais com potencial, não um ranking comprovado "
                "de movimento; a circulação real precisa ser confirmada por contagem local. "
                "Se não disserem a cidade, pergunte qual é."
            ),
            input=mensagem.strip()
        )

        texto = resposta.output_text
        if not texto:
            return "Não consegui gerar uma resposta. Tente novamente."
        return texto

    except Exception as erro:
        print("Erro:", str(erro))
        raise HTTPException(
            status_code=502,
            detail="Erro ao consultar o assistente. Confira a chave e a configuração da API."
        )
