from fastapi import FastAPI
import csv
from pathlib import Path
from appSchemas import CoreBOM
from typing import List
app = FastAPI()

# Set of components to exclude for efficient lookup - REMOVED
excluded_components = {

}

@app.get("/core/tree", response_model=List[CoreBOM])
def get_bom_tree_from_csv():
    """
    Reads a CSV file containing Bill of Materials (BOM) data,
    filters out specified components, and structures the data into a tree format.
    """
    csvPath = Path(__file__).parent / "filtered_coreBOM.csv"
    boms = {}
    id_counter = {}

    with open(csvPath, newline='', encoding="utf-8") as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            # Skip the row if its "Material Plant View" is in the exclusion set
            if row["Material Plant View"] in excluded_components:
                continue

            fp = row["Finished Product"]
            # Increment a counter for the finished product to generate a unique ID
            id_counter[fp] = id_counter.get(fp, 0) + 1
            comp_id = f"{fp}-{id_counter[fp]:01d}"

            # Create the component dictionary
            component = {
                "id": comp_id,
                "componentNumber": row["Material Plant View"],
                "partDescription": row["Material description"],
                "quantityNoDim": float(row["Quantity w/o Dim"]),
                "netWeight":float(row["netWeight"]),
                "materialType": row["materialType"]
            }

            if fp not in boms:
                boms[fp] = {
                    "finishedProduct": fp,
                    "components": []
                }
            
            boms[fp]["components"].append(component)
            
    # Return the structured BOM data as a list
    return list(boms.values())