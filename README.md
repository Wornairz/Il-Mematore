# Il Mematore

Bot Telegram per cercare e creare meme in linguaggio naturale.

## Ricerca dei meme

I template sono letti dalla repo [meme-dataset](https://github.com/Wornairz/meme-dataset) (di default la cartella `../meme-dataset`, oppure `MEME_DATASET_DIR`).
Ogni template diventa un testo (nome, alias, descrizione, uso) e un modello di embedding multilingue lo confronta con la richiesta in italiano. L'indice sta in memoria e si ricostruisce da solo quando il dataset cambia (cache in `.cache/`).

```bash
pip install -r requirements.txt
python -m mematore "il meme del tizio che guarda un'altra mentre la fidanzata si arrabbia"
python -m eval.run --models minilm mpnet e5-large potion --modes vector -v   # misura su eval/queries.yml
pytest
```

`mematore/agent.py` sceglie tra i candidati con un LLM; è una semplice funzione `complete(system, user) -> str`, quindi funziona con qualsiasi provider.
