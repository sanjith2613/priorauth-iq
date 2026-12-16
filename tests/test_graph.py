def test_graph_links(toolbox):
    g = toolbox.graph
    assert g.edges["request:PAR_0023", "request:PAR_0005"]["rel"] == "DUPLICATE_OF"
    assert g.edges["email:MSG_002", "doc:ADD_0010"]["rel"] == "MENTIONS"
    assert g.edges["request:PAR_0014", "criterion:POL_103.C1"]["rel"] == "FAILS"
    assert g.nodes["org:ORG_016"]["network"] == "out of network"


def test_neighbors_tool(toolbox):
    out = toolbox.graph_neighbors("MBR_00418")
    assert {"PAR_0005", "PAR_0023"} <= set(out["evidence_ids"])
