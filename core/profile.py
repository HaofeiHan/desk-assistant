"""The editable 'what I know about you' file: one markdown bullet per line.

Only lines the user explicitly confirms are ever written here.
"""
from pathlib import Path


class Profile:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.write_text("# About you\n\n", encoding="utf-8")

    def lines(self):
        out = []
        for raw in self.path.read_text(encoding="utf-8").splitlines():
            s = raw.strip()
            if s.startswith("- "):
                out.append(s[2:].strip())
        return out

    def _write(self, lines):
        body = "# About you\n\n" + "".join(f"- {x}\n" for x in lines)
        self.path.write_text(body, encoding="utf-8")

    def add(self, text):
        text = " ".join(text.split())[:200]
        if not text:
            return self.lines()
        ls = self.lines()
        if text not in ls:
            ls.append(text)
            self._write(ls)
        return ls

    def update(self, idx, text):
        ls = self.lines()
        text = " ".join(text.split())[:200]
        if 0 <= idx < len(ls) and text:
            ls[idx] = text
            self._write(ls)
        return ls

    def delete(self, idx):
        ls = self.lines()
        if 0 <= idx < len(ls):
            ls.pop(idx)
            self._write(ls)
        return ls

    def clear(self):
        self._write([])
        return []
