import { useId, useRef, useState } from 'react';

const POP_WIDTH = 360;

// A value with the model's reasoning on hover or keyboard focus. Without reasoning, the value is shown plain.
// The pop-up is fixed to the viewport so table scroll boxes cannot clip it.
export default function Why({ children, reasoning, title }) {
  const [pos, setPos] = useState(null);
  const ref = useRef(null);
  const id = useId();
  if (!reasoning) return children;

  function show() {
    const r = ref.current?.getBoundingClientRect();
    if (!r) return;
    const width = Math.min(POP_WIDTH, window.innerWidth - 16);
    const left = Math.max(8, Math.min(r.right - width, window.innerWidth - width - 8));
    const below = window.innerHeight - r.bottom > 220;
    setPos(below ? { left, top: r.bottom + 6, width } : { left, bottom: window.innerHeight - r.top + 6, width });
  }

  return (
    <span
      ref={ref}
      className="why"
      tabIndex={0}
      aria-describedby={pos ? id : undefined}
      onMouseEnter={show}
      onMouseLeave={() => setPos(null)}
      onFocus={show}
      onBlur={() => setPos(null)}
    >
      <span className="why-value">{children}</span>
      <span className="why-mark" aria-hidden="true">i</span>
      {pos && (
        <span className="why-pop" role="tooltip" id={id} style={pos}>
          {title && <strong className="why-title">{title}</strong>}
          <span className="why-text">{reasoning}</span>
        </span>
      )}
    </span>
  );
}
