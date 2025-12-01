<script setup>
import { ref, computed, provide, onMounted, watch } from "vue";
import GoldenBomTreeItem from "./GoldenBomTreeItem.vue";
import FlowExample from "./FlowExample.vue";
import { tooltips } from "./tooltips.vue";

const props = defineProps({
  loading: Boolean,
  error: String,
  optimalBOMs: Object,
  coreResults: Object,
  coreMatching: Array,
  singleCoreMatching: Boolean,
});
console.log("[BOMViewer] Initializing component with props:", {
  loading: props.loading,
  error: props.error,
  optimalBOMs: props.optimalBOMs,
  coreResults: props.coreResults,
  coreMatching: props.coreMatching,
});

watch(
  () => props.loading,
  (val) => console.log("[BOMViewer] loading changed:", val)
);
watch(
  () => props.error,
  (val) => console.log("[BOMViewer] error changed:", val)
);
watch(
  () => props.optimalBOMs,
  (val) => console.log("[BOMViewer] optimalBOMs updated:", val)
);
watch(
  () => props.coreResults,
  (val) => console.log("[BOMViewer] coreResults updated:", val)
);
watch(
  () => [props.singleCoreMatching, props.coreMatching],
  ([newSingle, newCore]) => {
    console.log(
      "[BOMViewer] WATCHER singleCoreMatching:",
      newSingle,
      "| coreMatching:",
      newCore,
      "| coreMatching.length:",
      newCore ? newCore.length : "undefined"
    );
  }
);

onMounted(() => {
  console.log("[BOMViewer] Component mounted");
});

const expandedProducts = ref(new Set());
const expandedCores = ref(new Set());
const expandedSections = ref({
  goldenBOMs: true,
  assignments: true,
  cores: true,
  requirements: true,
  surplus: true,
  flow: true,
});
const expandedProductFlows = ref({});

function toggleSection(sectionName) {
  const before = expandedSections.value[sectionName];
  expandedSections.value[sectionName] = !before;
  console.log(`[BOMViewer] toggleSection('${sectionName}') ->`, !before);
}
function toggleProductFlow(index) {
  const before = !!expandedProductFlows.value[index];
  expandedProductFlows.value[index] = !before;
  console.log(`[BOMViewer] toggleProductFlow(${index}) ->`, !before);
}

const remanList = computed(() => {
  const api = props.optimalBOMs;
  if (!api || !Array.isArray(api.fgPartsPerBom)) {
    console.log(
      "[BOMViewer] remanList computed: no data, returning empty array"
    );
    return [];
  }
  const list = api.fgPartsPerBom.map((item) => item.parts).flat();
  console.log(`[BOMViewer] remanList computed: found ${list.length} parts`);
  return list;
});
provide("remanList", remanList);

const expandAllState = ref(false);
const collapseAllState = ref(false);

function expandAll() {
  console.log("[BOMViewer] expandAll triggered");
  collapseAllState.value = false;
  expandAllState.value = true;
  setTimeout(() => (expandAllState.value = false), 50);
}
function collapseAll() {
  console.log("[BOMViewer] collapseAll triggered");
  expandAllState.value = false;
  collapseAllState.value = true;
  setTimeout(() => (collapseAllState.value = false), 50);
}
function logCoreMatchingStatus() {
  console.log(
    "[BOMViewer] singleCoreMatching:",
    props.singleCoreMatching,
    "| coreMatching:",
    props.coreMatching,
    "| coreMatching.length:",
    props.coreMatching ? props.coreMatching.length : "undefined"
  );
  return "";
}
function toggleProductRow(partNumber) {
  const expanded = expandedProducts.value.has(partNumber);
  if (expanded) {
    expandedProducts.value.delete(partNumber);
  } else {
    expandedProducts.value.add(partNumber);
  }
  console.log(`[BOMViewer] toggleProductRow('${partNumber}') ->`, !expanded);
}
function toggleCoreRow(coreNumber) {
  const expanded = expandedCores.value.has(coreNumber);
  if (expanded) {
    expandedCores.value.delete(coreNumber);
  } else {
    expandedCores.value.add(coreNumber);
  }
  console.log(`[BOMViewer] toggleCoreRow('${coreNumber}') ->`, !expanded);
}

const selectedCoreMap = computed(() => {
  if (!props.coreMatching || !props.coreMatching.length) return {};
  const map = {};
  for (const entry of props.coreMatching) {
    map[entry.finalPartNumber] = entry.finishedProduct;
  }
  return map;
});

const showTooltip = ref(false);
const tooltipX = ref(0);
const tooltipY = ref(0);
const tooltipSection = ref("");

function onTitleMouseOver(event, section) {
  showTooltip.value = true;
  tooltipSection.value = section;
  tooltipX.value = event.clientX + 10;
  tooltipY.value = event.clientY + 10;
}
function onTitleMouseMove(event) {
  tooltipX.value = event.clientX + 10;
  tooltipY.value = event.clientY + 10;
}
function onTitleMouseOut() {
  showTooltip.value = false;
  tooltipSection.value = "";
}
</script>

<template>
  <div>
    <div v-if="loading" class="spinner-container">
      <div class="spinner"></div>
      <p>Loading...</p>
    </div>

    <div v-if="error" style="color: red; margin-bottom: 1em">{{ error }}</div>
    <div v-if="optimalBOMs">
      <div class="about-container">
        <h2
          @click="toggleSection('goldenBOMs')"
          class="expandable-title"
          @mouseover="(event) => onTitleMouseOver(event, 'goldenBOMs')"
          @mousemove="onTitleMouseMove"
          @mouseleave="onTitleMouseOut"
        >
          <span class="expand-icon">{{
            expandedSections.goldenBOMs ? "▼" : "▶"
          }}</span>
          Selected Products & Golden BOMs
        </h2>
        <div
          v-if="showTooltip && tooltipSection === 'goldenBOMs'"
          :style="`position: fixed; top: ${tooltipY}px; left: ${tooltipX}px; background: #222; color: #fff; padding: 0.7em 1em; border-radius: 6px; z-index: 1000; font-size: 0.95em; max-width: 320px; pointer-events: none;`"
        >
          {{ tooltips.goldenBOMs }}
        </div>
        <div v-if="expandedSections.goldenBOMs">
          <p>
            Optimal assembly structure for each requested product to maximise
            remanufactured parts.
          </p>
          <table class="results-table">
            <thead>
              <tr>
                <th style="width: 40px"></th>
                <th>Final Part Number</th>
                <th>Total Reconditioned Parts per Unit</th>
                <th
                  v-if="
                    singleCoreMatching && coreMatching && coreMatching.length
                  "
                >
                  Selected Core
                </th>
              </tr>
            </thead>
            <tbody>
              <template
                v-for="bom in optimalBOMs.optimalBoms"
                :key="bom.finalPartNumber"
              >
                <tr
                  @click="toggleProductRow(bom.finalPartNumber)"
                  class="expandable-row"
                >
                  <td>
                    <span class="expand-icon">{{
                      expandedProducts.has(bom.finalPartNumber) ? "▼" : "▶"
                    }}</span>
                  </td>
                  <td>{{ bom.finalPartNumber }}</td>
                  <td>{{ bom.fgCount }}</td>
                  <td
                    v-if="
                      singleCoreMatching && coreMatching && coreMatching.length
                    "
                  >
                    {{ selectedCoreMap[bom.finalPartNumber] || "—" }}
                  </td>
                </tr>
                <tr
                  v-if="expandedProducts.has(bom.finalPartNumber)"
                  class="details-row"
                >
                  <td
                    :colspan="
                      singleCoreMatching && coreMatching && coreMatching.length
                        ? 4
                        : 3
                    "
                  >
                    <div class="details-container">
                      <div
                        style="
                          display: flex;
                          align-items: center;
                          gap: 1em;
                          margin-bottom: 1em;
                        "
                      >
                        <h4>Golden BOM for {{ bom.finalPartNumber }}</h4>
                        <div style="flex: 1"></div>
                        <button @click="expandAll" class="action-button">
                          Expand All
                        </button>
                        <button @click="collapseAll" class="action-button">
                          Collapse All
                        </button>
                      </div>
                      <table class="tree-table">
                        <thead>
                          <tr>
                            <th>Component Number</th>
                            <th>Description</th>
                            <th>Level</th>
                            <th>Quantity</th>
                            <th>Unit</th>
                            <th>Phantom Item</th>
                            <th>Assembly Indicator</th>
                            <th>Net Weight</th>
                            <th>Weight Unit</th>
                            <th>Priority</th>
                            <th>Usage Probability</th>
                            <th>Alternative Item</th>
                            <th>Alt Item Group</th>
                            <th>Material Type</th>
                          </tr>
                        </thead>
                        <tbody>
                          <GoldenBomTreeItem
                            v-for="comp in bom.components"
                            :key="comp.id"
                            :model="comp"
                            :expandAll="expandAllState"
                            :collapseAll="collapseAllState"
                          />
                        </tbody>
                      </table>
                    </div>
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>
      </div>
      <div
        class="about-container"
        v-if="optimalBOMs.fgAssignments && optimalBOMs.fgAssignments.length"
      >
        <h2
          @click="toggleSection('assignments')"
          class="expandable-title"
          @mouseover="(event) => onTitleMouseOver(event, 'assignments')"
          @mousemove="onTitleMouseMove"
          @mouseleave="onTitleMouseOut"
        >
          <span class="expand-icon">
            {{ expandedSections.assignments ? "▼" : "▶" }}
          </span>
          Reconditioned Component Assignments
        </h2>
        <div
          v-if="showTooltip && tooltipSection === 'assignments'"
          :style="`position: fixed; top: ${tooltipY}px; left: ${tooltipX}px; background: #222; color: #fff; padding: 0.7em 1em; border-radius: 6px; z-index: 1000; font-size: 0.95em; max-width: 320px; pointer-events: none;`"
        >
          {{ tooltips.assignments }}
        </div>

        <div v-if="expandedSections.assignments">
          <p>
            Optimal assignment of reconditioned components, including assignment
            of any common components.
          </p>
          <table class="results-table">
            <thead>
              <tr>
                <th>Component</th>
                <th>Can Be Used In</th>
                <th>Assigned To</th>
                <th>Quantity</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="assignment in optimalBOMs.fgAssignments"
                :key="assignment.componentNumber"
              >
                <td>{{ assignment.componentNumber }}</td>
                <td>
                  {{ assignment.assignmentDetails.containedIn.join(", ") }}
                </td>
                <td>
                  {{
                    assignment.assignmentDetails.assignedTo.length
                      ? assignment.assignmentDetails.assignedTo.join(", ")
                      : "Not selected"
                  }}
                </td>
                <td>{{ assignment.assignmentDetails.Qty }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <div v-if="coreResults">
      <div class="about-container">
        <h2
          @click="toggleSection('cores')"
          class="expandable-title"
          @mouseover="(event) => onTitleMouseOver(event, 'cores')"
          @mousemove="onTitleMouseMove"
          @mouseleave="onTitleMouseOut"
        >
          <span class="expand-icon">{{
            expandedSections.cores ? "▼" : "▶"
          }}</span>
          Core Selection and Disassemblies
        </h2>
        <div
          v-if="showTooltip && tooltipSection === 'cores'"
          :style="`position: fixed; top: ${tooltipY}px; left: ${tooltipX}px; background: #222; color: #fff; padding: 0.7em 1em; border-radius: 6px; z-index: 1000; font-size: 0.95em; max-width: 320px; pointer-events: none;`"
        >
          {{ tooltips.cores }}
        </div>
        <div v-if="expandedSections.cores">
          <p>The following cores should be disassembled to meet the demand.</p>
          <table class="results-table">
            <thead>
              <tr>
                <th style="width: 40px"></th>
                <th>Core Part Number</th>
                <th>Quantity to Disassemble</th>
              </tr>
            </thead>
            <tbody>
              <template
                v-for="core in coreResults.coreRequirements"
                :key="core.coreNumber"
              >
                <tr
                  @click="toggleCoreRow(core.coreNumber)"
                  class="expandable-row"
                >
                  <td>
                    <span class="expand-icon">{{
                      expandedCores.has(core.coreNumber) ? "▼" : "▶"
                    }}</span>
                  </td>
                  <td>{{ core.coreNumber }}</td>
                  <td>{{ core.quantityToDisassemble }}</td>
                </tr>
                <tr
                  v-if="expandedCores.has(core.coreNumber)"
                  class="details-row"
                >
                  <td colspan="3">
                    <div class="details-container">
                      <h4>Component Yields for {{ core.coreNumber }}</h4>
                      <table class="nested-table">
                        <thead>
                          <tr>
                            <th>Component Number</th>
                            <th>Yield per Core</th>
                            <th>Total Yield</th>
                          </tr>
                        </thead>
                        <tbody>
                          <tr
                            v-for="yieldInfo in core.componentYields"
                            :key="yieldInfo.componentNumber"
                          >
                            <td>{{ yieldInfo.componentNumber }}</td>
                            <td>{{ yieldInfo.yieldPerCore.toFixed(2) }}</td>
                            <td>{{ yieldInfo.totalYield }}</td>
                          </tr>
                        </tbody>
                      </table>
                    </div>
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>
      </div>
      <div class="about-container">
        <h2
          @click="toggleSection('requirements')"
          class="expandable-title"
          @mouseover="(event) => onTitleMouseOver(event, 'requirements')"
          @mousemove="onTitleMouseMove"
          @mouseleave="onTitleMouseOut"
        >
          <span class="expand-icon">{{
            expandedSections.requirements ? "▼" : "▶"
          }}</span>
          Reconditioned Component Requirements vs. Yield
        </h2>
        <div
          v-if="showTooltip && tooltipSection === 'requirements'"
          :style="`position: fixed; top: ${tooltipY}px; left: ${tooltipX}px; background: #222; color: #fff; padding: 0.7em 1em; border-radius: 6px; z-index: 1000; font-size: 0.95em; max-width: 320px; pointer-events: none;`"
        >
          {{ tooltips.requirements }}
        </div>
        <div v-if="expandedSections.requirements">
          <p>
            Comparison of the total required quantity of each remanufactured
            component against the total quantity produced from the disassembly
            plan.
          </p>
          <table class="results-table">
            <thead>
              <tr>
                <th>Component Number</th>
                <th>Required</th>
                <th>Produced</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="comp in coreResults.finalRequiredComponents"
                :key="comp.componentNumber"
              >
                <td>{{ comp.componentNumber }}</td>
                <td>{{ comp.required }}</td>
                <td>{{ comp.produced }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <div
        class="about-container"
        v-if="
          coreResults.finalLeftoverComponents &&
          coreResults.finalLeftoverComponents.length
        "
      >
        <h2
          @click="toggleSection('surplus')"
          class="expandable-title"
          @mouseover="(event) => onTitleMouseOver(event, 'surplus')"
          @mousemove="onTitleMouseMove"
          @mouseleave="onTitleMouseOut"
        >
          <span class="expand-icon">{{
            expandedSections.surplus ? "▼" : "▶"
          }}</span>
          Surplus Components
        </h2>
        <div
          v-if="showTooltip && tooltipSection === 'surplus'"
          :style="`position: fixed; top: ${tooltipY}px; left: ${tooltipX}px; background: #222; color: #fff; padding: 0.7em 1em; border-radius: 6px; z-index: 1000; font-size: 0.95em; max-width: 320px; pointer-events: none;`"
        >
          {{ tooltips.surplus }}
        </div>
        <div v-if="expandedSections.surplus">
          <p>
            The following components will be left over after fulfilling all
            requirements.
          </p>
          <table class="results-table">
            <thead>
              <tr>
                <th>Component Number</th>
                <th>Leftover Quantity</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="comp in coreResults.finalLeftoverComponents"
                :key="comp.componentNumber"
              >
                <td>{{ comp.componentNumber }}</td>
                <td>{{ comp.quantity }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <div
        class="about-container"
        v-if="optimalBOMs && optimalBOMs.optimalBoms.length > 0"
      >
        <h2
          @click="toggleSection('flow')"
          class="expandable-title"
          @mouseover="(event) => onTitleMouseOver(event, 'flow')"
          @mousemove="onTitleMouseMove"
          @mouseleave="onTitleMouseOut"
        >
          <span class="expand-icon">{{
            expandedSections.flow ? "▼" : "▶"
          }}</span>
          BOM Tree Structures
        </h2>
        <div
          v-if="showTooltip && tooltipSection === 'flow'"
          :style="`position: fixed; top: ${tooltipY}px; left: ${tooltipX}px; background: #222; color: #fff; padding: 0.7em 1em; border-radius: 6px; z-index: 1000; font-size: 0.95em; max-width: 320px; pointer-events: none;`"
        >
          {{ tooltips.flow }}
        </div>
        <div v-if="expandedSections.flow" class="nested-container">
          <div
            v-for="(bom, index) in optimalBOMs.optimalBoms"
            :key="bom.finalPartNumber || index"
            class="product-flow-item"
          >
            <h3
              @click="toggleProductFlow(index)"
              class="expandable-title-nested"
            >
              <span class="expand-icon">{{
                expandedProductFlows[index] ? "▼" : "▶"
              }}</span>
              Flow for {{ bom.finalPartNumber }}
            </h3>
            <div v-if="expandedProductFlows[index]">
              <FlowExample :bom="bom" />
            </div>
          </div>
        </div>
      </div>
    </div>

    <div
      v-if="!loading && !optimalBOMs && !error"
      class="initial-message-container"
    >
      Submit part numbers and quantities to see core allocation results.
    </div>
  </div>
</template>

<style scoped>
.results-table {
  width: 100%;
  border-collapse: collapse;
  margin-top: 1em;
}
.results-table th,
.results-table td {
  text-align: left;
  padding: 0.5em 0.75em;
  border-bottom: 1px solid #ddd;
}
.results-table th {
  background-color: #555;
  color: #fff;
}
.about-container {
  border: 1px solid #ddd;
  border-radius: 8px;
  padding: 1.5em;
  margin-bottom: 2em;
  background: #555;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
}
.about-container h2 {
  margin-top: 0;
  border-bottom: 2px solid #007bff;
  padding-bottom: 0.5em;
  color: #ddd;
}

.expandable-title {
  cursor: pointer;
  user-select: none;
  display: flex;
  align-items: center;
}
.expandable-title:hover {
  color: #fff;
}

.spinner-container {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  margin: 2em 0;
  padding: 2em;
}
.spinner {
  border: 4px solid rgba(0, 0, 0, 0.1);
  border-left-color: #007bff;
  border-radius: 50%;
  width: 36px;
  height: 36px;
  animation: spin 1s linear infinite;
  margin-bottom: 0.5em;
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.expandable-row {
  cursor: pointer;
  user-select: none;
}
.expandable-row:hover {
  background-color: #ddd;
}
.expand-icon {
  display: inline-block;
  width: 20px;
  text-align: center;
  color: #007bff;
  font-weight: bold;
}
.details-row td {
  padding: 0;
  border-top: none;
  border-bottom: 1px solid #555;
}
.details-container {
  padding: 1em 1.5em 1.5em 1em;
  background-color: #555;
}
.details-container h4 {
  margin-top: 0;
  margin-bottom: 1em;
  color: #ddd;
}
.nested-table {
  width: 100%;
  border-collapse: collapse;
}
.nested-table th,
.nested-table td {
  border: 1px solid #ccc;
  padding: 0.4em 0.6em;
  text-align: left;
}
.nested-table th {
  background-color: #555;
}

.tree-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.6em;
}
.tree-table th,
.tree-table td {
  text-align: left;
  padding: 0.3em 0.4em;
  border-bottom: 1px solid #ccc;
}
.action-button {
  padding: 0.3em 1em;
  border: 1px solid #ccc;
  background-color: #fff;
  border-radius: 4px;
  cursor: pointer;
}
.action-button:hover {
  background-color: #f0f0f0;
}
.initial-message-container {
  display: flex;
  justify-content: center;
  align-items: center;
  height: 100%;
  color: #888;
  font-size: 1.2rem;
}
.tooltip {
  position: absolute;
  background-color: #333;
  color: #fff;
  padding: 0.5em 1em;
  border-radius: 4px;
  font-size: 0.9em;
  white-space: nowrap;
  z-index: 1000;
}
</style>
