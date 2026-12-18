import { Canvas } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";

const amber = ["#c95422", "#e07528", "#f09339", "#ef6927"];

function HalwaPan() {
  return (
    <group>
      <mesh position={[0, -0.2, 0]}>
        <cylinderGeometry args={[1.35, 1.06, 0.38, 48, 1, true]} />
        <meshStandardMaterial color="#342c43" side={2} roughness={0.52} metalness={0.4} />
      </mesh>
      <mesh position={[0, -0.4, 0]}>
        <cylinderGeometry args={[1.08, 1.08, 0.08, 48]} />
        <meshStandardMaterial color="#2d243a" />
      </mesh>
      <mesh rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[1.35, 0.065, 10, 48]} />
        <meshStandardMaterial color="#5d526f" metalness={0.55} />
      </mesh>
      {[-1.38, 1.38].map((x) => (
        <mesh key={x} position={[x, -0.065, 0]} rotation={[Math.PI / 2, 0, 0]}>
          <torusGeometry args={[0.25, 0.053, 8, 22]} />
          <meshStandardMaterial color="#5d526f" metalness={0.55} />
        </mesh>
      ))}
      <mesh position={[0, -0.17, 0]} scale={[1.1, 0.24, 1.1]}>
        <sphereGeometry args={[1, 36, 18]} />
        <meshStandardMaterial color="#d66422" roughness={0.73} />
      </mesh>
      {Array.from({ length: 70 }, (_, index) => {
        const angle = index * 2.39996;
        const radius = Math.sqrt(index / 70) * 1.04;
        return (
          <mesh key={index}
            position={[Math.cos(angle) * radius, 0.09 - radius * radius * 0.16, Math.sin(angle) * radius]}
            rotation={[0, angle, 0]}>
            <capsuleGeometry args={[0.023, 0.11, 2, 4]} />
            <meshStandardMaterial color={amber[index % amber.length]} />
          </mesh>
        );
      })}
      <group position={[0.58, 0.3, -0.58]} rotation={[0, -0.55, -0.24]}>
        <mesh>
          <boxGeometry args={[0.14, 0.07, 1.35]} />
          <meshStandardMaterial color="#bd8660" />
        </mesh>
        <mesh position={[0, 0, 0.69]} scale={[0.25, 0.057, 0.35]}>
          <sphereGeometry args={[1, 20, 12]} />
          <meshStandardMaterial color="#cf9570" />
        </mesh>
      </group>
    </group>
  );
}

export default function KitchenScene() {
  return (
    <Canvas
      aria-hidden="true" camera={{ position: [3, 3.2, 4], fov: 35 }} dpr={[1, 1.5]} frameloop="demand"
      fallback={<p className="scene-unavailable">3D is unavailable in this browser.</p>}
    >
      <color attach="background" args={["#291a36"]} />
      <ambientLight intensity={1.7} />
      <directionalLight position={[2, 4, 3]} intensity={3} color="#ffd4ac" />
      <HalwaPan />
      <OrbitControls enableZoom={false} enablePan={false} enableDamping={false} maxPolarAngle={Math.PI / 2} />
    </Canvas>
  );
}
