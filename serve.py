"""
serve.py — preview your generated demo sites at http://localhost:8000

A file:// path works for a quick look, but a real local server behaves exactly
like the hosted version (relative links, fetches, etc.) and gives you a clean
URL to glance at while you're on a call.

Usage:
    python serve.py                 # list sites, serve them, open the index
    python serve.py "ballwin"       # serve + open the site whose folder matches
    python serve.py --port 9000     # use a different port

Stop the server with Ctrl+C.
"""

from __future__ import annotations

import os
import argparse
import functools
import webbrowser
import http.server
import socketserver

from config import OUTPUT_DIR

SITES_DIR = os.path.join(OUTPUT_DIR, "sites")


def list_sites() -> list[str]:
    """Folder names under output/sites that contain an index.html."""
    if not os.path.isdir(SITES_DIR):
        return []
    sites = []
    for name in sorted(os.listdir(SITES_DIR)):
        if os.path.isfile(os.path.join(SITES_DIR, name, "index.html")):
            sites.append(name)
    return sites


def pick_site(sites: list[str], needle: str) -> str | None:
    """Return the one site folder matching needle (case-insensitive substring)."""
    matches = [s for s in sites if needle.lower() in s.lower()]
    if not matches:
        print(f'No site matches "{needle}". Available sites:')
        for s in sites:
            print(f"  - {s}")
        return None
    if len(matches) > 1:
        print(f'"{needle}" matches several sites; using the first:')
        for s in matches:
            print(f"  - {s}")
    return matches[0]


def main() -> None:
    ap = argparse.ArgumentParser(description="Preview generated demo sites locally")
    ap.add_argument("site", nargs="?", default=None,
                    help="Name (or part of it) of the site folder to open")
    ap.add_argument("--port", type=int, default=8000, help="Port to serve on (default 8000)")
    args = ap.parse_args()

    sites = list_sites()
    if not sites:
        print(f"No sites found in {SITES_DIR}. Build one first, e.g.:")
        print('  python run_pipeline.py --top 1')
        return

    # Decide which URL to open in the browser.
    if args.site:
        chosen = pick_site(sites, args.site)
        if chosen is None:
            return
        open_path = f"/{chosen}/index.html"
    elif len(sites) == 1:
        open_path = f"/{sites[0]}/index.html"
    else:
        open_path = "/"  # directory listing of all sites

    url = f"http://localhost:{args.port}{open_path}"

    # Serve the sites directory specifically, so URLs are /<folder>/index.html.
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITES_DIR)
    try:
        with socketserver.TCPServer(("", args.port), handler) as httpd:
            print(f"Serving {SITES_DIR} at http://localhost:{args.port}")
            print(f"Opening {url}")
            print("Press Ctrl+C to stop.")
            webbrowser.open(url)
            httpd.serve_forever()
    except OSError as e:
        print(f"! Could not start server on port {args.port}: {e}")
        print(f"  Another server may already be running there — try: python serve.py --port {args.port + 1}")
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
