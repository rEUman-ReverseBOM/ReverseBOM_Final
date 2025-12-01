from fastapi import FastAPI, HTTPException, Query, Body
import httpx
from collections import defaultdict
from appSchemas import OptimalSourcingResponse,CoreBOM,OptimalBOMResponse,BOMRequest,ComponentGroupSearchRequest, coreComponent, BOMTree,selectionBOMRequest, OptimalSourcingWithBOMResponse
from fastapi.middleware.cors import CORSMiddleware
from typing import Dict, Any, List, Set
import utils as ut
import json
import logging
from logging.handlers import RotatingFileHandler


log_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(name)s - %(message)s')

log_file = 'api.log'
file_handler = RotatingFileHandler(
    log_file,
    maxBytes=5*1024*1024, # 5 MB
    backupCount=5
)
file_handler.setFormatter(log_formatter)
file_handler.setLevel(logging.INFO)

console_handler = logging.StreamHandler()
console_handler.setFormatter(log_formatter)
console_handler.setLevel(logging.INFO)

logger = logging.getLogger()
logger.setLevel(logging.INFO)
logger.addHandler(file_handler)



app = FastAPI(
    title="Reverse BOM API",
    description="API for calculating yields of finished products based on their Bill of Materials (BOM). Currently running on a test server to get BoM Data",
    version="1.4.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"], 
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.post("/core/tree/component-group-search",
    summary="Returns Disassembly BOMs containing any of the component numbers, with full component lists",
    tags=["Core - Functional"],
    deprecated=True,
    response_model=List[CoreBOM],
    description=(
        "Fetches the /core/tree endpoint and returns every CoreBOM whose components "
        "include any of the given component numbers; each BOM is returned with its full "
        "list of components, sorted by the matching component's quantityNoDim (high→low)."
    )
)
async def search_core_bom_group_by_components(
    req: ComponentGroupSearchRequest = Body(...)
) -> List[CoreBOM]:
    # --- Step 1: Fetch the source data ---
    core_bom_url = "http://localhost:8000/core/tree"
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(core_bom_url)
            response.raise_for_status()
            boms = response.json()
    except (httpx.RequestError, httpx.HTTPStatusError) as e:
        raise HTTPException(status_code=502, detail=f"Could not fetch BOM data: {e}")

    if not boms:
        raise HTTPException(status_code=404, detail="No BOM data found in core service.")

    # --- Step 2: Call the utility function to perform the logic ---
    filtered_results_dicts = ut.filter_cores_by_components(boms, req.componentNumbers)

    if not filtered_results_dicts:
        raise HTTPException(
            status_code=404,
            detail=f"No Core BOMs found containing any of: {req.componentNumbers}")

    validated_results = [CoreBOM(**bom_dict) for bom_dict in filtered_results_dicts]

    return validated_results

@app.get("/core/tree/component-individual-search",
    response_model=List[CoreBOM],
    summary="Returns Disassembly BOMs with components matching a component number",
    tags=["Core - Testing"],
    description="Return a list of CoreBOMs, each filtered to components matching a specific component number, sorted by quantityNoDim (high to low)."
)
async def get_core_bom_by_component_number(
    componentNumber: str = Query(..., description="Component number to filter for")
):
    """
    Fetches the /core/tree endpoint and filters the components of each finished product to only those matching the given component number.
    Returns a list of CoreBOMs, each with at least one matching component, sorted by quantityNoDim (descending).
    """
    core_bom_url = "http://localhost:8000/core/tree"
    async with httpx.AsyncClient() as client:
        response = await client.get(core_bom_url)
        if response.status_code != 200:
            raise HTTPException(status_code=502, detail="Could not fetch BOM data from core service.")
        boms = response.json()
    results = []
    for bom in boms:
        filtered_components = [
            coreComponent(
                id=comp.get("id"),
                componentNumber=comp.get("componentNumber"),
                partDescription=comp.get("partDescription"),
                quantityNoDim=comp.get("quantityNoDim"),
                netWeight=comp.get("netWeight"),
                materialType=comp.get("materialType")
            )
            for comp in bom.get("components", [])
            if comp.get("componentNumber") == componentNumber
        ]
        if filtered_components:
            results.append(CoreBOM(
                finishedProduct=bom.get("finishedProduct"),
                components=filtered_components
            ))
    results.sort(
        key=lambda bom: (
            bom.components[0].quantityNoDim if bom.components and bom.components[0].quantityNoDim is not None else float('-inf')
        ),
        reverse=True
    )
    if not results:
        raise HTTPException(
            status_code=404,
            detail=f"Component number '{componentNumber}' not found in any Core BOM"
        )
    return results

@app.get("/core/tree/component-group-search",
    response_model=List[CoreBOM],
    summary="Returns Disassembly BOMs containing a component number, with full component lists",
    tags=["Core - Testing"],
    description=(
        "Fetches the /core/tree endpoint and returns every CoreBOM whose components "
        "include the given component number; each BOM is returned with its full "
        "list of components, sorted by the matching component's quantityNoDim (high→low)."
    )
)
async def get_core_bom_group_by_component_number(
    componentNumber: str = Query(..., description="Component number to search for")
):
    """
    For each finished product BOM, if any component's componentNumber equals the query,
    include that entire BOM (all its components) in the results. Results are sorted
    by the matching component's quantityNoDim descending.
    """
    core_bom_url = "http://localhost:8000/core/tree"
    async with httpx.AsyncClient() as client:
        response = await client.get(core_bom_url)
        if response.status_code != 200:
            raise HTTPException(status_code=502, detail="Could not fetch BOM data from core service.")
        boms = response.json()

    results: List[CoreBOM] = []

    for bom in boms:
        # Identify all matching raw dicts
        raw_matches = [
            comp for comp in bom.get("components", [])
            if comp.get("componentNumber") == componentNumber
        ]
        if not raw_matches:
            continue

        # Build full coreComponent list
        full_components = [
            coreComponent(
                id=comp.get("id"),
                componentNumber=comp.get("componentNumber"),
                partDescription=comp.get("partDescription"),
                quantityNoDim=comp.get("quantityNoDim"),
                netWeight=comp.get("netWeight"),
                materialType=comp.get("materialType")
            )
            for comp in bom.get("components", [])
        ]

        results.append(CoreBOM(
            finishedProduct=bom.get("finishedProduct"),
            components=full_components
        ))

    if not results:
        raise HTTPException(
            status_code=404,
            detail=f"Component number '{componentNumber}' not found in any Core BOM"
        )

    # Sort by the highest quantityNoDim among matching components inside each CoreBOM
    def sort_key(core_bom: CoreBOM) -> float:
        # find all comps in this CoreBOM matching the query
        matching_qnds = [
            c.quantityNoDim if c.quantityNoDim is not None else float("-inf")
            for c in core_bom.components
            if c.componentNumber == componentNumber
        ]
        return max(matching_qnds, default=float("-inf"))

    results.sort(key=sort_key, reverse=True)

    return results

@app.get("/core/tree/finished-product",
    response_model=CoreBOM,
    summary="Returns the full core BOM tree for a given Core",
    tags=["Core - Functional"],
    description="Return the full core BOM tree for a given core number."
)
async def get_core_bom_by_finished_product(
    finishedProduct: str = Query(..., description="Finished product number to search for")
):
    """
    Fetches the /core/tree endpoint and returns the BOM for the specified finished product number.
    """
    core_bom_url = "http://localhost:8000/core/tree"
    async with httpx.AsyncClient() as client:
        response = await client.get(core_bom_url)
        if response.status_code != 200:
            raise HTTPException(status_code=502, detail="Could not fetch BOM data from core service.")
        boms = response.json()
    for bom in boms:
        if bom.get("finishedProduct") == finishedProduct:
            return bom
    raise HTTPException(
        status_code=404,
        detail=f"Finished product '{finishedProduct}' not found in core BOM."
    )

@app.get("/prod-bom/product-search",
    response_model=BOMTree,
    summary="Returns the full BOM for a given final part number",
    tags=["Product BOM - Functional"],
    description="Fetches and returns the full BOM structure for the specified final part number from the assembly BOM service."
)
async def get_bom_by_final_part_number(
    finalPartNumber: str = Query(..., description="Final part number to search for")):
    url = "http://localhost:8002/prod/tree"
    async with httpx.AsyncClient() as client:
        response = await client.get(url)
        if response.status_code != 200:
            raise HTTPException(status_code=502, detail="Could not fetch BOM data from prodBOM service.")
        data = response.json()
    bom = next((b for b in data if b.get("finalPartNumber") == finalPartNumber), None)
    if not bom:
        raise HTTPException(status_code=404, detail=f"Final part number '{finalPartNumber}' not found in prod BOM.")
    return bom
async def fetch_and_filter(finalPartNumber: str) -> dict:
    url = "http://localhost:8002/prod/tree"
    async with httpx.AsyncClient() as client:
        resp = await client.get(url)
        if resp.status_code != 200:
            raise HTTPException(502, "Could not fetch BOM data from prodBOM service.")
        data = resp.json()
    bom = next((b for b in data if b.get("finalPartNumber") == finalPartNumber), None)
    if not bom:
        raise HTTPException(404, f"Final part number '{finalPartNumber}' not found.")
    filtered = dict(bom)
    filtered["components"] = ut.filter_best_alternatives(bom.get("components", []))
    return filtered

@app.post("/prod-bom/optimal-boms",
    summary="output optimal BOMs for a list of final part numbers",
    response_model=OptimalBOMResponse,
    tags=["Product BOM - Optimization"],
    description=(
        "Given a list of final part numbers and quantities, this endpoint determines the globally "
        "optimal assignment of common reconditioned parts to maximize their total count across "
        "the entire production order. It identifies reconditioned parts by querying "
        "the disassembly BOM service. The response includes the final 'Golden BOM' for each product, "
        "details on common parts, their final assignments, and total required quantities."
    )
)
async def optimise_boms(payload: selectionBOMRequest) -> Dict[str, Any]:
    requests = payload.BOMRequest
    conflict_selection = payload.conflictSelection
    MassTarget = payload.MassTarget
    PROD_BOM_URL = "http://localhost:8002/prod/tree"
    CORE_BOM_URL = "http://localhost:8000/core/tree"
    
    # --- Step 1: Fetch Data ---
    try:
        async with httpx.AsyncClient(timeout=900.0) as client:
            prod_resp = await client.get(PROD_BOM_URL)
        prod_resp.raise_for_status()
        all_prod_boms = prod_resp.json()
    except (httpx.RequestError, httpx.HTTPStatusError) as e:
        raise HTTPException(502, f"Failed to fetch assembly BOM tree: {e}")

    try:
        async with httpx.AsyncClient(timeout=900.0) as client:
            core_resp = await client.get(CORE_BOM_URL)
        core_resp.raise_for_status()
        all_core_boms = core_resp.json()
    except (httpx.RequestError, httpx.HTTPStatusError) as e:
        raise HTTPException(502, f"Failed to fetch disassembly BOM tree: {e}")

    reman_parts_all: Set[str] = {
        comp["componentNumber"]
        for core in all_core_boms
        for comp in core.get("components", [])
        if "componentNumber" in comp
    }
    for bom in all_prod_boms:
        if bom.get("components"):
            for component in bom["components"]:
                component["isReman"] = component.get("componentNumber") in reman_parts_all

    part_in_bom: Dict[str, Set[str]] = defaultdict(set)
    for bom in all_prod_boms:
        fpn = bom.get("finalPartNumber")
        if not isinstance(fpn, str):
            continue
        raw = json.dumps(bom)
        for part in reman_parts_all:
            if part in raw:
                part_in_bom[part].add(fpn)

    reman_conflicts: Set[str] = {p for p, prods in part_in_bom.items() if len(prods) > 1}
    reman_parts_info = {"all": reman_parts_all, "conflicts": reman_conflicts}
    use_mass = bool(MassTarget)  # treat None/absent as False

    if conflict_selection is False:
        # Conflict NOT allowed
        if use_mass:
            print("Solving (no conflicts) with MASS objectives.")
            final_response = ut.Solve_optimal_boms_mass(
                requests, all_prod_boms, reman_parts_info, part_in_bom
            )
        else:
            print("Solving (no conflicts) with QUANTITY objectives.")
            final_response = ut.solve_optimal_boms(
                requests, all_prod_boms, reman_parts_info, part_in_bom
            )

    elif conflict_selection is True:
        # Conflict allowed
        if use_mass:
            print("Solving (conflicts allowed) with MASS objectives.")
            final_response = ut.solve_optimal_boms_AllowConflict_mass(
                requests, all_prod_boms, reman_parts_info, part_in_bom
            )
        else:
            print("Solving (conflicts allowed) with QUANTITY objectives.")
            final_response = ut.solve_optimal_boms_AllowConflict(
                requests, all_prod_boms, reman_parts_info, part_in_bom
            )
    else:
        raise HTTPException(400, "Invalid conflict selection value. Must be true or false.")

    if final_response is None:
        raise HTTPException(500, "Could not generate an optimal BOM solution.")

    # --- Step 3: Build and Return Response ---
    return final_response

@app.post("/sourcing/optimal-core-requirements-with-bom",
    summary="Calculates min cores and returns Optimal BOM + sourcing data",
    tags=["Core Selection - Optimization"],
    response_model=OptimalSourcingWithBOMResponse,
    description=(
        "Runs the full end-to-end optimization: first calls the Optimal BOM service, "
        "then solves a two-phase ILP: Phase 1 finds minimum cores, Phase 2 minimizes excess at that core count."
    )
)
async def get_optimal_core_sourcing_with_bom(payload: selectionBOMRequest) -> OptimalSourcingWithBOMResponse:
    logging.info("Starting end-to-end optimal sourcing process...")

    # --- Step 1: Fetch all base BOM data from source services ---
    PROD_BOM_URL = "http://localhost:8002/prod/tree"
    CORE_BOM_URL = "http://localhost:8000/core/tree"
    try:
        async with httpx.AsyncClient(timeout=900.0) as client:
            prod_resp = await client.get(PROD_BOM_URL)
            prod_resp.raise_for_status()
            all_prod_boms = prod_resp.json()

            core_resp = await client.get(CORE_BOM_URL)
            core_resp.raise_for_status()
            all_core_boms = core_resp.json()
        logging.info("Successfully fetched base product and core BOM data.")
    except (httpx.RequestError, httpx.HTTPStatusError) as e:
        raise HTTPException(status_code=502, detail=f"Failed to fetch base BOM data: {e}")

    # --- Step 2: Run the BOM optimization logic directly ---
    bom_optimization_results = await ut.run_bom_optimization(payload, all_prod_boms, all_core_boms)
    if bom_optimization_results is None:
        raise HTTPException(status_code=500, detail="Optimal BOM sub-process failed to find a solution.")
    
    optimal_bom_data = OptimalBOMResponse(**bom_optimization_results)
    logging.info("Optimal BOM configuration determined.")

    # --- Step 3: Calculate total demand for remanufactured parts ---
    total_reman_demand: Dict[str, float] = defaultdict(float)
    for reqs in optimal_bom_data.fgRequirements.values():
        for req in reqs:
            total_reman_demand[req.componentNumber] += req.Qty

    if not total_reman_demand:
        logging.warning("No remanufactured components are required by the optimal BOMs. Returning empty sourcing response.")
        empty_sourcing = OptimalSourcingResponse(
            coreRequirements=[], finalRequiredComponents=[], finalLeftoverComponents=[]
        )
        return OptimalSourcingWithBOMResponse(
            optimalBOMResponse=optimal_bom_data, optimalSourcingResponse=empty_sourcing
        )
    
    logging.info(f"Calculated total demand for {len(total_reman_demand)} unique remanufactured parts.")

    # --- Step 4: Find available cores that can supply the required parts ---
    available_cores = ut.filter_cores_by_components(
    all_core_boms, list(total_reman_demand.keys())
    )
    if not available_cores:
        raise HTTPException(
        status_code=404,
        detail=f"No cores found that can supply the required components: {list(total_reman_demand.keys())}"
    )
    # --- Step 5: Solve the core sourcing optimization problem ---
    if payload.singleCoreSelection is False:
        logging.info("Solving multi-core sourcing optimization...")
        core_solution_vars = ut.solve_two_phase_core_optimization(total_reman_demand, available_cores, disable_step2=True)
        if core_solution_vars is None:
            raise HTTPException(status_code=409, detail="Core sourcing optimization failed or was infeasible.")
    else:
        raise HTTPException(status_code=400, detail="Invalid singleCoreSelection value. Must be false for this endpoint.")
    
    logging.info("Core sourcing optimization complete. Formatting final response.")

    # --- Step 6: Format and return the combined response ---
    sourcing_dict = ut.build_sourcing_response_dict(
        core_solution_vars, available_cores, total_reman_demand
    )
    
    sourcing = OptimalSourcingResponse(**sourcing_dict)
    
    return OptimalSourcingWithBOMResponse(
        optimalBOMResponse=optimal_bom_data,
        optimalSourcingResponse=sourcing
    )

@app.post("/prod-bom/first-non-reman-bom",
    summary="Get the first alt-group BOM variant with no reman parts for multiple parts",
    response_model=List[BOMTree],
    tags=["Product BOM - comparison"],
)
async def get_first_non_reman_bom(requests: List[BOMRequest]) -> List[BOMTree]:
    """
    Accepts a list of final part numbers and returns a cleaned Bill of Materials (BOM) for each.
    
    This endpoint efficiently processes batch requests by:
    1. Fetching all product and core data once.
    2. Iterating through the requested parts.
    3. For each part, selecting the first alternative component group that does not contain
       remanufactured parts.
    4. Returning a list of cleaned BOMs.
    """
    logging.info(f"Fetching first non-reman BOMs for {len(requests)} requests.")
    try:
        # Use an asynchronous client within an async context manager
        async with httpx.AsyncClient(timeout=900.0) as client:
            # Await the asynchronous calls
            prod_response = await client.get("http://localhost:8002/prod/tree")
            prod_response.raise_for_status()
            all_trees = prod_response.json()

            core_response = await client.get("http://localhost:8000/core/tree")
            core_response.raise_for_status()
            cores = core_response.json()
        logging.info("Successfully fetched base product and core BOM data.")

    except httpx.RequestError as e:
        raise HTTPException(status_code=503, detail=f"A downstream service is unavailable: {e.request.url!s}")
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=e.response.status_code, detail=f"Error from downstream service: {e.response.text}")

    reman_parts = {
        c.get("componentNumber")
        for core_bom in cores
        for c in core_bom.get("components", [])
        if c.get("componentNumber")
    }
    tree_map = {t.get("finalPartNumber"): t for t in all_trees}

    results = []
    for request in requests:
        final_pn = request.finalPartNumber
        
        tree = tree_map.get(final_pn)
        
        # Use standard HTTPException
        if not tree:
            raise HTTPException(
                status_code=404,
                detail=f"BOM for part number '{final_pn}' not found."
            )

        clean_tree = ut.select_first_clean(tree, reman_parts)


        results.append(BOMTree(
            finalPartNumber=final_pn,
            components=clean_tree["components"]
        ))
    
    logging.info(f"Successfully processed {len(results)} non-reman BOMs.")
    return results

@app.post("/prod-bom/optimal-single-core",
    summary="Finds the optimal BOM and single Core source for each product",
    response_model=OptimalSourcingWithBOMResponse,
    tags=["Product BOM - Optimization"],
    description=(
        "Performs a combined optimization to find the best BOM and single Core pairing for each product. "
        "The goal is to maximize the total number of remanufactured components used across the entire order."
    )
)
async def find_optimal_single_core_config(payload: selectionBOMRequest) -> OptimalSourcingWithBOMResponse:
    logging.info(f"Starting single-core optimization for {len(payload.BOMRequest)} product order(s).")
    PROD_BOM_URL = "http://localhost:8002/prod/tree"
    CORE_BOM_URL = "http://localhost:8000/core/tree"

    # === Step 1: Fetch All Base Data ===
    try:
        async with httpx.AsyncClient(timeout=900.0) as client:
            prod_resp = await client.get(PROD_BOM_URL)
            prod_resp.raise_for_status()
            all_prod_boms = prod_resp.json()

            core_resp = await client.get(CORE_BOM_URL)
            core_resp.raise_for_status()
            all_core_boms = core_resp.json()
        logging.info("Successfully fetched base product and core BOM data.")
    except (httpx.RequestError, httpx.HTTPStatusError) as e:
        raise HTTPException(status_code=502, detail=f"Failed to fetch base data: {e}")

    # === Step 2: Identify and Filter Relevant Cores for the Entire Order ===
    master_reman_list: Set[str] = {
        comp["componentNumber"] for core in all_core_boms
        for comp in core.get("components", []) if "componentNumber" in comp
    }

    # Helper function to recursively find all component part numbers in a BOM tree.
    def _get_all_components(node: Dict[str, Any], components_set: Set[str]):
        if part_num := node.get("componentNumber"):
            components_set.add(part_num)
        for child in node.get("components", []):
            _get_all_components(child, components_set)

    # Find all unique components across all requested product BOMs.
    requested_fpns = {o.finalPartNumber for o in payload.BOMRequest}
    components_in_scope: Set[str] = set()
    for bom in all_prod_boms:
        if bom.get("finalPartNumber") in requested_fpns:
            _get_all_components(bom, components_in_scope)
    
    logging.info(f"Found {len(components_in_scope)} unique components in the scope of the request.")

    reman_components_to_find = list(components_in_scope & master_reman_list)
    available_core_boms: List[Dict[str, Any]] = []

    if reman_components_to_find:
        available_core_boms = ut.filter_cores_by_components(
            all_core_boms=all_core_boms,
            component_numbers_to_find=reman_components_to_find
        )
    
    logging.info(f"Filtered to {len(available_core_boms)} relevant core BOMs that can supply needed parts.")

    # === Step 3: Call the Solver ===
    if payload.MassTarget:
        logging.info("Calling single-core solver with MASS objective.")
        optimal_assignments = ut.solve_single_core_optimization_mass(
            orders=payload.BOMRequest,
            all_prod_boms=all_prod_boms,
            all_core_boms=all_core_boms,
            available_core_boms=available_core_boms
        )
    else:
        logging.info("Calling single-core solver with QUANTITY objective.")
        optimal_assignments = ut.solve_single_core_optimization(
            orders=payload.BOMRequest,
            all_prod_boms=all_prod_boms,
            all_core_boms=all_core_boms,
            available_core_boms=available_core_boms
        )
    logging.info(f"Solver returned {len(optimal_assignments)} optimal assignments.")

    # === Step 4: Build and Return Response ===
    if not optimal_assignments:
         raise HTTPException(status_code=404, detail="Solver could not find an optimal configuration for any of the requested products.")

    logging.info("Building final response from optimal assignments...")
    bom_response_dict, sourcing_response_dict, core_match = ut.build_single_core_response(
        optimal_assignments=optimal_assignments,
        orders=payload.BOMRequest,
        all_prod_boms=all_prod_boms,
        all_core_boms=all_core_boms
    )
    
    optimal_bom_response_obj = OptimalBOMResponse(**bom_response_dict)
    optimal_sourcing_response_obj = OptimalSourcingResponse(**sourcing_response_dict)
    
    logging.info("Response building complete.")
    return OptimalSourcingWithBOMResponse(
        optimalBOMResponse=optimal_bom_response_obj,
        optimalSourcingResponse=optimal_sourcing_response_obj,
        coreMatching=core_match
    )