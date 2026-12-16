// The Nerdiary mouse (public/mysz-logo.svg) spinning while data is loading.
// People who ask the system for less motion see it still, with the text.

export const MOUSE_LOGO = '/mysz-logo.svg'

interface MouseLoaderProps {
  label?: string
  // Height of the mouse in pixels.
  size?: number
  // Next to the text (in a button) instead of above it.
  inline?: boolean
  className?: string
}

export const MouseLoader = ({ label = 'Ładowanie...', size = 40, inline = false, className = '' }: MouseLoaderProps) => (
  <span
    role="status"
    aria-live="polite"
    aria-label={label ? undefined : 'Ładowanie'}
    className={`inline-flex items-center justify-center text-[#7D6149] ${
      inline ? 'gap-1.5' : 'flex-col gap-2'
    } ${className}`}
  >
    <img
      src={MOUSE_LOGO}
      alt=""
      aria-hidden="true"
      style={{ height: size, width: size }}
      className="object-contain motion-safe:animate-spin motion-safe:[animation-duration:1.4s]"
    />
    {label && <span>{label}</span>}
  </span>
)
