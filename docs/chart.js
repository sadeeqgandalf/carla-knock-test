/** Draw an SVG chart at its real width, and again whenever that changes, so that its text stays readable on a phone. */
export function chart(svg, height, render) {
  let drawn = 0;
  const draw = () => {
    const width = Math.round(svg.getBoundingClientRect().width);
    if (!width || width === drawn) return;
    drawn = width;
    const narrow = width < 620, tall = Math.round(narrow ? height * 0.72 : height);
    svg.setAttribute("viewBox", `0 0 ${width} ${tall}`);
    render(width, tall, narrow);
  };
  new ResizeObserver(draw).observe(svg);
  draw();
}
