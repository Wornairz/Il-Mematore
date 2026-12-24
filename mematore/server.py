"""The MCP server: exposes the search (mematore.rag) and the drawing (mematore.render) as tools.

    python -m mematore.server                 # stdio: the client starts it
    python -m mematore.server --http          # http://127.0.0.1:8000/mcp

No LLM in here: understanding the request and choosing among the candidates is up to whoever connects.
"""
import argparse
import os
import threading
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote

from mcp.server import MCPServer
from mcp.server.apps import Apps
from mcp.server.mcpserver import Image
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from .catalog import load_templates
from .rag import DEFAULT_MODEL, Index
from .render import RenderError, blank, capacities, render

INSTRUCTIONS = """\
Il Mematore finds meme templates and writes texts on them.

Finding: people name a meme, describe its picture, or describe the situation they want a meme for.
search_memes returns the closest templates, which may all be wrong: judge them by what they show and what they are
for. If none convinces you, search again with different words, in English too. If the meme they want is not there,
say so instead of passing off another one. If the request is vague, propose up to 3 memes rather than asking.

Making: pick the template, put each text in the role it belongs to and call render_meme. Keep the user's words; if a
text does not fit, shorten it and say so. If they leave the texts to you, write them short.
"""

# Where the images of the dataset are published, for clients that show a picture from its address.
IMAGES_URL = os.environ.get("MEME_IMAGES_URL", "https://wornairz.github.io/meme-dataset/images/")

_lock = threading.Lock()


@lru_cache(maxsize=1)
def _templates():
    return {t.slug: t for t in load_templates()}


@lru_cache(maxsize=1)
def _load_index():
    return Index(list(_templates().values()), os.environ.get("MEMATORE_EMBEDDINGS", DEFAULT_MODEL))


def _index():
    with _lock:
        return _load_index()


def _template(slug):
    if slug not in _templates():
        raise ToolError(f"There is no template '{slug}'. Use a slug returned by search_memes.")
    return _templates()[slug]


def _summary(t):
    return {"slug": t.slug, "name": t.name, "description": t.description, "usage": t.usage,
            "image_url": IMAGES_URL + quote(t.image.name)}


READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)

# Chat apps keep the pictures returned by a tool folded away: this view shows the finished meme in the chat.
VIEWER = "ui://il-mematore/meme.html"
apps = Apps()
apps.add_html_resource(VIEWER, Path(__file__).with_name("viewer.html").read_text(encoding="utf-8"))


@apps.tool(resource_uri=VIEWER, annotations=READ_ONLY, structured_output=False)
def render_meme(
    slug: Annotated[str, Field(description="The template, as returned by search_memes")],
    layout: Annotated[Literal["ttbt", "boxes"], Field(description="One of the layouts of that template")],
    texts: Annotated[list[str], Field(description='One text per role of the layout, in the same order. "" leaves one empty')],
) -> list:
    """Make the meme: write the texts on a template and return the picture. Do not describe the result: it is shown."""
    try:
        return [Image(data=render(_template(slug), layout, texts), format="jpeg")]
    except RenderError as e:
        raise ToolError(str(e)) from e


mcp = MCPServer("il-mematore", title="Il Mematore", instructions=INSTRUCTIONS, extensions=[apps])


@mcp.tool(annotations=READ_ONLY)
def search_memes(
    query: Annotated[str, Field(description="What the meme shows or when it is used, in any language", min_length=1)],
    n: Annotated[int, Field(description="How many candidates to return", ge=1, le=20)] = 10,
) -> list[dict]:
    """Search the meme templates by meaning. Returns the closest ones, best first, with the texts each one takes."""
    return [{**_summary(t), "layouts": t.roles()} for t, _ in _index().search(query, n)]


@mcp.tool(annotations=READ_ONLY, structured_output=False)
def get_template(slug: Annotated[str, Field(description="A slug returned by search_memes")]) -> list:
    """Show one template: its picture and, for each layout, the texts it takes, in order, and how long they can be."""
    t = _template(slug)
    layouts = {name: [{"role": r, "max_chars": c} for r, c in zip(roles, capacities(t, name))]
               for name, roles in t.roles().items()}
    return [{**_summary(t), "aliases": t.aliases, "layouts": layouts}, Image(data=blank(t), format="jpeg")]


def main():
    ap = argparse.ArgumentParser(prog="python -m mematore.server")
    ap.add_argument("--http", action="store_true", help="serve over HTTP instead of stdio")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    _templates()  # fail now, not at the first request, if the dataset is missing
    # The embedding model takes a while to load: start now, without making the client wait to connect.
    threading.Thread(target=_index, daemon=True).start()
    if a.http:
        mcp.run(transport="streamable-http", host=a.host, port=a.port, stateless_http=True)
    else:
        mcp.run()


if __name__ == "__main__":
    main()
