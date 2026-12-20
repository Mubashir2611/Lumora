from graph.neo4j_client import get_session
import json, re

# Words to ignore when extracting keywords from question
STOPWORDS = {
    "what", "how", "does", "do", "is", "are", "the", "a", "an",
    "in", "of", "to", "and", "for", "use", "uses", "used",
    "between", "from", "with", "both", "its", "this", "that",
    "which", "why", "when", "where", "was", "were", "has",
    "have", "had", "their", "it", "be", "by", "on", "as",
    "compare", "difference", "explain", "describe", "tell"
}

def extract_keywords(question: str) -> list[str]:
    """
    Extracts meaningful keywords from the question.
    "How does BERT use self-attention?" →
    ["bert", "self-attention", "self", "attention"]
    """
    question_lower = question.lower()
    # Keep hyphenated terms as-is (self-attention, pre-training)
    tokens = re.findall(r'[a-z]+-[a-z]+|[a-z]+', question_lower)
    keywords = []
    for t in tokens:
        if t not in STOPWORDS and len(t) > 2:
            keywords.append(t)
            # Also add individual parts of hyphenated terms
            if '-' in t:
                keywords.extend([p for p in t.split('-') if len(p) > 2])
    return list(set(keywords))

def build_graph_for_question(question: str) -> str:
    """
    Main function called after every answer.
    Builds a graph showing only concepts relevant to the question.
    Falls back to full library graph if no concepts match.
    """
    keywords = extract_keywords(question)
    print(f"Graph keywords: {keywords}")
    if not keywords:
        return build_graph_for_all_papers()

    nodes, edges = [], []
    added_nodes, edge_set = set(), set()

    def add_node(nid, label, color, size, tooltip="", glow=False):
        if nid not in added_nodes:
            node = {
                "id": nid, "label": label[:22], "title": tooltip or label,
                "color": {"background": color, "border": "#ffffff",
                          "highlight": {"background": "#ffffff", "border": color}},
                "size": size, "shape": "dot",
                "font": {"color": "#e0e0e0", "size": 12},
                "borderWidth": 3 if glow else 2,
                "borderWidthSelected": 4
            }
            # Glow effect for matched concept nodes — bright white border
            if glow:
                node["color"]["border"] = "#FFD700" # gold border = question match
                node["font"]["size"] = 13
            nodes.append(node)
            added_nodes.add(nid)

    def add_edge(src, dst, label, color):
        key = f"{src}|{dst}|{label}"
        if key not in edge_set:
            edges.append({"from": src, "to": dst, "label": label,
                          "color": {"color": color, "opacity": 0.75},
                          "arrows": "to",
                          "font": {"color": "#888888", "size": 9},
                          "smooth": {"type": "continuous"}})
            edge_set.add(key)

    try:
        with get_session() as session:

            # Step 1: Find concepts that match the question keywords
            concept_result = session.run("""
                MATCH (c:Concept)
                WHERE any(kw IN $keywords WHERE
                    toLower(c.name) CONTAINS kw OR kw CONTAINS toLower(c.name))
                RETURN c.name AS concept
            """, keywords=keywords)
            matched_concepts = [r["concept"] for r in concept_result if r["concept"]]
            print(f"Matched concepts: {matched_concepts}")

            # If no concepts matched, fall back to full graph
            if not matched_concepts:
                print("No concept matches — showing full graph")
                return build_graph_for_all_papers()

            # Step 2: Get papers + their authors that cover those concepts
            paper_result = session.run("""
                MATCH (p:Paper)-[:COVERS]->(c:Concept)
                WHERE c.name IN $concepts
                OPTIONAL MATCH (p)-[:WRITTEN_BY]->(a:Author)
                RETURN DISTINCT p.paper_id AS pid, p.title AS ptitle,
                       collect(DISTINCT a.name) AS authors
            """, concepts=matched_concepts)

            for row in paper_result:
                pid = row["pid"]
                ptitle = row["ptitle"] or "Paper"
                if not pid: continue
                add_node(pid, ptitle, "#D85A30", 32, ptitle)
                for a in row["authors"]:
                    if a:
                        add_node(a, a, "#378ADD", 14)
                        add_edge(pid, a, "author", "#378ADD")

            # Step 3: Add matched concept nodes (with gold glow)
            for concept in matched_concepts:
                add_node(concept, concept, "#1D9E75", 22,
                          f"Matched concept: {concept}", glow=True)

            # Step 4: Add edges from papers to matched concepts
            edge_result = session.run("""
                MATCH (p:Paper)-[:COVERS]->(c:Concept)
                WHERE c.name IN $concepts
                RETURN p.paper_id AS pid, c.name AS concept
            """, concepts=matched_concepts)
            for r in edge_result:
                if r["pid"] in added_nodes and r["concept"] in added_nodes:
                    add_edge(r["pid"], r["concept"], "covers", "#FFD700")

            # Draw gold edge between papers sharing matched concepts
            shared_result = session.run("""
                MATCH (p1:Paper)-[:COVERS]->(c:Concept)<-[:COVERS]-(p2:Paper)
                WHERE p1.paper_id < p2.paper_id
                AND c.name IN $concepts
                RETURN DISTINCT p1.paper_id AS pid1, p2.paper_id AS pid2,
                       collect(DISTINCT c.name)[0] AS shared_concept
            """, concepts=matched_concepts)
            for r in shared_result:
                if r["pid1"] in added_nodes and r["pid2"] in added_nodes:
                    add_edge(r["pid1"], r["pid2"],
                            f"related: {r['shared_concept'][:15]}",
                            "#FFD700")        

    except Exception as e:
        print(f"Graph error: {e}")
        return ""

    if not nodes:
        return build_graph_for_all_papers()

    return _render_html(nodes, edges)

def build_graph_for_all_papers() -> str:
    """Full library graph — used by Graph page."""
    return _build_graph(paper_ids=None)

def _build_graph(paper_ids=None) -> str:
    nodes, edges = [], []
    added_nodes, edge_set = set(), set()

    def add_node(nid, label, color, size, tooltip=""):
        if nid not in added_nodes:
            nodes.append({"id": nid, "label": label[:22],
                "title": tooltip or label, "shape": "dot",
                "color": {"background": color, "border": "#ffffff"},
                "size": size, "font": {"color": "#e0e0e0", "size": 12},
                "borderWidth": 2})
            added_nodes.add(nid)

    def add_edge(src, dst, label, color):
        key = f"{src}|{dst}|{label}"
        if key not in edge_set:
            edges.append({"from": src, "to": dst, "label": label,
                "color": {"color": color, "opacity": 0.7},
                "arrows": "to",
                "font": {"color": "#888888", "size": 9},
                "smooth": {"type": "continuous"}})
            edge_set.add(key)

    try:
        with get_session() as session:
            if paper_ids:
                q = "MATCH (p:Paper) WHERE p.paper_id IN $ids"
                r = session.run(q + " OPTIONAL MATCH (p)-[:WRITTEN_BY]->(a:Author) OPTIONAL MATCH (p)-[:COVERS]->(c:Concept) RETURN p.paper_id AS pid, p.title AS ptitle, collect(DISTINCT a.name) AS authors, collect(DISTINCT c.name) AS concepts", ids=paper_ids)
            else:
                r = session.run("MATCH (p:Paper) OPTIONAL MATCH (p)-[:WRITTEN_BY]->(a:Author) OPTIONAL MATCH (p)-[:COVERS]->(c:Concept) RETURN p.paper_id AS pid, p.title AS ptitle, collect(DISTINCT a.name) AS authors, collect(DISTINCT c.name) AS concepts")
            for row in r:
                pid = row["pid"]; ptitle = row["ptitle"] or "Paper"
                if not pid: continue
                add_node(pid, ptitle, "#D85A30", 32, ptitle)
                for a in row["authors"]:
                    if a: add_node(a, a, "#378ADD", 14); add_edge(pid, a, "author", "#378ADD")
                for c in row["concepts"]:
                    if c: add_node(c, c, "#1D9E75", 18); add_edge(pid, c, "covers", "#1D9E75")

            # Draw direct gold edge between papers that share concepts
            shared_result = session.run("""
                MATCH (p1:Paper)-[:COVERS]->(c:Concept)<-[:COVERS]-(p2:Paper)
                WHERE p1.paper_id < p2.paper_id
                RETURN DISTINCT p1.paper_id AS pid1, p2.paper_id AS pid2,
                       collect(DISTINCT c.name)[0] AS shared_concept
            """)
            for r in shared_result:
                if r["pid1"] in added_nodes and r["pid2"] in added_nodes:
                    add_edge(r["pid1"], r["pid2"],
                            f"related: {r['shared_concept'][:15]}",
                            "#FFD700")        
    except Exception as e:
        print(f"Graph error: {e}"); return ""
    return _render_html(nodes, edges)

def _render_html(nodes, edges) -> str:
    if not nodes: return ""
    return f"""
<html><head>
<script src="https://cdnjs.cloudflare.com/ajax/libs/vis/4.21.0/vis.min.js"></script>
<link href="https://cdnjs.cloudflare.com/ajax/libs/vis/4.21.0/vis.min.css" rel="stylesheet"/>
<style>body{{margin:0;background:#1a1a2e;overflow:hidden}}#g{{width:100%;height:490px}}</style>
</head><body><div id="g"></div>
<script>
var N=new vis.DataSet({json.dumps(nodes)});
var E=new vis.DataSet({json.dumps(edges)});
new vis.Network(document.getElementById('g'),{{nodes:N,edges:E}},{{
 physics:{{solver:'forceAtlas2Based',
  forceAtlas2Based:{{gravitationalConstant:-80,springLength:140,springConstant:0.04}},
  stabilization:{{iterations:200}}}},
 nodes:{{shape:'dot',scaling:{{min:12,max:38}}}},
 edges:{{smooth:{{type:'continuous'}},width:1.5}},
 interaction:{{hover:true,tooltipDelay:80,navigationButtons:true}}
}});
</script></body></html>"""