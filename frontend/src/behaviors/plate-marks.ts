/**
 * The engraved marks on the two plates. A ring of a mark is one petal in some two hundred turns, so
 * the page brings the petal, and one line for the whole ring is put together here.
 */
export function drawPlateMarks(): void {
  for (const ring of document.querySelectorAll<SVGPathElement>("[data-petal]:not([d])")) {
    const numbers = (ring.dataset.petal ?? "").match(/-?\d+/g)?.map(Number) ?? [];
    const count = Number(ring.dataset.petals);
    let line = "";
    for (let turn = 0; turn < count; turn += 1) {
      const cos = Math.cos((2 * Math.PI * turn) / count);
      const sin = Math.sin((2 * Math.PI * turn) / count);
      numbers.forEach((x, at) => {
        if (at % 2) return;
        const y = numbers[at + 1] ?? 0;
        // The first pair is where the petal starts; then come two pairs for each bend.
        line += at === 0 ? "M" : at % 4 === 2 ? "q" : " ";
        line += `${Math.round(x * cos - y * sin)} ${Math.round(x * sin + y * cos)}`;
      });
    }
    ring.setAttribute("d", line);
  }
}
