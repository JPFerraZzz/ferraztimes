# Ferraz Times

Jornal diário pessoal, "The New York Ferraz". O servidor de casa monta a edição às 9:30 e a app de iPhone mostra-a às 10:00.

```
iPhone (app xtool) ──Tailscale──> ferraz-times (Python) ──> Claude (resumos)
        │                              │
        └── envia a agenda             ├── feeds RSS (Portugal, tech, IA, cibersegurança)
                                       ├── contentores, RAM, disco
                                       ├── Seerr (filmes que já dão para descarregar)
                                       ├── GitHub (envios) e profile.json (interesses, cursos)
                                       └── Open-Meteo (tempo)
```

As notícias da secção Portugal usam o título e o lead originais do jornal (sem IA, para não inventar nem tomar partido), e ficam de fora a opinião, as crónicas, os boletins de rádio e o Público Brasil. A IA traduz e resume as fontes em inglês, escolhe as notícias e sugere a ordem da lista do dia. Se o Claude falhar, saem os textos originais e o jornal sai na mesma.

O Claude corre dentro do contentor com `claude -p`, sem ferramentas, porque o texto dos feeds vem de fora.

Lista do dia: `data/lista.md`, secção `## Hoje`, uma tarefa por linha (`- texto`). `- [x]` esconde uma tarefa feita e `- 2026-12-28: texto` só aparece a partir desse dia.

Na primeira página da app escreves o que tens para amanhã. Se às 21:00 (e outra vez às 23:00) não houver nada escrito, o servidor avisa no ntfy (`NTFY_URL` e `REMIND_AT` no `.env`).

## 1. Servidor

O deploy está em `~/docker/ferraz-times` no `servidor`. No `.env` preenche `FERRAZ_TOKEN` (`openssl rand -hex 24`), `CLAUDE_CODE_OAUTH_TOKEN` (`claude setup-token`, vale 1 ano), `TAILSCALE_IP` (`tailscale ip -4`) e `SEERR_*`. A porta 8787 só é publicada no IP Tailscale.

```
# no portátil, a partir da raiz do projeto
tar czf - --exclude=__pycache__ server .env.example docker-compose.yml \
  | ssh utilizador@servidor 'cd ~/docker/ferraz-times && tar xzf - && docker compose up -d --build ferraz-times'
```

Montar uma edição já, para testar (o token é o do `.env`):

```
curl -X POST -H "Authorization: Bearer TOKEN" "http://localhost:8787/build?force=1"
docker compose logs -f ferraz-times
```

`localhost` não responde, porque a porta está só no IP Tailscale: usa `http://servidor:8787`. Atenção: depois de montada a edição de hoje, a das 9:30 já não corre.

Perfil (copia `data/profile.example.json` para `data/profile.json`). `data/profile.json` no servidor (é essa a cópia que conta; os projetos mudam com `~/bin/projetos.py add|remove "Nome"`) tem os interesses e pesos, projetos e cursos. Edita à vontade. Fontes: cria `data/feeds.json` (mesmo formato de `DEFAULT_FEEDS` em `collectors.py`) para trocar ou acrescentar.

## 2. App

```
cd app
xtool dev
```

Na app: engrenagem, URL `http://servidor:8787` (ou o IP 100.x do Tailscale) e o token. Dá acesso ao Calendário quando pedir. A agenda é enviada de cada vez que abres a app, e a edição das 9:30 usa a última agenda enviada.

Com Apple ID gratuito a app expira de 7 em 7 dias. A app tenta ir buscar o jornal por volta das 9:55, mas o iOS decide se a acorda; se não, vai buscá-lo quando a abres.

## O que foi testado

- `cd server && python3 -m unittest discover -s tests` (27 testes).
- No servidor: feeds, proxy do Docker (só a lista de contentores), GitHub, build diário às 9:30, e build com o modelo parado.
- Seerr: filmes populares e datas digitais verificados com a API real.
- A app Swift compila e corre no iPhone.
