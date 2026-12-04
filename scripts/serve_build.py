"""Serve an explicitly selected first-party build; block symlinks and dotfiles."""
import argparse
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit


class BuildHandler(SimpleHTTPRequestHandler):
    def do_HEAD(self):
        relative = unquote(urlsplit(self.path).path).lstrip("/")
        root = Path(self.directory).resolve()
        target = root / relative
        if any(x.startswith(".") or x == ".." for x in Path(relative).parts) or not target.resolve().is_relative_to(root) or target.is_symlink():
            self.send_error(403); return
        return super().do_HEAD()

    def do_GET(self):
        relative = unquote(urlsplit(self.path).path).lstrip("/")
        root = Path(self.directory).resolve()
        target = root / relative
        if any(x.startswith(".") or x == ".." for x in Path(relative).parts) or not target.resolve().is_relative_to(root):
            self.send_error(403); return
        for parent in [target, *target.parents]:
            if parent == root:
                break
            if parent.is_symlink():
                self.send_error(403); return
        # Unity compressed payloads are served with their actual encoding.
        return super().do_GET()

    def end_headers(self):
        if self.path.split("?")[0].endswith(".br"):
            self.send_header("Content-Encoding", "br")
        elif self.path.split("?")[0].endswith(".gz"):
            self.send_header("Content-Encoding", "gzip")
        super().end_headers()

    def guess_type(self, path):
        p = str(path)
        if p.endswith((".br", ".gz")):
            p = p.rsplit(".", 1)[0]
        if p.endswith(".wasm"):
            return "application/wasm"
        if p.endswith(".js"):
            return "application/javascript"
        return super().guess_type(p)

    def list_directory(self, path):
        self.send_error(403, "Directory listing disabled")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(); parser.add_argument("directory"); parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    root = Path(args.directory).resolve()
    if not root.is_dir():
        parser.error("Build directory does not exist")
    server = ThreadingHTTPServer(("127.0.0.1", args.port), functools.partial(BuildHandler, directory=str(root)))
    print(f"First-party build at http://127.0.0.1:{args.port}/", flush=True)
    server.serve_forever()
