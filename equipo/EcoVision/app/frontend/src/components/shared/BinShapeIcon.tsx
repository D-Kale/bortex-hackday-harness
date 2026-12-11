import type { BinShape } from "@/types/ecovision";

interface BinShapeIconProps {
  shape: BinShape;
  size?: number;
  fill?: string;
  stroke?: string;
  label?: string;
  className?: string;
}

/**
 * Distinct high-contrast geometric shape icons for colorblind accessibility (Rule 11).
 */
export function BinShapeIcon({
  shape,
  size = 40,
  fill = "currentColor",
  stroke = "currentColor",
  label,
  className,
}: BinShapeIconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      role="img"
      aria-label={label ?? shape}
      className={className}
    >
      {shape === "circle" && (
        <circle
          cx="32"
          cy="32"
          r="24"
          fill={fill}
          stroke={stroke}
          strokeWidth="4"
        />
      )}
      {shape === "triangle" && (
        <polygon
          points="32,8 57,54 7,54"
          fill={fill}
          stroke={stroke}
          strokeWidth="4"
          strokeLinejoin="round"
        />
      )}
      {shape === "square" && (
        <rect
          x="10"
          y="10"
          width="44"
          height="44"
          rx="4"
          fill={fill}
          stroke={stroke}
          strokeWidth="4"
        />
      )}
      {shape === "hexagon" && (
        <polygon
          points="32,6 55,19 55,45 32,58 9,45 9,19"
          fill={fill}
          stroke={stroke}
          strokeWidth="4"
          strokeLinejoin="round"
        />
      )}
      {shape === "diamond" && (
        <>
          <polygon
            points="32,6 58,32 32,58 6,32"
            fill={fill}
            stroke={stroke}
            strokeWidth="4"
            strokeLinejoin="round"
          />
          <line
            x1="23"
            y1="23"
            x2="41"
            y2="41"
            stroke={stroke}
            strokeWidth="4.5"
            strokeLinecap="round"
          />
          <line
            x1="41"
            y1="23"
            x2="23"
            y2="41"
            stroke={stroke}
            strokeWidth="4.5"
            strokeLinecap="round"
          />
        </>
      )}
    </svg>
  );
}
