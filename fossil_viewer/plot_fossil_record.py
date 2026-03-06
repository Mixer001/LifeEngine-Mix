from tkinter import Tk
from tkinter.filedialog import askopenfilename
# pyautogui is unused, but importing it fixes wrong display resolution of the tkinter file dialog (at least on windows)
import pyautogui 

import networkx as nx
import matplotlib.pyplot as plt

# Basic plotter for TLE fossil record files by https://github.com/Mixer001

#----------------------
log = False
#----------------------

class MiniStream:
    "A wrapper adding a file-like `read` operation to a `bytes` object"
    def __init__(self, data: bytes):
        self.__bytes = data
        self.__offset = 0
        self.__len = len(data)

    def __next__(self):
        if self.is_end():
            raise StopIteration
        else:
            return self.read(1)
    
    def read(self, n: int = 1) -> bytes | None:
        if self.is_end():
            return None
        if self.__offset + n <= self.__len:
            self.__offset += n
            return self.__bytes[self.__offset-n:self.__offset]
        else:
            self.__offset = self.__len
            return self.__bytes[self.__offset:]
        
    def is_end(self):
        return self.__offset == self.__len
    
    def __bool__(self):
        return not self.is_end()
        
def bytesToInt(b: bytes) -> int:
    "Concatenate bytes into an `int`"
    out = 0
    mul = 1
    for x in reversed(b):
        out += x*mul
        mul *= 256
    return out

Tk().withdraw()
filename = askopenfilename(defaultextension="fssl")

if not filename: exit()

# Read the file!
print("Reading data...")
tree_of_life = nx.DiGraph() 
# The code assumes the graph is a tree/forest. I don't know what happens if it is not.
# I also don't know what tomfoolery would need to have happened for it to have loops
with open(filename, "rb") as file:
    while True:
        # The fssl files consist of blocks
        # Each block begins with two bytes containing the size of the block (excluding these 2 bytes)
        init_bytes = MiniStream(file.read(2))
        # init_bytes empty when EOF is reached
        if not init_bytes:
            break

        n_bytes = bytesToInt(init_bytes.read(2)) # Number of bytes remaining in the block

        entry = MiniStream(file.read(n_bytes)) # Read the rest of the block

        entry_type = entry.read(1)[0] # First byte is the type: 0x01 = ancestry, 0x02 = anatomy

        len_species_name = entry.read(1)[0] # Length of species name in bytes
        species_name = entry.read(len_species_name).decode() # Read the species name encoded in utf-8

        if entry_type == 1:
            # Ancestry
            len_ancestor_name = bytesToInt(entry.read(1)) # Length of ancestor's name
            if len_ancestor_name:
                ancestor_name = entry.read(len_ancestor_name).decode() # Ancestor name in utf-8
            else:
                ancestor_name = ""
            # End of ancestry-type block
            tree_of_life.add_node(species_name, node_type="simple")
            if len_ancestor_name:
                tree_of_life.add_edge(ancestor_name, species_name)
            if log:
                print("Species {} originated from {}".format(
                    species_name, 
                    ancestor_name if ancestor_name else "<none>"
                ))

        elif entry_type == 2:
            # Anatomy (+ other details)
            birth_time = bytesToInt(entry.read(4)) # 32 bit birth tick
            death_time = bytesToInt(entry.read(4)) - 1 # 32 bit extinction tick (0 if not extinct, remap to -1)
            # Read anatomy data here
            # End of anatomy-type block
            tree_of_life.add_node(species_name, node_type="full", birth_t=birth_time, death_t=death_time)
            if log:
                print("Species {} lived from {} to {}".format(species_name, birth_time, death_time))

        else:
            raise RuntimeError("Unknown entry type: ", entry_type)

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
def dfs_by_birth(G: nx.DiGraph, source):
    """Generator iterating over the tree in a sorted-by-birth DFS order. Parents are 
    always before children, if two nodes have the same parent the younger one (born 
    later in the simulation) is traversed first.
    Simplified version of an algorithm from https://gist.github.com/hagberg/3751844."""
    sort_key = lambda n: G.nodes[n]["birth_t"]
    stack =  [iter(sorted(G.successors(source), key=sort_key, reverse=True))]
    yield source
    while stack:
        children = stack[-1]
        try:
            child = next(children)
            stack.append(iter(sorted(G.successors(child), key=sort_key, reverse=True)))
            yield child
        except StopIteration:
            stack.pop()

class BranchPlacer:
    def __init__(self):
        self.__values = [(0, 0)]

    def place_branch(self, y_from, y_to) -> int:
        """Calculate the `x` position of a branch (species) on a plot, 
        avoiding collisions with already placed branches. The arguments 
        specify the tick range the branch is supposed to cover. Negative 
        numbers are treated like positive infinity."""
        def after(a, b) -> bool:
            "Check if `a` comes after `b`, treating negatives like positive infinity"
            if b < 0:
                return False
            elif a < 0:
                return True
            else:
                return a > b
            
        ind_b = 0
        ind_d = len(self.__values)
        new_x = self.__values[-1][1] + 1
        for i, (y, x) in enumerate(self.__values):
            if after(y_from, y):
                ind_b = i + 1
            if after(y, y_to):
                new_x = self.__values[i-1][1] + 1
                ind_d = i
                break
        self.__values.insert(ind_b, (y_from, new_x))
        for i in range(ind_d+1, len(self.__values)):
            if self.__values[i][1] <= new_x:
                ind_d = i
            else:
                break
        del self.__values[ind_b+1:ind_d+1]
        return new_x
    
placer = BranchPlacer()
for node in dfs_by_birth(tree_of_life, "<LUCA>"):
    y_from = tree_of_life.nodes[node]["birth_t"]
    y_to = tree_of_life.nodes[node]["last_t"]
    tree_of_life.nodes[node]["x_pos"] = placer.place_branch(y_from, y_to) - 1


# Get last event recorded in the timeline for plotting
# We know "the present" is some arbitrary time after that point
last_event = -1
for node, data in tree_of_life.nodes(data=True):
    last_event = max(last_event, data["last_t"], data["birth_t"])


# Draw the tree
for node, data in tree_of_life.nodes(data=True):
    y_from = data["birth_t"]
    y_to = data["death_t"] if data["death_t"] > 0 else last_event + 100
    y_extend = data["last_t"] if data["last_t"] > 0 else last_event + 100
    if node == "<LUCA>":
        plt.plot([0, 0], [y_from, y_extend], lw=0.5, color='k', ls='dotted')
    else:
        pred = next(tree_of_life.predecessors(node))
        plt.plot(
            [tree_of_life.nodes[pred]["x_pos"], data["x_pos"], data["x_pos"]],
            [y_from, y_from, y_to],
            lw=1.0, color='k'
        )
        if y_extend > y_to:
            plt.plot([data["x_pos"], data["x_pos"]], [y_to, y_extend], lw=0.5, color='k', ls='dotted')
plt.show()