<template>
  <div class="container about-page-layout">
    <h1>About Page</h1>

    <div class="about-container">
      <h2>About the Product to Core Mapping Tool</h2>
      <p>
        This tool takes an input of product numbers and quantities and returns
        the optimal core components required for their production. This
        functions by determining the optimal ("Golden") BOM for each component
        to maximise the use of remanufactured parts. The selection of cores is
        calculated from the minimum total cores required to produce the
        requested products.
      </p>
    </div>
  </div>
</template>

<script setup>
import { onMounted, onBeforeUnmount, ref, nextTick } from "vue";
import mermaid from "mermaid";
import Panzoom from "@panzoom/panzoom";

const mermaidKey1 = ref(0);
const mermaidContainer1 = ref(null);
const panzoomViewport1 = ref(null);
let panzoomInstance1 = null;

const mermaidKey2 = ref(0);
const mermaidContainer2 = ref(null);
const panzoomViewport2 = ref(null);
let panzoomInstance2 = null;

onMounted(async () => {
  mermaid.initialize({
    startOnLoad: false,
    theme: "dark",
    securityLevel: "loose",
    fontFamily: "inherit",
  });

  await mermaid.run({
    nodes: [mermaidContainer1.value, mermaidContainer2.value],
  });

  await nextTick();

  const svgElement1 = mermaidContainer1.value.querySelector("svg");
  if (svgElement1 && panzoomViewport1.value) {
    panzoomInstance1 = Panzoom(svgElement1, {
      maxScale: 5,
      minScale: 0.3,
      canvas: true,
    });
    panzoomViewport1.value.addEventListener(
      "wheel",
      panzoomInstance1.zoomWithWheel
    );
  }

  const svgElement2 = mermaidContainer2.value.querySelector("svg");
  if (svgElement2 && panzoomViewport2.value) {
    panzoomInstance2 = Panzoom(svgElement2, {
      maxScale: 5,
      minScale: 0.3,
      canvas: true,
    });
    panzoomViewport2.value.addEventListener(
      "wheel",
      panzoomInstance2.zoomWithWheel
    );
  }
});

onBeforeUnmount(() => {
  if (panzoomInstance1) {
    panzoomInstance1.destroy();
  }
  if (panzoomViewport1.value && panzoomInstance1) {
    panzoomViewport1.value.removeEventListener(
      "wheel",
      panzoomInstance1.zoomWithWheel
    );
  }

  if (panzoomInstance2) {
    panzoomInstance2.destroy();
  }
  if (panzoomViewport2.value && panzoomInstance2) {
    panzoomViewport2.value.removeEventListener(
      "wheel",
      panzoomInstance2.zoomWithWheel
    );
  }
});

const zoomIn1 = () => panzoomInstance1?.zoomIn();
const zoomOut1 = () => panzoomInstance1?.zoomOut();
const resetZoom1 = () => panzoomInstance1?.reset();

const zoomIn2 = () => panzoomInstance2?.zoomIn();
const zoomOut2 = () => panzoomInstance2?.zoomOut();
const resetZoom2 = () => panzoomInstance2?.reset();
</script>

<style scoped>
.about-page-layout {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2rem;
  padding: 2rem 0;
}
h1 {
  padding-bottom: 2rem;
}

.about-container {
  border: 2px solid #bbb;
  border-radius: 8px;
  padding: 2em;
  background: var(--color-background-soft);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
  width: 100%;
}

.flowchart-wrapper {
  background: #0d1117;
  border-color: #30363d;
  padding: 1.5em;
  display: flex;
  flex-direction: column;
}

.flowchart-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 1rem;
}

.flowchart-header h2 {
  color: #c9d1d9;
  margin: 0;
}

.controls {
  display: flex;
  gap: 0.5rem;
}

.controls button {
  background-color: #21262d;
  border: 1px solid #30363d;
  color: #c9d1d9;
  border-radius: 6px;
  width: 32px;
  height: 32px;
  font-size: 18px;
  cursor: pointer;
  transition: background-color 0.2s;
  display: flex;
  align-items: center;
  justify-content: center;
}

.controls button:hover {
  background-color: #30363d;
}

.panzoom-viewport {
  width: 100%;
  height: 1000px;
  overflow: hidden;
  border: 1px solid #30363d;
  border-radius: 6px;
}

.mermaid {
  text-align: center;
  font-size: 14px;
  white-space: pre-wrap;
}

.mermaid :deep(svg) {
  cursor: grab;
  min-width: 100%;
  min-height: 100%;
}

.mermaid :deep(svg:active) {
  cursor: grabbing;
}
</style>
