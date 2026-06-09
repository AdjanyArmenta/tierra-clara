// === Expedientes con labels bilingües ===
const expedientes = [
  { label: "CASE FILE", title: "Cláusula 7.2", subtitle: "Uso exclusivo del desarrollador" },
  { label: "CONTRACT", title: "30 años + prórroga", subtitle: "Contrato de arrendamiento ejidal" },
  { label: "TREATY", title: "Convenio 169 OIT", subtitle: "Consulta previa, libre, informada" },
  { label: "PERMIT", title: "MIA pendiente", subtitle: "SEMARNAT — Sin resolución" },
  { label: "ASSEMBLY", title: "Acta ejidal", subtitle: "87 de 320 ejidatarios presentes" },
  { label: "CLAUSE", title: "Arbitraje CDMX", subtitle: "Renuncia a jurisdicción local" },
  { label: "PERMIT", title: "Permiso CRE", subtitle: "Generación de 180 MW" },
  { label: "TERRITORY", title: "Tierras ejidales", subtitle: "Hopelchén, Campeche" },
  { label: "LAW", title: "Artículo 45", subtitle: "Ley Agraria — Contratos a 30 años" },
  { label: "PRECEDENT", title: "Cansahcab", subtitle: "Negado por SEMARNAT (2019)" },
  { label: "PRECEDENT", title: "Yucatán Solar", subtitle: "Amparo IV-171/2019" },
  { label: "IMPACT", title: "Reserva Los Petenes", subtitle: "Corredor biológico afectado" },
  { label: "RIGHT", title: "Consulta libre", subtitle: "Previa e informada" },
  { label: "PRECEDENT", title: "Ticul A", subtitle: "Denuncia ante CIDH" },
  { label: "REGULATION", title: "EIS — 90 días", subtitle: "Evaluación de Impacto Social" },
];

const container = document.getElementById('container');
const hook = document.getElementById('hook');
const line1 = document.getElementById('line-1');
const line2 = document.getElementById('line-2');
const hero = document.getElementById('hero');
const brandFooter = document.getElementById('brand-footer');
const btnStart = document.getElementById('btn-start');
const btnSkip = document.getElementById('btn-skip');

// === Crear expedientes en DOM ===
const expedienteElements = [];

expedientes.forEach((data) => {
  const el = document.createElement('div');
  el.className = 'expediente';

  el.innerHTML = `
    <div class="label">${data.label}</div>
    <div class="title">${data.title}</div>
    <div class="subtitle">${data.subtitle}</div>
  `;

  const startX = Math.random() * (window.innerWidth - 240);
  el.style.left = `${startX}px`;

  const initialRotation = (Math.random() - 0.5) * 30;
  el.style.transform = `rotate(${initialRotation}deg)`;
  el.dataset.baseRotation = initialRotation;

  container.appendChild(el);
  expedienteElements.push({ element: el, baseRotation: initialRotation });
});

// === Timeline maestro ===
const tl = gsap.timeline();

// FASE 1: Hook aparece línea por línea
tl.to(line1, {
  opacity: 1,
  y: 0,
  duration: 0.8,
  ease: "power2.out",
}, 0.3);

tl.to(line2, {
  opacity: 1,
  y: 0,
  duration: 0.8,
  ease: "power2.out",
}, 1.0);

// FASE 2: Hook se desvanece
tl.to(hook, {
  opacity: 0,
  y: -30,
  duration: 0.6,
  ease: "power2.in",
}, 2.6);

// FASE 3: Caen los expedientes
expedienteElements.forEach((item, i) => {
  const { element, baseRotation } = item;
  const finalY = window.innerHeight - 100 - (Math.random() * 280);
  const finalRotation = baseRotation + (Math.random() - 0.5) * 25;

  tl.to(element, {
    opacity: 1,
    duration: 0.1,
  }, 3.0 + i * 0.12);

  tl.to(element, {
    y: finalY,
    rotation: finalRotation,
    duration: 1.1,
    ease: "power2.in",
  }, 3.0 + i * 0.12);
});

// FASE 4: Expedientes se atenúan y aparece el hero
tl.to(".expediente", {
  opacity: 0.35,
  duration: 1.0,
  ease: "power1.out",
}, "-=0.2");

tl.to(hero, {
  opacity: 1,
  duration: 1.2,
  ease: "power2.out",
  onStart: () => hero.classList.add('visible'),
}, "<+0.2");

tl.to(brandFooter, {
  opacity: 1,
  duration: 0.8,
  ease: "power2.out",
}, "-=0.4");

// === Hover sutil en expedientes ===
expedienteElements.forEach(({ element, baseRotation }) => {
  element.addEventListener('mouseenter', () => {
    gsap.to(element, {
      opacity: 1,
      scale: 1.05,
      rotation: baseRotation * 0.3,
      duration: 0.3,
      ease: "power2.out",
    });
  });

  element.addEventListener('mouseleave', () => {
    gsap.to(element, {
      opacity: 0.35,
      scale: 1,
      rotation: baseRotation,
      duration: 0.3,
      ease: "power2.out",
    });
  });
});

// === Click Comencemos: transición al chat ===
btnStart.addEventListener('click', () => {
  // Expedientes barridos hacia los lados
  expedienteElements.forEach(({ element }) => {
    const direction = Math.random() > 0.5 ? 1 : -1;
    gsap.to(element, {
      x: direction * (window.innerWidth / 2 + 300),
      rotation: direction * 45,
      opacity: 0,
      duration: 0.9,
      ease: "power2.in",
      delay: Math.random() * 0.25,
    });
  });

  gsap.to(hero, {
    opacity: 0,
    y: -30,
    duration: 0.6,
    ease: "power2.in",
    delay: 0.3,
  });

  gsap.to(brandFooter, {
    opacity: 0,
    duration: 0.4,
  });

  setTimeout(() => {
    window.location.href = 'chat.html';
  }, 1200);
});

// === Skip intro: ir directo al hero ===
btnSkip.addEventListener('click', () => {
  tl.progress(1);
  btnSkip.style.display = 'none';
});

// === Inicializar hook lines como ocultas ===
gsap.set([line1, line2], { opacity: 0, y: 20 });