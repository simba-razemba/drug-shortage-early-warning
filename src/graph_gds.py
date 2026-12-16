"""Graph Data Science on the loaded graph: supply degree and supplier-similarity communities.

Usage (after python -m src.graph_load):  python -m src.graph_gds
"""
from src.graph import get_driver

GDS_STATEMENTS = [
    # Shared-supply graph: weighted degree = how tied up a drug is with others' suppliers
    "CALL gds.graph.drop('inj_shared', false) YIELD graphName RETURN graphName",
    """MATCH (d:DrugGroup {form: 'injection'})<-[:IN_GROUP]-(:Product)-[:LABELED_BY]->(:Labeler)-[:PART_OF]->(c:Company)
       WITH DISTINCT d, c
       WITH c, collect(d) AS ds
       UNWIND ds AS d1
       UNWIND ds AS d2
       WITH d1, d2, c WHERE elementId(d1) < elementId(d2)
       WITH d1, d2, count(c) AS shared
       WITH gds.graph.project('inj_shared', d1, d2, {relationshipProperties: {shared: shared}},
                              {undirectedRelationshipTypes: ['*']}) AS g
       RETURN g.nodeCount AS nodes, g.relationshipCount AS links""",
    """CALL gds.degree.write('inj_shared', {relationshipWeightProperty: 'shared', writeProperty: 'supply_degree'})
       YIELD nodePropertiesWritten RETURN nodePropertiesWritten""",

    # Supplier-similarity clusters: Jaccard similarity, then Louvain
    "CALL gds.graph.drop('inj_bip', false) YIELD graphName RETURN graphName",
    """MATCH (d:DrugGroup {form: 'injection'})<-[:IN_GROUP]-(:Product)-[:LABELED_BY]->(:Labeler)-[:PART_OF]->(c:Company)
       WITH DISTINCT d, c
       WITH gds.graph.project('inj_bip', d, c,
              {sourceNodeLabels: labels(d), targetNodeLabels: labels(c), relationshipType: 'MADE_BY'}) AS g
       RETURN g.nodeCount AS nodes, g.relationshipCount AS links""",
    """CALL gds.nodeSimilarity.mutate('inj_bip', {topK: 10, similarityCutoff: 0.2,
         mutateRelationshipType: 'SIMILAR', mutateProperty: 'score'})
       YIELD relationshipsWritten RETURN relationshipsWritten""",
    """CALL gds.louvain.write('inj_bip', {nodeLabels: ['DrugGroup'], relationshipTypes: ['SIMILAR'],
         relationshipWeightProperty: 'score', writeProperty: 'supply_community', concurrency: 1})
       YIELD communityCount, modularity RETURN communityCount, round(modularity, 3) AS modularity""",
]


def run_gds():
    with get_driver() as driver:
        for stmt in GDS_STATEMENTS:
            records, _, _ = driver.execute_query(stmt)
            label = " ".join(stmt.split()[:2])[:40]
            result = dict(records[0]) if records else "no rows (nothing to drop)"
            print(f"  {label:42} {result}")


if __name__ == "__main__":
    run_gds()
