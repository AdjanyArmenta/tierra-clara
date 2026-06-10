// Landing — turbina eólica + animaciones GSAP de entrada
// ── TURBINE PHYSICS ──
    const blades = document.getElementById('turbine-blades');
    let rotation = 0;
    let velocity = 0.3; // base wind speed
    let targetVelocity = 0.3;
    let lastScrollY = window.scrollY;
    let scrollTimeout;

    function animateTurbine() {
      // Smooth velocity transition (inertia)
      velocity += (targetVelocity - velocity) * 0.05;
      rotation += velocity;
      blades.setAttribute('transform', `translate(200, 200) rotate(${rotation})`);
      requestAnimationFrame(animateTurbine);
    }

    // Scroll-linked wind
    window.addEventListener('scroll', () => {
      const currentScrollY = window.scrollY;
      const scrollDelta = currentScrollY - lastScrollY;
      const scrollSpeed = Math.abs(scrollDelta);

      // Faster spin when scrolling
      targetVelocity = 0.3 + (scrollSpeed * 0.15);

      // Cap max speed
      if (targetVelocity > 8) targetVelocity = 8;

      lastScrollY = currentScrollY;

      // Return to base wind after scroll stops
      clearTimeout(scrollTimeout);
      scrollTimeout = setTimeout(() => {
        targetVelocity = 0.3;
      }, 150);
    });

    // Start animation
    animateTurbine();

    // ── GSAP ENTRANCE ANIMATIONS ──
    gsap.registerPlugin(ScrollTrigger);

    // Hero staggered entrance
    gsap.to('.hero-title', {
      opacity: 1, y: 0, duration: 1.2, delay: 0.2,
      ease: 'power3.out'
    });
    gsap.to('.hero-tagline', {
      opacity: 1, y: 0, duration: 1, delay: 0.6,
      ease: 'power3.out'
    });
    gsap.to('.hero-cta', {
      opacity: 1, y: 0, duration: 0.8, delay: 1.0,
      ease: 'power3.out'
    });

    // Scroll-triggered reveals
    const revealElements = document.querySelectorAll('.reveal');
    revealElements.forEach((el, i) => {
      if (el.closest('.hero')) return;

      gsap.to(el, {
        scrollTrigger: {
          trigger: el,
          start: 'top 88%',
          toggleActions: 'play none none none'
        },
        opacity: 1,
        y: 0,
        duration: 1,
        ease: 'power3.out',
        delay: i % 3 * 0.08
      });
    });
