STEPOWER - API para Kodular

ARQUIVOS
- main.py: servidor Python
- requirements.txt: bibliotecas necessárias

PUBLICAÇÃO
1. Envie os dois arquivos para um repositório GitHub.
2. Crie um Web Service no Render conectado ao repositório.
3. Build Command: pip install -r requirements.txt
4. Start Command: uvicorn main:app --host 0.0.0.0 --port $PORT
5. Nas variáveis de ambiente do Render, configure OPENAI_API_KEY com sua chave de API.
6. Opcional: OPENAI_MODEL com um modelo habilitado na sua conta. O padrão é gpt-4.1-mini.

KODULAR
Web.Url = https://SEU-SERVICO.onrender.com/chat
No clique do botão, use Web.PostText com o texto da CaixaDeTexto.
No evento Web.RecebeuTexto, mostre o parâmetro conteúdoDaResposta.

IMPORTANTE
- O endpoint /chat recebe texto puro (text/plain), compatível com Web.PostText.
- Nunca coloque a chave da API dentro do aplicativo.
- O uso da API OpenAI pode ter cobrança separada da assinatura do ChatGPT.
- A pesquisa na web pode gerar custos adicionais de API.
- Os locais retornados são sugestões com potencial de circulação; não são contagens reais de pedestres.
