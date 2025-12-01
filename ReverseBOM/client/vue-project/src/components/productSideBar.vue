<script setup>
import { ref, reactive, computed, watch } from "vue";
import { tooltips } from "./tooltips.vue";

const emit = defineEmits(["submit-entries"]);

const showTooltip = ref(false);
const tooltipX = ref(0);
const tooltipY = ref(0);

const showToggleTooltip = ref("");
const toggleTooltipX = ref(0);
const toggleTooltipY = ref(0);

function onToggleMouseOver(event, which) {
  showToggleTooltip.value = which;
  toggleTooltipX.value = event.clientX + 10;
  toggleTooltipY.value = event.clientY + 10;
}
function onToggleMouseOut() {
  showToggleTooltip.value = "";
}

const entries = reactive([]);
const selected = ref("");
const prefix = ref("");
const partNumber = ref("");
const quantity = ref("");
const singleCoreMatching = ref(false);
const allowReconditionedConflict = ref(true);
const solverTarget = ref("Mass");

function setSolverTarget(target) {
  if (solverTarget.value === target) {
    solverTarget.value = target === "Mass" ? "Quantity" : "Mass";
  } else {
    solverTarget.value = target;
  }
}

const solverTargetOptions = {
  Mass: "Mass",
  Quantity: "Quantity",
};

const filteredEntries = computed(() =>
  entries.filter((e) =>
    e.partNumber.toLowerCase().startsWith(prefix.value.toLowerCase())
  )
);

watch(selected, (entry) => {
  if (entry) {
    partNumber.value = entry.partNumber;
    quantity.value = entry.quantity;
  }
});

watch(singleCoreMatching, (val) => {
  if (val) {
    allowReconditionedConflict.value = true;
  }
});

function create() {
  if (hasValidInput()) {
    if (!entries.some((e) => e.partNumber === partNumber.value)) {
      entries.push({
        partNumber: partNumber.value,
        quantity: parseInt(quantity.value, 10),
      });
      partNumber.value = quantity.value = "";
    }
  }
}

function update() {
  if (hasValidInput() && selected.value) {
    const i = entries.indexOf(selected.value);
    if (i !== -1) {
      entries[i] = {
        partNumber: partNumber.value,
        quantity: parseInt(quantity.value, 10),
      };
      selected.value = "";
      partNumber.value = "";
      quantity.value = "";
    }
  }
}

function del() {
  if (selected.value) {
    const i = entries.indexOf(selected.value);
    if (i !== -1) {
      entries.splice(i, 1);
      selected.value = partNumber.value = quantity.value = "";
    }
  }
}

function hasValidInput() {
  return (
    partNumber.value.trim() !== "" &&
    Number.isInteger(quantity.value) &&
    quantity.value > 0
  );
}
function submit() {
  console.log("Submit button clicked, current entries:", entries);
  emit("submit-entries", {
    entries: entries.map((e) => ({ ...e })),
    options: {
      singleCoreMatching: singleCoreMatching.value,
      allowReconditionedConflict: allowReconditionedConflict.value,
      solverTarget: solverTarget.value,
    },
  });
  console.log("Options Submitted:", {
    singleCoreMatching: singleCoreMatching.value,
    allowReconditionedConflict: allowReconditionedConflict.value,
    solverTarget: solverTarget.value,
  });
}
function inputMessage() {
  if (
    !partNumber.value.trim() ||
    quantity.value === "" ||
    quantity.value === null ||
    quantity.value === undefined
  ) {
    return "Input Product number and Qty";
  }
  if (!hasValidInput()) {
    return "Invalid entry";
  }
  if (selected.value) {
    return "Press update to modify";
  }
  return "Press create to add";
}
</script>

<template>
  <div class="sidebar">
    <input
      v-model="prefix"
      placeholder="Filter Product number"
      class="product-search-bar"
    />

    <div class="table-container">
      <table class="part-table">
        <thead>
          <tr>
            <th style="width: 65%">Product Number</th>
            <th style="width: 35%">Qty</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="entry in filteredEntries"
            :key="entry.partNumber"
            :class="{ selected: selected === entry }"
            @click="selected === entry ? (selected = '') : (selected = entry)"
          >
            <td>{{ entry.partNumber }}</td>
            <td>{{ entry.quantity }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <label>
      Product Number:
      <input v-model="partNumber" />
    </label>
    <label>
      Product Quantity:
      <input v-model.number="quantity" type="number" />
    </label>

    <div class="buttons">
      <button
        @click="create"
        :class="{
          ready: !selected && inputMessage() === 'Press create to add',
        }"
      >
        Create
      </button>
      <button
        @click="update"
        :class="{
          ready: selected && inputMessage() === 'Press update to modify',
        }"
      >
        Update
      </button>
      <button @click="del">Delete</button>
      <button @click="submit">Submit</button>
    </div>
    <p :class="{ invalid: inputMessage() === 'Invalid entry' }">
      {{ inputMessage() }}
    </p>

    <div class="toggle-container">
      <div class="toggle-title">Query Parameters</div>
      <label
        class="toggle-switch"
        @mouseover="(event) => onToggleMouseOver(event, 'singleCoreMatching')"
        @mousemove="(event) => onToggleMouseOver(event, 'singleCoreMatching')"
        @mouseleave="onToggleMouseOut"
      >
        <input type="checkbox" v-model="singleCoreMatching" />
        <span
          class="slider"
          :class="{
            green: singleCoreMatching,
            red: !singleCoreMatching,
          }"
        ></span>
        <span class="label-text">Direct Product-to-Core Matching</span>
      </label>
      <label
        class="toggle-switch"
        @mouseover="
          (event) => onToggleMouseOver(event, 'allowReconditionedConflict')
        "
        @mousemove="
          (event) => onToggleMouseOver(event, 'allowReconditionedConflict')
        "
        @mouseleave="onToggleMouseOut"
      >
        <input
          type="checkbox"
          v-model="allowReconditionedConflict"
          :disabled="singleCoreMatching"
        />
        <span
          class="slider"
          :class="{
            green: singleCoreMatching && allowReconditionedConflict,
            grey: singleCoreMatching && allowReconditionedConflict,
            red: !allowReconditionedConflict,
          }"
        ></span>
        <span class="label-text">Allow reconditioned conflict</span>
      </label>
      <label
        class="toggle-switch"
        @mouseover="(event) => onToggleMouseOver(event, 'solverTargetMass')"
        @mousemove="(event) => onToggleMouseOver(event, 'solverTargetMass')"
        @mouseleave="onToggleMouseOut"
      >
        <input
          type="checkbox"
          :checked="solverTarget === 'Mass'"
          @change="setSolverTarget('Mass')"
        />
        <span
          class="slider"
          :class="{
            green: solverTarget === 'Mass',
            red: solverTarget !== 'Mass',
          }"
        ></span>
        <span class="label-text">Solver target: Mass</span>
      </label>
      <label
        class="toggle-switch"
        @mouseover="(event) => onToggleMouseOver(event, 'solverTargetQuantity')"
        @mousemove="(event) => onToggleMouseOver(event, 'solverTargetQuantity')"
        @mouseleave="onToggleMouseOut"
      >
        <input
          type="checkbox"
          :checked="solverTarget === 'Quantity'"
          @change="setSolverTarget('Quantity')"
        />
        <span
          class="slider"
          :class="{
            green: solverTarget === 'Quantity',
            red: solverTarget !== 'Quantity',
          }"
        ></span>
        <span class="label-text">Solver target: Quantity</span>
      </label>
      <div
        v-if="showToggleTooltip"
        :style="`position: fixed; top: ${toggleTooltipY}px; left: ${toggleTooltipX}px; background: #222; color: #fff; padding: 0.7em 1em; border-radius: 6px; z-index: 1000; font-size: 0.95em; max-width: 320px; pointer-events: none;`"
      >
        {{ tooltips[showToggleTooltip] }}
      </div>
    </div>
  </div>
</template>

<style scoped>
.table-container {
  height: 200px;
  margin-bottom: 1em;
  background: #d1d8e0;
  overflow: hidden;
}

* {
  font-size: inherit;
}

input {
  display: block;
  margin-bottom: 10px;
}

label {
  display: block;
  margin-top: 10px;
  margin-bottom: 0;
}

.part-table {
  width: 100%;
  border-collapse: collapse;
  font-family: "Oxygen Mono", "Fira Mono", "Consolas", monospace;
  table-layout: fixed;
}

.part-table thead,
.part-table tbody {
  display: block;
}

.part-table thead tr {
  width: 100%;
  display: flex;
}

.part-table tbody {
  height: 170px;
  overflow-y: auto;
}

.part-table tr {
  display: flex;
  width: 100%;
}

.part-table th,
.part-table td {
  box-sizing: border-box;
  border-right: 1px solid #b2bec3;
  padding: 0em 0.5em;
  font-size: 1em;
  color: #222;
  flex-basis: 50%;
  flex-shrink: 0;
  flex-grow: 0;
  text-align: left;
}

.part-table th:last-child,
.part-table td:last-child {
  border-right: none;
}

.part-table th {
  background: #b2bec3;
}

.part-table td {
  background: inherit;
  height: 1.5em;
}

.part-table tr:nth-child(even) td {
  background: #f1f2f6;
}

.part-table tr:nth-child(odd) td {
  background: #d1d8e0;
}

.part-table tr.selected td {
  background: #20bf6b !important;
  color: #fff;
  cursor: pointer;
}

.buttons {
  clear: both;
}

button + button {
  margin-left: 5px;
}

.invalid {
  color: #eb3b5a;
}

.ready {
  background-color: #20bf6b !important;
  color: #fff;
  border: none;
}

.toggle-container {
  margin-top: 20px;
  border-top: 1px solid #b2bec3;
  padding-top: 15px;
}

.toggle-title {
  font-weight: bold;
  font-size: 1.1em;
  margin-bottom: 10px;
  color: var(--color-text);
}

.toggle-switch {
  position: relative;
  display: flex;
  align-items: center;
  width: 100%;
  margin-bottom: 15px;
  cursor: pointer;
  font-size: 1em;
  color: #333;
}

.toggle-switch input {
  opacity: 0;
  width: 0;
  height: 0;
}

.slider {
  position: relative;
  display: inline-block;
  width: 44px;
  height: 24px;
  background-color: #ccc;
  border-radius: 24px;
  transition: background-color 0.2s;
  flex-shrink: 0;
  margin-right: 10px;
}

.slider::before {
  position: absolute;
  content: "";
  height: 18px;
  width: 18px;
  left: 3px;
  bottom: 3px;
  background-color: white;
  border-radius: 50%;
  transition: transform 0.2s;
}

.toggle-switch input:checked + .slider {
  background-color: #20bf6b;
}

.toggle-switch input:checked + .slider::before {
  transform: translateX(20px);
}

.label-text {
  white-space: nowrap;
  color: var(--color-text);
}

.slider.green {
  background-color: #20bf6b !important;
}

.slider.red {
  background-color: #eb3b5a !important;
}

.slider.grey {
  background-color: #888 !important;
}
</style>
