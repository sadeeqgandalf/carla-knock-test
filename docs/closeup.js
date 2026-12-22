// An enlarged photo with laser dots on it, and a switch that moves them from one place to another.
export function closeup({ figure, svg, buttons, picture, data, phone, moved = () => {} }) {
  const crop = matchMedia("(max-width: 760px)");  // a phone shows part of the photo, large enough to see
  const frame = () => svg.setAttribute("viewBox", crop.matches ? phone : `0 0 ${data.width} ${data.height}`);
  crop.addEventListener("change", frame);
  frame();
  svg.innerHTML = `<image href="${picture}" width="${data.width}" height="${data.height}" preserveAspectRatio="none"/>` + data.hit.map(([x, y]) => `<circle class="dot" r=".8" cx="${x}" cy="${y}"/>`).join("");
  const dots = [...svg.querySelectorAll("circle")];

  function show(at) {
    figure.dataset.at = at;
    buttons.forEach((b) => b.setAttribute("aria-pressed", b.dataset.at === at));
    dots.forEach((dot, i) => { dot.style.transform = `translate(${data[at][i][0] - data.hit[i][0]}px, ${data[at][i][1] - data.hit[i][1]}px)`; });
    moved(at);
  }
  show("hit");

  // Step through all of them once when it comes into view. A press ends that.
  let over = matchMedia("(prefers-reduced-motion: reduce)").matches;
  buttons.forEach((b) => { b.onclick = () => { over = true; show(b.dataset.at); }; });
  const seen = new IntersectionObserver(([e]) => {
    if (!e.isIntersecting) return;
    seen.disconnect();
    buttons.slice(1).forEach((b, i) => setTimeout(() => over || show(b.dataset.at), 1500 + 4000 * i));
  }, { threshold: 0.7 });
  seen.observe(figure);
}
