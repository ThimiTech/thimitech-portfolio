<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import {
  type BufferGeometry,
  Scene,
  Group,
  Mesh,
  SphereGeometry,
  ConeGeometry,
  OrthographicCamera,
  MeshLambertMaterial,
  DirectionalLight,
  AmbientLight,
} from 'three'
import { SVGRenderer } from 'three/examples/jsm/renderers/SVGRenderer.js'

const props = defineProps<{ angle: number }>()
const host = ref<HTMLElement>()
const scene = new Scene()
const camera = new OrthographicCamera(-2, 2, 2, -2, 0.1, 30)
camera.position.z = 10
const sun = new DirectionalLight(0xfff2da, 2.6)
sun.position.set(-4, 6, 4)
scene.add(sun, new AmbientLight(0xcde5ff, 1.65))
const sphere = new SphereGeometry(1, 12, 9)
function friend(x: number, scale: number, color: string) {
  const group = new Group()
  scene.add(group)
  group.position.set(x, -1.9, 0)
  group.scale.setScalar(scale)
  function part(
    c: string,
    x: number,
    y: number,
    z: number,
    r: number,
    h = r,
    geometry: BufferGeometry = sphere,
  ) {
    const mesh = new Mesh(geometry, new MeshLambertMaterial({ color: c }))
    mesh.position.set(x, y, z)
    mesh.scale.set(r, h, r)
    group.add(mesh)
    return mesh
  }
  part('white', 0, 1, 0, 0.96, 1)
  part('white', 0, 2.29, 0, 0.72)
  part(color, 0, 1.76, 0, 0.72, 0.19)
  part(color, 0, 2.87, 0, 0.71, 0.57)
  part(color, 0, 2.77, 0, 0.77, 0.17)
  part('white', 0, 3.46, 0, 0.21)
  for (const side of [-1, 1]) {
    part('#141b27', side * 0.27, 2.4, 0.66, 0.085)
    part('#ff9090', side * 0.42, 2.18, 0.56, 0.11, 0.07)
  }
  for (const y of [0.72, 1.19]) part('#142638', 0, y, 0.95, 0.084)
  part('#ff7500', 0, 2.25, 0.84, 0.13, 0.46, new ConeGeometry(1, 1, 10)).rotation.x = Math.PI / 2
  return group
}
const big = friend(-0.58, 1, '#cf1633')
const small = friend(1, 0.69, '#007c54')
onMounted(() => {
  const renderer = new SVGRenderer()
  renderer.setSize(200, 200)
  host.value!.appendChild(renderer.domElement)
  watch(
    () => props.angle,
    (a) => {
      big.rotation.y = 0.25 + Math.sin(a / 70) * 0.8
      small.rotation.y = -0.3 + Math.sin(a / 70) * 0.8
      renderer.render(scene, camera)
    },
    { immediate: true },
  )
})
</script>
<template><span ref="host" aria-hidden="true" /></template>
<style scoped>
span {
  position: absolute;
  bottom: 0;
  left: 0;
  width: 100%;
  pointer-events: none;
}
span :deep(svg) {
  width: 100%;
  height: auto;
  background: transparent !important;
}
</style>
