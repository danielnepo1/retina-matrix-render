# retina-matrix-render

Pacote isolado de deploy do laboratório da Matrix (`retina_matrix/web`) no **Render Free** (Web Service Docker).
Não altera `danielnepo1/retinitis-pigmentosa`: o build baixa o tarball do commit fixo
`99ef6845b3832113c46b9676c9615344363b1b15` e confere a integridade com `python3 -m retina_english verify && python3 -m retina_discovery verify`.

## Arquivos
- `Dockerfile`: python:3.12-slim, tarball do commit fixo, `retina_matrix/requirements.txt`, verificação `retina_english` e `retina_discovery`, usuário não-root, porta 10000.
- `render_entrypoint.py`: exige `RETINA_AUTH`, sobe a Matrix em `127.0.0.1:3000` e faz proxy em `0.0.0.0:$PORT`.
- `render.yaml`: Blueprint (web, docker, free, healthcheck `/healthz`).
- `.dockerignore`.

## Variáveis de ambiente
| Variável | Obrigatória | Padrão | Uso |
|---|---|---|---|
| `RETINA_AUTH` | sim (segredo) | — | `usuario:senha`, senha com pelo menos 16 caracteres. Sem ela, ou com senha curta, o serviço não sobe. |
| `PORT` | não | `10000` | Porta pública; o Render define sozinho. |
| `RETINA_HOME` | não | `/tmp/retina-home` | Pasta gravável do estado local (efêmera no Render Free). |
| `RETINA_EXTERNAL_WORKER` | não | desligado | `1` passa `--external-worker` (não inicia o worker de campanhas `/v2`). Padrão: worker interno, laboratório completo. |
| `PYTHONUNBUFFERED` | não | `1` | Logs imediatos. |

## Funcionamento
- `GET /healthz` (sem senha) responde `200 {"status":"ok"}` se a Matrix local responde, senão `503`. É o healthcheck do Render.
- Qualquer outra rota é repassada à Matrix com método, caminho, corpo e cabeçalhos originais (`Authorization`, `X-Retina`, `Sec-Fetch-Site`...). Status, cabeçalhos (incluindo `WWW-Authenticate`) e corpo voltam intactos. Sem senha: `401`.
- A Matrix nunca escuta fora de `127.0.0.1`; `--private-preview` nunca é usado.
- `SIGTERM`/`SIGINT` encerram a Matrix e o worker.

## Teste local
```
docker build -t retina-matrix-render .
docker run --rm -p 10080:10080 -e PORT=10080 -e RETINA_AUTH='daniel:troque-por-uma-senha-longa' retina-matrix-render
curl -i http://127.0.0.1:10080/healthz
curl -i http://127.0.0.1:10080/
curl -i -u daniel:troque-por-uma-senha-longa http://127.0.0.1:10080/
```

Uso apenas de pesquisa. Simulação não é prova de tratamento nem recomendação clínica.
