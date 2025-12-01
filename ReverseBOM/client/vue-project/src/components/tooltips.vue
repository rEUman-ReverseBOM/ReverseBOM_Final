<script>
export const tooltips = {
  goldenBOMs: `This section shows the results of the BOM selection solver for each reconditioned product in the search query. This is formatted in a hierarchical BOM structure with reconditioned components highlighted for easy identification.`,

  assignments: `Displays how reconditioned components are optimally assigned to each product, including the allocation of common components that can be used in multiple assemblies. This helps ensure the best use of available reconditioned parts.`,

  cores: `Lists the core products that should be disassembled to meet the demand for remanufactured components. The table shows the required quantity to disassemble for each core and, when expanded, the yield of each component from those cores.`,

  requirements: `Compares the total required quantity of each remanufactured component (to fulfil all product demands) with the total quantity produced from the disassembly plan. This helps identify any shortages or surpluses in the plan.`,

  surplus: `Shows components that will be left over after all requirements have been fulfilled. These are surplus parts resulting from the disassembly process that are not needed for current production.`,

  flow: `Provides a flowchart visualization for each product's BOM, illustrating the structure and relationships between assemblies and components in the optimal configuration.\n colours represent alternate groups, this is shown in the full BOM view.\n Weights are rolled up through parent components to the top level, showing the total weight of each assembly.\n The flowchart also indicates alternative items and their groupings, allowing for total calculation.`,

  singleCoreMatching: `When enabled, each finished product will be matched to a single core for remanufacturing, ensuring one-to-one mapping. Disabling allows more flexible matching across multiple cores.`,

  allowReconditionedConflict: `When enabled, the same reconditioned component can be assigned to multiple products, even if this creates a conflict. Disable for stricter, conflict-free assignments.`,

  solverTargetMass: `Sets the solver's optimization target to minimize the total mass of new components used. This MILP solver prioritizes the use of reconditioned parts to achieve the lowest overall weight.`,

  solverTargetQuantity: `Sets the solver's optimization target to minimize the total number of new components used. This MILP solver prioritizes the use of reconditioned parts to achieve the lowest overall part count.`,
};
</script>
