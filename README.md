# Il Mematore

Bot Telegram per cercare e creare meme in linguaggio naturale.

## Catalogo dei template

Lo script `catalog/download.py` scarica i template da tre fonti aperte e li unisce:

| Fonte | Cosa porta |
|---|---|
| [memefact-templates](https://huggingface.co/datasets/sergiogpinto/memefact-templates) (Apache-2.0) | ~658 template Imgflip con descrizioni di Know Your Meme e didascalie d'esempio |
| [memegen](https://github.com/jacebrowning/memegen) (MIT) | ~209 template con la posizione di ogni box di testo |
| [Imgflip `get_memes`](https://imgflip.com/api) | i 100 template più usati del mese (immagini e GIF) |

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m catalog.download
```

Risultato in `data/` (non versionata):

- `data/raw/` i dati originali di ogni fonte
- `data/images/imgflip/` le immagini dei template Imgflip, una per ID
- `data/catalog_raw.json` il catalogo unito, con un riepilogo in cima
- `data/memegen_matches.csv` come ogni template memegen è stato abbinato a uno Imgflip (per nome o per somiglianza dell'immagine), da controllare a mano

Lo script si può rilanciare: salta quello che ha già scaricato.
