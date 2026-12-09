"""
Chapter 7 — Memory — Example 1
The Agentic AI Bible (Revised & Expanded Edition 2026)
Companion repository: github.com/agentic-ai-bible/code

Setup:
    pip install -r requirements.txt
    export ANTHROPIC_API_KEY=your_key_here

Run:
    python ch07_01_query_competitors.py
"""

# download from neo4j.com/download, user=neo4j, password=panagiotis1, database=pnz

from neo4j import GraphDatabase


"""
SEED = ""
CREATE (nvidia:Company {name: 'Nvidia', sector: 'Semiconductors'})
CREATE (amd:Company {name: 'AMD', sector: 'Semiconductors'})
CREATE (intel:Company {name: 'Intel', sector: 'Semiconductors'})
CREATE (nvidia)-[:COMPETES_WITH]->(amd)
CREATE (nvidia)-[:COMPETES_WITH]->(intel)
CREATE (amd)-[:COMPETES_WITH]->(intel)
""

with driver.session() as session:
    session.run(SEED)
"""
   
driver = GraphDatabase.driver("bolt://localhost:7687", auth=("neo4j", "panagiotis1")) 
#driver.verify_connectivity()

def query_competitors(company_name: str) -> list[dict]:
    """Retrieve companies with a direct COMPETES_WITH relationship."""
    with driver.session() as session:
        result = session.run(
            "MATCH (c:Company {name: $name})-[:COMPETES_WITH]-(competitor:Company) "
            "RETURN competitor.name AS name, competitor.sector AS sector "
            "ORDER BY competitor.name",
            name=company_name,
        )
        return [dict(record) for record in result]

def query_shared_board_members(company_a: str, company_b: str) -> list[dict]:
    """Find executives who sit on the boards of both companies."""
    with driver.session() as session:
        result = session.run(
            "MATCH (a:Company {name: $a})<-[:BOARD_MEMBER_OF]-(p:Person)"
            "-[:BOARD_MEMBER_OF]->(b:Company {name: $b}) "
            "RETURN p.name AS person, p.title AS title",
            a=company_a, b=company_b,
        )
        return [dict(record) for record in result]

if __name__ == '__main__':
    import os
    if not os.getenv('ANTHROPIC_API_KEY'):
        print('Set ANTHROPIC_API_KEY env var to run this example.')
        print('  export ANTHROPIC_API_KEY=your_key_here')
    else:
        result = query_competitors('Nvidia')
        print(result)