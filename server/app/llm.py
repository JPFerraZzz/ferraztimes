import json
import os
import re
import subprocess
import time

from .util import clip, log, no_dashes

SYSTEM = (
    "És redator de um jornal português. Escreves sempre em português europeu (de Portugal), nunca do "
    "Brasil: 'utilizador' (e não 'usuário'), 'ficheiro', 'equipa', 'telemóvel', 'palavras-passe' (e não "
    "'senhas'), 'repôs' (e não 'resetou'), 'está a ser' (e não 'está sendo'). "
    "Só afirmas o que está no texto. Não inventas, não explicas, não opinas, não usas adjetivos de valor "
    "nem tomas partido em política. Não usas travessões nem emojis."
)


def claude_generate(model, timeout):
    """Chama o Claude Code sem ferramentas: o texto dos feeds vem de fora e nao pode mandar em nada."""
    def generate(prompt, max_tokens):
        # ambiente minimo: o processo nao recebe os outros segredos do .env
        env = {k: os.environ[k] for k in ("PATH", "CLAUDE_CODE_OAUTH_TOKEN") if k in os.environ}
        env.update(HOME="/tmp", DISABLE_AUTOUPDATER="1")
        run = subprocess.run(
            ["claude", "-p", "--model", model, "--tools", "", "--strict-mcp-config",
             "--no-session-persistence", "--output-format", "json", "--system-prompt", SYSTEM],
            input=prompt, capture_output=True, text=True, timeout=timeout, env=env, cwd="/tmp")
        out = json.loads(run.stdout or "{}")
        if run.returncode != 0 or out.get("is_error") or "result" not in out:
            raise RuntimeError(str(out.get("result") or run.stderr)[:200])
        return out["result"]
    return generate


def _clean(text):
    t = (text or "").strip()
    t = no_dashes(t).replace("\u2013", "-")
    # tira marcacao markdown sem estragar "C#" nem nomes com "_"
    t = re.sub(r"\*+|`+|__+|(?m:^\s*#+\s*)", "", t)
    t = t.split("\n\n")[0]
    t = re.sub(r"\s+", " ", t).strip().strip('"\u201c\u201d')
    return t


def _complete_sentences(t):
    """Se o modelo parar a meio: fica so com as frases acabadas."""
    ends = [m.end() for m in re.finditer(r"[.!?\u2026][\"\u201d\u00bb)]?(?=\s|$)", t)]
    return t[:ends[-1]] if ends else ""


def _whole_input(text, limit=900):
    """Texto cortado a meio de uma frase faz o modelo "acabar" a frase a inventar."""
    t = re.sub(r"\s*\[(\.\.\.|\u2026)\]\s*$", "...", clip(text, limit))
    if t.endswith(("...", "\u2026")):
        return _complete_sentences(t.rstrip(".\u2026 ")) or t
    return t


class Writer:
    """Escreve texto curto com o modelo. Nunca levanta: se o modelo falhar,
    demorar demais ou o orcamento de tempo acabar, devolve o fallback."""

    def __init__(self, generate, budget_seconds=1200):
        self.generate = generate
        self.budget = budget_seconds
        self.start = time.monotonic()
        self.failures = 0
        self.calls = 0
        self.fallbacks = 0

    def _ask(self, prompt, max_tokens, fallback, max_chars, sentences=True):
        if self.generate is None or self.failures >= 3 or time.monotonic() - self.start > self.budget:
            self.fallbacks += 1
            return fallback
        try:
            self.calls += 1
            out = _clean(self.generate(prompt, max_tokens))
        except Exception as e:
            self.failures += 1
            log(f"llm falhou ({self.failures}/3): {type(e).__name__}: {e}")
            self.fallbacks += 1
            return fallback
        self.failures = 0
        if sentences:
            out = _complete_sentences(out)
        if not out or len(out) > max_chars:
            self.fallbacks += 1
            return fallback
        return out

    def summarize(self, title, text):
        text = (text or "").strip()
        fallback = clip(text, 240) if text else ""
        if not text:
            return fallback
        prompt = (
            f"Notícia em inglês.\nTítulo: {title}\nTexto: {_whole_input(text)}\n\n"
            "Diz em português de Portugal o que aconteceu, em 1 ou 2 frases curtas. "
            "Responde apenas com o resumo."
        )
        return self._ask(prompt, 110, fallback, 420)

    def translate(self, title, text):
        """Titulo e resumo em portugues de uma noticia em ingles. Se falhar, ficam os originais."""
        text = (text or "").strip()
        fallback = (title, clip(text, 240) if text else "")
        prompt = (
            f"Notícia em inglês.\nTítulo: {title}\nTexto: {_whole_input(text) or '(sem texto)'}\n\n"
            "Responde em português de Portugal com exatamente duas linhas e mais nada. "
            "Primeira linha: o título traduzido. "
            "Segunda linha: o que aconteceu, em 1 ou 2 frases curtas. Se não houver texto, repete o título."
        )
        for _ in range(2):  # uma segunda tentativa quando a resposta vem mal formada
            if self.generate is None or self.failures >= 3 or time.monotonic() - self.start > self.budget:
                break
            try:
                self.calls += 1
                raw = self.generate(prompt, 180)
            except Exception as e:
                self.failures += 1
                log(f"llm falhou ({self.failures}/3): {type(e).__name__}: {e}")
                break
            self.failures = 0
            lines = [_clean(re.sub(r"(?i)^\W*(título|resumo)\W*:", "", line))
                     for line in (raw or "").splitlines() if line.strip()]
            if len(lines) >= 2:
                head, body = lines[0].rstrip("."), _complete_sentences(" ".join(lines[1:]))
                if head and len(head) <= 200 and body and len(body) <= 500:
                    return head, body if text else ""
        self.fallbacks += 1
        return fallback

    def pick(self, instruction, titles, count):
        """Indices (a partir de 0) das noticias escolhidas. Lista vazia se o modelo falhar."""
        if self.generate is None or self.failures >= 3 or time.monotonic() - self.start > self.budget:
            return []
        prompt = (f"{instruction}\n\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(titles, 1)) +
                  f"\n\nResponde apenas com até {count} números separados por vírgulas, do mais importante "
                  "para o menos.")
        try:
            self.calls += 1
            raw = self.generate(prompt, 40)
        except Exception as e:
            self.failures += 1
            self.fallbacks += 1
            log(f"llm falhou ({self.failures}/3): {type(e).__name__}: {e}")
            return []
        self.failures = 0
        chosen = []
        if re.fullmatch(r"[\d\s,.;]+", (raw or "").strip()):
            for n in map(int, re.findall(r"\d+", raw)):
                if 1 <= n <= len(titles) and n - 1 not in chosen:
                    chosen.append(n - 1)
        if not chosen:
            self.fallbacks += 1
        return chosen[:count]

    def paragraph(self, instruction, facts, fallback, max_tokens=140):
        prompt = f"{instruction}\n\nFactos:\n" + "\n".join(f"- {f}" for f in facts)
        return self._ask(prompt, max_tokens, fallback, 600)
