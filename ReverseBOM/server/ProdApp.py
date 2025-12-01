from fastapi import FastAPI, HTTPException
from pathlib import Path
import csv
from itertools import groupby
from operator import itemgetter
from typing import List
from appSchemas import BOMTree  
# --- FastAPI App Initialization ---
app = FastAPI(
    title="Product BOM API",
    description="This API provides endpoints to manage and retrieve Product BOM (Bill of Materials) data.",
    version="1.0.0"
)

def parse_bom_csv_to_tree(csv_path: Path) -> List[dict]:
    """
    Parses a BOM CSV file and converts it into a hierarchical tree structure.
    """
    try:
        with open(csv_path, mode='r', encoding='utf-8') as infile:
            reader = csv.DictReader(infile)
            
            if not reader.fieldnames:
                return [] 
            
            first_col_name = reader.fieldnames[0]
            data = list(reader)

    except FileNotFoundError:
        return []

    if not data:
        return []

    data.sort(key=itemgetter(first_col_name))
    result = []
    
    def to_bool(val: str) -> bool:
        return str(val).strip().lower() in {"x", "1", "true"}

    for final_pn, group in groupby(data, key=itemgetter(first_col_name)):
        tree = []
        stack = []
        id_counter = [0]

        def create_node(row: dict) -> dict:
            id_counter[0] += 1
            def none_if_empty(val): return val if val else None

            return {
                "id": f"{final_pn}-{id_counter[0]}",
                "finalPartNumber": final_pn,
                "level": int(row["Level"]),
                "componentNumber": none_if_empty(row.get("Component number")),
                "objectDescription": none_if_empty(row.get("Object description")),
                "componentQuantity": none_if_empty(row.get("Component quantity")),
                "componentUnit": none_if_empty(row.get("Component unit")),
                "phantomItem": to_bool(row.get("Phantom item", "")),
                "bulkMatItemMat": none_if_empty(row.get("Bulk Mat. (Item Mat)")),
                "assemblyIndicator": to_bool(row.get("Assembly indicator", "")),
                "netWeight": none_if_empty(row.get("Net Weight")),
                "weightUnit": none_if_empty(row.get("Weight Unit")),
                "priority": none_if_empty(row.get("Priority")),
                "alternativeItem": to_bool(row.get("Alternative item", "")),
                "usageProbability": none_if_empty(row.get("Usage probability")),
                "altItemGroup": none_if_empty(row.get("AltItemGroup")),
                "materialType": none_if_empty(row.get("materialType")),
                "isReman": False,
                "components": [],
                "_level": int(row["Level"])  # key for tree building
            }

        # Iterate through each row in the current group to build the tree.
        for row in group:
            node = create_node(row)
            level = node["_level"]

            while stack and stack[-1]["_level"] >= level:
                stack.pop()

            if stack:
                stack[-1]["components"].append(node)
            else:
                tree.append(node)

            stack.append(node)
            
        # Clean up the temporary '_level' keys from the final structure.
        def clean(node: dict):
            node.pop("_level", None)
            for comp in node["components"]:
                clean(comp)
        for n in tree:
            clean(n)

        result.append({
            "finalPartNumber": final_pn,
            "components": tree
        })

    return result

@app.get(
    "/prod/tree",
    response_model=List[BOMTree],
    tags=["Product BOM"],
    description="Get the full BOM tree for all Final Part Numbers directly from the CSV."
)
def get_bom_tree_from_csv():
    """
    Retrieves the Bill of Materials from the source CSV file,
    parses it into a tree, and returns the result.
    """
    csv_path = Path("filtered_prodBOM.csv")
    if not csv_path.exists():
        raise HTTPException(status_code=404, detail="BOM CSV file not found.")
    
    tree_data = parse_bom_csv_to_tree(csv_path)
    
    return tree_data