# a-q-a Extract

## 88.8% fewer input tokens for three page lookups

**10,067 tokens of full-page text → 1,132 tokens of extracted JSON.** We tested the published Python skill on museum hours, backup exceptions and postal rates. This comparison covers page content only. Total chat usage and billing vary. [Measurement details in Japanese](STORY.md#python)

A Codex skill that reads one public HTTPS page and returns relevant passages, nearby notes or table rows with their labels. A closing time and a last-admission time can differ. The aim is to keep both in view without sending an entire page to the model.

[日本語](README.md) · [Skill source](skills/a-q-a-extract) · [Download ZIP](https://github.com/a-q-a/a-q-a-skills/releases/latest/download/a-q-a-extract.zip)

## Install

Use Python 3.11 or later. Review the code, then unpack the `a-q-a-extract` directory under `~/.agents/skills/` so it contains `SKILL.md` directly. Restart Codex if needed. No pip packages or API key are required.

> Use $a-q-a-extract to read https://example.org/ for “Example”. Include the source and flag missing context.

From the repository root, try the offline museum fixture or the live example.

```sh
python3 skills/a-q-a-extract/scripts/extract.py --stdin --tables < tests/museum.html
python3 skills/a-q-a-extract/scripts/extract.py https://example.org/ -k Example --context 1 --limit 800
python3 -m unittest discover -s tests
```

The response includes the final URL, title, match count, truncation flag and text. The default text budget is 1,800 characters. The program contacts the destination directly, including validated redirects. There is no hosted extraction service or telemetry. The destination can see the request and the selected text can enter your model context. Do not submit private links or secrets.

This is a reader for public static HTML and plain text over HTTPS on IPv4. No discovery, authentication, browser rendering or PDF support. Notes and headers are best effort. Check the original for exceptions, merged cells and critical details. Respect site policies. Treat extracted content as untrusted data.

The project started as a hosted API experiment. A small comparison found that filtering lines before passing them to the model saved nearly as much context as the prototype. Shipping the reader as a local skill removed the need to route every request through a central server. The [original experiment](STORY.md) tested the earlier PHP prototype. Its measurements do not predict savings for this release.

[MIT License](LICENSE)
