<script setup>
import { ref, watch, nextTick, inject, onMounted } from "vue";
import { VueFlow, useVueFlow } from "@vue-flow/core";
import { Position } from "@vue-flow/core";

const props = defineProps({
  bom: { type: Object, default: () => null },
});

const nodes = ref([]);
const edges = ref([]);
const fullBom = ref(null);
const isFullView = ref(false);
const optimalNodeIds = ref(new Set());
const isLoading = ref(false);
const remanList = inject("remanList", ref([]));
const { onPaneReady } = useVueFlow();
const GREEN_BG = "#34d399";
const GREEN_BORDER = "#059669";
const GREEN_TEXT = "#064e3b";
const GREY_BG = "#9ca3af";
const GREY_LINE = "#b4b8bf";

const GREY_BORDER = "#4b5563";
const GREY_TEXT = "#1f2937";

function getOptimalNodeIds(bomData) {
  if (!bomData) return new Set();
  const ids = new Set();
  const traverse = (components) => {
    components.forEach((c) => {
      if (c && c.id) {
        ids.add(c.id);
      }
      if (c && Array.isArray(c.components)) {
        traverse(c.components);
      }
    });
  };
  if (bomData && bomData.finalPartNumber) ids.add(bomData.finalPartNumber);
  if (Array.isArray(bomData.components)) {
    traverse(bomData.components);
  }
  return ids;
}
const colorPalette = [
  "#e6194B",
  "#3cb44b",
  "#ffe119",
  "#4363d8",
  "#f58231",
  "#911eb4",
  "#42d4f4",
  "#f032e6",
  "#bfef45",
  "#fabed4",
  "#469990",
  "#9A6324",
  "#800000",
  "#aaffc3",
  "#808000",
  "#ffd8b1",
  "#000075",
];

const colorAssignmentCache = new Map();
let nextColorIndex = 0;

function getMarkerColor(key) {
  if (colorAssignmentCache.has(key)) {
    return colorAssignmentCache.get(key);
  }
  const color = colorPalette[nextColorIndex % colorPalette.length];
  nextColorIndex++;
  colorAssignmentCache.set(key, color);
  return color;
}
const generateFlowData = (bomData, highlightIds = null) => {
  if (!bomData) {
    nodes.value = [];
    edges.value = [];
    return;
  }

  const newEdges = [];
  const allNodes = new Map();

  const build = (comps, parentId) => {
    if (!Array.isArray(comps)) return;
    comps.forEach((c) => {
      if (!c || !c.id) {
        console.warn("Skipping BOM component due to missing data or ID:", c);
        return;
      }

      const id = c.id;
      if (!allNodes.has(id)) {
        allNodes.set(id, { data: c, children: [], parent: parentId });
      } else {
        allNodes.get(id).parent = parentId;
      }
      if (parentId) {
        allNodes.get(parentId).children.push(id);

        let markerColor;
        const nodeData = allNodes.get(id).data;

        if (nodeData.alternativeItem === false) {
          markerColor = GREY_LINE;
        } else {
          const key = `${parentId}-${nodeData.altItemGroup}`;
          markerColor = getMarkerColor(key);
        }

        newEdges.push({
          id: `e-${parentId}-${id}`,
          source: id,
          target: parentId,
          animated: false,
          sourceHandle: Position.Top,
          targetHandle: Position.Bottom,
          markerStart: {
            type: "arrowclosed",
            width: 20,
            height: 20,
            color: markerColor,
          },
          style: {
            stroke: markerColor,
            strokeWidth: 4,
          },
        });
      }
      if (Array.isArray(c.components) && c.components.length) {
        build(c.components, id);
      }
    });
  };

  if (!bomData.finalPartNumber) {
    console.error("Root BOM object is missing a finalPartNumber.", bomData);
    nodes.value = [];
    edges.value = [];
    return;
  }
  const rootId = bomData.finalPartNumber;
  allNodes.set(rootId, {
    data: { ...bomData, level: 0, componentNumber: bomData.finalPartNumber },
    children: [],
    parent: null,
  });

  if (Array.isArray(bomData.components)) {
    build(bomData.components, rootId);
  }

  const styledEdges = newEdges.map((edge) => {
    if (highlightIds) {
      const isOptEdge =
        highlightIds.has(edge.source) && highlightIds.has(edge.target);
      return {
        ...edge,
        style: {
          stroke: isOptEdge ? GREEN_BORDER : GREY_BORDER,
          strokeWidth: 4,
        },
      };
    }
    return edge;
  });

  const positions = {};
  const levels = {};
  const H_GAP = 240;
  const V_GAP = 580;

  allNodes.forEach((n, id) => {
    const lvl = n.data.level;
    (levels[lvl] = levels[lvl] || []).push(id);
    n.descendantWeightSum = 0;
  });

  const lvlKeys = Object.keys(levels)
    .map(Number)
    .sort((a, b) => b - a);

  lvlKeys.forEach((lvl) => {
    levels[lvl].forEach((id) => {
      const node = allNodes.get(id);
      const parentId = node.parent;

      if (parentId && allNodes.has(parentId)) {
        const parentNode = allNodes.get(parentId);
        const isChildSelected = highlightIds?.has(id);

        if (isChildSelected) {
          const quantity = parseFloat(node.data.componentQuantity) || 1;
          const totalUnitWeight =
            (parseFloat(node.data.netWeight) || 0) + node.descendantWeightSum;
          parentNode.descendantWeightSum += totalUnitWeight * quantity;
        }
      }
    });
  });

  let leafIdx = 0;
  const order = new Map();
  allNodes.forEach((n, id) => {
    if (!n.children.length) order.set(id, leafIdx++);
  });

  for (let pass = 0; pass < 5; pass++) {
    lvlKeys.forEach((lvl) => {
      levels[lvl].forEach((id) => {
        const kids = allNodes.get(id).children;
        if (kids.length) {
          const avg =
            kids.map((c) => order.get(c)).reduce((s, v) => s + v, 0) /
            kids.length;
          order.set(id, avg);
        }
      });
    });
    lvlKeys.forEach((lvl) => {
      levels[lvl]
        .sort((a, b) => order.get(a) - order.get(b))
        .forEach((id, i, arr) => {
          const nxt = arr[i + 1];
          if (nxt && order.get(nxt) <= order.get(id) + 0.9) {
            order.set(nxt, order.get(id) + 1);
          }
        });
    });
  }

  allNodes.forEach((_, id) => {
    positions[id] = {
      x: (order.get(id) || 0) * H_GAP,
      y: allNodes.get(id).data.level * -V_GAP,
    };
  });

  const finalNodes = [];
  allNodes.forEach((node, id) => {
    const num = node.data.componentNumber || node.data.finalPartNumber;
    const isOpt = highlightIds?.has(id);
    const isReman = remanList.value.includes(num);

    const bgColor = isOpt ? GREEN_BG : GREY_BG;
    const textColor = isOpt ? GREEN_TEXT : GREY_TEXT;
    const borderColor = isReman ? "red" : isOpt ? GREEN_BORDER : GREY_BORDER;
    const qty = parseFloat(node.data.componentQuantity);
    let displayWeight = 0;
    if (node.children.length === 0) {
      displayWeight = (parseFloat(node.data.netWeight) || 0) * (qty || 1);
    } else {
      displayWeight = node.descendantWeightSum;
    }
    const displayQty = node.data.level === 0 ? 1 : qty;
    const alg = node.data.altItemGroup || "N/A";
    finalNodes.push({
      id,
      label: `${num}\nQty: ${displayQty}\n${displayWeight.toFixed(
        3
      )} kg\nalt:${alg}`,
      position: positions[id],
      sourcePosition: Position.Top,
      targetPosition: Position.Bottom,
      style: {
        backgroundColor: bgColor,
        border: `10px solid ${borderColor}`,
        color: textColor,
        padding: "0px",
      },
    });
  });

  nodes.value = finalNodes;
  edges.value = newEdges;
};
onPaneReady(({ fitView }) => {
  fitView({ padding: 1.0, duration: 400 });
});

onMounted(() => {
  if (props.bom) {
    optimalNodeIds.value = getOptimalNodeIds(props.bom);
    generateFlowData(props.bom, optimalNodeIds.value);
  }
});

watch(
  () => props.bom,
  (b) => {
    isFullView.value = false;
    fullBom.value = null;
    optimalNodeIds.value = getOptimalNodeIds(b);
    generateFlowData(b, optimalNodeIds.value);
  },
  { deep: true }
);

async function toggleFullBom() {
  if (isFullView.value) {
    isFullView.value = false;
    generateFlowData(props.bom, optimalNodeIds.value);
    return;
  }

  if (!fullBom.value) {
    isLoading.value = true;
    try {
      const url = `http://127.0.0.1:8001/prod-bom/product-search?finalPartNumber=${props.bom.finalPartNumber}`;
      const res = await fetch(url);
      if (!res.ok) {
        throw new Error(
          `Failed to fetch full BOM: ${res.status} ${res.statusText}`
        );
      }
      fullBom.value = await res.json();
    } catch (error) {
      console.error("Error fetching full BOM:", error);
      alert(error.message);
      return;
    } finally {
      isLoading.value = false;
    }
  }

  isFullView.value = true;
  generateFlowData(fullBom.value, optimalNodeIds.value);
}
</script>

<template>
  <div
    style="
      position: relative;
      height: 500px;
      width: 100%;
      background: #3e3e3e;
      border-radius: 8px;
    "
  >
    <button
      @click="toggleFullBom"
      :disabled="isLoading"
      style="
        position: absolute;
        top: 12px;
        left: 12px;
        z-index: 10;
        background: #1f2937;
        color: white;
        padding: 6px 10px;
        border-radius: 4px;
        border: none;
        cursor: pointer;
      "
    >
      {{
        isLoading
          ? "Loading..."
          : isFullView
          ? "Hide Full BOM"
          : "Show Full BOM"
      }}
    </button>

    <VueFlow
      v-model:nodes="nodes"
      v-model:edges="edges"
      :fit-view-on-init="true"
      :min-zoom="0.1"
      :nodes-draggable="false"
    >
      <template #node="{ node, label, style }">
        <div
          class="custom-node"
          :class="{ 'root-node': node.type === 'output' }"
          :style="[style, node.style]"
        >
          <div>{{ label }}</div>
        </div>
      </template>
    </VueFlow>
  </div>
</template>

<style>
@import "@vue-flow/core/dist/style.css";
@import "@vue-flow/core/dist/theme-default.css";

button:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.vue-flow__edge-path {
  stroke-width: 10;
}

.vue-flow__node {
  border-radius: 6px;
  font-family: monospace;
  font-size: 32px;
  text-align: center;
  white-space: pre-wrap;
  border: none;
  box-shadow: 0 4px 6px -1px rgb(0 0 0 / 0.1), 0 2px 4px -2px rgb(0 0 0 / 0.1);
  width: 220px;
  height: 220px;
}

.custom-node {
  display: flex;
  justify-content: center;
  align-items: center;
  padding: 5px;
  width: 100%;
  height: 100%;
}

.root-node {
  font-weight: bold;
}
</style>
