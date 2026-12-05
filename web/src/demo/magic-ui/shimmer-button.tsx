// Adapted from Magic UI shimmer-button, discovered via 21st.dev. See LICENSE.
import React, { type ComponentPropsWithoutRef, type CSSProperties } from "react"

export interface ShimmerButtonProps extends ComponentPropsWithoutRef<"button"> {
  shimmerColor?: string
  shimmerSize?: string
  borderRadius?: string
  shimmerDuration?: string
  background?: string
  className?: string
  children?: React.ReactNode
}

export const ShimmerButton = React.forwardRef<
  HTMLButtonElement,
  ShimmerButtonProps
>(
  ({ shimmerColor = "#fff", shimmerSize = "1px", borderRadius = "12px",
    shimmerDuration = "2s", background = "#143653", className, children, ...props }, ref) => (
    <button
      ref={ref}
      className={`shimmer-button ${className ?? ""}`}
      style={{
        "--shimmer-color": shimmerColor,
        "--radius": borderRadius,
        "--speed": shimmerDuration,
        "--cut": shimmerSize,
        "--bg": background,
      } as CSSProperties}
      {...props}
    >
      <span className="shimmer-spark" aria-hidden="true" />
      <span className="shimmer-backdrop" aria-hidden="true" />
      <span className="shimmer-content">{children}</span>
    </button>
  )
)

ShimmerButton.displayName = "ShimmerButton"
