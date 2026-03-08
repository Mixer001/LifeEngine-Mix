import networkx as __nx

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

def read_fssl(path: str, log: bool = False) -> __nx.DiGraph:
    tree_of_life = __nx.DiGraph() 
    # The code assumes the graph is a tree/forest. I don't know what happens if it is not.
    # I also don't know what tomfoolery would need to have happened for it to have loops
    with open(path, "rb") as file:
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
                if species_name not in tree_of_life.nodes:
                    tree_of_life.add_node(species_name, node_type="simple")
                if len_ancestor_name:
                    if ancestor_name not in tree_of_life.nodes:
                        tree_of_life.add_node(ancestor_name, node_type="simple")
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
                
                anatomy = []
                while True:
                    cell_data = entry.read(3)
                    if not cell_data: break
                    anatomy.append({
                        "r": cell_data[0] if cell_data[0] < 128 else cell_data[0]-256,
                        "c": cell_data[1] if cell_data[1] < 128 else cell_data[1]-256,
                        "type": cell_data[2]
                    })
                # End of anatomy-type block
                tree_of_life.add_node(species_name, node_type="full", birth_t=birth_time, death_t=death_time, anatomy=anatomy)

                if log:
                    print("Species {} lived from {} to {}".format(species_name, birth_time, death_time))

            else:
                raise RuntimeError("Unknown entry type: ", entry_type)
    return tree_of_life