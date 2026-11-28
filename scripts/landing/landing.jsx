import React, { Component, useEffect, useMemo, useRef } from 'react';
import { createRoot } from 'react-dom/client';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { Environment } from '@react-three/drei/core/Environment.js';
import { Lightformer } from '@react-three/drei/core/Lightformer.js';
import { MeshTransmissionMaterial } from '@react-three/drei/core/MeshTransmissionMaterial.js';
import { meshGradientFragmentShader } from '@paper-design/shaders';
import { Color, MathUtils, NoToneMapping, Vector4 } from 'three';
import gsap from 'gsap';
import ScrollTrigger from 'gsap/ScrollTrigger';
import { createRibbon } from './ribbon.js';

gsap.registerPlugin(ScrollTrigger);

const stage = document.querySelector('#optical-stage');
const chapters = [...document.querySelectorAll('[data-scene]')];
const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
const evidence = new URLSearchParams(location.search).has('still');
const playhead = { value: 0, darkEdge: -1, time: 0, invalidate: null };
const palette = (hex) => hex.map((value) => new Color(value));
const paleGround = new Color('#f8f3e8');
const darkGround = new Color('#12312a');
const glassTint = new Color('#b0c0b3');
const waveformTint = new Color('#729b88');
const palettes = [
  palette(['#f8f3eb', '#eec7b7', '#c8cddd', '#dee6d8', '#c6d9ca', '#f3d3ae', '#e3d0e4']),
  palette(['#fcf4e9', '#e9d5c5', '#d4ddd4', '#f8eee5', '#dde6d8', '#f4dcc0', '#dedbdb']),
  palette(['#f5ece4', '#ead6cf', '#c0d3cd', '#f5efe8', '#d5ded3', '#eedcc5', '#e3d5eb']),
  palette(['#f9f1e7', '#ecd9cd', '#d4d9de', '#f7efe8', '#d6e3d6', '#f3e3cf', '#e5d7e1']),
  palette(['#f5ece3', '#eed8c9', '#d2d2e0', '#ecf0e2', '#c7ddd2', '#f2deca', '#ddd7e3']),
  palette(['#f8f3eb', '#eec7b7', '#c8cddd', '#dee6d8', '#c6d9ca', '#f3d3ae', '#e3d0e4'])
];

const looks = [
  { x: .325, y: -.14, mobileX: .04, mobileY: -.62, scale: .99, angle: -.095, pose: 0, floor: 1, trim: .64 },
  { x: 0, y: -.35, mobileX: 0, mobileY: -.32, scale: 1.08, angle: -.055, pose: 1, floor: .20, trim: .55 },
  { x: .43, y: -.05, mobileX: .06, mobileY: -.55, scale: 1.37, angle: -.14, pose: 2, floor: .5, trim: 0 },
  { x: -.52, y: -.35, mobileX: 0, mobileY: -.13, scale: .87, angle: 0, pose: 3, floor: 0, trim: .8 },
  { x: 0, y: -.08, mobileX: 0, mobileY: -.13, scale: 1.28, angle: 0, pose: 4, floor: .25, trim: .35 },
  { x: .34, y: -.09, mobileX: .04, mobileY: -.52, scale: .98, angle: -.085, pose: 0, floor: .52, trim: .64 }
];

const clamp = (value) => MathUtils.clamp(value, 0, 1);
function chaptersAt(value) {
  const current = Math.min(4, Math.floor(value));
  return [current, current + 1, MathUtils.smoothstep(value - current, 0, 1)];
}
function blend(a, b, mix) {
  return a + (b - a) * mix;
}

function Illumination() {
  return <Environment frames={1} resolution={256} environmentIntensity={1}>
    <Lightformer form="rect" color="#fff4e5" intensity={3.3} position={[-4, 6, 6]} scale={[16, 6, 1]} target={[1, 0, 0]} />
    <Lightformer form="rect" color="#ffebd2" intensity={5.2} position={[3, 3.8, -6]} scale={[20, .9, 1]} target={[1, 0, 0]} />
    <Lightformer form="rect" color="#fff9e9" intensity={3.7} position={[1, -3.8, 5]} scale={[17, .85, 1]} target={[1, 0, 0]} />
    <Lightformer form="rect" color="#b4dacf" intensity={2.1} position={[8, 1, 1]} scale={[4.3, 10, 1]} target={[1, 0, 0]} />
    <Lightformer form="rect" color="#d2c0ed" intensity={2.1} position={[-7, 1.8, -2]} scale={[6.5, 9, 1]} target={[1, 0, 0]} />
    <Lightformer form="rect" color="#62796f" intensity={.75} position={[1, -5, -3]} scale={[16, 5, 1]} target={[1, 0, 0]} />
  </Environment>;
}

const atmosphereVertex = `
  varying vec2 v_objectUV;
  void main() {
    v_objectUV = uv - .5;
    gl_Position = vec4(position.xy, .99, 1.);
  }
`;

const atmosphereFragment = meshGradientFragmentShader
  .replace('#version 300 es', '')
  .replace('in vec2 v_objectUV;', 'varying vec2 v_objectUV;')
  .replace('out vec4 fragColor;', `
    uniform float u_darkEdge;
    uniform float u_dark;
    uniform float u_floor;
    uniform float u_center;
    uniform float u_mobile;
    uniform float u_aspect;
    uniform vec3 u_pale;
    uniform vec3 u_forest;

    float ellipse(vec2 p, vec2 center, vec2 radius, float angle) {
      vec2 q = p - center;
      float c = cos(angle), s = sin(angle);
      q = mat2(c, -s, s, c) * q;
      return length(q / radius);
    }

    float reflectedArc(vec2 uv, vec2 center, vec2 radius, float angle) {
      float d = ellipse(uv, center, radius, angle);
      float delta = (d - 1.) * 11.;
      return exp(-delta * delta);
    }
  `)
  .replace('fragColor = vec4(color, opacity);', `
    vec2 screen = v_objectUV + .5;
    float leftPorcelain = (1. - smoothstep(.17, .70, screen.x)) * .79;
    color = mix(color, u_pale, leftPorcelain);
    float shadowY = mix(.20, .13, u_mobile);
    vec2 floorCenter = vec2(u_center, shadowY);
    float spread = mix(1., 1.22, clamp((u_aspect - 1.3) * .42, 0., 1.));
    float floorShadow = exp(-pow(ellipse(screen, floorCenter, vec2(.233 / spread, .048), -.035), 2.));
    vec3 shadow = vec3(.27, .30, .23);
    color = mix(color, shadow, floorShadow * u_floor * .24);
    float leftBounce = reflectedArc(screen, floorCenter + vec2(-.071, .007), vec2(.099, .021), -.09);
    float rightBounce = reflectedArc(screen, floorCenter + vec2(.06, .021), vec2(.127, .037), .045);
    float warmBounce = exp(-pow(ellipse(screen, floorCenter + vec2(.045, -.013), vec2(.22, .073), .035), 2.));
    color += u_floor * (warmBounce * vec3(.10, .057, .022) + (leftBounce + rightBounce) * vec3(.116, .082, .04));
    float darkMask = (1. - smoothstep(u_darkEdge - .12, u_darkEdge + .09, screen.y));
    vec3 forest = mix(u_forest, color * vec3(.27, .49, .43), .37 * smoothstep(.29, .93, screen.x));
    forest += u_floor * (leftBounce + rightBounce + .5 * floorShadow) * vec3(.056, .058, .04);
    color = mix(color, forest, darkMask * u_dark);
    gl_FragColor = vec4(color, 1.);
    #include <colorspace_fragment>
  `);

function Atmosphere() {
  const shader = useRef(null);
  const uniforms = useMemo(() => ({
    u_time: { value: .8 },
    u_colors: { value: Array.from({ length: 10 }, () => new Vector4()) },
    u_colorsCount: { value: 7 },
    u_distortion: { value: .25 },
    u_swirl: { value: .095 },
    u_grainMixer: { value: 0 },
    u_grainOverlay: { value: .055 },
    u_darkEdge: { value: -1 },
    u_dark: { value: 0 },
    u_floor: { value: 1 },
    u_center: { value: .735 },
    u_mobile: { value: 0 },
    u_aspect: { value: 16 / 9 },
    u_pale: { value: paleGround },
    u_forest: { value: darkGround }
  }), []);

  useFrame(({ size }) => {
    const [left, right, mix] = chaptersAt(playhead.value);
    const a = looks[left], b = looks[right];
    const mobile = size.width <= 760;
    const material = shader.current.uniforms;
    material.u_time.value = .8 + Math.min(5, playhead.value) * .34;
    material.u_aspect.value = size.width / size.height;
    material.u_mobile.value = Number(mobile);
    material.u_center.value = .5 + .5 * (mobile ? blend(a.mobileX, b.mobileX, mix) : blend(a.x, b.x, mix));
    material.u_floor.value = blend(a.floor, b.floor, mix);
    material.u_darkEdge.value = playhead.darkEdge;
    material.u_dark.value = Number(playhead.darkEdge > -.12);
    for (let i = 0; i < 7; i += 1) {
      const first = palettes[left][i], second = palettes[right][i];
      material.u_colors.value[i].set(blend(first.r, second.r, mix), blend(first.g, second.g, mix), blend(first.b, second.b, mix), 1);
    }
  }, -2);

  return <mesh frustumCulled={false} renderOrder={-1}>
    <planeGeometry args={[2, 2]} />
    <shaderMaterial ref={shader} uniforms={uniforms} vertexShader={atmosphereVertex} fragmentShader={atmosphereFragment} depthWrite={false} toneMapped={false} />
  </mesh>;
}

function applyShape(mesh, a, b, mix) {
  const weights = mesh.morphTargetInfluences;
  weights.fill(0);
  if (a.pose) weights[a.pose - 1] += 1 - mix;
  if (b.pose) weights[b.pose - 1] += mix;
}

function Sculpture() {
  const object = useRef(null);
  const glass = useRef(null);
  const thread = useRef(null);
  const forms = useMemo(() => [createRibbon(), createRibbon(true)], []);
  useEffect(() => () => forms.forEach((geometry) => geometry.dispose()), [forms]);
  useFrame(({ size, viewport }) => {
    const [left, right, mix] = chaptersAt(playhead.value);
    const a = looks[left], b = looks[right];
    const mobile = size.width <= 760;
    const part = (name) => blend(a[name], b[name], mix);
    const framing = mobile ? Math.min(1.05, viewport.width / 9.3) : Math.min(1.15, viewport.width / 17);
    const theta = playhead.time * .35;
    object.current.position.set(
      viewport.width * part(mobile ? 'mobileX' : 'x') * .5,
      viewport.height * part(mobile ? 'mobileY' : 'y') * .5 + Math.sin(theta) * .035,
      0
    );
    object.current.scale.setScalar(part('scale') * framing);
    object.current.rotation.set(.08 + Math.sin(theta) * .077, -.08 + Math.sin(theta * .71) * .105, part('angle'));
    applyShape(glass.current, a, b, mix);
    applyShape(thread.current, a, b, mix);
    thread.current.material.opacity = part('trim') * .82;
    const waveformFocus = Math.max(0, 1 - Math.abs(playhead.value - 3));
    glass.current.material.envMapIntensity = 1 + .23 * MathUtils.smoothstep(playhead.value, 4.2, 5);
    glass.current.material.attenuationColor.copy(glassTint).lerp(waveformTint, waveformFocus);
  }, -1);

  return <group ref={object}>
    <mesh ref={glass} args={[forms[0]]} frustumCulled={false}>
      <MeshTransmissionMaterial
        samples={6} resolution={1000} backsideResolution={512}
        backside backsideThickness={.23} thickness={.49} transmission={1}
        roughness={.062} ior={1.47} chromaticAberration={.032}
        anisotropicBlur={.08} distortion={.034} distortionScale={.45}
        temporalDistortion={0} attenuationColor="#cfdbce" attenuationDistance={8}
        vertexColors clearcoat={.46} clearcoatRoughness={.13} iridescence={.095}
        iridescenceIOR={1.33} iridescenceThicknessMinimum={190} iridescenceThicknessMaximum={380}
      />
    </mesh>
    <mesh ref={thread} args={[forms[1]]} frustumCulled={false} renderOrder={1}>
      <meshBasicMaterial color="#ffe7ba" transparent depthWrite={false} toneMapped={false} />
    </mesh>
  </group>;
}

function FrameController() {
  const invalidate = useThree((state) => state.invalidate);
  const ready = useRef(0);
  useFrame(() => {
    if (ready.current < 2) {
      ready.current += 1;
      if (ready.current === 1) invalidate();
      else document.body.classList.add('optical-ready');
    }
  });
  useEffect(() => {
    playhead.invalidate = invalidate;
    let last = -1;
    const tick = (time) => {
      if (document.hidden || time - last < 1 / 27) return;
      last = time;
      playhead.time = evidence ? 0 : time;
      invalidate();
    };
    if (!evidence) gsap.ticker.add(tick);
    return () => {
      gsap.ticker.remove(tick);
      playhead.invalidate = null;
      document.body.classList.remove('optical-ready');
    };
  }, [invalidate]);
  return null;
}

class OpticalFallback extends Component {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? null : this.props.children;
  }
}

function OpticalStage() {
  return <OpticalFallback>
    <Canvas
      dpr={[1, 1.35]}
      frameloop="demand"
      camera={{ position: [0, 0, 15], fov: 38, near: .1, far: 70 }}
      gl={{ alpha: false, antialias: true, powerPreference: 'high-performance', toneMapping: NoToneMapping }}
      onCreated={({ gl }) => {
        const canvas = gl.domElement;
        canvas.addEventListener('webglcontextlost', () => document.body.classList.remove('optical-ready'));
      }}
    >
      <FrameController />
      <Atmosphere />
      <Illumination />
      <Sculpture />
    </Canvas>
  </OpticalFallback>;
}

function attachScroll() {
  const main = document.querySelector('main');
  const update = () => {
    const offsets = chapters.map((section) => section.getBoundingClientRect().top);
    const height = innerHeight;
    let value = 0;
    for (let i = 1; i < offsets.length; i += 1) {
      const chapter = offsets[i];
      const width = Math.min(height * .72, (offsets[i] - offsets[i - 1]) * .82);
      value += clamp((width - chapter) / width);
    }
    playhead.value = value;
    playhead.darkEdge = 1.14 - offsets.at(-1) / height;
    playhead.invalidate?.();
  };

  ScrollTrigger.create({ trigger: main, start: 'top top', end: 'bottom bottom', onUpdate: update, onRefresh: update });
  gsap.to('.hero-copy', {
    y: -36, scrollTrigger: { trigger: '.hero', start: 'top top', end: 'bottom top', scrub: true }
  });

  const words = gsap.utils.toArray('.listening-verbs span');
  const turns = gsap.utils.toArray('.dialogue-turns li');
  const labels = gsap.utils.toArray('.layer-legend li');
  gsap.from(words, {
    y: 15, opacity: .18, stagger: .14, ease: 'none',
    scrollTrigger: { trigger: '.listening', start: 'top 64%', end: 'top -7%', scrub: true }
  });
  gsap.from(labels, {
    x: -10, opacity: .4, stagger: .12, ease: 'none',
    scrollTrigger: { trigger: '.layers', start: 'top 64%', end: 'top 9%', scrub: true }
  });
  gsap.from(turns, {
    y: 10, opacity: .21, stagger: .18, ease: 'none',
    scrollTrigger: { trigger: '.dialogue', start: 'top 61%', end: 'top -9%', scrub: true }
  });
  const openPortals = gsap.timeline({
    scrollTrigger: { trigger: '.pathways', start: 'top 72%', end: 'top 12%', scrub: true }
  });
  openPortals.from('.pathway-student', { x: 25, y: 12, ease: 'none' }, 0)
    .from('.pathway-teacher', { x: -25, y: 12, ease: 'none' }, 0);
  update();
}

const root = createRoot(stage);
const animations = gsap.matchMedia();
animations.add('(prefers-reduced-motion: no-preference)', () => {
  root.render(<OpticalStage />);
  const context = gsap.context(attachScroll);
  return () => {
    root.render(null);
    context.revert();
  };
});
if (motion.matches) document.body.classList.remove('optical-ready');
window.addEventListener('pagehide', (event) => {
  if (!event.persisted) {
    animations.revert();
    root.unmount();
  }
});
