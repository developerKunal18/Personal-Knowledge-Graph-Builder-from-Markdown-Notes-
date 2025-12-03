#!/usr/bin/env python3
"""
Personal Knowledge Graph Builder from Markdown (Day 51)
Usage:
    python kg_from_md.py /path/to/markdown_folder output.html
"""
import os
import re
import sys
import json
from pathlib import Path
from collections import Counter, defaultdict
from bs4 import BeautifulSoup
import markdown
import networkx as nx

# optional visualization
try:
    from pyvis.network import Network
    PYVIS = True
except Exception:
    PYVIS = False

LINK_RE = re.compile(r'\[([^\]]+)\]\(([^)]+)\)')     # [text](file.md)
WIKILINK_RE = re.compile(r'\[\[([^\]]+)\]\]')        # [[Note Title]]

def read_md(path: Path) -> str:
    return path.read_text(encoding="utf-8")

def md_to_text(md: str) -> str:
    # convert to HTML and strip tags to get plain text
    html = markdown.markdown(md)
    soup = BeautifulSoup(html, "html.parser")
    return soup.get_text(separator=" ").strip()

def extract_title(md: str, filename: str) -> str:
    # Prefer first H1 or filename fallback
    for line in md.splitlines():
        if line.startswith("# "):
            return line.lstrip("# ").strip()
    # fallback to filename without ext
    return Path(filename).stem.replace("_", " ").replace("-", " ").title()

def find_links(md: str):
    links = []
    for m in LINK_RE.finditer(md):
        text, target = m.groups()
        links.append(target)
    for m in WIKILINK_RE.finditer(md):
        links.append(m.group(1))
    return links

def normalize_target(target: str):
    # strip anchors and query
    target = target.split("#")[0].split("?")[0]
    target = target.strip()
    # remove .md
    if target.lower().endswith(".md"):
        target = Path(target).stem
    return target

def build_graph(folder: Path):
    notes = {}
    for p in folder.rglob("*.md"):
        md = read_md(p)
        title = extract_title(md, p.name)
        text = md_to_text(md)
        links = [normalize_target(t) for t in find_links(md)]
        notes[Path(p).stem] = {"path": str(p.resolve()), "title": title, "text": text, "links": links}

    # build networkx graph
    G = nx.DiGraph()
    # add nodes
    for nid, meta in notes.items():
        G.add_node(nid, title=meta["title"], text=meta["text"], path=meta["path"])

    # add explicit link edges
    for nid, meta in notes.items():
        for tgt in meta["links"]:
            if tgt in notes:
                G.add_edge(nid, tgt, type="link")

    # optional: add inferred edges by top keyword overlap
    # compute top words per note
    wordsets = {}
    for nid, meta in notes.items():
        words = re.findall(r'\b[a-zA-Z]{4,}\b', meta["text"].lower())
        common = [w for w,_ in Counter(words).most_common(25)]
        wordsets[nid] = set(common)

    # connect nodes with overlap > threshold
    for a in notes:
        for b in notes:
            if a==b: continue
            overlap = len(wordsets[a] & wordsets[b])
            if overlap >= 3 and not G.has_edge(a,b):   # threshold tuning
                G.add_edge(a,b, type="inferred", weight=overlap)

    return G, notes

def export_csv(G: nx.DiGraph, nodes_out="nodes.csv", edges_out="edges.csv"):
    import csv
    with open(nodes_out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id","title","path"])
        for n,d in G.nodes(data=True):
            w.writerow([n, d.get("title",""), d.get("path","")])
    with open(edges_out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["source","target","type","weight"])
        for u,v,d in G.edges(data=True):
            w.writerow([u,v,d.get("type",""), d.get("weight",1)])

def visualize_pyvis(G: nx.DiGraph, notes: dict, out_html="graph.html"):
    if not PYVIS:
        print("pyvis not installed — skipping interactive HTML. Install pyvis to enable.")
        return
    try:
        net = Network(height="1000px", width="100%", notebook=False, bgcolor="#111", font_color="white", directed=True)
        net.force_atlas_2based()
        for n,d in G.nodes(data=True):
            title = d.get("title","")
            text = d.get("text","")
            path = d.get("path","")
            label = title if title else n
            # short label and longer tooltip
            net.add_node(n, label=label, title=f"<b>{label}</b><br/>{text[:400]}<br/><i>{path}</i>", shape="dot", size=15)
        for u,v,d in G.edges(data=True):
            color = "orange" if d.get("type")=="inferred" else "lightblue"
            width = 1 + int(d.get("weight",1))
            net.add_edge(u, v, color=color, width=width)
        net.show(out_html)
        print(f"Interactive graph saved to {out_html}")
    except Exception as e:
        print(f"Warning: PyVis visualization failed ({e}). CSV files still generated.")

def main():
    if len(sys.argv) < 3:
        print("Usage: python kg_from_md.py /path/to/notes out.html")
        return
    folder = Path(sys.argv[1])
    out_html = sys.argv[2]
    if not folder.exists():
        print("Folder not found:", folder)
        return
    G, notes = build_graph(folder)
    export_csv(G, nodes_out="nodes.csv", edges_out="edges.csv")
    visualize_pyvis(G, notes, out_html=out_html)
    print("Done. nodes.csv & edges.csv written, and HTML graph exported.")

if __name__ == "__main__":
    main()
