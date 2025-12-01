<script setup>
import { ref, computed, watch, inject } from "vue";

const props = defineProps({
  model: { type: Object, required: true },
  level: { type: Number, default: 0 },
  expandAll: { type: Boolean, default: false },
  collapseAll: { type: Boolean, default: false },
});

const remanList = inject("remanList", ref([]));

const isReman = computed(() => {
  const list = remanList.value || [];
  return list.includes(props.model.componentNumber);
});

const isOpen = ref(false);
const toggle = () => {
  if (props.model.components?.length) {
    isOpen.value = !isOpen.value;
  }
};

watch(
  () => props.expandAll,
  (val) => {
    if (val && props.model.components?.length) isOpen.value = true;
  },
  { immediate: true }
);

watch(
  () => props.collapseAll,
  (val) => {
    if (val && props.model.components?.length) isOpen.value = false;
  }
);

const rowStyle = computed(() => {
  const lvl = Number(props.model.level);
  if (isNaN(lvl) || lvl < 1) return "";
  const hue = (lvl * 40) % 360;
  const saturation = "85%";
  const lightness = "90%";
  return `background-color: hsl(${hue}, ${saturation}, ${lightness}) !important; color: #222 !important;`;
});
</script>

<template>
  <tr :class="['column-lines', { 'reman-border': isReman }]" :style="rowStyle">
    <td>
      <span
        :style="{
          marginLeft: level * 5 + 'px',
          cursor: model.components?.length ? 'pointer' : 'default',
        }"
        @click="toggle"
        :class="{ bold: model.components?.length }"
      >
        <span v-if="model.components?.length">
          [{{ isOpen ? "−" : "+" }}]
        </span>
        {{ model.componentNumber }}
      </span>
    </td>
    <td>{{ model.objectDescription }}</td>
    <td>{{ model.level }}</td>
    <td>{{ model.componentQuantity }}</td>
    <td>{{ model.componentUnit }}</td>
    <td>{{ model.phantomItem ? "Yes" : "" }}</td>
    <td>{{ model.assemblyIndicator ? "Yes" : "" }}</td>
    <td>{{ model.netWeight }}</td>
    <td>{{ model.weightUnit }}</td>
    <td>{{ model.priority }}</td>
    <td>{{ model.usageProbability }}</td>
    <td>{{ model.alternativeItem ? "Yes" : "" }}</td>
    <td>{{ model.altItemGroup }}</td>
    <td>{{ model.materialType }}</td>
  </tr>

  <template v-if="isOpen && model.components?.length">
    <GoldenBomTreeItem
      v-for="(child, i) in props.model.components"
      :key="child.id || i"
      :model="child"
      :level="level + 1"
      :expandAll="expandAll"
      :collapseAll="collapseAll"
    />
  </template>
</template>

<style scoped>
.bold {
  font-weight: bold;
}
.column-lines > td {
  border-right: 1px solid #ccc;
}
.column-lines > td:last-child {
  border-right: none;
}

.reman-border > td {
  border-top: 2px solid red !important;
  border-bottom: 2px solid red !important;
}

.reman-border > td:first-child {
  border-left: 2px solid red !important;
}

.reman-border > td:last-child {
  border-right: 2px solid red !important;
}
</style>
