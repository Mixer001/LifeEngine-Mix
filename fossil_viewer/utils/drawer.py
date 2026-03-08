import networkx as __nx

class TreeStyle:
    def __init__(
        self,
        line_width,
        line_spacing,
        line_color = "#000",
        text_color = "#fff"
    ):
        self.line_w = line_width
        self.line_s = line_spacing
        self.line_c = line_color
        self.text_c = text_color

class SVGConstructor:
    def __init__(self, width: float, height: float, **attributes):
        self._content = f'<svg{self.__parse_attributes(attributes)} width="{width}" height="{height}" xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">\n'
        # self._content = f'<svg{self.__parse_attributes(attributes)} width="{width}" height="{height}" viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">'
        self._ends = ['</svg>']
        self._done = False
    
    @property
    def is_done(self):
        return self._done

    def __parse_attributes(self, attributes):
        attrs = []
        for prop, val in attributes.items():
            attrs.append(f' {prop.replace("_", "-")}="{val}"')
        return ''.join(attrs)

    def open_group(self, **attributes) -> bool:
        if self._done:
            return False
        self._content += f'<g{self.__parse_attributes(attributes)}>\n'
        self._ends.append('</g>')
        return True
    
    def close_element(self) -> bool:
        try:
            self._content += self._ends.pop()
            if not self._ends:
                self._done = True
            return True
        except IndexError:
            return False
        
    def draw_branch(self, x1: float, x2: float, y1: float, y2: float, **attributes):
        if not self._done:
            self._content += f'<path d="M{x1} {y1}H{x2}V{y2}"{self.__parse_attributes(attributes)}/>\n'
            return True
        return False

    def draw_text(self, x: float, y: float, text: str, **attributes):
        if not self._done:
            self._content += f'<text x="{x}" y="{y}"{self.__parse_attributes(attributes)}>{text}</text>\n'
            return True
        return False
    
    def draw_vline(self, x: float, y1: float, y2: float, **attributes):
        if not self._done:
            self._content += f'<line x1="{x}" x2="{x}" y1="{y1}" y2="{y2}"{self.__parse_attributes(attributes)}/>\n'
            return True
        return False

    def finalise(self) -> str:
        while not self._done:
            self.close_element()
        return self._content

def tree_to_svg(G: __nx.DiGraph, luca: str, t_scale: float, style: TreeStyle, click_callback: str = None) -> str:
    # Calculate bounds and constants
    last_event_t = 0
    max_x = 0
    for node, data in G.nodes(data=True):
        last_event_t = max(last_event_t, data["last_t"], data["birth_t"])
        max_x = max(max_x, data["x_pos"])
    max_y = (last_event_t + 100) / t_scale
    x_mult = style.line_w + style.line_s

    svg = SVGConstructor(max_x*x_mult + style.line_w, max_y, id="tree-graph")
    svg.open_group(id="tree-branches", stroke=style.line_c, stroke_width=style.line_w, stroke_linejoin="round", fill="none")
    # Draw branches
    for node, data in G.nodes(data=True):
        y_from = data["birth_t"] / t_scale
        y_to = data["death_t"] / t_scale if data["death_t"] >= 0 else max_y
        y_extend = data["last_t"] / t_scale if data["last_t"] >= 0 else max_y
        if node != luca:
            parent = next(G.predecessors(node))
            svg.draw_branch(
                G.nodes[parent]["x_pos"]*x_mult - style.line_w*0.5,
                data["x_pos"]*x_mult,
                y_from, y_to,
            )
            if y_to < y_extend:
                svg.draw_vline(
                    data["x_pos"]*x_mult,
                    y_to, y_extend,
                    stroke_width=style.line_w / 2
                )
        else:
            svg.draw_vline(
                0,
                y_from, y_extend,
                stroke_width=style.line_w / 2,
            )
    svg.close_element()

    # Draw names
    svg.open_group(id="tree-labels", transform="rotate(90)", fill=style.text_c, stroke="none", font_size=style.line_w*0.6, font_family="sans-serif", font_weight="bold", text_anchor="end", dominant_baseline="middle")
    for node, data in G.nodes(data=True):
        y_to = data["death_t"] / t_scale if data["death_t"] >= 0 else max_y
        if node != luca:
            if click_callback:
                svg.draw_text(
                    y_to-style.line_w*0.25, 
                    -data["x_pos"]*x_mult, 
                    node, 
                    onclick=f"{click_callback}('{node}')"
                )
            else:
                svg.draw_text(
                    y_to-style.line_w*0.25, 
                    -data["x_pos"]*x_mult, 
                    node
                )
    return svg.finalise()