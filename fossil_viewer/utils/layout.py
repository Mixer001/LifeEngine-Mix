import networkx as __nx

def dfs_by_birth(G: __nx.DiGraph, source):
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
    
def layout_tree(G: __nx.DiGraph, origin):
    placer = BranchPlacer()
    for node in dfs_by_birth(G, origin):
        y_from = G.nodes[node]["birth_t"]
        y_to = G.nodes[node]["last_t"]
        G.nodes[node]["x_pos"] = placer.place_branch(y_from, y_to) - 1