"""Neo4j connection helpers for the drug shortage graph."""
import os
from dotenv import load_dotenv
from neo4j import GraphDatabase

load_dotenv()

def get_driver():
    return GraphDatabase.driver(
        os.getenv("NEO4J_URI"),
        auth=(os.getenv("NEO4J_USER"), os.getenv("NEO4J_PASSWORD")),
    )

if __name__ == "__main__":
    with get_driver() as driver:
        driver.verify_connectivity()
        records, _, _ = driver.execute_query("RETURN gds.version() AS v")
        print("Connected. GDS version:", records[0]["v"])
