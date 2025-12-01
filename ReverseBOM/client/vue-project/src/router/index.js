import { createRouter, createWebHistory } from "vue-router";
import Home from "../views/Home.vue";
import About from "../views/About.vue";

import ProductToCore from "@/views/ProductToCore.vue";

const routes = [
  { path: "/", component: Home },
  { path: "/about", component: About },
  { path: "/product-to-core", component: ProductToCore },
];

const router = createRouter({
  history: createWebHistory(),
  routes,
});

export default router;
