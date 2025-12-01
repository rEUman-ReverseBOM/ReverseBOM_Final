<script setup>
import { ref } from "vue";
import ProductSideBar from "@/components/productSideBar.vue";
import ProductYieldResults from "@/components/productYieldResults.vue";

const optimalBOMs = ref(null);
const coreResults = ref(null);
const coreMatching = ref(null);
const loading = ref(false);
const error = ref("");
const singleCoreMatching = ref(false);
console.log("[MainView] Component initialized");

async function handleSidebarSubmit(formData) {
  const {
    entries,
    options: { singleCoreMatching: scm, allowReconditionedConflict },
  } = formData;

  singleCoreMatching.value = scm;

  console.log("[MainView] handleSidebarSubmit called with formData:", formData);
  console.time("[MainView] handleSidebarSubmit duration");

  error.value = "";
  optimalBOMs.value = null;
  coreResults.value = null;
  loading.value = true;
  console.log("[MainView] State before fetch -> loading:", loading.value);

  try {
    console.time("[MainView] payload preparation");

    const payload = {
      singleCoreSelection: singleCoreMatching.value,
      conflictSelection: allowReconditionedConflict,
      BOMRequest: entries.map((e) => ({
        finalPartNumber: e.partNumber,
        quantity: Number(e.quantity),
      })),
    };

    console.timeEnd("[MainView] payload preparation");
    console.log("[MainView] Prepared payload:", payload);

    let endpointUrl = "";
    if (singleCoreMatching.value) {
      console.log(
        "[MainView] Single core selection is TRUE. Using new combined endpoint."
      );
      endpointUrl = "http://127.0.0.1:8001/prod-bom/optimal-single-core";
    } else {
      console.log(
        "[MainView] Single core selection is FALSE. Using original sequential endpoint."
      );
      endpointUrl =
        "http://127.0.0.1:8001/sourcing/optimal-core-requirements-with-bom";
    }

    console.time("[MainView] fetch optimization");
    console.log(`[MainView] Fetching from endpoint: ${endpointUrl}`);
    const resp = await fetch(endpointUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    console.timeEnd("[MainView] fetch optimization");
    console.log("[MainView] Response status:", resp.status);

    console.time("[MainView] parse JSON");
    if (!resp.ok) {
      const errorData = await resp.json().catch(() => null);
      const detail = errorData?.detail || `HTTP error! Status: ${resp.status}`;
      console.timeEnd("[MainView] parse JSON");
      throw new Error(detail);
    }
    const {
      optimalBOMResponse,
      optimalSourcingResponse,
      coreMatching: apiCoreMatching,
    } = await resp.json();
    console.timeEnd("[MainView] parse JSON");
    console.log("[MainView] Received optimalBOMResponse:", optimalBOMResponse);
    console.log(
      "[MainView] Received optimalSourcingResponse:",
      optimalSourcingResponse
    );
    console.log("[MainView] Received coreMatching:", apiCoreMatching);

    optimalBOMs.value = optimalBOMResponse;
    coreResults.value = optimalSourcingResponse;
    coreMatching.value = apiCoreMatching;
  } catch (e) {
    console.error("[MainView] Error in handleSidebarSubmit:", e);
    error.value = e.message;
    console.log("[MainView] Error message set:", error.value);
  } finally {
    loading.value = false;
    console.log("[MainView] Loading complete, loading:", loading.value);
    console.timeEnd("[MainView] handleSidebarSubmit duration");
  }
}
</script>

<template>
  <div class="layout-sidebar-main">
    <ProductSideBar class="sidebar" @submit-entries="handleSidebarSubmit" />

    <div class="main-content">
      <ProductYieldResults
        :loading="loading"
        :error="error"
        :optimalBOMs="optimalBOMs"
        :coreResults="coreResults"
        :coreMatching="coreMatching"
        :singleCoreMatching="singleCoreMatching"
      />

      <div class="about-container">
        <h2>About The Results</h2>
        <h3>Selected Product & Golden BOMs</h3>
        <p>
          This shows the optimal assembly ("Golden BOM") structure for the
          selected products to maximise the quantity of reconditioned components
          used across all assemblies. Alternative groups are selected based on
          the assignment of common reconditioned components, which is then
          iterated through all possible combinations. The toggle for “Direct
          Product to Core Matching” allows only one core selection per product,
          with the core and BOM selected to maximise the quantity of
          remanufactured components from this limitation, this is the
          “Traditional” remanufacturing process. the “Allow remanufactured
          components conflict” toggle allows a single reconditioned part number
          to be allocated to multiple product assemblies, increasing
          reconditioned component volume, but also disassemblies. This section
          returns a complete BOM for each product detailing all parts required
          for assembly in the optimal configuration.
        </p>
        <h3>Cores to Disassemble</h3>
        <p>
          This shows the results for the optimal selection of cores to
          disassemble. This is optimised based on the toggle selection criteria
          and:
        </p>
        <div class="list">
          <ol>
            <li>Maximises the quantity of reconditioned components.</li>
            <li>Minimises the number of core disassemblies.</li>
            <li>Minimises the number of end components.</li>
          </ol>
        </div>
        <p>
          PULP is used to determine the optimal core selection, with the results
          below showing the cores, component yield rate, and total quantity
          produced.
        </p>
        <h3>Component Requirement vs Production</h3>
        <p>
          This shows the reconditioned components and required quantities, based
          on the "Golden BOM", compared to the components produced from the core
          disassemblies. This gives assurance that the minimum demand is met for
          the required components.
        </p>
        <h3>Surplus Components</h3>
        <p>
          This shows the components and quantities remaining after the required
          components ("Demand") is subtracted. These will be the components that
          are either discarded or added to inventory.
        </p>
        <h3>BOM Flowcharts</h3>
        <p>
          This shows the tree structures for the product "Golden BOMs" detailing
          component levels,and child and parent pairs. The "Show full BOM“
          button shows the selected configuration in comparison to the full BOM
          containing all alternative component groups. Reconditioned components
          are outlined in red for visibility. Branch colours outline the
          alternate group IDs for alternate components, when the Full BOM view
          is selected, alternate choices on the same level are clearly visibly
          by matching colour.
        </p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.layout-sidebar-main {
  display: grid;
  grid-template-columns: 350px 1fr;
  height: 100%;
}

.sidebar {
  background-color: var(--vt-c-black-mute);
  overflow-y: auto;
  padding: 1rem;
}

.main-content {
  padding: 1rem;
  height: 100%;
  overflow-y: auto;
}

.about-container {
  border: 2px solid #bbb;
  border-radius: 8px;
  padding: 2em;
  background: var(--color-background-soft);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
  max-width: 700px;
  margin: 0 auto 1rem auto;
}
.about-container h3 {
  margin-top: 1em;
  text-align: center;
}
.about-container h2 {
  margin-top: 0em;
}
.about-container p {
  margin-top: 0em;
  text-align: center;
}

.list {
  display: flex;
  justify-content: center;
  align-items: center;
}
</style>
