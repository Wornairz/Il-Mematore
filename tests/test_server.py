import asyncio
import json

import pytest
from mcp import Client

from conftest import WordEmbedder
from mematore import server
from mematore.rag import Index


@pytest.fixture
def call(templates, monkeypatch):
    index = Index(templates, embedder=WordEmbedder())
    monkeypatch.setattr(server, "_templates", lambda: {t.slug: t for t in templates})
    monkeypatch.setattr(server, "_index", lambda: index)

    def run(tool, **args):
        async def go():
            async with Client(server.mcp) as c:
                return await c.call_tool(tool, args)
        return asyncio.run(go())
    return run


def test_search(call):
    r = call("search_memes", query="everything burns", n=1)
    [found] = r.structured_content["result"]
    assert found["slug"] == "dog"
    assert found["layouts"] == {"boxes": ["the sign", "the tag"]}
    assert found["image_url"].endswith("/images/dog.png")


def test_get_template_gives_the_details_and_the_picture(call):
    details, image = call("get_template", slug="cat").content
    assert [t["role"] for t in json.loads(details.text)["layouts"]["ttbt"]] == ["top: the setup", "bottom: the punchline"]
    assert image.mime_type == "image/jpeg"


def test_render(call):
    r = call("render_meme", slug="cat", layout="ttbt", texts=["uno", "due"])
    assert not r.is_error and [c.type for c in r.content] == ["image"]


def test_the_client_can_read_what_went_wrong(call):
    r = call("render_meme", slug="cat", layout="ttbt", texts=["uno"])
    assert r.is_error and "takes 2 texts, got 1" in r.content[0].text
    r = call("get_template", slug="nope")
    assert r.is_error and "no template 'nope'" in r.content[0].text


def test_the_finished_meme_comes_with_a_view_that_shows_it_in_the_chat():
    async def go():
        async with Client(server.mcp) as c:
            tools = {t.name: t for t in (await c.list_tools()).tools}
            uri = tools["render_meme"].meta["ui"]["resourceUri"]
            return (await c.read_resource(uri)).contents[0]
    page = asyncio.run(go())
    assert page.mime_type == "text/html;profile=mcp-app"
    assert "ui/notifications/tool-result" in page.text
