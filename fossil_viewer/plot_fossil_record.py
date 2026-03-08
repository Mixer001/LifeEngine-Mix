from tkinter import Tk
from tkinter.filedialog import askopenfilename, asksaveasfilename
# pyautogui is unused, but importing it fixes wrong display resolution of the tkinter file dialog (at least on windows)
import pyautogui 

import networkx as nx

from utils import drawer, layout, fssl_reader
import json
import re
import os.path

# Basic plotter for TLE fossil record files by https://github.com/Mixer001

Tk().withdraw()
filename = askopenfilename(defaultextension="fssl", filetypes=[("Fossil record files", "*.fssl")])

if not filename: exit()

# Read the file!
print("Reading data...")
tree_of_life = fssl_reader.read_fssl(filename, False)

# Log some basic info
n_connected_components = nx.algorithms.number_connected_components(tree_of_life.to_undirected(as_view=True))
print(
"""
Tree of life data:
  Species: {}
  Connected components: {}
""".format(
    len(tree_of_life),
    n_connected_components
))

# Check if forest
try:
    assert tree_of_life.number_of_edges() - tree_of_life.number_of_nodes() + n_connected_components == 0
except AssertionError:
    print("Achievement unlocked: [HOW DID WE GET HERE?]\nHave loops in your phylogenetic graph")
    exit()

# Prune simple-only branches
# They are the biggest contribution to savefile size, but need to be included in case some major species are linked through them
def prune_simple(G: nx.DiGraph) -> nx.DiGraph:
    g = G.copy()
    for node, data in G.nodes(data=True):
        if data["node_type"] == "simple":
            for p in g.predecessors(node):
                for s in g.successors(node):
                    g.add_edge(p, s)
            g.remove_node(node)
    return g

print("Pruning negligible branches...")
tree_of_life = prune_simple(tree_of_life)
print("Remaining {} species".format(len(tree_of_life)))


# Add hypothetical LUCA to connect possible forest into a tree
tree_of_life.add_node("<LUCA>", node_type="full", birth_t=0, death_t=0)
for n, in_deg in tree_of_life.in_degree:
    if n != "<LUCA>" and in_deg == 0:
        tree_of_life.add_edge("<LUCA>", n)


# Calculate time of the last tick each organism had impact on the world by having a notable descendant or being alive
def calc_last_impact(G: nx.DiGraph):
    "Adds a `last_t` attribute to each node in `G`."
    for node, data in G.nodes(data=True):
        data["last_t"] = data["death_t"]
        if data["last_t"] < 0:
            continue
        for child in G.successors(node):
            child_birth_t = G.nodes[child]["birth_t"]
            if child_birth_t > data["last_t"]:
                data["last_t"] = child_birth_t

calc_last_impact(tree_of_life)


# Layout calculations
layout.layout_tree(tree_of_life, "<LUCA>")


# Draw the tree
save_path = asksaveasfilename(defaultextension="html", filetypes=[("HTML files", "*.html")])
if not save_path: exit()
print("\nSaving...")
with open(save_path, "w") as fout:
    style = drawer.TreeStyle(
        line_width=5,
        line_spacing=2,
        text_color="#aaa"
    )
    svg_drawing = drawer.tree_to_svg(tree_of_life, "<LUCA>", 50, style, click_callback="showAnatomy")

    anatomy_dict = {species:anatomy for species, anatomy in tree_of_life.nodes(data="anatomy")}

    template: str
    with open(os.path.join(os.path.dirname(__file__), "template.html"), "r") as template_file:
        template = template_file.read()

    subs = {
        "<!--ANATOMY DICT-->": json.dumps(anatomy_dict),
        "<!--SVG-->": svg_drawing
    }
    def from_dict(dct):
        def lookup(match):
            key = match.group(0)
            return dct.get(key, f'<!--{key.upper()} NOT FOUND-->')
        return lookup
    fout.write(re.sub(r"<!--.*-->", from_dict(subs), template))
