# Il Mematore

Server MCP per cercare meme in linguaggio naturale. Le interfacce (Claude, ChatGPT, un bot) stanno fuori e si collegano al server: capire la richiesta e scegliere tra i candidati spetta a loro. Qui non c'è nessun LLM e non serve nessuna chiave API.

| Parte | Cosa fa |
|---|---|
| `mematore/catalog.py` | legge i template dalla repo [meme-dataset](https://github.com/Wornairz/meme-dataset) |
| `mematore/rag/` | la ricerca: embedding multilingue e indice in memoria |
| `mematore/render/` | scrive i testi sull'immagine |
| `mematore/server.py` | il server MCP, uno strato sottile sopra le altre parti |

`rag` e `render` non si conoscono tra loro e non sanno nulla di MCP: lo controlla `tests/test_separation.py`.

## Avvio

`meme-dataset` va clonata accanto a questa repo, oppure indicata con `MEME_DATASET_DIR`.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m mematore.rag "il tizio che suda davanti a due pulsanti"   # solo la ricerca; la prima volta scarica il modello (2,2 GB)
python -m mematore.server          # server MCP su stdio
python -m mematore.server --http   # server MCP su http://127.0.0.1:8000/mcp
```

Per Claude Desktop, in `claude_desktop_config.json` (con i percorsi veri):

```json
{
  "mcpServers": {
    "il-mematore": {
      "command": "/percorso/Il-Mematore/.venv/bin/python",
      "args": ["-m", "mematore.server"],
      "env": { "PYTHONPATH": "/percorso/Il-Mematore" }
    }
  }
}
```

Il server HTTP non ha autenticazione: per ora va usato solo in locale.

## Strumenti

- `search_memes(query, n)`: i template più vicini per significato, con descrizione, uso, testi richiesti e indirizzo dell'immagine.
- `get_template(slug)`: i dettagli di un template e la sua immagine.
- `render_meme(slug, layout, texts)`: scrive i testi e restituisce l'immagine. Se un testo non ci sta, l'errore dice quanto può essere lungo. Dei template GIF usa solo il primo fotogramma.

## Frasi in italiano

Il dataset è in inglese, le richieste no. `mematore/rag/phrases_it.txt` aggiunge a ogni meme qualche frase in italiano: chi o cosa si vede e quando si usa. Un meme aggiunto al dataset si trova anche senza, ma conviene scriverne la riga; `eval.rag.run` elenca quelli che mancano.

## Test

```bash
pytest                         # veloci, senza modello
python -m eval.rag.run -v      # quanto spesso la ricerca trova il meme giusto
```

L'indice si ricostruisce da solo quando cambiano i testi. Indice e modello stanno in `.cache/`.
