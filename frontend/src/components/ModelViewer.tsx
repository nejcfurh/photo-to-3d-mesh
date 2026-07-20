import { Suspense, useEffect, useMemo, useState } from 'react'
import { Canvas } from '@react-three/fiber'
import { Bounds, Center, OrbitControls, useGLTF } from '@react-three/drei'
import * as THREE from 'three'
import { MOCK_GLB_URL } from '../api'

/** Neutral clay so bare geometry reads clearly — same look you get in the STL. */
function useClay() {
  return useMemo(
    () => new THREE.MeshStandardMaterial({ color: '#b4b4bb', roughness: 0.65, metalness: 0 }),
    [],
  )
}

function GlbModel({ url, textured }: { url: string; textured: boolean }) {
  const { scene } = useGLTF(url)
  const clay = useClay()

  const originals = useMemo(() => {
    const map = new Map<string, THREE.Material | THREE.Material[]>()
    scene.traverse((obj) => {
      if (obj instanceof THREE.Mesh) map.set(obj.uuid, obj.material)
    })
    return map
  }, [scene])

  // useGLTF caches the scene, so a mount can inherit another view's material
  // swap — this effect always reasserts the correct one, including on mount.
  useEffect(() => {
    scene.traverse((obj) => {
      if (obj instanceof THREE.Mesh) {
        const original = originals.get(obj.uuid)
        if (original) obj.material = textured ? original : clay
      }
    })
  }, [textured, scene, originals, clay])

  return <primitive object={scene} />
}

function PlaceholderKnot({ textured }: { textured: boolean }) {
  return (
    <mesh>
      <torusKnotGeometry args={[0.6, 0.22, 220, 32]} />
      <meshStandardMaterial
        color={textured ? '#7c8cf8' : '#b4b4bb'}
        metalness={textured ? 0.3 : 0}
        roughness={textured ? 0.25 : 0.65}
      />
    </mesh>
  )
}

export function ModelViewer({ url }: { url: string }) {
  const [textured, setTextured] = useState(true)

  return (
    <div className="panel relative h-[460px] w-full overflow-hidden rounded-[20px] bg-surface">
      <button
        className="absolute top-3 right-3 z-10 rounded-full border border-line bg-surface/80 px-3 py-1.5 text-xs font-medium text-fg backdrop-blur transition hover:border-accent"
        onClick={() => setTextured((t) => !t)}
        title="Toggle textures and colors"
      >
        {textured ? '● Textured' : '○ Geometry'}
      </button>
      <Canvas camera={{ position: [0, 0.6, 2.4], fov: 40 }}>
        <ambientLight intensity={0.7} />
        <directionalLight position={[3, 4, 2]} intensity={1.4} />
        <directionalLight position={[-3, 2, -2]} intensity={0.5} />
        <Suspense fallback={null}>
          <Bounds fit clip observe margin={1.2}>
            <Center>
              {url === MOCK_GLB_URL ? (
                <PlaceholderKnot textured={textured} />
              ) : (
                <GlbModel url={url} textured={textured} />
              )}
            </Center>
          </Bounds>
        </Suspense>
        <OrbitControls makeDefault enableDamping autoRotate autoRotateSpeed={1.5} />
      </Canvas>
    </div>
  )
}
