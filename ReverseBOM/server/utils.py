from typing import List, Dict, Any, Tuple, Set, Optional
from collections import defaultdict
import pulp
import copy
import math
import logging
import pulp
import json
import appSchemas as schema

#TODO: Change wording from FG to something more suitable


def safe_to_int(
        value: float, tolerance: float = 1e-9) -> int:
    """
    Converts a float to an int, handling small solver precision errors.
    If the value is very close to a whole number, it's rounded.
    Otherwise, it's rounded up to ensure any larger-than-expected
    fractional requirement is met.
    """
    if abs(value - round(value)) < tolerance:
        return int(round(value))
    return math.ceil(value)

async def run_bom_optimization(
    payload: 'schema.selectionBOMRequest',
    all_prod_boms: List[Dict[str, Any]],
    all_core_boms: List[Dict[str, Any]]
) -> Optional[Dict[str, Any]]:
    """
    Runs the full BOM optimization logic by preparing the data and dispatching to the
    correct solver based on user-defined parameters.

    Args:
        payload: The request body containing the list of products and optimization settings.
        all_prod_boms: A list of all available product (assembly) BOMs.
        all_core_boms: A list of all available core (disassembly) BOMs.

    Returns:
        A dictionary containing the complete, structured optimization response,
        or None if the optimization fails.
    """
    # --- Step 1: Extract optimization parameters from the request payload ---
    requests = payload.BOMRequest
    conflict_selection = payload.conflictSelection
    MassTarget = payload.MassTarget
    use_mass = bool(MassTarget)

    # --- Step 2: Prepare data for the optimization solver ---
    # Create a set of all unique component numbers that can be yielded from any core BOM.
    reman_parts_all: Set[str] = {
        comp["componentNumber"]
        for core in all_core_boms
        for comp in core.get("components", [])
        if "componentNumber" in comp
    }

    # For each remanufactured part, find all the final products (BOMs) it appears in.
    part_in_bom: Dict[str, Set[str]] = defaultdict(set)
    for bom in all_prod_boms:
        fpn = bom.get("finalPartNumber")
        if not isinstance(fpn, str):
            continue

        raw = json.dumps(bom)
        for part in reman_parts_all:
            if part in raw:
                part_in_bom[part].add(fpn)

    # A part is 'conflicting' if it can be used in more than one final product.
    reman_conflicts: Set[str] = {p for p, prods in part_in_bom.items() if len(prods) > 1}
    reman_parts_info = {"all": reman_parts_all, "conflicts": reman_conflicts}

    # --- Step 3: Select and run the appropriate optimization solver ---
    # Based on user preferences (allow conflicts, target mass vs. quantity),
    # dispatch to one of the four specialized solver functions.
    final_response = None
    if conflict_selection is False:
        # --- Logic for when a common part CANNOT be assigned to multiple products ---
        if use_mass:
            logging.info("Solving (no conflicts) with MASS objectives.")
            final_response = Solve_optimal_boms_mass(
                requests, all_prod_boms, reman_parts_info, part_in_bom
            )
        else:
            logging.info("Solving (no conflicts) with QUANTITY objectives.")
            final_response = solve_optimal_boms(
                requests, all_prod_boms, reman_parts_info, part_in_bom
            )

    elif conflict_selection is True:
        # --- Logic for when a common part CAN be assigned to multiple products ---
        if use_mass:
            logging.info("Solving (conflicts allowed) with MASS objectives.")
            final_response = solve_optimal_boms_AllowConflict_mass(
                requests, all_prod_boms, reman_parts_info, part_in_bom
            )
        else:
            logging.info("Solving (conflicts allowed) with QUANTITY objectives.")
            final_response = solve_optimal_boms_AllowConflict(
                requests, all_prod_boms, reman_parts_info, part_in_bom
            )
    else:
        # This case handles invalid input for 'conflict_selection'.
        return None

    # --- Step 4: Return the final, structured response from the solver ---
    return final_response

#--------------------------------------------------
#Core-search utility functions
#--------------------------------------------------
def filter_cores_by_components(
    all_core_boms: List[Dict[str, Any]],
    component_numbers_to_find: List[str]
) -> List[Dict[str, Any]]:
    """
    Filters a list of core BOMs to find those containing specific components.

    Args:
        all_core_boms: The complete list of core BOMs to search through.
        component_numbers_to_find: A list of component numbers to search for.

    Returns:
        A new list of core BOMs that contain at least one of the specified
        components, sorted by the yield quantity of the matching components.
    """
    search_set = set(component_numbers_to_find)
    results: List[Dict[str, Any]] = []

    for bom in all_core_boms:
        # Check if any component in this BOM matches the search criteria
        if any(comp.get("componentNumber") in search_set for comp in bom.get("components", [])):
            results.append(bom)

    # Define a key for sorting the results based on the highest yield ('quantityNoDim')
    # of the matching components within each BOM.
    def sort_key(item: Dict[str, Any]) -> float:
        qnds = [
            comp.get("quantityNoDim", float("-inf"))
            for comp in item.get("components", [])
            if comp.get("componentNumber") in search_set
        ]
        return max(qnds, default=float("-inf"))

    results.sort(key=sort_key, reverse=True)
    return results

#--------------------------------------------------
#Product-search utility functions
#--------------------------------------------------

def filter_best_alternatives(components):
    """
    Recursively filters a list of components to resolve alternative item groups.

    For each group of alternative items, this function selects the single best
    component based on the highest 'usageProbability'. Components that are not
    part of an alternative group are kept. The filtering is applied
    recursively to the children of each kept component.

    Args:
        components: A list of component dictionaries from a BOM tree level.

    Returns:
        A new list of component dictionaries where each alternative item group
        has been resolved to a single choice.
    """ 
    groups = {}
    for comp in components:
        group = comp.get("altItemGroup")
        if group:
            groups.setdefault(group, []).append(comp)
        else:
            groups.setdefault(None, []).append(comp)
    filtered = []
    for group, comps in groups.items():
        if group is None:
            for comp in comps:
                comp_copy = dict(comp)
                if "components" in comp_copy:
                    comp_copy["components"] = filter_best_alternatives(comp_copy.get("components", []))
                filtered.append(comp_copy)
        else:
            best = max(comps, key=lambda c: c.get("usageProbability") or 0)
            best_copy = dict(best)
            if "components" in best_copy:
                best_copy["components"] = filter_best_alternatives(best_copy.get("components", []))
            filtered.append(best_copy)
    return filtered

#--------------------------------------------------
# Fns for Comparison "Clean" BOM
#--------------------------------------------------

def contains_reman(subtree: Dict[str, Any], reman_set: Set[str]) -> bool:
    """
    Recursively checks if the given subtree contains any component number
    present in the reman_set.
    """
    if subtree.get("componentNumber") in reman_set:
        return True
    for child in subtree.get("components", []):
        if contains_reman(child, reman_set):
            return True
    return False

def select_first_clean(tree: Dict[str, Any], reman_set: Set[str]) -> Dict[str, Any]:
    """
    Greedily walks `tree["components"]`. For each altItemGroup it:
      1) Collects all siblings in that group.
      2) Chooses the first one whose subtree has NO reconditioned components;
         if none are clean, the entire group is pruned.
      3) Recurses into that chosen subtree.
    Non-alt nodes are also recursed into, but pruned if they contain reconditioned components.
    """
    tree_copy = copy.deepcopy(tree)
    cleaned: List[Dict[str, Any]] = []
    
    processed_alt_groups: Set[str] = set()

    for comp in tree_copy.get("components", []):
        group = comp.get("altItemGroup")
        
        if group:
            if group in processed_alt_groups:
                continue
            
            processed_alt_groups.add(group)
            
            siblings = [
                c for c in tree_copy["components"]
                if c.get("altItemGroup") == group
            ]
            
            chosen_template = next(
                (sib for sib in siblings if not contains_reman(sib, reman_set)),
                None
            )
            
            if chosen_template:
                cleaned.append(select_first_clean(chosen_template, reman_set))
        else:
            if not contains_reman(comp, reman_set):
                cleaned.append(select_first_clean(comp, reman_set))

    tree_copy["components"] = cleaned
    return tree_copy

#--------------------------------------------------
#New Prod BOM Selection fns
#--------------------------------------------------

def prune_tree(node: Dict[str, Any], product: str, y_vars: Dict[Tuple[str, str], pulp.LpVariable]) -> Dict[str, Any]:
    """
    Recursively prunes a BOM tree based on the results of an optimization.

    This function walks a BOM tree and includes only the components that were
    selected by the solver (i.e., where the corresponding PuLP decision
    variable has a value > 0.5). This is used to construct the final
    "Golden BOM" from the full, unresolved BOM.

    Args:
        node: The current node (component dictionary) of the BOM tree.
        product: The final product number, used as a key for y_vars.
        y_vars: A dictionary of the solved PuLP decision variables.

    Returns:
        A new dictionary representing the pruned BOM tree node with only
        the selected child components.
    """
    pruned: Dict[str, Any] = {k: v for k, v in node.items() if k != "components"}
    pruned["components"] = []

    # split alt‐groups vs standalone
    children = node.get("components", [])
    alt_groups, standalone = defaultdict(list), []
    for c in children:
        if c.get("alternativeItem") and c.get("altItemGroup") is not None:
            alt_groups[c["altItemGroup"]].append(c)
        else:
            standalone.append(c)

    # pick exactly one per alt‐group
    for grp, choices in alt_groups.items():
        for choice in choices:
            var = y_vars.get((product, choice["id"]))
            if var is not None and var.varValue is not None and var.varValue > 0.5:
                pruned["components"].append(prune_tree(choice, product, y_vars))
                break

    # always include standalone
    for child in standalone:
        pruned["components"].append(prune_tree(child, product, y_vars))

    return pruned

def build_response(
    orders: List[Any],
    part_map: Dict[str, Set[str]],
    reman_info: Dict[str, Set[str]],
    result: Dict[str, Any],
    usage: Dict[str, Set[str]],
    counts: Dict[str, float],
    boms: List[Dict[str, Any]],
    y_vars: Dict[Tuple[str, str], pulp.LpVariable],
    var_properties: Dict[Tuple[str, str], Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Constructs the final response object for the multi-BOM optimization endpoint.

    This function takes the raw inputs and the solved optimization results to
    build the complex, nested dictionary required by the OptimalBOMResponse
    schema. It calculates part assignments, requirements, and generates the
    final "Golden BOM" for each product in the order.

    Args:
        orders: The original list of product orders.
        part_map: A mapping of reman parts to the products that contain them.
        reman_info: A dictionary containing sets of all and conflicting reman parts.
        result: The summary and details dictionary from the solver.
        usage: A dictionary mapping reman parts to the products they could be used in.
        counts: The calculated total remanufactured part count per product.
        boms: The list of all original, unresolved product BOMs.
        y_vars: The dictionary of solved PuLP decision variables for component selection.
        var_properties: The dictionary of properties associated with each variable.

    Returns:
        A dictionary conforming to the OptimalBOMResponse schema.
    """
    # --- Component lookup ---
    lookup: Dict[Tuple[str, str], Dict[str, Any]] = {}
    def collect(fp: str, comps: List[Dict[str, Any]]):
        for c in comps:
            lookup[(fp, c["id"])] = c
            if sub := c.get("components"):
                collect(fp, sub)
    for bom in boms:
        fpn = bom.get("finalPartNumber")
        if isinstance(fpn, str):
            collect(fpn, bom.get("components", []))

    # --- Prepare request set and relevant parts ---
    reqs = {o.finalPartNumber for o in orders}
    relevant_parts = sorted(
        part for part, prods in part_map.items() if prods & reqs
    )

    # --- fgPartsPerBom ---
    fg_parts_per_bom = [
        {
            "productNumber": o.finalPartNumber,
            "parts": sorted([p for p in relevant_parts if o.finalPartNumber in part_map.get(p, set())])
        }
        for o in orders
    ]
    reman_parts_lookup = {
        item["productNumber"]: set(item["parts"])
        for item in fg_parts_per_bom
    }

    def flag_reman_components(components_list, reman_set):
        """Recursively adds the 'isReman' flag to components."""
        if not components_list:
            return
        for component in components_list:
            part_num = component.get("componentNumber")
            component["isReman"] = part_num in reman_set
            
            if "components" in component:
                flag_reman_components(component.get("components", []), reman_set)
    common_fg_parts = sorted(
        p for p in relevant_parts if len(part_map.get(p, set()) & reqs) > 1
    )

    fg_requirements_agg: Dict[str, Dict[str, float]] = {}
    for o in orders:
        aggregated_items: Dict[str, float] = defaultdict(float)
        for (prod, cid), prop in var_properties.items():
            if prod != o.finalPartNumber or prop["reman_coeff"] == 0:
                continue
            v = y_vars.get((prod, cid))
            if v and v.varValue is not None and v.varValue > 0.5:
                aggregated_items[prop["num"]] += o.quantity * prop["reman_coeff"]
        fg_requirements_agg[o.finalPartNumber] = dict(aggregated_items)

    # --- Calculate final assignments and quantities ---
    assigns: List[Dict[str, Any]] = []
    conflict_map = result["details"].get("conflicting_part_assignments", {})

    for part in relevant_parts:
        contained = sorted(part_map.get(part, set()) & reqs)
        
        assigned_products = []
        if part in conflict_map:
            assignment = conflict_map[part]
            if isinstance(assignment, str):
                assigned_products = [assignment]
            else:
                assigned_products = assignment  
        elif len(contained) == 1:
            assigned_products = [contained[0]]

        total_qty = 0.0
        for product in assigned_products:
            total_qty += fg_requirements_agg.get(product, {}).get(part, 0.0)

        assigns.append({
            "componentNumber": part,
            "assignmentDetails": {
                "containedIn": contained,
                "assignedTo": sorted(assigned_products),
                "Qty": total_qty
            }
        })
        
    # --- optimalBoms (Golden BOMs) ---
    optimal_boms: List[Dict[str, Any]] = []
    for o in orders:
        original = next((b for b in boms if b.get("finalPartNumber") == o.finalPartNumber), None)
        if not original: continue
        
        golden = prune_tree(original, o.finalPartNumber, y_vars)
        reman_set_for_bom = reman_parts_lookup.get(o.finalPartNumber, set())

        flag_reman_components(golden.get("components", []), reman_set_for_bom)

        fgcount = sum(
            prop["reman_coeff"]
            for (prod, cid), prop in var_properties.items()
            if prod == o.finalPartNumber
            and (v := y_vars.get((prod, cid))) and v.varValue is not None
            and v.varValue > 0.5
        )

        optimal_boms.append({
            "finalPartNumber": o.finalPartNumber,
            "components": golden.get("components", []),
            "fgCount": fgcount,
            "totalFGCount": counts.get(o.finalPartNumber, 0.0),
        })

    # --- Final Response ---
    # Convert aggregated requirements back to the original list format for the final output
    final_fg_reqs: Dict[str, List[Dict[str, Any]]] = {
        prod: [{"componentNumber": comp, "Qty": qty} for comp, qty in comps.items()]
        for prod, comps in fg_requirements_agg.items()
    }

    return {
        "fgPartsPerBom": fg_parts_per_bom,
        "commonFgParts": common_fg_parts,
        "fgAssignments": assigns,
        "fgRequirements": final_fg_reqs,
        "optimalBoms": optimal_boms
    }

    # --- optimalBoms (Golden BOMs) ---

def process_components(
    prob: pulp.LpProblem,
    components: List[Dict[str, Any]],
    product: str,
    reman_info: Dict[str, Set[str]],
    y_vars: Dict[Tuple[str, str], pulp.LpVariable],
    var_properties: Dict[Tuple[str, str], Dict[str, Any]],
    parent_var: Optional[pulp.LpVariable] = None,
    parent_qty: float = 1,
) -> None:
    """
    Recursively traverses a BOM tree to build the PuLP optimization model.

    For each component in the tree, this function creates a binary decision
    variable. It sets up the linear constraints that govern the BOM selection,
    such as ensuring exactly one choice is made from an alternative item group
    and linking child components to their parents. It populates the y_vars
    and var_properties dictionaries which are essential for the solver.

    Args:
        prob: The PuLP problem object to which variables and constraints are added.
        components: The list of component dictionaries at the current level of the tree.
        product: The final product number for which the model is being built.
        reman_info: A dictionary containing sets of all and conflicting reman parts.
        y_vars: The dictionary to be populated with PuLP decision variables.
        var_properties: The dictionary to be populated with properties of each variable.
        parent_var: The PuLP variable of the parent component, used to link constraints.
        parent_qty: The rolled-up quantity from the parent, used to calculate totals.

    Returns:
        None. Modifies the prob, y_vars, and var_properties objects in place.
    """   
    if not components:
        return

    level = components

    alt_map: Dict[Any, List[Tuple[str, pulp.LpVariable]]] = defaultdict(list)
    std_vars: List[pulp.LpVariable] = []

    for c in level:
        cid = c["id"]
        var = pulp.LpVariable(f"V_{product}_{cid}", cat="Binary")
        y_vars[(product, cid)] = var

        # Roll up quantities down the branch (parent qty * this component's qty)
        qty = parent_qty * c.get("componentQuantity", 1)
        is_reman = c.get("componentNumber") in reman_info["all"]

        # Leaf = node with no children
        has_sub = bool(c.get("components", []))
        is_leaf = not has_sub

        var_properties[(product, cid)] = {
            "num": c.get("componentNumber"),
            "reman_coeff": qty if is_reman else 0,
            "end_coeff": qty if is_leaf else 0,       
            "mass_coeff": (qty * float(c.get("netWeight", 0.0))) if is_leaf else 0.0,
        }

        # Group into alt or standard
        if c.get("alternativeItem") and c.get("altItemGroup") is not None:
            alt_map[c["altItemGroup"]].append((cid, var))
        else:
            std_vars.append(var)

    # Link standard children to parent choice 
    if parent_var is not None:
        for v in std_vars:
            prob.addConstraint(v == parent_var, f"link_{v.name}")

    # Exactly-one selection for alt groups
    for grp, cid_var_list in alt_map.items():
        vars_list = [v for _, v in cid_var_list]
        safe_grp = str(grp).replace('.', '_')
        first_cid = cid_var_list[0][0].replace('-', '_')

        if parent_var is not None:
            # If the parent is selected (1), pick exactly one option; if parent is 0, pick none
            name = f"AltLink_{product}_{safe_grp}_{first_cid}"
            prob.addConstraint(pulp.lpSum(vars_list) == parent_var, name)
        else:
            # At the root, exactly one option must be chosen
            name = f"AltGroup_Root_{product}_{safe_grp}_{first_cid}"
            prob.addConstraint(pulp.lpSum(vars_list) == 1, name)

    # Recurse into all children with updated rolled-up quantity
    for c in level:
        if c.get("components"):
            process_components(
            prob,
            c["components"],
            product,
            reman_info,
            y_vars,
            var_properties,
            y_vars[(product, c["id"])],
            parent_qty * c.get("componentQuantity", 1),
)

#--------------------------------------------------
# Fns for Optimal BOMs SOLVERS
#--------------------------------------------------


def Solve_optimal_boms_mass(
    orders: List[Any],
    boms: List[Dict[str, Any]],
    reman_info: Dict[str, Set[str]],
    part_map: Dict[str, Set[str]],
) -> Optional[Dict[str, Any]]:
    y_vars: Dict[Tuple[str, str], pulp.LpVariable] = {}
    var_properties: Dict[Tuple[str, str], Dict[str, Any]] = {}
    qty_map = {o.finalPartNumber: o.quantity for o in orders}
    """
    Solves the multi-BOM optimization with a MASS objective and NO conflicts.

    This function uses a two-stage lexicographic optimization:
    1.  Maximize Total Remanufactured MASS: First, it finds the maximum
        possible mass of remanufactured components across all orders.
    2.  Minimize Total MASS: Then, holding the reman mass at its optimal
        value, it minimizes the total mass of all leaf components.

    This version enforces that a conflicting remanufactured part can only be
    assigned to one product line in the final solution.

    Args:
        orders: The list of requested products and their quantities.
        boms: A list of all available, unresolved product BOMs.
        reman_info: Information about all possible and conflicting reman parts.
        part_map: A mapping of reman parts to the products they appear in.

    Returns:
        A dictionary conforming to the OptimalBOMResponse schema, or None if
        the optimization is infeasible.
    """
    # ----------------------
    # Stage 1: Maximise REMAN MASS (not count)
    # ----------------------
    p1 = pulp.LpProblem("MaxRemanMass", pulp.LpMaximize)

    # Build variables/coeffs/selection constraints (alt groups, links)
    for o in orders:
        bom = next((b for b in boms if b.get("finalPartNumber") == o.finalPartNumber), None)
        if bom:
            process_components(p1, bom.get("components", []), o.finalPartNumber, reman_info, y_vars, var_properties)

    # Conflicts NOT allowed: for each conflicting component number, at most one assignment overall
    conflicts: Dict[str, List[pulp.LpVariable]] = defaultdict(list)
    for (prod, cid), props in var_properties.items():
        if props.get("reman_coeff", 0) and props.get("num") in reman_info.get("conflicts", set()):
            conflicts[props["num"]].append(y_vars[(prod, cid)])
    for num, vs in conflicts.items():
        p1.addConstraint(pulp.lpSum(vs) <= 1, f"c_{num}")

    # Objective 1: remanufactured mass (only leaves contribute mass; only reman entries count)
    reman_mass_expr = pulp.lpSum(
        qty_map.get(prod, 0) *
        (props.get("mass_coeff", 0.0)) *
        (1.0 if props.get("reman_coeff", 0.0) > 0.0 else 0.0) *
        y_vars[(prod, cid)]
        for (prod, cid), props in var_properties.items()
    )
    p1 += reman_mass_expr

    p1.solve(pulp.PULP_CBC_CMD(msg=False))
    if p1.status != pulp.LpStatusOptimal:
        return None
    max_rem_mass = pulp.value(reman_mass_expr)

    # -----------------------------------
    # Stage 2: Minimise TOTAL MASS
    # -----------------------------------
    p2 = pulp.LpProblem("MinMass", pulp.LpMinimize)

    # Reuse variables and constraints from Stage 1
    for v in p1.variables():
        p2.addVariable(v)
    for name, c in p1.constraints.items():
        p2.addConstraint(c, name)

    # Objective 2: total mass across all selected leaves
    mass_expr = pulp.lpSum(
        qty_map.get(prod, 0) * props.get("mass_coeff", 0.0) * y_vars[(prod, cid)]
        for (prod, cid), props in var_properties.items()
    )
    p2 += mass_expr

    # Fix reman mass to the Stage-1 maximum (lexicographic: first maximise reman mass, then minimise total mass)
    p2 += reman_mass_expr == max_rem_mass

    p2.solve(pulp.PULP_CBC_CMD(msg=False))
    if p2.status != pulp.LpStatusOptimal:
        return None

    # We still report total_end_components for compatibility (computed from the solution)
    end_expr = pulp.lpSum(
        qty_map.get(prod, 0) * props.get("end_coeff", 0.0) * y_vars[(prod, cid)]
        for (prod, cid), props in var_properties.items()
    )
    min_end = pulp.value(end_expr)

    # ------------------------
    # Build outputs
    # ------------------------
    # NOTE: summary["total_reman_parts"] represents the **maximum reman mass**.
    summary = {"total_reman_parts": max_rem_mass, "total_end_components": min_end}
    details: Dict[str, Any] = defaultdict(lambda: defaultdict(list))
    rem_counts: Dict[str, float] = defaultdict(float)

    for (prod, cid), v in y_vars.items():
        val = v.varValue
        if val is not None and val > 0.5:
            prop = var_properties[(prod, cid)]
            details[prod]["selected_components"].append(prop.get("num"))
            rem_counts[prod] += qty_map[prod] * float(prop.get("reman_coeff", 0.0))
            if prop.get("reman_coeff") and prop.get("num") in conflicts:
                details["conflicting_part_assignments"][prop["num"]] = prod

    usage: Dict[str, Set[str]] = defaultdict(set)
    for (prod, cid), prop in var_properties.items():
        if prop["reman_coeff"]: usage[prop["num"]].add(prod)
    
    results = {"summary": summary, "details": details}

    # 4. Call build_response internally and return the final dictionary
    return build_response(
        orders, part_map, reman_info, results, usage, rem_counts, boms, y_vars, var_properties
    )

def solve_optimal_boms(
    orders: List[Any],
    boms: List[Dict[str, Any]],
    reman_info: Dict[str, Set[str]],
    part_map: Dict[str, Set[str]],
) -> Optional[Dict[str, Any]]:
    y_vars: Dict[Tuple[str, str], pulp.LpVariable] = {}
    var_properties: Dict[Tuple[str, str], Dict[str, Any]] = {}
    qty_map = {o.finalPartNumber: o.quantity for o in orders}
    """
    Solves the multi-BOM optimization with a QUANTITY objective and NO conflicts.

    This function uses a two-stage lexicographic optimization:
    1.  Maximize Total Remanufactured COUNT: First, it finds the maximum
        possible quantity of remanufactured components across all orders.
    2.  Minimize Total End Components: Then, holding the reman count at its
        optimal value, it minimizes the total number of all leaf components.

    This version enforces that a conflicting remanufactured part can only be
    assigned to one product line in the final solution.

    Args:
        orders: The list of requested products and their quantities.
        boms: A list of all available, unresolved product BOMs.
        reman_info: Information about all possible and conflicting reman parts.
        part_map: A mapping of reman parts to the products they appear in.

    Returns:
        A dictionary conforming to the OptimalBOMResponse schema, or None if
        the optimization is infeasible.
    """
    # max reman
    p1 = pulp.LpProblem("MaxReman", pulp.LpMaximize)
    for o in orders:
        bom = next((b for b in boms if b.get("finalPartNumber") == o.finalPartNumber), None)
        if bom:
            process_components(p1, bom.get("components", []), o.finalPartNumber, reman_info, y_vars, var_properties)
    # conflicts
    conflicts: Dict[str, List[pulp.LpVariable]] = defaultdict(list)
    for (prod, cid), props in var_properties.items():
        if props["reman_coeff"] and props["num"] in reman_info["conflicts"]:
            conflicts[props["num"]].append(y_vars[(prod, cid)])
    for num, vs in conflicts.items(): p1.addConstraint(pulp.lpSum(vs) <= 1, f"c_{num}")

    p1 += pulp.lpSum(qty_map.get(prod, 0) * props["reman_coeff"] * y_vars[(prod, cid)]
                     for (prod, cid), props in var_properties.items())
    p1.solve(pulp.PULP_CBC_CMD(msg=False))
    if p1.status != pulp.LpStatusOptimal: return None
    max_rem = pulp.value(p1.objective)

    # min end
    p2 = pulp.LpProblem("MinEnd", pulp.LpMinimize)
    for v in p1.variables(): p2.addVariable(v)
    p2 += pulp.lpSum(qty_map.get(prod, 0) * props["end_coeff"] * y_vars[(prod, cid)]
                     for (prod, cid), props in var_properties.items())
    for name, c in p1.constraints.items(): p2.addConstraint(c, name)
    p2 += pulp.lpSum(qty_map.get(prod, 0) * props["reman_coeff"] * y_vars[(prod, cid)]
                     for (prod, cid), props in var_properties.items()) == max_rem
    p2.solve(pulp.PULP_CBC_CMD(msg=False))
    if p2.status != pulp.LpStatusOptimal: return None
    min_end = pulp.value(p2.objective)

    # 3. Build the intermediate results needed for build_response
    summary = {"total_reman_parts": max_rem, "total_end_components": min_end}
    details: Dict[str, Any] = defaultdict(lambda: defaultdict(list))
    rem_counts: Dict[str, float] = defaultdict(float)
    conflicts_set = reman_info.get("conflicts", set())
    
    for (prod, cid), v in y_vars.items():
        val = v.varValue
        if val is not None and val > 0.5:
            prop = var_properties[(prod, cid)]
            details[prod]["selected_components"].append(prop["num"])
            rem_counts[prod] += qty_map[prod] * prop["reman_coeff"]
            if prop["reman_coeff"] and prop["num"] in conflicts_set:
                details["conflicting_part_assignments"][prop["num"]] = prod

    usage: Dict[str, Set[str]] = defaultdict(set)
    for (prod, cid), prop in var_properties.items():
        if prop["reman_coeff"]: usage[prop["num"]].add(prod)
    
    results = {"summary": summary, "details": details}

    # 4. Call build_response internally and return the final dictionary
    return build_response(
        orders, part_map, reman_info, results, usage, rem_counts, boms, y_vars, var_properties
    )

def solve_optimal_boms_AllowConflict_mass(
    orders: List[Any],
    boms: List[Dict[str, Any]],
    reman_info: Dict[str, Set[str]],
    part_map: Dict[str, Set[str]],
) -> Optional[Dict[str, Any]]:
    y_vars: Dict[Tuple[str, str], pulp.LpVariable] = {}
    var_properties: Dict[Tuple[str, str], Dict[str, Any]] = {}
    qty_map = {o.finalPartNumber: o.quantity for o in orders}
    """
    Solves the multi-BOM optimization with a MASS objective, allowing conflicts.

    This function uses a two-stage lexicographic optimization:
    1.  Maximize Total Remanufactured MASS: First, it finds the maximum
        possible mass of remanufactured components across all orders.
    2.  Minimize Total MASS: Then, holding the reman mass at its optimal
        value, it minimizes the total mass of all leaf components.

    This version ALLOWS a conflicting remanufactured part to be assigned to
    multiple different product lines in the final solution.

    Args:
        orders: The list of requested products and their quantities.
        boms: A list of all available, unresolved product BOMs.
        reman_info: Information about all possible and conflicting reman parts.
        part_map: A mapping of reman parts to the products they appear in.

    Returns:
        A dictionary conforming to the OptimalBOMResponse schema, or None if
        the optimization is infeasible.
    """
    # ----------------------
    # Stage 1: Maximise REMAN MASS
    # ----------------------
    p1 = pulp.LpProblem("MaxRemanMass", pulp.LpMaximize)

    for o in orders:
        bom = next((b for b in boms if b.get("finalPartNumber") == o.finalPartNumber), None)
        if bom:
            process_components(p1, bom.get("components", []), o.finalPartNumber, reman_info, y_vars, var_properties)

    # Objective: sum of mass for **reman** leaf components, scaled by order qty
    reman_mass_expr = pulp.lpSum(
        qty_map.get(prod, 0) *
        (props.get("mass_coeff", 0.0)) *
        (1.0 if props.get("reman_coeff", 0.0) > 0.0 else 0.0) *
        y_vars[(prod, cid)]
        for (prod, cid), props in var_properties.items()
    )
    p1 += reman_mass_expr

    p1.solve(pulp.PULP_CBC_CMD(msg=False))
    if p1.status != pulp.LpStatusOptimal: return None
    max_rem_mass = pulp.value(reman_mass_expr)

    # -----------------------------------
    # Stage 2: Minimise TOTAL MASS 
    # -----------------------------------
    p2 = pulp.LpProblem("MinMass", pulp.LpMinimize)
    for v in p1.variables(): p2.addVariable(v)
    for name, c in p1.constraints.items(): p2.addConstraint(c, name)

    # Mass objective: only leaves contribute
    mass_expr = pulp.lpSum(
        qty_map.get(prod, 0) * props.get("mass_coeff", 0.0) * y_vars[(prod, cid)]
        for (prod, cid), props in var_properties.items()
    )
    p2 += mass_expr

    p2 += reman_mass_expr == max_rem_mass

    p2.solve(pulp.PULP_CBC_CMD(msg=False))
    if p2.status != pulp.LpStatusOptimal: return None

    # Compute total_end_components from the chosen solution
    end_expr = pulp.lpSum(
        qty_map.get(prod, 0) * props.get("end_coeff", 0.0) * y_vars[(prod, cid)]
        for (prod, cid), props in var_properties.items()
    )
    min_end = pulp.value(end_expr)

    # ------------------------
    # Build outputs
    # ------------------------
    # NOTE: 'total_reman_parts' represents the maximum **reman mass**.
    summary = {"total_reman_parts": max_rem_mass, "total_end_components": min_end}
    details: Dict[str, Any] = defaultdict(lambda: defaultdict(list))
    rem_counts: Dict[str, float] = defaultdict(float)

    for (prod, cid), v in y_vars.items():
        val = v.varValue
        if val is not None and val > 0.5:
            prop = var_properties[(prod, cid)]
            details[prod]["selected_components"].append(prop.get("num"))
            rem_counts[prod] += qty_map[prod] * float(prop.get("reman_coeff", 0.0))
            if prop.get("reman_coeff") and prop.get("num") in reman_info.get("conflicts", set()):
                details["conflicting_part_assignments"][prop["num"]].append(prod)

    usage: Dict[str, Set[str]] = defaultdict(set)
    for (prod, cid), prop in var_properties.items():
        if prop["reman_coeff"]: usage[prop["num"]].add(prod)
    
    results = {"summary": summary, "details": details}

    # 4. Call build_response internally and return the final dictionary
    return build_response(
        orders, part_map, reman_info, results, usage, rem_counts, boms, y_vars, var_properties
    )

def solve_optimal_boms_AllowConflict(
    orders: List[Any],
    boms: List[Dict[str, Any]],
    reman_info: Dict[str, Set[str]],
    part_map: Dict[str, Set[str]],
) -> Optional[Dict[str, Any]]:
    y_vars: Dict[Tuple[str, str], pulp.LpVariable] = {}
    var_properties: Dict[Tuple[str, str], Dict[str, Any]] = {}
    qty_map = {o.finalPartNumber: o.quantity for o in orders}
    """
    Solves the multi-BOM optimization with a QUANTITY objective, allowing conflicts.

    This function uses a two-stage lexicographic optimization:
    1.  Maximize Total Remanufactured COUNT: First, it finds the maximum
        possible quantity of remanufactured components across all orders.
    2.  Minimize Total End Components: Then, holding the reman count at its
        optimal value, it minimizes the total number of all leaf components.

    This version ALLOWS a conflicting remanufactured part to be assigned to
    multiple different product lines in the final solution.

    Args:
        orders: The list of requested products and their quantities.
        boms: A list of all available, unresolved product BOMs.
        reman_info: Information about all possible and conflicting reman parts.
        part_map: A mapping of reman parts to the products they appear in.

    Returns:
        A dictionary conforming to the OptimalBOMResponse schema, or None if
        the optimization is infeasible.
    """
    # max reman
    p1 = pulp.LpProblem("MaxReman", pulp.LpMaximize)
    for o in orders:
        bom = next((b for b in boms if b.get("finalPartNumber") == o.finalPartNumber), None)
        if bom:
            process_components(p1, bom.get("components", []), o.finalPartNumber, reman_info, y_vars, var_properties)
    # conflicts
 

    p1 += pulp.lpSum(qty_map.get(prod, 0) * props["reman_coeff"] * y_vars[(prod, cid)]
                     for (prod, cid), props in var_properties.items())
    p1.solve(pulp.PULP_CBC_CMD(msg=False))
    if p1.status != pulp.LpStatusOptimal: return None
    max_rem = pulp.value(p1.objective)

    # min end
    p2 = pulp.LpProblem("MinEnd", pulp.LpMinimize)
    for v in p1.variables(): p2.addVariable(v)
    p2 += pulp.lpSum(qty_map.get(prod, 0) * props["end_coeff"] * y_vars[(prod, cid)]
                     for (prod, cid), props in var_properties.items())
    for name, c in p1.constraints.items(): p2.addConstraint(c, name)
    p2 += pulp.lpSum(qty_map.get(prod, 0) * props["reman_coeff"] * y_vars[(prod, cid)]
                     for (prod, cid), props in var_properties.items()) == max_rem
    p2.solve(pulp.PULP_CBC_CMD(msg=False))
    if p2.status != pulp.LpStatusOptimal: return None
    min_end = pulp.value(p2.objective)

    # 3. Build the intermediate results needed for build_response
    summary = {"total_reman_parts": max_rem, "total_end_components": min_end}
    details: Dict[str, Any] = defaultdict(lambda: defaultdict(list))
    rem_counts: Dict[str, float] = defaultdict(float)
    for (prod, cid), v in y_vars.items():
        val = v.varValue
        if val is not None and val > 0.5:
            prop = var_properties[(prod, cid)]
            details[prod]["selected_components"].append(prop["num"])
            rem_counts[prod] += qty_map[prod] * prop["reman_coeff"]
            if prop["reman_coeff"] and prop["num"] in reman_info.get("conflicts", set()):
                # Append the product to a list of assignments for that component
                details["conflicting_part_assignments"][prop["num"]].append(prod)

    usage: Dict[str, Set[str]] = defaultdict(set)
    for (prod, cid), prop in var_properties.items():
        if prop["reman_coeff"]: usage[prop["num"]].add(prod)
    
    results = {"summary": summary, "details": details}

    # 4. Call build_response internally and return the final dictionary
    return build_response(
        orders, part_map, reman_info, results, usage, rem_counts, boms, y_vars, var_properties
    )

#--------------------------------------------------
# Helper functions for Optimal Core
#--------------------------------------------------

def solve_two_phase_core_optimization(
    total_reman_demand: Dict[str, float],
    available_cores: List[Dict[str, Any]],
    disable_step2: bool = False
) -> Optional[Dict[str, pulp.LpVariable]]:
    """
    Solves a two-phase ILP to find the optimal core sourcing.

    Phase 1: Minimize the total number of cores required to meet demand.
    Phase 2: With the core count fixed, minimize the total excess components produced.

    Args:
        total_reman_demand: A dictionary mapping component numbers to their required quantities.
        available_cores: A list of dictionaries, where each dictionary represents a
                         core BOM with its components and yields.
        disable_step2: If True, skips Phase 2 and returns the result from Phase 1.

    Returns:
        A dictionary of PuLP variables representing the optimal quantity of each core
        to disassemble, or None if the optimisation is infeasible.
    """
    # --- Phase 1: Minimize total cores ---
    logging.info("Starting Phase 1: Minimize total cores")
    prob1 = pulp.LpProblem("Phase1_MinCores", pulp.LpMinimize)
    core_vars_1 = {
        c['finishedProduct']: pulp.LpVariable(f"qty1_{c['finishedProduct']}", lowBound=0, cat='Integer')
        for c in available_cores
    }
    yield_vars_1 = {}
    for c in available_cores:
        fp = c['finishedProduct']
        for comp in c.get('components', []):
            pn = comp['componentNumber']
            cap = float(comp.get('quantityNoDim', 0)) / -100.0
            var = pulp.LpVariable(f"yield1_{fp}_{pn}", lowBound=0, cat='Integer')
            yield_vars_1[(fp, pn)] = var
            prob1 += var <= core_vars_1[fp] * cap

    # For each required component, ensure total production meets or exceeds demand
    for pn, req in total_reman_demand.items():
        prob1 += (
            pulp.lpSum(v for (fp2, pn2), v in yield_vars_1.items() if pn2 == pn) >= req,
            f"Demand1_{pn}"
        )

    prob1 += pulp.lpSum(core_vars_1.values())

    prob1.solve(pulp.PULP_CBC_CMD(msg=False))
    if pulp.LpStatus[prob1.status] != 'Optimal':
        return None

    objective_value = pulp.value(prob1.objective)

    if not isinstance(objective_value, (int, float)):
        return None

    min_cores = safe_to_int(objective_value)
    logging.info(f"Phase 1: Minimum cores required = {min_cores}")

    # If disable_step2 is True, return the result from Phase 1 directly.
    if disable_step2:
        logging.info("Phase 2 disabled. Returning result from Phase 1.")
        return core_vars_1

    # --- Phase 2: Minimize excess with fixed cores ---
    logging.info("Starting Phase 2: Minimize excess components")
    prob2 = pulp.LpProblem("Phase2_MinExcess", pulp.LpMinimize)
    core_vars_2 = {
        c['finishedProduct']: pulp.LpVariable(f"qty2_{c['finishedProduct']}", lowBound=0, cat='Integer')
        for c in available_cores
    }
    yield_vars_2 = {}
    for c in available_cores:
        fp = c['finishedProduct']
        for comp in c.get('components', []):
            pn = comp['componentNumber']
            cap = float(comp.get('quantityNoDim', 0)) / -100.0
            var = pulp.LpVariable(f"yield2_{fp}_{pn}", lowBound=0, cat='Integer')
            yield_vars_2[(fp, pn)] = var
            prob2 += var <= core_vars_2[fp] * cap

    # Demand constraints are the same as in Phase 1
    for pn, req in total_reman_demand.items():
        prob2 += (
            pulp.lpSum(v for (fp2, pn2), v in yield_vars_2.items() if pn2 == pn) >= req,
            f"Demand2_{pn}"
        )

    # Constraint: The total number of cores must equal the minimum found in Phase 1
    prob2 += pulp.lpSum(core_vars_2.values()) == min_cores

    # Objective: Minimize the total number of produced components minus the total demand
    total_produced2 = pulp.lpSum(v for v in yield_vars_2.values())
    total_demand = sum(total_reman_demand.values())
    prob2 += total_produced2 - total_demand

    prob2.solve(pulp.PULP_CBC_CMD(msg=False))
    if pulp.LpStatus[prob2.status] != 'Optimal':
        print("Warning: Phase 2 was infeasible. Falling back to Phase 1 results.")
        return core_vars_1

    return core_vars_2

def build_sourcing_response_dict(
    core_solution_vars: Dict[str, pulp.LpVariable],
    available_cores: List[Dict[str, Any]],
    total_reman_demand: Dict[str, float]
) -> Dict[str, Any]:
    """
    Processes the results of the core optimization into a structured dictionary.

    Args:
        core_solution_vars: The solved decision variables from the PuLP model.
        available_cores: The list of available core BOMs.
        total_reman_demand: A dictionary of required component quantities.

    Returns:
        A dictionary containing the calculated core requirements, required components,
        and leftover components.
    """
    produced = defaultdict(int)
    core_requirements = []
    logging.info("Building sourcing response dictionary... - util")
    for fp, var in core_solution_vars.items():
        qty = safe_to_int(var.varValue or 0.0)
        if qty <= 0:
            continue
        
        bom = next((c for c in available_cores if c['finishedProduct'] == fp), None)
        if not bom:
            continue

        yields = []
        for comp in bom.get('components', []):
            pn = comp['componentNumber']
            cap = float(comp.get('quantityNoDim', 0)) / -100.0
            total_yield = math.floor(qty * cap)
            if total_yield > 0:
                yields.append({
                    'componentNumber': pn,
                    'yieldPerCore': cap,
                    'totalYield': total_yield
                })
                produced[pn] += total_yield
        
        core_requirements.append({
            'coreNumber': fp,
            'quantityToDisassemble': qty,
            'componentYields': yields
        })

    # Create a lookup for component details to get materialType and netWeight
    component_details = {}
    for core in available_cores:
        for comp in core.get('components', []):
            pn = comp.get('componentNumber')
            if pn and pn not in component_details:
                component_details[pn] = {
                    'materialType': comp.get('materialType'),
                    'netWeight': float(comp.get('netWeight', 0.0))
                }

    final_required, final_leftover = [], []
    all_components = sorted(set(total_reman_demand) | set(produced))
    
    for pn in all_components:
        req = total_reman_demand.get(pn, 0)
        pr = produced.get(pn, 0)
        if req > 0:
            final_required.append({'componentNumber': pn, 'required': req, 'produced': pr})
        
        leftover_qty = pr - req
        if leftover_qty > 0:
            details = component_details.get(pn, {})
            unit_weight = details.get('netWeight', 0.0)
            final_leftover.append({
                'componentNumber': pn,
                'quantity': int(leftover_qty),
                'totalNetWeight': leftover_qty * unit_weight,
                'materialType': details.get('materialType')
            })

    return {
        "coreRequirements": core_requirements,
        "finalRequiredComponents": final_required,
        "finalLeftoverComponents": final_leftover
    }

#---------------------------------------------------
# Single Core Optimization
#---------------------------------------------------

def solve_single_core_optimization(
    orders: List[Any],
    all_prod_boms: List[Dict[str, Any]],
    all_core_boms: List[Dict[str, Any]],
    available_core_boms: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Finds the optimal BOM and Core, using pre-fetched available core data.
    This function no longer makes any HTTP requests.
    """
    logging.info("Starting single core optimization with %d pre-fetched available cores.", len(available_core_boms))
    optimal_assignments = {}

    # --- Pre-computation ---
    raw_yields: Dict[str, Dict[str, float]] = {}
    for core in all_core_boms:
        core_id = core.get("finishedProduct")
        if isinstance(core_id, str) and core_id:
            rates: Dict[str, float] = {}
            for comp in core.get("components", []):
                comp_num = comp.get("componentNumber")
                num_dim = comp.get("quantityNoDim")
                if isinstance(comp_num, str) and comp_num and num_dim is not None:
                    rates[comp_num] = abs(float(num_dim)) / 100.0
            
            raw_yields[core_id] = rates

    available_core_ids = {core.get("finishedProduct") for core in available_core_boms}

    # --- Main Loop ---
    for i, order in enumerate(orders):
        product_id, order_qty = order.finalPartNumber, order.quantity
        logging.info("="*50)
        logging.info("Processing Order %d/%d: Product '%s' with Quantity %d", i + 1, len(orders), product_id, order_qty)

        prod_tree = next((b for b in all_prod_boms if b.get('finalPartNumber') == product_id), None)
        if prod_tree is None or order_qty <= 0:
            logging.warning("Skipping '%s': BOM not found or quantity is zero.", product_id)
            continue

        # --- Data Preparation ---
        id_to_num, R = {}, defaultdict(float)
        def _dfs_demand(node: Dict, multiplier: float):
            node_id, part_num = node.get("id", node.get("componentNumber", "")), node.get("componentNumber", "")
            if node_id and part_num: id_to_num[node_id] = part_num
            
            current_req = multiplier * float(node.get("componentQuantity") or 1.0)
            if node_id: R[node_id] += current_req
            
            for child in node.get("components", []): 
                _dfs_demand(child, current_req)
        _dfs_demand(prod_tree, float(order_qty))
        all_component_ids = list(R.keys())

        parents: Set[str] = set()
        def _mark_parents(node: Dict):
            node_id = node.get("id", node.get("componentNumber", ""))
            if node.get("components"):
                parents.add(node_id)
                for child in node.get("components", []): _mark_parents(child)
        _mark_parents(prod_tree)
        leaf_ids = [nid for nid in all_component_ids if nid not in parents]
        logging.info("Product '%s' BOM: Found %d components, %d of which are leaf nodes.", product_id, len(all_component_ids), len(leaf_ids))

        # --- Filter pre-fetched cores for relevance to this product ---
        product_components = {id_to_num[nid] for nid in all_component_ids if nid in id_to_num}
        relevant_core_ids = [
            cid for cid in available_core_ids
            if cid in raw_yields and any(part in raw_yields[cid] for part in product_components)
        ]
        
        if not relevant_core_ids:
            logging.warning(
                "No relevant cores for '%s'. Using non-reman fallback to generate a default BOM.", product_id
            )
            # Generate the best possible non-reman BOM using the existing function.
            best_non_reman_components = filter_best_alternatives(prod_tree.get("components", []))
            
            # Add a placeholder assignment for this product.
            optimal_assignments[product_id] = {
                "bom": {"finalPartNumber": product_id, "components": best_non_reman_components},
                "core": None, # No core is selected
                "reman_reqs": {}, # No remanufacturing requirements
                "core_cost": 0.0 # No cost from cores
            }
            continue
        
        yields = {cid: raw_yields[cid] for cid in relevant_core_ids}
        core_ids = relevant_core_ids
        logging.info("For '%s', filtered to %d relevant cores for solving.", product_id, len(core_ids))

        # --- MILP Setup ---
        M_vals = [math.ceil(d / min(y for y in [yields[c].get(id_to_num[nid],0) for c in core_ids] if y > 0)) for nid, d in R.items() if d > 0 and any(yields[c].get(id_to_num[nid],0) > 0 for c in core_ids)]
        M = max(M_vals) if M_vals else 0

        prob = pulp.LpProblem(f"BOM_Opt_{product_id}", pulp.LpMinimize)
        x = {nid: pulp.LpVariable(f"x_{nid}", cat="Binary") for nid in all_component_ids}
        z = {nid: pulp.LpVariable(f"z_{nid}", cat="Binary") for nid in all_component_ids}
        y = {cid: pulp.LpVariable(f"y_{cid}", cat="Binary") for cid in core_ids}
        q = {cid: pulp.LpVariable(f"q_{cid}", lowBound=0, cat="Integer") for cid in core_ids}
        
        # --- Add Constraints ---
        def _add_bom_constraints(p, node, parent_var):
             children = node.get("components", [])
             alt_groups: Dict[Any, List[Any]] = defaultdict(list)
             standard_children = []
             for ch in children:
                 child_id = ch.get("id", ch.get("componentNumber", ""))
                 vid = x[child_id]
                 if ch.get("alternativeItem") and ch.get("altItemGroup") is not None:
                     alt_groups[ch["altItemGroup"]].append(vid)
                 else:
                     standard_children.append(vid)
             for v in standard_children:
                 p += (v == parent_var) if parent_var is not None else (v == 1)
             for grp in alt_groups.values():
                 p += (pulp.lpSum(grp) == parent_var) if parent_var is not None else (pulp.lpSum(grp) == 1)
             for ch in children:
                 _add_bom_constraints(p, ch, x[ch.get("id", ch.get("componentNumber", ""))])
        _add_bom_constraints(prob, prod_tree, None)
        prob += pulp.lpSum(y.values()) == 1, "Select_Exactly_One_Core"
        for cid in core_ids: prob += q[cid] <= M * y[cid], f"Link_q_y_{cid}"
        for nid in all_component_ids:
            prob += z[nid] <= x[nid], f"Reman_Requires_Selection_{nid}"
            prob += pulp.lpSum(yields[c].get(id_to_num[nid], 0) * q[c] for c in core_ids) >= z[nid] * R[nid], f"Supply_Meets_Demand_{nid}"

        # --- Phase I: Maximize remanufactured leaf nodes ---
        p1 = prob.copy()
        p1.sense = pulp.LpMaximize
        p1.setObjective(pulp.lpSum(z[nid] for nid in leaf_ids))
        p1.solve(pulp.PULP_CBC_CMD(msg=False))
        max_reman_nodes = pulp.value(p1.objective)
        if not isinstance(max_reman_nodes, (int, float)):
            logging.error("Skipping '%s': Solver Phase 1 failed.", product_id)
            continue

        # --- Phase II: Minimize total cores for max reman ---
        p2 = prob.copy()
        p2 += pulp.lpSum(z[nid] for nid in leaf_ids) >= max_reman_nodes, "Fix_Max_Reman"
        p2.setObjective(pulp.lpSum(q.values()))
        p2.solve(pulp.PULP_CBC_CMD(msg=False))
        min_cores_qty = pulp.value(p2.objective)
        if not isinstance(min_cores_qty, (int, float)):
            logging.error("Skipping '%s': Solver Phase 2 failed.", product_id)
            continue
            
        # --- Phase III: Minimize BOM complexity ---
        p3 = prob.copy()
        p3 += pulp.lpSum(z[nid] for nid in leaf_ids) >= max_reman_nodes, "Fix_Max_Reman_P3"
        p3 += pulp.lpSum(q.values()) <= min_cores_qty, "Fix_Min_Cores_P3"
        p3.setObjective(pulp.lpSum(x[nid] for nid in leaf_ids))
        p3.solve(pulp.PULP_CBC_CMD(msg=False))
        
        # --- Extract Results ---
        if p3.status != pulp.LpStatusOptimal:
            logging.warning("Skipping '%s': Final optimization was not optimal.", product_id)
            continue
        
        sel_core = next((c for c in core_ids if (y[c].value() or 0) > 0.5), None)
        if not sel_core:
            logging.warning("Skipping '%s': Could not determine selected core from results.", product_id)
            continue

        def _prune_bom(node: Dict) -> Optional[Dict]:
             node_id = node.get("id", node.get("componentNumber", ""))
             if node_id in x and (x[node_id].value() or 0) < 0.5: return None
             pruned = {k: v for k, v in node.items() if k != "components"}
             pruned["components"] = [pc for c in node.get("components",[]) if (pc := _prune_bom(c))]
             return pruned
        golden_bom = _prune_bom(prod_tree) or {}

        reman_reqs_per_unit = {id_to_num[nid]: R[nid]/order_qty for nid in leaf_ids if (z[nid].value() or 0) > 0.5 and nid in id_to_num}
        total_core_qty = q[sel_core].value() or 0
        core_cost_per_unit = total_core_qty / order_qty if order_qty > 0 else 0
        logging.info("Result for '%s': Selected Core '%s', Total Qty %d. Found %d reman components.", product_id, sel_core, total_core_qty, len(reman_reqs_per_unit))

        optimal_assignments[product_id] = {
            "bom": golden_bom, "core": sel_core,
            "reman_reqs": reman_reqs_per_unit, "core_cost": core_cost_per_unit
        }
        logging.info("Successfully generated optimal assignment for '%s'.", product_id)

    logging.info("Single core optimization complete. Found assignments for %d out of %d products.", len(optimal_assignments), len(orders))
    return optimal_assignments

def solve_single_core_optimization_mass(
    orders: List[Any],
    all_prod_boms: List[Dict[str, Any]],
    all_core_boms: List[Dict[str, Any]],
    available_core_boms: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Mass-target variant:
    Phase I:   Maximize total remanufactured MASS of leaf components (rolled-up qty * netWeight).
    Phase II:  Minimize total cores used, subject to Phase I optimum.
    Phase III: Minimize BOM complexity (same as before).
    Returns the same structure as the quantity-target function.
    """
    logging.info("Starting single core optimization (MASS target) with %d pre-fetched available cores.", len(available_core_boms))
    optimal_assignments = {}

    # --- Pre-computation over cores ---
    raw_yields: Dict[str, Dict[str, float]] = {}
    for core in all_core_boms:
        core_id = core.get("finishedProduct")
        if isinstance(core_id, str) and core_id:
            rates: Dict[str, float] = {}
            for comp in core.get("components", []):
                comp_num = comp.get("componentNumber")
                num_dim = comp.get("quantityNoDim")
                if isinstance(comp_num, str) and comp_num and num_dim is not None:
                    rates[comp_num] = abs(float(num_dim)) / 100.0
            raw_yields[core_id] = rates

    available_core_ids = {core.get("finishedProduct") for core in available_core_boms}

    # --- Main Loop (per order) ---
    for i, order in enumerate(orders):
        product_id, order_qty = order.finalPartNumber, order.quantity
        logging.info("="*50)
        logging.info("Processing Order %d/%d: Product '%s' with Quantity %d", i + 1, len(orders), product_id, order_qty)

        prod_tree = next((b for b in all_prod_boms if b.get('finalPartNumber') == product_id), None)
        if prod_tree is None or order_qty <= 0:
            logging.warning("Skipping '%s': BOM not found or quantity is zero.", product_id)
            continue

        # --- Demand roll-up + id map ---
        id_to_num, R = {}, defaultdict(float)

        def _dfs_demand(node: Dict, multiplier: float):
            node_id = node.get("id", node.get("componentNumber", ""))
            part_num = node.get("componentNumber", "")
            if node_id and part_num:
                id_to_num[node_id] = part_num

            current_req = multiplier * float(node.get("componentQuantity") or 1.0)
            if node_id:
                R[node_id] += current_req

            for child in node.get("components", []):
                _dfs_demand(child, current_req)

        _dfs_demand(prod_tree, float(order_qty))
        all_component_ids = list(R.keys())

        # --- Identify leaves ---
        parents: Set[str] = set()
        def _mark_parents(node: Dict):
            node_id = node.get("id", node.get("componentNumber", ""))
            if node.get("components"):
                parents.add(node_id)
                for child in node.get("components", []):
                    _mark_parents(child)
        _mark_parents(prod_tree)
        leaf_ids = [nid for nid in all_component_ids if nid not in parents]
        logging.info("Product '%s' BOM: Found %d components, %d of which are leaf nodes.", product_id, len(all_component_ids), len(leaf_ids))

        # --- Collect netWeight per node ---
        W: Dict[str, float] = {}
        def _dfs_weights(node: Dict):
            nid = node.get("id", node.get("componentNumber", ""))
            if nid:
                try:
                    W[nid] = float(node.get("netWeight") or 0.0)
                except (TypeError, ValueError):
                    W[nid] = 0.0
            for child in node.get("components", []):
                _dfs_weights(child)
        _dfs_weights(prod_tree)

        # --- Filter pre-fetched cores for relevance ---
        product_components = {id_to_num[nid] for nid in all_component_ids if nid in id_to_num}
        relevant_core_ids = [
            cid for cid in available_core_ids
            if cid in raw_yields and any(part in raw_yields[cid] for part in product_components)
        ]
        if not relevant_core_ids:
            logging.warning(
                "No relevant cores for '%s'. Using non-reman fallback to generate a default BOM.", product_id
            )
            # Generate the best possible non-reman BOM using the existing function.
            best_non_reman_components = filter_best_alternatives(prod_tree.get("components", []))
            
            optimal_assignments[product_id] = {
                "bom": {"finalPartNumber": product_id, "components": best_non_reman_components},
                "core": None,
                "reman_reqs": {},
                "core_cost": 0.0 
            }
            continue

        yields = {cid: raw_yields[cid] for cid in relevant_core_ids}
        core_ids = relevant_core_ids
        logging.info("For '%s', filtered to %d relevant cores for solving.", product_id, len(core_ids))

        # --- MILP setup  ---
        M_vals = [
            math.ceil(d / min(y for y in [yields[c].get(id_to_num[nid], 0) for c in core_ids] if y > 0))
            for nid, d in R.items()
            if d > 0 and any(yields[c].get(id_to_num[nid], 0) > 0 for c in core_ids)
        ]
        M = max(M_vals) if M_vals else 0

        prob = pulp.LpProblem(f"BOM_Opt_{product_id}", pulp.LpMinimize)
        x = {nid: pulp.LpVariable(f"x_{nid}", cat="Binary") for nid in all_component_ids}
        z = {nid: pulp.LpVariable(f"z_{nid}", cat="Binary") for nid in all_component_ids}
        y = {cid: pulp.LpVariable(f"y_{cid}", cat="Binary") for cid in core_ids}
        q = {cid: pulp.LpVariable(f"q_{cid}", lowBound=0, cat="Integer") for cid in core_ids}

        # --- BOM structure constraints ---
        def _add_bom_constraints(p, node, parent_var):
            children = node.get("components", [])
            alt_groups: Dict[Any, List[Any]] = defaultdict(list)
            standard_children = []
            for ch in children:
                child_id = ch.get("id", ch.get("componentNumber", ""))
                vid = x[child_id]
                if ch.get("alternativeItem") and ch.get("altItemGroup") is not None:
                    alt_groups[ch["altItemGroup"]].append(vid)
                else:
                    standard_children.append(vid)
            # Standard children follow parent; at root they’re required
            for v in standard_children:
                p += (v == parent_var) if parent_var is not None else (v == 1)
            # Exactly-one alt per group when parent is selected; one at root
            for grp in alt_groups.values():
                p += (pulp.lpSum(grp) == parent_var) if parent_var is not None else (pulp.lpSum(grp) == 1)
            # Recurse
            for ch in children:
                _add_bom_constraints(p, ch, x[ch.get("id", ch.get("componentNumber", ""))])

        _add_bom_constraints(prob, prod_tree, None)

        # Exactly one core selected + linking/bounds 
        prob += pulp.lpSum(y.values()) == 1, "Select_Exactly_One_Core"
        for cid in core_ids:
            prob += q[cid] <= M * y[cid], f"Link_q_y_{cid}"
        for nid in all_component_ids:
            prob += z[nid] <= x[nid], f"Reman_Requires_Selection_{nid}"
            prob += pulp.lpSum(yields[c].get(id_to_num[nid], 0) * q[c] for c in core_ids) >= z[nid] * R[nid], f"Supply_Meets_Demand_{nid}"

        # ========== Phase I: Maximize REMAN MASS  ==========
        p1 = prob.copy()
        p1.sense = pulp.LpMaximize
        reman_mass_expr = pulp.lpSum(z[nid] * R[nid] * W.get(nid, 0.0) for nid in leaf_ids)
        p1.setObjective(reman_mass_expr)
        p1.solve(pulp.PULP_CBC_CMD(msg=False))
        max_reman_mass = pulp.value(reman_mass_expr)
        if not isinstance(max_reman_mass, (int, float)):
            logging.error("Skipping '%s': Solver Phase 1 (mass) failed.", product_id)
            continue

        # ========== Phase II: Minimize total cores for max reman MASS ==========
        p2 = prob.copy()
        p2 += pulp.lpSum(z[nid] * R[nid] * W.get(nid, 0.0) for nid in leaf_ids) >= max_reman_mass, "Fix_Max_Reman_Mass"
        p2.setObjective(pulp.lpSum(q.values()))
        p2.solve(pulp.PULP_CBC_CMD(msg=False))
        min_cores_qty = pulp.value(p2.objective)
        if not isinstance(min_cores_qty, (int, float)):
            logging.error("Skipping '%s': Solver Phase 2 failed.", product_id)
            continue

        # ========== Phase III: Minimize BOM complexity  ==========
        p3 = prob.copy()
        p3 += pulp.lpSum(z[nid] * R[nid] * W.get(nid, 0.0) for nid in leaf_ids) >= max_reman_mass, "Fix_Max_Reman_Mass_P3"
        p3 += pulp.lpSum(q.values()) <= min_cores_qty, "Fix_Min_Cores_P3"
        golden_mass_expr = pulp.lpSum(x[nid] * R[nid] * W.get(nid, 0.0) for nid in leaf_ids)
        p3.setObjective(golden_mass_expr)
        p3.solve(pulp.PULP_CBC_CMD(msg=False))

        # --- Extract results---
        if p3.status != pulp.LpStatusOptimal:
            logging.warning("Skipping '%s': Final optimization was not optimal.", product_id)
            continue

        sel_core = next((c for c in core_ids if (y[c].value() or 0) > 0.5), None)
        if not sel_core:
            logging.warning("Skipping '%s': Could not determine selected core from results.", product_id)
            continue

        def _prune_bom(node: Dict) -> Optional[Dict]:
            node_id = node.get("id", node.get("componentNumber", ""))
            if node_id in x and (x[node_id].value() or 0) < 0.5:
                return None
            pruned = {k: v for k, v in node.items() if k != "components"}
            pruned["components"] = [pc for c in node.get("components", []) if (pc := _prune_bom(c))]
            return pruned

        golden_bom = _prune_bom(prod_tree) or {}

        reman_reqs_per_unit = {
            id_to_num[nid]: R[nid] / order_qty
            for nid in leaf_ids
            if (z[nid].value() or 0) > 0.5 and nid in id_to_num
        }
        total_core_qty = q[sel_core].value() or 0
        core_cost_per_unit = total_core_qty / order_qty if order_qty > 0 else 0

        logging.info(
            "Result for '%s': Selected Core '%s', Total Qty %d. Max reman mass %.3f.",
            product_id, sel_core, total_core_qty, float(max_reman_mass or 0.0)
        )

        optimal_assignments[product_id] = {
            "bom": golden_bom, "core": sel_core,
            "reman_reqs": reman_reqs_per_unit, "core_cost": core_cost_per_unit
        }
        logging.info("Successfully generated optimal assignment for '%s'.", product_id)

    logging.info("Single core (MASS) optimization complete. Found assignments for %d out of %d products.", len(optimal_assignments), len(orders))
    return optimal_assignments

def build_single_core_response(
    optimal_assignments: Dict[str, Any],
    orders: List[Any],
    all_prod_boms: List[Dict[str, Any]],
    all_core_boms: List[Dict[str, Any]]
) -> Tuple[Dict[str, Any], Dict[str, Any], list]:
    """
    Builds the two main response dictionaries, now with detailed logging.
    """
    logging.info("--- Building Final API Response ---")
    logging.info("Received %d optimal assignments to process.", len(optimal_assignments))
    request_quantities = {o.finalPartNumber: o.quantity for o in orders}
    reqs_set = set(request_quantities.keys())

    # --- Part 1: Calculations for the OptimalBOMResponse ---
    master_reman_list = {c["componentNumber"] for core in all_core_boms for c in core.get("components",[]) if "componentNumber" in c}
    logging.info("Created master list of %d possible remanufacturable components.", len(master_reman_list))
    
    part_map: Dict[str, Set[str]] = defaultdict(set)
    for bom in all_prod_boms:
        fpn = bom.get("finalPartNumber")
        if isinstance(fpn, str) and fpn in reqs_set:
            def find_parts(node: Dict, current_fpn: str):
                part_num = node.get("componentNumber")
                if part_num and part_num in master_reman_list: part_map[part_num].add(current_fpn)
                for sub_comp in node.get("components", []): find_parts(sub_comp, current_fpn)
            find_parts(bom, fpn)

    relevant_parts = sorted([p for p, prods in part_map.items() if prods & reqs_set])
    logging.info("Identified %d relevant parts across the ordered products.", len(relevant_parts))

    fg_requirements_agg: Dict[str, Dict[str, float]] = defaultdict(dict)
    for fpn, assignment in optimal_assignments.items():
        qty = request_quantities.get(fpn, 0)
        for part, req_qty in assignment.get("reman_reqs", {}).items():
            fg_requirements_agg[fpn][part] = qty * req_qty

    assigns = []
    for part in relevant_parts:
        assigned_to = sorted([fpn for fpn, reqs in fg_requirements_agg.items() if part in reqs])
        total_qty = sum(fg_requirements_agg.get(fpn, {}).get(part, 0.0) for fpn in assigned_to)
        assigns.append({"componentNumber": part, "assignmentDetails": {"containedIn": sorted(list(part_map.get(part,set()))), "assignedTo": assigned_to, "Qty": total_qty}})
    logging.info("Created %d 'fgAssignments' entries.", len(assigns))
    def flag_reman_components(components_list, reman_set):
        """Recursively adds the 'isReman' flag to components."""
        if not components_list:
            return
        for component in components_list:
            part_num = component.get("componentNumber")
            component["isReman"] = part_num in reman_set
            
            if "components" in component:
                flag_reman_components(component.get("components", []), reman_set)
    optimal_boms = []
    for fpn, assignment in optimal_assignments.items():
        golden_bom = assignment.get("bom", {})
        
        flag_reman_components(golden_bom.get("components", []), master_reman_list)
        reman_reqs = assignment.get("reman_reqs", {})
        qty = request_quantities.get(fpn, 0)
        optimal_boms.append({
            "finalPartNumber": fpn, 
            "components": golden_bom.get("components",[]),
            "fgCount": sum(reman_reqs.values()),
            "totalFGCount": sum(reman_reqs.values()) * qty
        })
    logging.info("Created %d 'optimalBoms' entries.", len(optimal_boms))

    bom_response_dict = {
        "fgPartsPerBom": [{"productNumber": o.finalPartNumber, "parts": sorted([p for p in relevant_parts if o.finalPartNumber in part_map.get(p,set())])} for o in orders],
        "commonFgParts": sorted([p for p in relevant_parts if len(part_map.get(p,set()) & reqs_set) > 1]),
        "fgAssignments": assigns,
        "fgRequirements": {p: [{"componentNumber":c, "Qty":q} for c,q in comps.items()] for p,comps in fg_requirements_agg.items()},
        "optimalBoms": optimal_boms
    }
    logging.info("BOM Response preparation complete.")

    # Create a lookup for component details to get materialType and netWeight
    component_details = {}
    for core in all_core_boms:
        for comp in core.get('components', []):
            pn = comp.get('componentNumber')
            if pn and pn not in component_details:
                component_details[pn] = {
                    'materialType': comp.get('materialType'),
                    'netWeight': float(comp.get('netWeight', 0.0))
                }

    # --- Part 2: Calculations for the OptimalSourcingResponse ---
    
    core_yields_map = {
        c.get("finishedProduct"): {
            comp.get("componentNumber"): abs(float(comp.get("quantityNoDim", 0)) / 100.0)
            for comp in c.get("components", []) if comp.get("componentNumber") and comp.get("quantityNoDim") is not None
        }
        for c in all_core_boms if c.get("finishedProduct")
    }
    
    total_reman_demand, total_core_reqs = defaultdict(float), defaultdict(float)
    for fpn, assignment in optimal_assignments.items():
        qty = request_quantities.get(fpn, 0)
        core = assignment.get("core")
        if core:
            total_core_reqs[core] += qty * assignment.get("core_cost", 0)
        for part, req_qty in assignment.get("reman_reqs", {}).items():
            if core and part in core_yields_map.get(core, {}):
                total_reman_demand[part] += qty * req_qty

    total_produced = defaultdict(float)
    for core_num, num_to_disassemble in total_core_reqs.items():
        logging.info("Core '%s' requires %.2f units to be disassembled.", core_num, num_to_disassemble)
        yields = core_yields_map.get(core_num, {})
        for component, yield_per_core in yields.items():
            total_produced[component] += math.floor(num_to_disassemble * yield_per_core)
    
    final_required, final_leftover = [], []
    all_components = sorted(set(total_reman_demand) | set(total_produced))
    for pn in all_components:
        req, pr = total_reman_demand.get(pn, 0), total_produced.get(pn, 0)
        if req > 0:
            final_required.append({'componentNumber': pn, 'required': req, 'produced': pr})
        leftover_qty = pr - req
        if leftover_qty > 0:
            details = component_details.get(pn, {})
            unit_weight = details.get('netWeight', 0.0)
            final_leftover.append({
                'componentNumber': pn,
                'quantity': safe_to_int(leftover_qty),
                'totalNetWeight': leftover_qty * unit_weight,
                'materialType': details.get('materialType')
            })
    logging.info("Sourcing analysis: %d components required, %d components have leftovers.", len(final_required), len(final_leftover))
    
    sourcing_response_dict = {
        "coreRequirements": [
            {
                "coreNumber": core,
                "quantityToDisassemble": safe_to_int(qty), 
                "componentYields": [
                    {
                        "componentNumber": comp,
                        "yieldPerCore": yld,
                        "totalYield": safe_to_int(yld * qty)
                    }
                    for comp, yld in core_yields_map.get(core, {}).items()
                ]
            }
            for core, qty in total_core_reqs.items()
        ],
        "finalRequiredComponents": final_required,
        "finalLeftoverComponents": final_leftover,
    }
    logging.info("Sourcing Response preparation complete.")
    logging.info("--- Response Building Finished ---")
    
    # --- Build coreMatch list ---
    core_match = []
    for fpn, assignment in optimal_assignments.items():
        core = assignment.get("core")
        if core:
            core_match.append({
                "finalPartNumber": fpn,
                "finishedProduct": core
            })

    return bom_response_dict, sourcing_response_dict, core_match