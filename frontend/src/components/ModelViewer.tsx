import { Suspense } from 'react'
import { Canvas } from '@react-three/fiber'
import { Bounds, Center, OrbitControls, useGLTF } from '@react-three/drei'
import { MOCK_GLB_URL } from '../api'

function GlbModel({ url }: { url: string }) {
  const { scene } = useGLTF(url)
  return <primitive object={scene} />
}

function PlaceholderKnot() {
  return (
    <mesh>
      <torusKnotGeometry args={[0.6, 0.22, 220, 32]} />
      <meshStandardMaterial color="#7c8cf8" metalness={0.3} roughness={0.25} />
    </mesh>
  )
}

export function ModelViewer({ url }: { url: string }) {
  return (
    <div className="h-[460px] w-full overflow-hidden rounded-[20px] border border-line bg-surface">
      <Canvas camera={{ position: [0, 0.6, 2.4], fov: 40 }}>
        <ambientLight intensity={0.7} />
        <directionalLight position={[3, 4, 2]} intensity={1.4} />
        <directionalLight position={[-3, 2, -2]} intensity={0.5} />
        <Suspense fallback={null}>
          <Bounds fit clip observe margin={1.2}>
            <Center>
              {url === MOCK_GLB_URL ? <PlaceholderKnot /> : <GlbModel url={url} />}
            </Center>
          </Bounds>
        </Suspense>
        <OrbitControls makeDefault enableDamping autoRotate autoRotateSpeed={1.5} />
      </Canvas>
    </div>
  )
}
