# Figment 🔮

A toy web browser where every page is hallucinated by an LLM.

It opens on a Google homepage. Search for something and the model invents a
results page. Click a result and it invents that site; click "About us" and it
invents that page too, knowing how you got there. Nothing is fetched from the
real internet: the only network traffic is to your LLM endpoint.

## Run

```bash
uv run figment
```

Click ⚙ and point it at any OpenAI-compatible endpoint:

| Server    | Endpoint URL                                  |
|-----------|-----------------------------------------------|
| Ollama    | `http://localhost:11434/v1`                   |
| LM Studio | `http://localhost:1234/v1`                    |
| llama.cpp | `http://localhost:8080/v1`                    |
| OpenAI    | `https://api.openai.com/v1` (plus an API key) |

"Test connection" lists the server's models. Settings persist; browsing
history doesn't (every session is a fresh daydream).

Pages can be several thousand tokens. Make sure the model's context window
and the "Max tokens" setting leave room: Ollama's default context is small,
so raise `num_ctx` for the model if pages come back cut off.

## How it works

- **Journey tree** (`figment/journey.py`): each page remembers the page it was
  reached from. The prompt gets the whole path: what you searched, which links
  you clicked, what you typed into forms. Typing a URL or searching from the
  address bar starts a fresh context.
- **Prompt** (`figment/prompts.py`): the target URL, the journey, text from the
  page you just left, and the stylesheet of an earlier page on the same site so
  it stays visually consistent.
- **Sandboxed view** (`figment/webview.py`): an embedded QtWebEngine view
  shows generated HTML via `setHtml()`. Every navigation is intercepted and
  turned into a generation; every network request from the page is blocked.
  An injected script records link text and form fields (passwords are masked
  before they reach the prompt) and turns dead `href="#"` links into real ones.
- **LLM client** (`figment/llm.py`): plain, non-streaming
  `POST /chat/completions`, one request at a time. Clicking elsewhere or
  pressing stop closes the connection, so local servers stop generating.

Controls: back/forward revisit cached pages, reload ⟳ imagines the page anew,
Esc stops, Ctrl+L focuses the address bar.

## Tests

```bash
uv run pytest
```
