import type { ComponentProps } from "react";
import { Slot } from "radix-ui";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";
const styles = cva(
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-full px-5 text-sm font-bold transition-colors disabled:cursor-not-allowed disabled:opacity-50",
  {
    variants: {
      variant: {
        primary: "bg-primary text-foreground hover:bg-[#ff784c]",
        outline: "border border-border bg-white hover:bg-cream",
        plain: "hover:bg-black/5",
      },
    },
    defaultVariants: { variant: "primary" },
  },
);
export function Button({
  asChild = false,
  variant,
  className,
  ...props
}: ComponentProps<"button"> &
  VariantProps<typeof styles> & { asChild?: boolean }) {
  const Tag = asChild ? Slot.Root : "button";
  return <Tag className={cn(styles({ variant }), className)} {...props} />;
}
